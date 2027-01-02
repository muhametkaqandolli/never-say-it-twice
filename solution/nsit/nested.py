"""Repositories inside the project folder: which one a rule is about, and which ones a tool call touches.

Someone may start Claude in a folder that holds several repositories. Each has its own rules, which a session started in
it uses. Only repositories count: a package someone ships may hold such files too. One behind a link that leads out of
the project folder doesn't count, and neither does a worktree of the project itself, which has the same rules.
"""

import os
import re

from . import util
from .util import expand_braces, has_rules, is_repo, real_rel

OPTION = re.compile(r"^-{1,2}[\w-]+=")
GIT_BASH_DRIVE = re.compile(r"^/([A-Za-z])(?=/|$)")


def _full(folder, path):
    path = path.replace("\\", "/") if os.name == "nt" else path
    path = util._home() + path[1:] if path == "~" or path.startswith("~/") else path
    if os.name == "nt":
        path = GIT_BASH_DRIVE.sub(r"\1:", path)
    return os.path.normpath(os.path.join(folder, path))


def _own_worktree(root, top):
    try:
        with open(os.path.join(top, ".git"), encoding="utf-8") as f:
            said = f.read(4000)
    except (OSError, ValueError):  # a folder: a repository of its own
        return False
    m = re.match(r"gitdir:\s*(.+?)[/\\]worktrees[/\\][^/\\]+\s*$", said)
    same = lambda path: os.path.normcase(os.path.realpath(path))
    return bool(m) and same(os.path.join(top, m.group(1))) == same(os.path.join(root, ".git"))


def repo_of(root, path, known=None):
    """The repository inside the project folder that holds a path (a whole one), or None. known: answers so far."""
    known = {} if known is None else known
    start = os.path.normcase(root).rstrip(os.sep) + os.sep
    top, passed = path, []
    while os.path.normcase(top).startswith(start):
        if top not in known and is_repo(top):
            # Spelled as the project folder is: /c/x/api and C:\x\api are one.
            known[top] = os.path.join(root, os.path.relpath(top, root)) \
                if real_rel(root, top) not in (None, ".") and not _own_worktree(root, top) else None
        if top in known:
            break
        passed.append(top)
        top = os.path.dirname(top)
    found = known.get(top)
    known.update((p, found) for p in passed)
    return found


def _words(command, tool):
    """The words of a command as they stand (a path may hold spaces), and then those of each command it runs, also in a
    script it hands to a shell (`bash -c '...'`), without the texts it is given, such as a commit message."""
    from .shell import commands_of, lines, split
    text = lines(command.replace("\\", "/") if tool == "PowerShell" else command, {})
    try:
        yield split(text.replace("\n", " ; "))
    except ValueError:  # an unclosed quote
        yield re.findall(r"[^\s\"'`;|&()<>]+", text)
    yield [word for one in commands_of(command, tool) or [] for word in one.split() + [";"]]


def _named(tool, tool_input, root, cwd, whole=False):
    """The whole paths a call may mean: its file, its folder, the folder a command runs in and each word of it."""
    from .shell import SHELL_TOOLS
    given = [tool_input.get(k) for k in ("file_path", "notebook_path", "path", "pattern", "glob")]
    if tool not in SHELL_TOOLS:
        return [_full(cwd, p) for p in given if isinstance(p, str) and p]
    command = str(tool_input.get("command") or "")
    if not whole:
        from . import own
        command = own.around_nsit(command, tool)  # what an nsit call quotes names no folder
        if own.only_nsit(command, tool):
            return []
    out = [cwd]
    for words in _words(command, tool):
        here, before = cwd, ""
        for word in words:
            word = OPTION.sub("", word)
            if "\0" in word:  # a heredoc's stand-in
                continue
            full = _full(here, word)
            out += [full] if here == root else [full, _full(root, word)]
            if before.lower() in ("cd", "pushd", "set-location", "-c") and os.path.isdir(full):
                here = full
            before = word
    return out


def touched(root, tool, tool_input, cwd=None, whole=False):
    """{repository: the paths in it that a call names}, for the repositories inside the project that have rules. One
    that is spelled in two ways (`/c/x/api` and `C:\\x\\api`, or a link to it) is one. whole: read the values of an nsit
    call in the command too."""
    known, tops, out = {}, {}, {}
    for path in _named(tool, tool_input if isinstance(tool_input, dict) else {}, root, cwd or root, whole):
        top = repo_of(root, path, known)
        if top is None:
            continue
        if top not in tops:
            real = os.path.normcase(os.path.realpath(top))
            tops[top] = next((t for t in out if os.path.normcase(os.path.realpath(t)) == real), top if has_rules(top) else None)
        if tops[top]:
            rel = os.path.relpath(path, top).replace(os.sep, "/")
            if rel not in out.setdefault(tops[top], []):
                out[tops[top]].append(rel)
    return out


# ---------- the repository a new rule is about ----------

def _into(root, paths):
    """(repository, the same paths from its top) when all of them lie in one repository, else None."""
    tops, out = set(), []
    for path in paths:
        plain = path.replace("\\", "/")
        fixed = re.split(r"[*?\[]", plain)[0]  # the part before a wildcard, whole folders only
        fixed = fixed if fixed == plain else fixed.rpartition("/")[0]
        full = _full(root, fixed)
        top = repo_of(root, full) if fixed and ".." not in plain.split("/") else None
        if not top:
            return None
        tops.add(top)
        there = os.path.relpath(full, top).replace(os.sep, "/")  # however it was written: ~/x/api/src, /c/x/api/src
        rest = plain[len(fixed):] or ("/" if plain.endswith("/") else "")
        out.append((there + rest) if there != "." else rest.lstrip("/"))
    return (tops.pop(), [p or "**" for p in out]) if len(tops) == 1 else None


def about(root, paths, until=None):
    """(repository, paths, until) for a rule to keep in the one repository inside a plain folder that it is about, with
    its paths and its end as they read there. None when it stays: the folder is a repository itself, whose team shares
    its rules, or the rule or its end is about something else as well."""
    if is_repo(root):
        return None
    found = _into(root, [p for path in paths for p in expand_braces(path)])
    kind, _, value = (x.strip() for x in (until or "").partition(":"))
    kind = kind.lower()  # as nsit reads it
    if found and kind in ("path-exists", "path-gone"):
        end = _into(root, [value])
        if not end or end[0] != found[0] or end[1] == ["**"]:
            return None
        until = "%s:%s" % (kind, end[1][0])
    return (found[0], found[1], until) if found else None


def inside(root):
    """The repositories directly inside a folder."""
    try:
        tops = [os.path.join(root, n) for n in sorted(os.listdir(root))]
    except OSError:
        return []
    return [t for t in tops if is_repo(t) and real_rel(root, t) is not None]


def with_ref(root, ref):
    """The names of those whose git knows a branch or tag: where an end on it can be checked."""
    from .util import git
    return [os.path.basename(t) for t in inside(root) if any(
        git(["rev-parse", "-q", "--verify", kind + ref], t) for kind in ("refs/heads/", "refs/remotes/origin/", "refs/tags/"))]
