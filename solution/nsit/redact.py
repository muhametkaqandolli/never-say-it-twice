"""The secret filter. Everything the plugin keeps passes through it before it reaches disk.

Three layers, applied in order:
1. values found in the project's .env files (secrets no pattern would recognise);
2. known token shapes and secret-named assignments (KEY=value, "password": "...");
3. long random-looking strings.

A hit is replaced with PLACEHOLDER and the rest of the text is kept, so the lesson survives.
"""

import math
import os
import re

PLACEHOLDER = "[secret removed]"

# Known token shapes. A superset of the patterns the hackathon kit's ./check greps for.
TOKEN_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)", re.S),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{16,}"),                 # Anthropic, OpenAI
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"\bglpat-[A-Za-z0-9_\-]{16,}"),                       # GitLab
    re.compile(r"\bnpm_[A-Za-z0-9]{20,}"),
    re.compile(r"\bpypi-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                     # AWS access key id
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),                   # Slack
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),                          # Google API key
    re.compile(r"\b[rsp]k_(?:live|test)_[0-9A-Za-z]{16,}"),           # Stripe
    re.compile(r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}"),   # SendGrid
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),  # JWT
    re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+"),
]

# A URL with a user and password before the host: keep the scheme and the host, drop the credentials.
URL_CREDENTIALS = re.compile(r"([a-z][a-z0-9+.\-]*://)[^/\s:@]+:[^/\s@]+@", re.I)

# Authorization schemes followed by a credential.
AUTH_SCHEME = re.compile(r"\b(Bearer|Basic)(\s+)[A-Za-z0-9._~+/\-]{16,}=*", re.I)

# Secret-named assignments: API_KEY=..., "password": "...", client_secret: ...
SECRET_NAME = (
    r"[A-Za-z0-9_.\-]*(?:secret|token|passw(?:or)?d|pwd|api[_\-]?key|access[_\-]?key|private[_\-]?key"
    r"|auth[_\-]?key|credentials?|session[_\-]?key|signing[_\-]?key|encryption[_\-]?key|dsn)[A-Za-z0-9_.\-]*"
)
ASSIGNMENT = re.compile(
    r"(?i)(\b" + SECRET_NAME + r"[\"']?\s*[:=]\s*)([\"']?)([^\s\"'`,;)}\]]{4,})(\2)"
)
REFERENCE = re.compile(r"^(?:\$\{?[A-Za-z_]|<|%[A-Za-z_]|process\.env|os\.environ|env\(|\*{3}|\[secret)")

# Secrets typed in words or passed inline, which no token shape catches. Each pattern has three groups:
# what comes before the value (kept), the value, and its closing quote (kept).
# Said in words: "the db password is X", "use token X", "API key: X", "secret = X". The value must also
# look like a secret (_secretish), so "the password is required" stays as it is.
SAID_WORD = (r"(?:pass(?:word|wd|phrase|code)|token|secret|credentials?"
             r"|(?:api|access|secret|private|auth|signing|encryption|session)[ _\-]?key)")
SAID = re.compile(r"(?i)(?P<pre>\b" + SAID_WORD + r"s?\b(?:\s+(?:is|was|=|:)|\s*[:=])?\s+(?P<q>[\"'`]?))"
                  r"(?P<value>[^\s\"'`,;)}\]]+)(?P=q)")
# A flag and its value: --password X, --api-key X, --token X (the = form is an assignment, caught below).
FLAG_WORD = (r"(?:pass(?:word|wd|phrase)|pwd|token|secret|credentials?"
             r"|(?:api|access|secret|private|auth|signing|encryption|session)[_\-]?key)")
FLAG = re.compile(r"(?i)(?P<pre>--[A-Za-z0-9\-]*" + FLAG_WORD + r"\s+(?P<q>[\"']?))(?P<value>[^\s\"']+)(?P=q)")
# Flags whose value is always a password: mysql -pX (attached, as those clients take it), sshpass -p X,
# and the password half of curl -u user:X or --user user:X.
MYSQL_P = re.compile(r"(?P<pre>\b(?:mysql\w*|mariadb\w*)\b[^\n;&|]*?\s-p(?P<q>[\"']?))(?P<value>[^\s\"']+)(?P=q)")
SSHPASS = re.compile(r"(?P<pre>\bsshpass\s+-p\s*(?P<q>[\"']?))(?P<value>[^\s\"']+)(?P=q)")
USER_PASS = re.compile(r"(?P<pre>(?:\s-u\s*|--user[=\s]\s*)(?P<q>[\"']?)[^\s:\"']+:)(?P<value>[^\s\"']+)(?P=q)")
# The same with only the password quoted: curl -u deploy:'X' (Haiku wrote it so).
USER_PASS_QUOTED = re.compile(r"(?P<pre>(?:\s-u\s*|--user[=\s]\s*)[^\s:\"']+:(?P<q>[\"']))(?P<value>[^\"'\n]+)(?P=q)")
FILE_LIKE = re.compile(r"^[\w\-.]+\.[A-Za-z]{1,5}$")
VERSION = re.compile(r"^v?\d+(?:\.\d+)+$")

# Long runs of token characters; judged by _looks_random.
CANDIDATE = re.compile(r"[A-Za-z0-9+/=_\-]{24,}")

WORDLIKE = [
    re.compile(r"[a-z]+\d*"),                       # lowercase word, maybe a version: eslint, node18
    re.compile(r"[A-Z]?[a-z]+(?:[A-Z][a-z]+)*\d*"),  # Camel or camelCase: UserProfileCard, useAuth
    re.compile(r"[A-Z]+\d*"),                       # UPPER: README, HTTP2
    re.compile(r"[A-Z]+[a-z]+(?:[A-Z][a-z]+)*"),     # HTTPServer, XMLParser
    re.compile(r"v?\d+"),                           # 2024, v3
]

BORING_VALUES = {
    "development", "production", "staging", "testing", "localhost", "true", "false", "debug",
    "info", "warning", "error", "enabled", "disabled",
}

ENV_SKIP_SUFFIXES = (".example", ".sample", ".template", ".dist", ".defaults")
PRUNE_DIRS = {".git", "node_modules", "vendor", ".venv", "venv", "dist", "build", "target", "__pycache__", ".next", ".cache"}


def _entropy(s):
    counts = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = float(len(s))
    return -sum(c / n * math.log(c / n, 2) for c in counts.values())


def _char_class(ch):
    if ch.islower():
        return 1
    if ch.isupper():
        return 2
    if ch.isdigit():
        return 3
    return 0


def _wordlike(piece):
    if len(piece) <= 3:
        return True
    return any(p.fullmatch(piece) for p in WORDLIKE)


def _looks_random(token):
    core = token.strip("=_-/+")
    if len(core) < 24:
        return False
    # Paths, package names and identifiers split into ordinary words.
    pieces = [p for p in re.split(r"[/_\-+=]", core) if p]
    if pieces and all(_wordlike(p) for p in pieces):
        return False
    classes = [_char_class(ch) for ch in core if _char_class(ch)]
    if len(classes) < 20:
        return False
    switches = sum(1 for a, b in zip(classes, classes[1:]) if a != b)
    return _entropy(core) >= 3.3 and switches >= 0.25 * (len(classes) - 1)


def _boring(value):
    v = value.strip().lower()
    return (
        v in BORING_VALUES
        or re.fullmatch(r"[\d.:]+", v) is not None
        or re.fullmatch(r"https?://(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?/?", v) is not None
    )


def _secretish(value):
    """A word after "password is" or --token that looks like a secret: 6+ characters with a digit or a symbol,
    and not a path, a file name, a URL, a version or a following flag."""
    v = value.rstrip(".")
    if len(v) < 6 or v.startswith((".", "~", "-", "@")) or "/" in v or "\\" in v or ":/" in v:
        return False
    if v.lower() in BORING_VALUES or VERSION.match(v) or FILE_LIKE.match(v):  # "password is 98765432" stays a secret
        return False
    return re.search(r"[0-9!#$%^&*+=?~@]", v) is not None


def _any_value(value):
    return True


def _not_a_number(value):
    return not re.fullmatch(r"[\d.]+", value)


# Applied in this order, each with the check its value must pass.
INLINE = [(MYSQL_P, _any_value), (SSHPASS, _any_value), (USER_PASS, _not_a_number), (USER_PASS_QUOTED, _not_a_number), (FLAG, _secretish), (SAID, _secretish)]


def env_values(root, max_depth=3):
    """Every value set in the project's .env files (not the .example ones), longest first."""
    values = set()
    if not root or not os.path.isdir(root):
        return []
    base_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        depth = dirpath.rstrip(os.sep).count(os.sep) - base_depth
        dirnames[:] = [] if depth >= max_depth else [d for d in dirnames if d not in PRUNE_DIRS]
        for name in filenames:
            if not (name == ".env" or name.startswith(".env.") or name == ".envrc" or name.endswith(".env")):
                continue
            if name.endswith(ENV_SKIP_SUFFIXES):
                continue
            values.update(_parse_env(os.path.join(dirpath, name)))
    return sorted(values, key=len, reverse=True)


def _parse_env(path):
    found = set()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return found
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        if "=" not in line:
            continue
        value = line.split("=", 1)[1].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        if len(value) >= 6 and not _boring(value):
            found.add(value)
    return found


class Redactor:
    """Redacts secrets from text. Build one per command; it reads the .env files once."""

    def __init__(self, root=None, extra_values=None):
        self.values = list(env_values(root)) if root else []
        if extra_values:
            self.values = sorted(set(self.values) | set(extra_values), key=len, reverse=True)
        self.hits = 0

    def text(self, s):
        if not isinstance(s, str) or not s:
            return s
        out = s
        for value in self.values:
            if value in out:
                self.hits += out.count(value)
                out = out.replace(value, PLACEHOLDER)
        for pattern in TOKEN_PATTERNS:
            out = self._sub(pattern, lambda m: PLACEHOLDER, out)
        out = self._sub(URL_CREDENTIALS, lambda m: m.group(1) + PLACEHOLDER + "@", out)
        out = self._sub(AUTH_SCHEME, lambda m: m.group(1) + m.group(2) + PLACEHOLDER, out)
        for pattern, check in INLINE:
            out = self._sub(pattern, lambda m, check=check: self._inline(m, check), out, count_hit=False)
        out = self._sub(ASSIGNMENT, self._assignment, out, count_hit=False)
        out = self._sub(CANDIDATE, self._candidate, out, count_hit=False)
        return out

    def _sub(self, pattern, repl, s, count_hit=True):
        def wrapped(m):
            if count_hit:
                self.hits += 1
            return repl(m)
        return pattern.sub(wrapped, s)

    def _inline(self, m, check):
        value = m.group("value")
        if PLACEHOLDER in value or REFERENCE.match(value) or not check(value):
            return m.group(0)
        self.hits += 1
        end = "." if value.endswith(".") and len(value.rstrip(".")) >= 6 else ""  # the sentence's full stop
        return m.group("pre") + PLACEHOLDER + end + m.group("q")

    def _assignment(self, m):
        value = m.group(3)
        if REFERENCE.match(value) or PLACEHOLDER in value or re.fullmatch(r"\d+", value) or _boring(value):
            return m.group(0)
        self.hits += 1
        return m.group(1) + m.group(2) + PLACEHOLDER + m.group(4)

    def _candidate(self, m):
        if not _looks_random(m.group(0)):
            return m.group(0)
        self.hits += 1
        return PLACEHOLDER

    def obj(self, value):
        """Redact every string inside a JSON-like value (dict keys included)."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.obj(v) for v in value]
        if isinstance(value, dict):
            return {self.text(k): self.obj(v) for k, v in value.items()}
        return value


def redact(text, root=None):
    """Convenience: (redacted text, number of hits)."""
    r = Redactor(root)
    return r.text(text), r.hits
