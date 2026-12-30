#!/usr/bin/env python3
"""Checks a commit against this project's kept rules (never-say-it-twice).

It reads the rules the plugin keeps, one file each in records/ beside it, every time it runs, so it
is the same file whatever the rules are: change the rules, not this file. It needs python3 and git.

  python3 .claude/never-say-it-twice/guard.py                    the staged changes (the pre-commit hook)
  python3 .claude/never-say-it-twice/guard.py --range A...B      the changes between two commits (CI)
  python3 .claude/never-say-it-twice/guard.py --list             what it checks and what it can't

It checks two kinds of pattern: a path pattern on an Edit or Write rule (no change may touch a
matching file) and a content pattern (no added line may match). A content pattern isn't looked for in
the files that say the rules: CLAUDE.md, AGENTS.md, .claude/rules/, the plugin's own and the one the
rule is kept in. A pattern for commands has nothing to match in a commit, so those rules are listed as
not checked, and so is a rule whose end date has passed. Any other end counts once the plugin has
retired the rule. Exit 1 when a rule is broken.
"""

import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RECORDS = os.path.join(HERE, "records")
ROOT = os.path.dirname(os.path.dirname(HERE))
SHOWN = 5  # matching lines shown per rule
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SAYS_RULES = re.compile(r"(?:^|/)(?:(?:CLAUDE(?:\.local)?|AGENTS)\.md$|\.claude/(?:rules|never-say-it-twice)/)")
REPORT = "<!-- nsit report:"  # how the page `nsit report --out` writes begins


class RecordError(Exception):
    pass


def load(folder=RECORDS):
    """Every kept rule's record, by id. One git can't read stops the check: a commit must not pass by accident."""
    rules = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError) as e:
            raise RecordError("can't read the rule in records/%s (%s)" % (name, e))
        if isinstance(rec, dict):
            rec["id"] = name[:-5]
            rules[rec["id"]] = rec
    return rules


def _valid(pattern):
    try:
        re.compile(pattern)
        return True
    except (re.error, TypeError):
        return False


def _order(rec):
    rid = rec.get("id") or ""
    return (rec.get("when") or "", int(rid[1:]) if re.fullmatch(r"r\d+", rid) else 0, rid)


def _end_date(rec):
    """The day a rule ended on, when that has passed (in UTC, as in the hooks), or None."""
    until = rec.get("until") or {}
    day = str(until.get("value")) if until.get("kind") == "date" else ""
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    return day if re.fullmatch(r"\d{4}-\d\d-\d\d", day) and now > day else None


def split(rules):
    """(checked, skipped) entries for the active rules that have a pattern, oldest first."""
    checked, skipped = [], []
    recs = [r for r in rules.values() if r.get("status") == "active" and (r.get("enforce") or {})]
    for rec in sorted(recs, key=_order):
        e = rec["enforce"]
        tool, path, content = (e.get("tool") or "Bash").strip(), e.get("pattern") or "", e.get("content") or ""
        if e.get("frozen"):  # a rule that leaves files alone: any change to them, whatever pattern it was given
            tool, path = "Edit", e["frozen"]
        base = {"id": rec["id"], "text": _one_line(rec.get("text"))}
        if not (path or content):
            continue
        if tool not in EDIT_TOOLS:
            reason = "a command pattern" if tool in ("Bash", "PowerShell") else \
                "a pattern for any tool call" if tool == "*" else "a pattern for %s calls" % tool
            skipped.append(dict(base, reason=reason))
            continue
        if _end_date(rec):
            skipped.append(dict(base, reason="its end date, %s, has passed" % _end_date(rec)))
            continue
        if not all(_valid(p) for p in (path, content) if p):
            skipped.append(dict(base, reason="a pattern Python can't read"))
            continue
        checked.append(dict(base, why=_one_line(rec.get("why")), who=rec.get("who") or "",
                            when=(rec.get("when") or "")[:10], file=rec.get("file") or "",
                            path=path, content=content))
    return checked, skipped


def _one_line(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


class GitError(Exception):
    pass


def _fix_env():
    """Run git from the project folder, keeping what a hook's own git told us about the repo."""
    here = os.getcwd()
    for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        if os.environ.get(name):
            os.environ[name] = os.path.abspath(os.path.join(here, os.environ[name]))
    if os.environ.get("GIT_DIR") and not os.environ.get("GIT_WORK_TREE"):
        os.environ["GIT_WORK_TREE"] = here  # git's own rule when only GIT_DIR is set
    os.chdir(ROOT)


def git(*args):
    p = subprocess.run(["git", "-c", "core.quotepath=off"] + list(args),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise GitError("git %s: %s" % (args[0], p.stderr.decode("utf-8", "replace").strip()))
    return p.stdout.decode("utf-8", "replace")


def _unquote(name):
    """A path git wrote in C-style quotes (it does for odd characters)."""
    name = name.rstrip("\t")
    if not (name.startswith('"') and name.endswith('"')):
        return name
    out, i, s = bytearray(), 0, name[1:-1]
    simple = {"n": 10, "t": 9, '"': 34, "\\": 92, "a": 7, "b": 8, "f": 12, "r": 13, "v": 11}
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            if s[i + 1] in simple:
                out.append(simple[s[i + 1]])
                i += 2
                continue
            if s[i + 1:i + 4].isdigit():
                out.append(int(s[i + 1:i + 4], 8))
                i += 4
                continue
        out += c.encode("utf-8")
        i += 1
    return out.decode("utf-8", "replace")


def _prefix():
    top = git("rev-parse", "--show-toplevel").strip()
    rel = os.path.relpath(os.path.realpath(ROOT), os.path.realpath(top)).replace(os.sep, "/")
    return "" if rel == "." else rel + "/"


def _ours(path, prefix):
    """The path relative to the project, or None when the change is outside it."""
    if not path.startswith(prefix):
        return None
    return path[len(prefix):]


def changes(diff_range=None):
    """({path: status}, {path: [(line number, added line)]}) for the change, relative to the project."""
    base = ["diff", "--no-renames", "--no-color", "--no-ext-diff"] + ([diff_range] if diff_range else ["--cached"])
    prefix = _prefix()
    touched = {}
    fields = git(*(base + ["--name-status", "-z"])).split("\0")
    for status, path in zip(fields[0::2], fields[1::2]):
        p = _ours(path, prefix)
        if p is not None and status:
            touched[p] = {"A": "added", "D": "deleted"}.get(status[0], "changed")
    added, path, n, header = {}, None, 0, True
    for line in git(*(base + ["-U0", "--src-prefix=a/", "--dst-prefix=b/"])).split("\n"):
        if line.startswith("diff --git "):
            path, header = None, True
        elif header and line.startswith("+++ "):
            name = _unquote(line[4:])
            path = _ours(name[2:], prefix) if name.startswith("b/") else None
        elif line.startswith("@@"):
            header = False
            m = re.match(r"@@ -\S+ \+(\d+)", line)
            n = int(m.group(1)) if m else 0
        elif not header and path is not None and line.startswith("+"):
            added.setdefault(path, []).append((n, line[1:]))
            n += 1
    return touched, added


def says_rules(path):
    """True for a file that says the rules, so it holds the very words a content pattern looks for."""
    if SAYS_RULES.search(path):
        return True
    if not path.lower().endswith(".md"):
        return False
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as f:
            return f.readline().startswith(REPORT)
    except OSError:
        return False


def broken(checked, touched, added):
    """[(rule, [what was found])] for every rule the change breaks."""
    out = []
    code = [path for path in sorted(added) if not says_rules(path)]
    for rule in checked:
        where = re.compile(rule["path"]) if rule.get("path") else None
        found = []
        if rule.get("content"):
            what = re.compile(rule["content"])
            for path in code:
                if path == rule.get("file") or where and not where.search(path):
                    continue
                found += ["%s:%d  + %s" % (path, n, text.strip()[:120]) for n, text in added[path] if what.search(text)]
        else:
            found = ["%s (%s)" % (path, touched[path]) for path in sorted(touched) if where.search(path)]
        if found:
            out.append((rule, found))
    return out


def report(hits):
    lines = ["never-say-it-twice: this change breaks %s, so it was stopped." %
             ("a kept rule" if len(hits) == 1 else "%d kept rules" % len(hits)), ""]
    for rule, found in hits:
        lines.append('%s: "%s"' % (rule["id"], rule["text"]))
        if rule.get("why"):
            lines.append("  Why: " + rule["why"])
        lines.append("  Kept by %s on %s in %s." % (rule.get("who") or "the team", rule.get("when") or "?", rule.get("file") or "the kept rules"))
        lines += ["  " + f for f in found[:SHOWN]]
        if len(found) > SHOWN:
            lines.append("  ... and %d more" % (len(found) - SHOWN))
        lines.append("")
    lines.append("Change it so it keeps the rule. If a rule no longer fits, change it with `nsit replace` or "
                 "`nsit retire` (this check reads them); `git commit --no-verify` skips the check once.")
    return "\n".join(lines)


def listing(checked, skipped):
    lines = ["Checked in each commit:" if checked else "No kept rule has a pattern a commit can show."]
    for r in checked:
        what = ("lines added matching /%s/" % r["content"]) + (" in files matching /%s/" % r["path"] if r.get("path") else "") \
            if r.get("content") else "changes to files matching /%s/" % r["path"]
        lines.append('  %s  %s: "%s"' % (r["id"], what, r["text"]))
    if skipped:
        lines.append("Not checked:")
        lines += ['  %s  %s: "%s"' % (r["id"], r["reason"], r["text"]) for r in skipped]
    return "\n".join(lines)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    try:
        checked, skipped = split(load())
    except RecordError as e:
        print("never-say-it-twice guard: %s" % e, file=sys.stderr)
        return 2
    if argv[:1] == ["--list"]:
        print(listing(checked, skipped))
        return 0
    diff_range = None
    if argv[:1] == ["--range"] and len(argv) == 2:
        diff_range = argv[1]
    elif argv:
        print("usage: guard.py [--range A...B | --list]", file=sys.stderr)
        return 2
    if not checked:
        return 0
    _fix_env()
    try:
        hits = broken(checked, *changes(diff_range))
    except GitError as e:
        print("never-say-it-twice guard: %s" % e, file=sys.stderr)
        return 2
    if hits:
        print(report(hits), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
