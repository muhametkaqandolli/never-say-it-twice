"""The guard: a self-contained script that checks commits against the kept rules.

Job 6 stops Claude breaking a rule twice. The guard backs the same rules outside Claude: it is
written to .claude/never-say-it-twice/guard.py and reads the rule records beside it when it runs, so
anyone with python3 can run it, before a commit (`nsit guard --install`) or in CI. It checks what a commit
can show: a path pattern on an Edit or Write rule, and a content pattern. Patterns for commands are
listed as not checked. It is written once a rule has a pattern, and again only when the plugin's copy
changes, so two branches that each enforce a rule don't both rewrite it.
"""

import os

from . import guard_script as S
from .util import STATE_DIR, git, read_text

GUARD = STATE_DIR + "/guard.py"
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard_script.py")
EDIT_TOOLS = S.EDIT_TOOLS
HOOK_MARK = "# never-say-it-twice guard"
split = S.split  # what the guard checks and what it can't, for `nsit guard`


def render(rules=None):
    """The guard reads the records itself, so its text is the same whatever the rules are."""
    return read_text(TEMPLATE)


def refresh(files, rules, force=False):
    """Rewrite the guard when it exists, when a shared rule has a pattern, or when asked. Returns True if written."""
    has_pattern = any(r.get("status") == "active" and (r.get("enforce") or {}) and not r.get("private")
                      for r in rules.values())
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
