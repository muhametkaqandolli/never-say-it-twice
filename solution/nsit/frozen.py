"""A rule that leaves files alone: "leave src/billing alone until the redesign is merged".

Such a rule is broken by any change to those files, so it needs no pattern from Claude: the hooks block every
edit there, and every command that writes there, from the first time and until the rule ends. It used to depend
on how the rule was kept. With only `--paths`, the first edit was held once and the next ones went through.

`leaves_alone` reads the rule's own words. It is strict on purpose: the rule must ban changing the files
themselves. One that rules out only some changes ("not without a test", "don't change the tax rounding in ...",
"never edit an applied migration; add a new one") is brought up once per session, as before.
"""

import os
import re

from .util import now_iso

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")

VERB = r"(?:touch|edit|modif(?:y|i)|chang(?:e|i)?|alter|mak(?:e|ing)\s+(?:any\s+)?(?:changes|edits)\s+(?:to|in)|commit\s+(?:changes\s+)?to|work\s+(?:on|in))(?:e?s|ed|d|ing|ng)?"
NOT = (r"(?:do\s+not|don'?t|never|must\s*n[o']t|should\s*n[o']t|shall\s+not|may\s+not|can\s*n[o']t|can't|not\s+to|"
       r"no\s*-?one|nobody|avoid|stop|refrain\s+from|is\s+not|are\s+not)")
BETWEEN = r"(?:\s+(?:ever|even|please|should|shall|may|must|can|is|are|to|be|get|gets|allowed|directly|manually))*"

# Where the files are named after the ban, and where they are named before it.
AFTER = [re.compile(p, re.I) for p in (
    r"\b" + NOT + BETWEEN + r"\s+" + VERB + r"\b(?P<files>.*)",
    r"\bno\s+(?:more\s+|new\s+|further\s+|other\s+)?(?:edits?|changes?|modifications?|commits?)\s+(?:to|in|on|under|inside|within)\b(?P<files>.*)",
    r"\b(?:leave|keep|let)\b(?P<files>.*?)\b(?:alone|untouched|unchanged|unmodified|frozen|as\s+(?:it|they)\s+(?:is|are)|as[ -]is|"
    r"be(?=\W*$|\s*[,;:()]|\s+(?:[—–-]|(?:because|since|as|for|at\s+all|right\s+now|now|today|yet|please)\b)))(?!\w)",  # not "be small"
    r"\bhands\s+off\b(?:\s+of\b)?(?P<files>.*)",
    r"\b(?:stay|keep)\s+(?:out\s+of|away\s+from|off)\b(?P<files>.*)",
    r"^\W*freeze\b(?P<files>.*)",
    r"\bfreeze\s+(?:on|in|of|for)\b(?P<files>.*)",
    r"\btreat\b(?P<files>.*?)\bas\s+frozen\b",
    r"\b(?:nothing|no\s+files?|no\s+code)\s+(?:in|under|inside|within|below)\b(?P<files>.*?)\b(?:is|are|gets?|may|should|can|must|will)\b.*?\b(?:touched|edited|changed|modified)\b",
)]
BEFORE = [re.compile(p, re.I) for p in (
    r"(?P<files>.*?)\b(?:is|are|stays?|remains?|must\s+(?:stay|remain)|should\s+(?:stay|remain)|has\s+to\s+stay)\s+"
    r"(?:(?:currently|now|completely|strictly|all)\s+)*(?:off[\s-]+limits|frozen|untouched|unchanged)\b",
    r"(?P<files>.*?)\b(?:must|should|may|can|is|are)\s*(?:not|n't)\s+(?:to\s+)?be\s+(?:touched|edited|changed|modified)\b",
    r"^(?P<files>[^:]+):\s*(?:please\s+)?" + NOT + BETWEEN + r"\s+" + VERB + r"\s*(?:it|this|them)?\s*$",
)]

# A condition in the ban's own sentence: some changes are fine, so the files are not simply left alone.
CONDITION = re.compile(r"\b(?:without|unless|except(?:ing|ion)?|other\s+than|apart\s+from|only|if|when(?:ever)?|before|after|"
                       r"first|more\s+than|outside|instead\s+of|rather\s+than)\b", re.I)
# Old files stay, new ones are welcome: a write there may be what the rule asks for.
GROWS = re.compile(r"\bappend[\s-]only\b|\b(?:add|create|write|make|start|use|put)\s+(?:a\s+|an\s+|it\s+in\s+a\s+)?"
                   r"(?:new|another|separate|follow[\s-]?up)\b", re.I)
READ_ONLY = re.compile(r"\bread[\s-]only\b", re.I)
UNTIL = re.compile(r"\b(?:until|till|'til|while|as\s+long\s+as|for\s+as\s+long\s+as|during)\b.*", re.I)
# "these" starts a reason only after the files were named: "src/billing these are generated", not "these files".
CUT = re.compile(r"[,;()]|\s[—–-]+\s|:\s|(?<=\S)\s+these\b|\b(?:because|since|so|for|by|from|due|whose|where|at\s+all|any\s*more|"
                 r"directly|manually|in\s+place|right\s+now|now|today|yet|please|"
                 r"(?:on|in)\s+(?:the\s+)?(?:main|master|trunk|[\w/.-]+\s+branch|this\s+(?:repo|project|branch)))\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
WORD = re.compile(r"[\w@~*./\\-]*[\w*/]")

# Words that may stand around the files' name without narrowing what is meant.
PLAIN = set("""a an the any all anything everything every each existing this that these those it its them their our your my whole entire
  or and nor in on of to under inside within below at there here file files folder folders directory directories dir code source
  sources module modules package packages page pages screen view component components area section part feature flow logic stuff
  service app site contents content generated vendored legacy old own kind else path paths tree subtree
  touch edit change modify add create delete remove move rename refactor rewrite reformat update alter commit""".split())


def _split_words(name):
    """PublicBookingPage.tsx -> public, booking, page, tsx."""
    return [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)]


def _scope_words(globs):
    words = set()
    for g in globs:
        for part in re.split(r"[/\\]", g):
            for w in _split_words(part) + [part.lower()]:
                words |= {w, w + "s", w[:-1] if w.endswith("s") else w}
    return words


def _pathlike(word):
    return ("/" in word.strip("/.") or word.endswith("/") or word.startswith("./")
            or re.fullmatch(r"[\w@.-]+\.[A-Za-z]\w{0,4}", word) is not None)


def _names_only_files(said, known):
    """The words after (or before) a ban name the files themselves and nothing inside them: the words, or None."""
    words = WORD.findall(said.replace("`", " ").replace('"', " ").replace("'s", " "))
    for w in words:
        low = w.lower()
        if not (low in PLAIN or low in known or _pathlike(w) or all(p in known | PLAIN for p in _split_words(w)) and _split_words(w)):
            return None
    return words


def leaves_alone(text, globs=()):
    """Does the rule ban every change to its files? The words that name them (maybe none, as in "don't touch
    it"), wrapped in a list so that it is true; or None."""
    text = READ_ONLY.sub("frozen", str(text or "")[:1000].replace("’", "'"))
    if GROWS.search(text):
        return None
    known = _scope_words(globs)
    for sentence in SENTENCE.split(text):
        sentence = UNTIL.sub("", sentence).strip().rstrip(".!")
        if not sentence or CONDITION.search(sentence):
            continue
        for patterns, last in ((AFTER, False), (BEFORE, True)):
            for p in patterns:
                m = p.search(sentence)
                if not m:
                    continue
                said = m.group("files")
                said = CUT.split(said)[-1 if last else 0] if CUT.search(said) else said
                words = _names_only_files(said, known)
                if words is None or last and not words:
                    continue
                if not words and not last:  # "src/billing: do not edit": what stands before the ban names them
                    continue
                return [words]
    return None


def glob_pattern(glob):
    """A path glob as a regular expression for a project-relative path."""
    g = glob.strip().replace("\\", "/")
    g = g[2:] if g.startswith("./") else g
    if not g.strip("/*"):
        return r"^"
    folder = not re.search(r"[*?\[{]", g) and "." not in g.rstrip("/").rsplit("/", 1)[-1]
    start = "^" if "/" in g.rstrip("/") or folder else "(?:^|/)"
    g, out, i, depth = g.rstrip("/") if folder or g.endswith("/") else g, "", 0, 0
    while i < len(g):
        c = g[i]
        if g.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
            continue
        if g.startswith("**", i):
            out, i = out + ".*", i + 2
            continue
        if c == "{" and "}" in g[i:]:
            out, depth = out + "(?:", depth + 1
        elif c == "}" and depth:
            out, depth = out + ")", depth - 1
        elif c == "," and depth:
            out += "|"
        else:
            out += {"*": "[^/]*", "?": "[^/]"}.get(c) or re.escape(c).replace("\\/", "/").replace("\\-", "-")
        i += 1
    if folder or glob.strip().endswith("/"):
        return start + out + "(?:/|$)"
    return start + (out[:-2] if out.endswith("/.*") else out + "$")


def _globs(rec, root, named):
    """The files a rule leaves alone: its paths, or the ones its words name when it was kept with no scope."""
    scope = rec.get("scope") or {}
    if scope.get("paths"):
        return list(scope["paths"])
    if scope.get("words") or scope.get("tools"):
        return []
    found = []
    for w in named:
        w = w.replace("\\", "/")
        w = w[2:] if w.startswith("./") else w
        if _pathlike(w) and ".." not in w and (os.path.exists(os.path.join(root, w.split("*")[0])) if "/" in w else True):
            found.append(w)
    return found


def of(rec, root):
    """{"pattern", "globs"} for a rule that leaves files alone, or None. The pattern matches a project-relative path."""
    scope = rec.get("scope") or {}
    edits = [t["pattern"] for t in scope.get("tools") or [] if t.get("tool") in EDIT_TOOLS]
    if scope.get("words") or len(edits) != len(scope.get("tools") or []):
        return None
    by_hand = given(rec) or {}
    if by_hand.get("content"):
        return None
    own = by_hand.get("pattern") if by_hand.get("tool") in EDIT_TOOLS else None
    named = leaves_alone(rec.get("text"), list(scope.get("paths") or []) + [re.sub(r"[\^$\\()|?+]", " ", p) for p in edits + ([own] if own else [])])
    if not named:
        return None
    globs = _globs(rec, root, named[0])
    patterns = sorted({glob_pattern(g) for g in globs}) or edits or ([own] if own else [])
    if not patterns:
        return None
    return {"pattern": patterns[0] if len(patterns) == 1 else "|".join("(?:%s)" % p for p in patterns), "globs": globs}


def given(rec):
    """The pattern someone gave the rule, without what `apply` added to it."""
    e = rec.get("enforce")
    return e.get("given") if e and e.get("frozen") else e


def apply(rec, root):
    """Give a rule that leaves files alone its block, or take it back when its words or its files changed."""
    by_hand, found = given(rec), of(rec, root)
    if found:
        since = (rec.get("enforce") or {}).get("since") or now_iso()
        rec["enforce"] = dict(by_hand or {"tool": "Edit", "pattern": found["pattern"]}, block_first=True, since=since,
                              frozen=found["pattern"], given=by_hand)
    else:
        rec["enforce"] = by_hand
    return found


def inside(root, path, cwd=None):
    """A path as a project-relative one, or None when it is outside."""
    full = path if os.path.isabs(path) else os.path.join(cwd or root, path)
    for norm in (os.path.abspath, os.path.realpath):
        rel = os.path.relpath(norm(full), norm(root)) if os.path.splitdrive(norm(full))[0].lower() == os.path.splitdrive(norm(root))[0].lower() else ".."
        rel = rel.replace(os.sep, "/")
        if rel != ".." and not rel.startswith("../"):
            return rel
    return None


def breaks(rec, root, tool, subject, cwd=None):
    """What this call changes among the files the rule leaves alone, or None."""
    found = of(rec, root)
    if not found:
        return None
    if tool in EDIT_TOOLS:
        rel = inside(root, subject) if subject else None
        return rel if rel and re.search(found["pattern"], rel) else None
    from . import shell
    if tool not in shell.SHELL_TOOLS:
        return None
    bases = [re.split(r"[*?\[{]", g[2:] if g.startswith("./") else g)[0].rstrip("/") for g in found["globs"]]
    for path, whole in shell.writes(subject, tool):
        rel = inside(root, path, cwd)
        if rel is None:
            continue
        if re.search(found["pattern"], rel) or re.search(found["pattern"], rel + "/"):
            return subject
        if whole and any(rel == "." or b.startswith(rel + "/") for b in bases if b):
            return subject
    return None
