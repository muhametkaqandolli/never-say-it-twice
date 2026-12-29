"""Hold the first use of a path or script that an instruction names and that is not there any more.

The stale scan (stale.py) finds such a line and says where the thing went. That note comes at session start, and
the work that follows may still go to the old place: a write there even brings the old file back beside the new one.
So the first call of a session that uses it is held once, with the new place and the commit, like a moment rule.
The same call then goes through: the person may want the old file back.

What the scan found is kept in the session's state, so a call costs one small file read and no git.
"""

import os
import re
import shlex

from .shell import ASSIGNMENT, HEREDOC_KEEP, OPERATORS, SHELL_TOOLS, SHELLS, SUBSHELL, WRAPPERS, _redirect_targets
from .util import one_line

FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "Read"}
# Programs that only look, print, or take a path as history: naming an old path there is no use of it.
NO_USE = {"git", "gh", "nsit", "ls", "dir", "find", "fd", "grep", "egrep", "fgrep", "rg", "ag", "echo", "printf", "test",
          "[", "[[", "stat", "file", "which", "rm", "rmdir", "tree", "cd", "pushd", "get-childitem", "gci", "test-path",
          "select-string", "sls", "remove-item", "ri", "del", "write-output", "write-host"}
RUNNER = re.compile(r"^(?:(?:npm|pnpm|yarn|bun)\s+(?:run(?:-script)?\s+)?([\w:.@/-]+)|make\s+([\w.-]+))")


def found(items):
    """What the scan's items say is gone, for the session's state."""
    out = []
    for it in items:
        gone = it.get("gone")
        if gone and not any(g["path"] == gone["path"] and g["kind"] == gone["kind"] for g in out):
            out.append(dict(gone, ref=it["ref"], fix=it["fix"]))
    return out


def _commands(text, tool, depth=0):
    """The words of each simple command, a program's folder kept: `./scripts/seed.sh` stays as written."""
    text = HEREDOC_KEEP.sub(r"\3", text or "")  # the body is data; the line that opens it may write a file
    inner = []
    if depth < 3:
        for m in SUBSHELL.finditer(text):
            inner += _commands(m.group(1) or m.group(2) or "", tool, depth + 1)
    text = SUBSHELL.sub(" x ", text).replace("\n", " ; ")
    if tool == "PowerShell":
        text = text.replace("\\", "/")
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return inner
    out, words = [], []
    for tok in tokens + [";"]:
        if tok not in OPERATORS:
            words.append(tok)
            continue
        while words and (ASSIGNMENT.match(words[0]) or os.path.basename(words[0]) in WRAPPERS):
            words.pop(0)
        if words and os.path.basename(words[0]) in SHELLS and "-c" in words[:-1] and depth < 3:
            out += _commands(words[words.index("-c") + 1], tool, depth + 1)
        elif words:
            out.append(words)
        words = []
    return out + inner


def _inside(root, base, path):
    """A path as a project-relative one, or None when it is outside."""
    full = os.path.abspath(path if os.path.isabs(path) else os.path.join(root, base, path))
    top = os.path.abspath(root)
    if not os.path.normcase(full).startswith(os.path.normcase(top) + os.sep):
        return None
    return full[len(top) + 1:].replace(os.sep, "/")


def _uses(root, tool, tool_input, cwd):
    """(paths, scripts) a call uses: project-relative paths, and (kind, name, folder) for package scripts."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool in FILE_TOOLS:
        path = _inside(root, cwd or root, str(ti.get("file_path") or ti.get("notebook_path") or ""))
        return ([path] if path else []), []
    if tool not in SHELL_TOOLS:
        return [], []
    paths, scripts, base = [], [], cwd or root
    for words in _commands(str(ti.get("command") or ""), tool):
        program = os.path.basename(words[0]).lower()
        if program in ("cd", "pushd", "set-location", "sl") and len(words) > 1:
            base = os.path.join(root, base, words[1])
            continue
        run = RUNNER.match(" ".join(words))
        if run:
            name = "test" if run.group(1) == "t" else run.group(1) or run.group(2)
            where = os.path.relpath(os.path.abspath(base), os.path.abspath(root)).replace(os.sep, "/") \
                if os.path.splitdrive(os.path.abspath(base))[0].lower() == os.path.splitdrive(os.path.abspath(root))[0].lower() \
                else ".."
            scripts.append(("script" if run.group(1) else "make", name, "" if where == "." else where))
        if program in NO_USE:
            words = _redirect_targets(words)[1]  # `echo x > src/lib/old.ts` still writes there
        for word in words:
            word = word.split("=", 1)[1] if word.startswith("--") and "=" in word else word
            if ("/" in word or "." in word) and "://" not in word and not word.startswith("-"):
                path = _inside(root, base, word)
                if path:
                    paths.append(path)
    return paths, scripts


def name(item):
    """One missing thing: `npm run build` and `make build` are two."""
    return "%s:%s:%s" % (item["kind"], item.get("folder") or "", item["path"])


def _still_gone(root, item):
    if item["kind"] == "path":
        return not os.path.exists(os.path.join(root, *item["path"].rstrip("/").split("/")))
    from .stale import Code
    have = (Code(root).scripts if item["kind"] == "script" else Code(root).targets)(item.get("folder") or "")
    return have is not None and item["path"] not in have


def first_use(root, items, tool, tool_input, cwd=None):
    """The reported items this call uses and that are still gone."""
    if not items:
        return []
    paths, scripts = _uses(root, tool, tool_input, cwd)
    hits = []
    for item in items:
        if item["kind"] == "path":
            old = os.path.normcase(item["path"].rstrip("/"))
            hit = any(os.path.normcase(p) == old or os.path.normcase(p).startswith(old + os.sep) for p in paths)
        else:
            hit = (item["kind"], item["path"], item.get("folder") or "") in scripts
        if hit and _still_gone(root, item):
            hits.append(item)
    return hits


def hold_reason(hits):
    return ("never-say-it-twice held this call once, because what it uses is not there any more: %s. %s"
            "If the person wants the old one used or made again, run the same call again; it goes through from now on in "
            "this session." % (
                "; ".join("%s (named in %s; fix that line with `%s`)" % (one_line(i["evidence"]), i["ref"], i["fix"])
                          for i in hits),
                "Use the new place instead. " if any(i.get("to") for i in hits) else ""))
