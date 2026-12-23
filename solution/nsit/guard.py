"""The guard: a generated, self-contained script that checks commits against the kept rules.

Job 6 stops Claude breaking a rule twice. The guard backs the same rules outside Claude: it is
written to .claude/never-say-it-twice/guard.py with every checkable pattern built in, so anyone
with python3 can run it, before a commit (`nsit guard --install`) or in CI. It checks what a commit
can show: a path pattern on an Edit or Write rule, and a content pattern. Patterns for commands are
listed as not checked. The index rewrites it on every save once it exists or a rule has a pattern.
"""

import os
import re

from .util import STATE_DIR, git, one_line, read_text

GUARD = STATE_DIR + "/guard.py"
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard_script.py")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
HOOK_MARK = "# never-say-it-twice guard"


def _valid(pattern):
    try:
        re.compile(pattern)
        return True
    except (re.error, TypeError):
        return False


def split(rules):
    """(checked, skipped) entries for the active rules that have a pattern, in id order."""
    checked, skipped = [], []
    recs = [r for r in rules.values() if r.get("status") == "active" and (r.get("enforce") or {})]
    for rec in sorted(recs, key=lambda r: int(re.sub(r"\D", "", r["id"]) or 0)):
        e = rec["enforce"]
        tool, path, content = (e.get("tool") or "Bash").strip(), e.get("pattern") or "", e.get("content") or ""
        if e.get("frozen"):  # a rule that leaves files alone: any change to them, whatever pattern it was given
            tool, path = "Edit", e["frozen"]
        base = {"id": rec["id"], "text": one_line(rec.get("text"))}
        if not (path or content):
            continue
        if tool not in EDIT_TOOLS:
            reason = "a command pattern" if tool in ("Bash", "PowerShell") else \
                "a pattern for any tool call" if tool == "*" else "a pattern for %s calls" % tool
            skipped.append(dict(base, reason=reason))
            continue
        if not all(_valid(p) for p in (path, content) if p):
            skipped.append(dict(base, reason="a pattern Python can't read"))
            continue
        checked.append(dict(base, why=one_line(rec.get("why")), who=rec.get("who") or "",
                            when=(rec.get("when") or "")[:10], file=rec.get("file") or "",
                            path=path, content=content))
    return checked, skipped


def render(rules):
    checked, skipped = split(rules)
    text = read_text(TEMPLATE)
    import pprint
    fmt = lambda v: pprint.pformat(v, width=110, sort_dicts=False)
    text = text.replace("RULES = []  # filled in by nsit", "RULES = " + fmt(checked), 1)
    text = text.replace("SKIPPED = []  # filled in by nsit", "SKIPPED = " + fmt(skipped), 1)
    return text


def refresh(files, rules, force=False):
    """Rewrite the guard when it exists, when a rule has a pattern, or when asked. Returns True if written."""
    has_pattern = any(r.get("status") == "active" and (r.get("enforce") or {}) for r in rules.values())
    if not (force or has_pattern or files.exists(GUARD)):
        return False
    text = render(rules)
    if files.read(GUARD) == text:
        return False
    files.write(GUARD, text)
    return True


# ---------- the pre-commit hook ----------

def from_top(root):
    """The guard's path from the git top level, where git runs a hook."""
    top = (git(["rev-parse", "--show-toplevel"], root) or "").strip()
    rel = os.path.relpath(os.path.realpath(os.path.join(root, *GUARD.split("/"))), os.path.realpath(top or root))
    return rel.replace(os.sep, "/")


def hook_text(root):
    rel = from_top(root)
    return ("#!/bin/sh\n%s: checks each commit against the project's kept rules.\n"
            "guard='%s'\n"
            "[ -f \"$guard\" ] || exit 0\n"
            "for py in python3 python; do\n"
            "  if $py -c '' >/dev/null 2>&1; then exec $py \"$guard\"; fi\n"
            "done\n"
            "echo 'never-say-it-twice: no python3, so the kept rules were not checked.' >&2\n"
            % (HOOK_MARK, rel.replace("'", "'\\''")))


def hook_path(root):
    rel = (git(["rev-parse", "--git-path", "hooks/pre-commit"], root) or "").strip()
    if not rel:
        return None
    return rel if os.path.isabs(rel) else os.path.join(root, rel)


def install(root):
    """Write the pre-commit hook. Returns (state, path): written, current, theirs, or no-git."""
    path = hook_path(root)
    if not path:
        return "no-git", None
    text = hook_text(root)
    old = read_text(path) if os.path.exists(path) else None
    if old is not None and HOOK_MARK not in old:
        return "theirs", path
    if old == text:
        return "current", path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(path, 0o755)
    return "written", path


def ignored(root):
    """True when git ignores the guard (and it is not tracked), so it stays on this machine."""
    out = git(["check-ignore", "-q", GUARD], root)
    return out is not None
