"""The secret filter. Everything the plugin keeps passes through it before it reaches disk.

Four layers, applied in order:
1. values found in the project's .env files, and the passwords inside them (secrets no pattern would recognise);
2. known token shapes, secret-named assignments (KEY=value, "password": "...") and passwords in commands;
3. secrets by where they stand and what they look like (spoken.py): "log in as qa with ...", a PIN, a signed link;
4. long random-looking strings.

A hit is replaced with PLACEHOLDER and the rest of the text is kept, so the lesson survives. A value recognised once
is removed from everything that goes through the same Redactor later, in any case of letters.
"""

import math
import os
import re
from urllib.parse import unquote

from . import spoken
from .util import PLACEHOLDER, walk

# Known token shapes.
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
URL_CREDENTIALS = re.compile(r"([a-z][a-z0-9+.\-]{0,30}://)[^/\s:@]*:[^/\s@]+@", re.I)

# Authorization schemes followed by a credential.
AUTH_SCHEME = re.compile(r"\b(Bearer|Basic)(\s+)[A-Za-z0-9._~+/\-]{16,}=*", re.I)

# An Authorization header whatever its scheme, and headers such as X-Partner-Auth.
AUTH_HEADER = re.compile(r"(?i)(?P<pre>\b(?:(?:proxy-)?authorization|x-[a-z0-9\-]*auth[a-z0-9\-]*)[\"']?\s*[:=]\s*(?P<q>[\"']?)"
                         r"(?:[A-Za-z][\w\-]*\s+)?)(?P<value>[^\s\"'`,;]{8,})(?P=q)")

# Secret-named assignments: API_KEY=..., "password": "...", client_secret: ...
SECRET_NAME = (
    r"[A-Za-z0-9_.\-]*(?:secret|token|passw(?:or)?d|passphrase|passcode|pwd|api[_\-]?key|access[_\-]?key|private[_\-]?key"
    r"|auth[_\-]?key|credentials?|session[_\-]?key|signing[_\-]?key|encryption[_\-]?key|dsn)[A-Za-z0-9_.\-]*"
)
ASSIGNMENT = re.compile(
    r"(?i)((?<![A-Za-z0-9_.\-])" + SECRET_NAME + r"[\"']?\s*[:=]\s*)([\"']?)([^\s\"'`,;)}\]]{4,})(\2)"
)
# The short names: pw=..., LDAP_BIND_PW=..., pin: 2804; and a password that is all digits.
SHORT_NAME = re.compile(r"(?i)(?P<pre>(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]*(?<![A-Za-z0-9])(?:pw|pass|passphrase|passcode|pin|pat|auth)[\"']?\s*[:=]\s*(?P<q>[\"']?))"
                        r"(?P<value>[^\s\"'`,;)}\]]{4,})(?P=q)")
PASSWORD_NUMBER = re.compile(r"(?i)(?P<pre>(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]*(?:password|passwd|pwd)[\"']?\s*[:=]\s*(?P<q>[\"']?))(?P<value>\d{4,})\b(?P=q)")
REFERENCE = re.compile(r"^(?:\$\{?[A-Za-z_]|<|%[A-Za-z_]|process\.env|os\.environ|env\(|\*{3}|\[secret|\{)")
CUT_SHORT = re.compile(r"[-_](?:\.{3}|…)$")  # sk-ant-..., 4f0c9e1b-…: someone left the secret out already

# Secrets typed in words or passed inline, which no token shape catches. Each pattern has three groups:
# what comes before the value (kept), the value, and its closing quote (kept).
# Said in words: "the db password is X", "use token X", "API key: X", "secret = X". The value must also
# look like a secret (_secretish), so "the password is required" stays as it is.
SAID_WORD = (r"(?:pass(?:word|wd|phrase|code)|token|secret|credentials?"
             r"|(?:api|access|secret|private|auth|signing|encryption|session)[ _\-]?key)")
SAID = re.compile(r"(?i)(?P<pre>\b" + SAID_WORD + r"s?\b(?:(?:\s+(?:is|was|=|:)|\s*[:=])\s+|\s+(?!\d+\b))(?P<q>[\"'`]?))"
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
# Other clients whose flag or argument is always a password.
CLIENTS = [re.compile(r"(?P<pre>" + head + r"(?P<q>[\"']?))(?P<value>[^\s\"']+)(?P=q)") for head in (
    r"\bredis-cli\b[^\n;&|]*?\s(?:-a|--pass)\s+", r"\bdocker\s+login\b[^\n;&|]*?\s-p\s+",
    r"\b(?:sqlcmd|osql|bcp)\b[^\n;&|]*?\s-P\s*", r"\b(?:un)?zip\b[^\n;&|]*?\s-P\s+", r"\b7za?\b[^\n;&|]*?\s-p",
    r"\bldap\w+\b[^\n;&|]*?\s-w\s+", r"\bmongo\w*\b[^\n;&|]*?\s-p\s+", r"\bopenssl\b[^\n;&|]*?\bpass:",
    r"\bopenssl\s+enc\b[^\n;&|]*?\s-k\s+", r"\s-(?:(?:src|dest)?(?:store|key)pass)\s+",
    r"\b(?:IDENTIFIED\s+BY|identified\s+by)\s+(?=[\"'])",
)] + [re.compile(r"(?P<pre>\becho\s+(?:-n\s+)?(?P<q>[\"']?))(?P<value>[^\s\"']+)(?P=q)(?=\s*\|\s*(?:sudo\s+-S|docker\s+login)\b)")]
FILE_LIKE = re.compile(r"^[\w\-.]+\.[A-Za-z]{1,5}$")
VERSION = re.compile(r"^v?\d+(?:\.\d+)+$")

# Long runs of token characters; judged by _looks_random.
CANDIDATE = re.compile(r"[A-Za-z0-9+/=_\-]{24,}")

COMMIT = re.compile(r"(?i)\b(?:commits?|sha(?:256)?|digest|rev(?:ision)?)\b[^.;\n]*$")

WORDLIKE = [
    re.compile(r"[a-z]+\d*"),                       # lowercase word, maybe a version: eslint, node18
    re.compile(r"[A-Z]?[a-z]+(?:[A-Z][a-z]+)*\d*"),  # Camel or camelCase: UserProfileCard, useAuth
    re.compile(r"[A-Z]+\d*"),                       # UPPER: README, HTTP2
    re.compile(r"[A-Z]+[a-z]+(?:[A-Z][a-z]+)*"),     # HTTPServer, XMLParser
    re.compile(r"v?\d+"),                           # 2024, v3
    re.compile(r"(?:[A-Z][a-z]{2,}|V?\d{1,2}(?=[A-Z]|$))+"),  # PaymentWebhookV3Controller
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


def _with_digit(value):
    return re.search(r"\d", value) is not None


def _short_value(value):
    """What follows `pw=` or `pin:`: a digit in it, and no version or name@version (`pin: node@22`)."""
    return _with_digit(value) and not re.search(r"[@/.]\d|^[~^]|^v?\d+\.", value)


# Applied in this order, each with the check its value must pass.
INLINE = ([(MYSQL_P, _any_value), (SSHPASS, _any_value)] + [(p, _any_value) for p in CLIENTS]
          + [(USER_PASS, _not_a_number), (USER_PASS_QUOTED, _not_a_number), (AUTH_HEADER, _with_digit), (SHORT_NAME, _short_value),
             (PASSWORD_NUMBER, _any_value), (FLAG, _secretish), (SAID, _secretish)])


def env_values(root, max_depth=3):
    """Every value set in the project's .env files (not the .example ones), longest first."""
    return sorted(_env(root, max_depth)[0], key=len, reverse=True)


def _env(root, max_depth=3):
    """(whole values, secret parts of them) of the project's .env files. A part is removed only where it stands
    alone: it may be short or a plain word."""
    values, parts = set(), set()
    if not root or not os.path.isdir(root):
        return values, parts
    base_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in walk(root):
        depth = dirpath.rstrip(os.sep).count(os.sep) - base_depth
        dirnames[:] = [] if depth >= max_depth else [d for d in dirnames if d not in PRUNE_DIRS]
        for name in filenames:
            if not (name == ".env" or name.startswith(".env.") or name == ".envrc" or name.endswith(".env")):
                continue
            if name.endswith(ENV_SKIP_SUFFIXES):
                continue
            for key, value in _parse_env(os.path.join(dirpath, name)):
                if len(value) >= 6 and not _boring(value):
                    values.add(value)
                parts.update(_parts(key, value))
    return values, parts


SECRET_KEY = re.compile(r"(?i)(?:^|_)(?:pass(?:word|wd|phrase|code)?|pwd|pw|pin|secret|token|auth|credentials?|(?:api_?)?key)(?:$|_)")


def _parts(key, value):
    """The secrets inside one .env value: the password of a URL or a DSN, a token in a link, user:password."""
    found = [m.group(1) for m in re.finditer(r"://[^/\s:@]*:([^/\s@]+)@", value)]
    found += [m.group(1) for m in re.finditer(
        r"(?i)(?:^|[?&;\s])[\w.\-]*(?:token|sig|signature|secret|password|pwd|key|pass)=([^&;\s]+)", value)]
    if SECRET_KEY.search(key) and "://" not in value:
        pair = re.match(r"^[^\s:]+:([^\s:]+)$", value)
        found += [value] + ([pair.group(1)] if pair else [])
    found += [unquote(f) for f in found]
    return {f for f in found if len(f) >= 4 and f.lower() not in BORING_VALUES and not REFERENCE.match(f)}


def _parse_env(path):
    """[(name, value)] of one .env file."""
    found = []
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
        key, value = [x.strip() for x in line.split("=", 1)]
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        found.append((key, value))
    return found


class Redactor:
    """Redacts secrets from text. Build one per command; it reads the .env files once."""

    def __init__(self, root=None, extra_values=None):
        values, parts = _env(root) if root else (set(), set())
        self.values = sorted(values | set(extra_values or ()), key=len, reverse=True)
        self.parts = set(parts)
        self.alone = set(parts)  # removed only where they stand alone: .env parts, and what was recognised so far
        self.hits = 0

    def text(self, s):
        """Redact a text people read: a prompt, a rule, a reason, a command."""
        return self._text(s, True)

    def name(self, s):
        """Redact a pattern, a path or an id: only what is certain, so that it keeps working."""
        return self._text(s, False)

    def _text(self, s, prose):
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
        if prose:
            for a, b in reversed(spoken.find(out, PLACEHOLDER)):
                self._learn(out[a:b])
                self.hits += 1
                out = out[:a] + PLACEHOLDER + out[b:]
        out = self._sub(CANDIDATE, self._candidate, out, count_hit=False)
        # In any case of letters: a key or a signature may lower-case what it is made from, and a lower-cased password
        # is still the password. Step 2 kept a failure's key as `curl deploy:<password>` lower-cased, beside the
        # command this Redactor had just taken the same password out of.
        for value in sorted(self.alone, key=len, reverse=True):
            if value.lower() in out.lower():
                alone = re.compile(r"(?<![\w-])" + re.escape(value) + r"(?![\w-])", re.I)
                out = self._sub(alone, lambda m: PLACEHOLDER, out)
        return out

    def _learn(self, value):
        """Remember a recognised value, so that a second mention goes too. Not a short or a plain one: 2804 may be a port."""
        if len(value) >= 6 and re.search(r"[0-9!#$%^&*+=?~@]", value) and not value.isdigit():
            self.alone.add(value)

    def _sub(self, pattern, repl, s, count_hit=True):
        def wrapped(m):
            if count_hit:
                self.hits += 1
            return repl(m)
        return pattern.sub(wrapped, s)

    def _inline(self, m, check):
        value = m.group("value")
        if PLACEHOLDER in value or REFERENCE.match(value) or CUT_SHORT.search(value) or not check(value):
            return m.group(0)
        self.hits += 1
        self._learn(value.rstrip("."))
        end = "." if value.endswith(".") and len(value.rstrip(".")) >= 6 else ""  # the sentence's full stop
        return m.group("pre") + PLACEHOLDER + end + m.group("q")

    def _assignment(self, m):
        value = m.group(3)
        if value.startswith(":") or REFERENCE.match(value) or CUT_SHORT.search(value) or PLACEHOLDER in value or re.fullmatch(r"\d+", value) or _boring(value):
            return m.group(0)
        self.hits += 1
        self._learn(value)
        return m.group(1) + m.group(2) + PLACEHOLDER + m.group(4)

    def _candidate(self, m):
        link = re.search(r"[a-z]+://[^\s\"'`<>]*$", m.string[max(0, m.start() - 300):m.start()], re.I)
        if link and "/" in m.group(0) and spoken.public_link(link.group(0) + m.group(0)):
            return m.group(0)  # a document, a commit, a design: the link is what the text is about
        if not _looks_random(m.group(0)):
            return m.group(0)
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", m.group(0)) and COMMIT.search(m.string[max(0, m.start() - 40):m.start()]):
            return m.group(0)  # a full commit id, said to be one
        self.hits += 1
        return PLACEHOLDER

    def obj(self, value):
        """Redact every string inside a JSON-like value (dict keys included)."""
        known = len(self.alone)
        out = self._obj(value, True)
        return self._obj(out, True) if len(self.alone) > known else out  # what was learned late may stand early

    def kept(self, value):
        """Redact something kept before, without what was recognised since: `use token push.*--force` in one rule's
        words must not cut `push.*--force` out of another rule's pattern, which then blocks nothing."""
        known, self.alone = self.alone, set(self.parts)
        try:
            return self.obj(value)
        finally:
            self.alone = known

    def _obj(self, value, prose):
        if isinstance(value, str):
            return self._text(value, prose)
        if isinstance(value, list):
            return [self._obj(v, prose) for v in value]
        if isinstance(value, dict):
            return {self.name(k): self._obj(v, prose and k not in NAMES) for k, v in value.items()}
        return value


# Fields that hold a pattern, a path, a branch or an id, not words.
NAMES = {"id", "tool", "pattern", "frozen", "content", "paths", "value", "file", "anchors", "when", "since", "kind",
         "session_id"}


def redact(text, root=None):
    """Convenience: (redacted text, number of hits)."""
    r = Redactor(root)
    return r.text(text), r.hits
