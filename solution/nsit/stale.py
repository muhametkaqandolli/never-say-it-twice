"""Job 2, part two: notice when an instruction has gone stale because the code moved.

Every instruction file is read: CLAUDE.md at any depth, a person's .claude/rules/ files, and every rule
the plugin keeps (its text, reason, paths and anchors). From each line come the things it points at:
backticked text, path-like words, package scripts (`npm run x`, `pnpm x`) and make targets.

- A path that is missing is stale only when git history shows it existed. The line then gets the commit
  that moved or deleted it and, when git saw a rename, the new place. A move not committed yet counts
  too. A word git never knew is left alone, so prose and planned paths make no noise.
- A script or make target is stale when package.json or the Makefile had it and lost it.
- A line the plugin wrote and a person then edited by hand no longer matches its record.

The plugin never edits a line by itself here. Claude gets each stale line with its evidence and a
suggested `nsit update` (or `nsit retire`, or `nsit replace` for an edited line), and decides.
"""

import collections
import difflib
import json
import os
import re

from . import places as P
from .state import STATE, read_json, write_json
from .util import git, one_line

REPORTED = STATE + "/stale.json"
MAX_REPORTS = 3        # a stale line comes up in at most this many sessions
MAX_LOOKUPS = 60       # git history lookups per scan, so a big file can't slow a hook down
MAX_ITEMS = 12

TICK = re.compile(r"`([^`\n]{2,160})`")
PATHY = re.compile(
    r"(?<![\w@:/.~$-])(?:\.{1,2}/)?[\w.-]+(?:/[\w.*-]+)+/?"
    r"|(?<![\w@:/.~$-])[\w-]+(?:\.[\w-]+)*\.(?:md|mdx|ts|tsx|js|jsx|mjs|cjs|json|py|sql|sh|ya?ml|toml|css|scss|html|"
    r"go|rs|rb|java|kt|swift|txt|lock|cfg|ini|conf|xml|vue|svelte|php|cs)\b")
RUN = re.compile(r"\b(npm|pnpm|yarn|bun)\s+(?:run(?:-script)?\s+)?([\w:.@/-]+)|\bmake\s+([\w.-]+)")
NPM_SHORT = {"test", "t", "start", "stop", "restart"}
PM_BUILTIN = {"install", "i", "ci", "add", "remove", "rm", "uninstall", "un", "up", "upgrade", "update", "dlx",
              "exec", "x", "create", "init", "why", "outdated", "audit", "link", "unlink", "publish", "pack",
              "store", "list", "ls", "info", "view", "import", "patch", "rebuild", "prune", "config", "set",
              "cache", "global", "workspace", "workspaces", "dedupe", "env", "bin", "root", "login", "logout",
              "version", "help", "node", "--version", "-v"}


# ---------- what a line points at ----------

def _clean(token):
    t = token.strip().strip("'\"()[]{}<>,;")
    t = re.sub(r":\d+(?::\d+)?$", "", t)      # src/a.ts:12
    t = t.rstrip(".,:;")
    return t[2:] if t.startswith("./") else t


def _is_path(t):
    if not t or " " in t or "://" in t or t.startswith(("/", "@", "~", "$", "-", "#", "http", "www.")):
        return False
    if any(c in t for c in "<>|=(){}"):
        return False
    return "/" in t or bool(PATHY.fullmatch(t)) or (t.startswith(".") and len(t) > 2)


def refs_in(text):
    """(kind, value) pairs a line points at: ("path", p), ("script", name) or ("make", target)."""
    found = []

    def add(item):
        if item not in found:
            found.append(item)

    def from_command(cmd):
        for pm, name, target in RUN.findall(cmd):
            if target:
                add(("make", target))
            elif name and not name.startswith("-"):
                explicit = re.search(r"\b%s\s+run" % pm, cmd) is not None
                if explicit or (pm == "npm" and name in NPM_SHORT) or (pm != "npm" and name not in PM_BUILTIN):
                    add(("script", "test" if name == "t" else name))

    for tick in TICK.findall(text):
        t = _clean(tick)
        if " " in tick.strip():
            from_command(tick)
            for word in tick.split():
                w = _clean(word)
                if _is_path(w) and ("/" in w or PATHY.fullmatch(w)):
                    add(("path", w))
        elif _is_path(t):
            add(("path", t))
    rest = TICK.sub(" ", text)
    from_command(rest)
    for word in PATHY.findall(rest):
        w = _clean(word)
        if _is_path(w):
            add(("path", w))
    return found


# ---------- the code as it is now ----------

class Code:
    """What the scan needs to know about the project, read once."""

    def __init__(self, root):
        self.root = root
        self.lookups = 0
        self._status = None
        self._scripts = {}
        self._targets = {}

    def exists(self, path, folder=""):
        base = re.split(r"[*?\[]", path)[0] if any(c in path for c in "*?[") else path
        base = base.rstrip("/")
        if not base:
            return True  # a glob over everything
        for where in ([folder, ""] if folder else [""]):
            if os.path.exists(os.path.join(self.root, *(where.split("/") if where else []), *base.split("/"))):
                return True
        return False

    def status(self):
        """Uncommitted moves and deletions: ({old: new}, {deleted}, [untracked])."""
        if self._status is None:
            moved, deleted, untracked = {}, set(), []
            out = git(["status", "--porcelain=v1", "-M", "--untracked-files=all"], self.root) or ""
            for line in out.splitlines():
                code, rest = line[:2], line[3:]
                if "R" in code and " -> " in rest:
                    old, new = rest.split(" -> ", 1)
                    moved[old.strip('"')] = new.strip('"')
                elif "D" in code:
                    deleted.add(rest.strip('"'))
                elif code == "??":
                    untracked.append(rest.strip('"'))
            self._status = (moved, deleted, untracked)
        return self._status

    def scripts(self, folder=""):
        if folder not in self._scripts:
            path = os.path.join(self.root, *(folder.split("/") if folder else []), "package.json")
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                self._scripts[folder] = dict(data.get("scripts") or {}) if isinstance(data, dict) else None
            except (OSError, ValueError):
                self._scripts[folder] = None
        return self._scripts[folder]

    def targets(self, folder=""):
        if folder not in self._targets:
            path = os.path.join(self.root, *(folder.split("/") if folder else []), "Makefile")
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    self._targets[folder] = set(re.findall(r"^([\w.-]+)\s*:(?!=)", f.read(), re.M))
            except OSError:
                self._targets[folder] = None
        return self._targets[folder]

    def git(self, args):
        self.lookups += 1
        return git(args, self.root)


def _dir_move(path, pairs):
    """Where a folder went, from the renames of the files that were in it."""
    prefix = path.rstrip("/") + "/"
    votes = collections.Counter()
    for old, new in pairs:
        if old.startswith(prefix):
            suffix = old[len(prefix):]
            if new.endswith("/" + suffix) or new == suffix:
                votes[new[: len(new) - len(suffix)].rstrip("/")] += 1
    if not votes:
        return None
    to = votes.most_common(1)[0][0]
    return to + "/" if path.endswith("/") else to


def where_now(code, path):
    """For a missing path git knew: {"to", "commit", "how"}; None when git never knew it."""
    plain = path.rstrip("/")
    if any(c in plain for c in "*?["):
        plain = re.split(r"[*?\[]", plain)[0].rstrip("/")
        if not plain:
            return None
    moved, deleted, untracked = code.status()
    if plain in moved:
        return {"to": moved[plain] + ("/" if path.endswith("/") else ""), "how": "moved, not committed yet", "commit": None}
    to = _dir_move(plain + "/" if path.endswith("/") else plain, list(moved.items()))
    if to:
        return {"to": to, "how": "moved, not committed yet", "commit": None}
    gone_now = plain in deleted or any(d.startswith(plain + "/") for d in deleted)
    if gone_now:
        name = plain.rsplit("/", 1)[-1]
        same = [u for u in untracked if u.rsplit("/", 1)[-1] == name] or \
               sorted({u[: u.index("/" + name + "/") + len(name) + 1] for u in untracked if "/" + name + "/" in "/" + u})
        if len(same) == 1:
            return {"to": same[0] + ("/" if path.endswith("/") else ""), "how": "moved, not committed yet", "commit": None}
        return {"to": None, "how": "deleted, not committed yet", "commit": None}
    if code.lookups >= MAX_LOOKUPS:
        return None
    if not code.git(["log", "-1", "--format=%h", "--", plain]):
        return None  # git never knew it: a word, not a path
    gone = code.git(["log", "-1", "--no-renames", "--diff-filter=D", "--date=short", "--format=%h%x09%ad%x09%s", "--", plain])
    if not gone:
        return None
    h, date, subject = (gone.split("\t") + ["", ""])[:3]
    pairs = []
    for line in (code.git(["show", "-M", "--name-status", "--format=", h]) or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].startswith("R"):
            pairs.append((parts[1], parts[2]))
    to = next((new for old, new in pairs if old == plain), None)
    if to and path.endswith("/"):
        to += "/"
    if not to:
        to = _dir_move(plain + "/" if path.endswith("/") else plain, pairs)
    commit = '%s (%s, "%s")' % (h, date, one_line(subject)[:90])
    return {"to": to, "how": "moved" if to else "deleted", "commit": commit}


def lost(code, kind, name, folder=""):
    """For a script or make target that is missing now but was there before: (evidence, closest)."""
    have = code.scripts(folder) if kind == "script" else code.targets(folder)
    if have is None or name in have:
        return None
    if code.lookups >= MAX_LOOKUPS:
        return None
    fname = os.path.join(folder, "package.json" if kind == "script" else "Makefile").replace(os.sep, "/")
    needle = ('"%s":' % name) if kind == "script" else ("%s:" % name)
    hit = code.git(["log", "-1", "-S" + needle, "--date=short", "--format=%h%x09%ad%x09%s", "--", fname])
    if not hit:
        return None  # it was never there: a builtin, or another package
    h, date, subject = (hit.split("\t") + ["", ""])[:3]
    close = difflib.get_close_matches(name, sorted(have), n=1, cutoff=0.6)
    what = "script" if kind == "script" else "make target"
    return ('%s no longer has the %s `%s`; it was removed in %s (%s, "%s")'
            % (fname, what, name, h, date, one_line(subject)[:90]), close[0] if close else None, h)


# ---------- the scan ----------

def _q(text):
    return "'%s'" % str(text).replace("'", "'\\''")


def _command_text(kind, name, line):
    """The text in the line that names a script, so `update` can swap it: "npm run test:unit"."""
    if kind == "make":
        m = re.search(r"\bmake\s+%s\b" % re.escape(name), line)
    else:
        m = re.search(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run(?:-script)?\s+)?%s(?![\w:.-])" % re.escape(name), line)
    return m.group(0) if m else name


def _check(code, ref, text, folder, extra_paths=()):
    items = []
    seen = set()
    refs = refs_in(text) + [("path", p) for p in extra_paths]
    for kind, value in refs:
        if (kind, value) in seen:
            continue
        seen.add((kind, value))
        if kind == "path":
            if any(c in value for c in "*?["):
                value = re.split(r"[*?\[]", value)[0]  # a glob is checked, and updated, by its folder
                if not value.rstrip("/"):
                    continue
            if code.exists(value, folder):
                continue
            where = where_now(code, value)
            if not where:
                continue
            if where["to"]:
                evidence = "`%s` %s to `%s`%s" % (value, where["how"], where["to"], " in " + where["commit"] if where["commit"] else "")
                fix = "nsit update %s --from %s --to %s" % (ref, _q(value), _q(where["to"]))
            else:
                evidence = "`%s` was %s%s" % (value, where["how"], " in " + where["commit"] if where["commit"] else "")
                fix = ("nsit update %s --from %s --to <where it lives now>, or nsit retire %s --reason "
                       "'<why it no longer applies>'" % (ref, _q(value), ref))
            items.append({"ref": ref, "what": value, "evidence": evidence, "fix": fix, "key": where["commit"] or where["how"]})
        else:
            found = lost(code, kind, value, folder)
            if not found:
                continue
            evidence, close, commit = found
            old = _command_text(kind, value, text)
            if close:
                fix = "nsit update %s --from %s --to %s" % (ref, _q(old), _q(old[: len(old) - len(value)] + close))
            else:
                fix = "nsit update %s --from %s --to <what runs it now>, or nsit retire %s --reason '...'" % (ref, _q(old), ref)
            items.append({"ref": ref, "what": old, "evidence": evidence, "fix": fix, "key": commit})
    return items


def _lines(files, path):
    return files.read(path).splitlines()


def scan(root, files, index):
    """Every stale reference in the project's instructions, with its evidence and a suggested fix."""
    code = Code(root)
    items = []
    for f in P.instruction_files(root):
        lines = _lines(files, f)
        folder = f.rsplit("/", 1)[0] if "/" in f and not f.startswith(".claude/") else ""
        in_comment = False
        for i, line in enumerate(lines):
            s = line.strip()
            if P.COMMENT_RE.match(s):
                continue
            if s.startswith("<!--"):
                in_comment = "-->" not in s
                continue
            if in_comment:
                in_comment = "-->" not in s
                continue
            if not s or P.comment_below(lines, i):
                continue  # a kept rule: checked through its record below
            items += _check(code, "%s:%d" % (f, i + 1), line, folder)
    for rec in index.active():
        text = " ".join(x for x in (rec.get("text"), rec.get("why")) if x)
        extra = list(rec["scope"].get("paths") or []) + [a for a in rec.get("anchors") or [] if _is_path(_clean(a))]
        items += _check(code, rec["id"], text + " " + " ".join("`%s`" % a for a in rec.get("anchors") or [] if " " in a),
                        "", extra)
        items += _drift(files, rec)
    # Bottom of each file first, so a retire never shifts the line number of a fix still to come.
    items.sort(key=lambda it: (it["ref"].rsplit(":", 1)[0], -int(it["ref"].rsplit(":", 1)[1]) if ":" in it["ref"] else 0))
    return items[:MAX_ITEMS]


def _drift(files, rec):
    """A line the plugin wrote that a person edited by hand no longer says what its record says."""
    if rec.get("place") != "inline" or not rec.get("file"):
        return []
    lines = _lines(files, rec["file"])
    ci = P.find_comment(lines, rec["id"])
    li = P.rule_line_above(lines, ci) if ci is not None else None
    if li is None:
        return []
    now = P.strip_mark(lines[li])
    kept = rec["text"] if rec.get("origin") == "person" else P.strip_mark(P.rule_line(rec))
    if one_line(now) == one_line(kept):
        return []
    rule, _, why = now.partition(" Why: ")
    fix = "nsit replace %s --rule %s%s" % (rec["id"], _q(rule.strip()), (" --why " + _q(why.strip())) if why.strip() else "")
    return [{"ref": rec["id"], "what": "the line", "key": "edited",
             "evidence": '%s:%d was edited by hand, but its record %s still says "%s"' % (rec["file"], li + 1, rec["id"], kept),
             "fix": fix + " (keeps the line as it is now, with fresh bookkeeping), or put the line back"}]


# ---------- reporting ----------

def key(item):
    """Names a stale reference across sessions: its file or rule, what it points at, and the change."""
    return "%s|%s|%s" % (item["ref"].rsplit(":", 1)[0], item["what"], item["key"])


def fresh(root, sid, items, redactor, already=(), where=REPORTED, keyfn=None, most=MAX_REPORTS):
    """Items to report in this session: not reported here yet, and seen in fewer than `most` sessions."""
    path = os.path.join(root, *where.split("/"))
    seen = read_json(path)
    out = []
    for it in items:
        it["id"] = k = (keyfn or key)(it)
        sessions = seen.get(k) or []
        if k in already or (sid not in sessions and len(sessions) >= most):
            continue
        if sid not in sessions:
            seen[k] = (sessions + [sid])[-most:]
        out.append(it)
    if out:
        write_json(root, path, seen, redactor)
    return out


def stop_reason(items):
    parts = ["never-say-it-twice: %s reported at the start of this session still %s at something that changed, "
             "and nothing was updated:" % ("an instruction" if len(items) == 1 else "%d instructions" % len(items),
                                         "points" if len(items) == 1 else "point")]
    for it in items:
        parts.append("%s (%s; fix: `%s`)." % (it["ref"], it["evidence"], it["fix"]))
    parts.append("Fix them now, one `nsit` command at a time, then finish. If one should stay as it is, end with a "
                 "one-line note saying why.")
    return " ".join(parts)


def note(items, after=None):
    head = ("never-say-it-twice: %s changed%s, so %s now point%s at the wrong thing:"
            % ("this instruction refers to something that" if len(items) == 1 else "these instructions refer to things that",
               " " + after if after else " in the code",
               "it" if len(items) == 1 else "they", "s" if len(items) == 1 else ""))
    parts = [head]
    for it in items:
        parts.append("- %s: %s. Fix: `%s`" % (it["ref"], it["evidence"], it["fix"]))
    parts.append("Run each fix on its own, in the order given, before you go on: `nsit update` changes only that "
                 "reference, keeps the rest of the line, and records why. If one should stay as it is, say so in one line.")
    return "\n".join(parts)
