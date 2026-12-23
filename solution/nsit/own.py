"""The plugin's own calls: one plain `nsit` command, as Claude runs it to keep a rule.

The PreToolUse hook lets such a call run without a permission prompt, so a rule can be kept in a normal
interactive session where nothing is allowed in advance. `nsit` writes only the project's markdown
instruction files and .claude/, and every record goes through the secret filter first. A call for help,
or one whose flags don't parse, runs too: it only prints the usage, which is how a model learns the flags.

An `nsit` call with more around it (a second command, a pipe, a redirect to a file, a substitution) is refused at
once with how to rerun it plainly, so keeping a rule never waits for an approval. A plain call that
reaches further gets Claude Code's normal prompt: another project (--project), a file outside this one
or not markdown, and `nsit guard --install`, which writes a git hook.
"""

import contextlib
import io
import os
import re
import shlex

REASON = ("never-say-it-twice: its own nsit command, which writes only this project's instruction files "
          "and .claude/, through the secret filter")

# Outside quotes, these make the shell do more than run one program with fixed arguments.
UNQUOTED = set(";&|<>()$`{}~#\n\r")
# Inside double quotes, these still substitute.
IN_DOUBLE = set("$`")
DRIVE = re.compile(r"^[A-Za-z]:")


def plain(command):
    """The command with line continuations taken out, or None when the shell would do more than run it."""
    out, quote, i = [], None, 0
    while i < len(command):
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = None
            out.append(c)
        elif c == "\\":
            nxt = command[i + 1:i + 2]
            if not nxt:
                return None
            if nxt != "\n":  # a backslash before a newline joins the lines
                out.append(c + nxt)
            i += 1
        elif quote == '"':
            if c in IN_DOUBLE:
                return None
            if c == '"':
                quote = None
            out.append(c)
        elif c in UNQUOTED:
            return None
        else:
            if c in "'\"":
                quote = c
            out.append(c)
        i += 1
    return None if quote else "".join(out)


def inside(path, suffix="", root=None):
    """A path that stays in the project, ending in suffix: relative, or absolute under root when it is known."""
    p = (path or "").replace("\\", "/")
    if not p or p.startswith("~") or not p.lower().endswith(suffix):
        return False
    if p.startswith("/") or DRIVE.match(p):
        return bool(root) and under(root, path)
    return ".." not in p.split("/")


def under(root, path):
    """True when an absolute path is inside root, after links are followed."""
    top, real = os.path.normcase(os.path.realpath(root)), os.path.normcase(os.path.realpath(path))
    return real.startswith(top.rstrip(os.sep) + os.sep)


NSIT_START = re.compile(r"^\s*nsit\b")
STDERR_TO_STDOUT = re.compile(r"\s+2>&1\s*$")  # a model adds it out of habit; it only merges the two outputs


OWN_BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "nsit")
# Only letters, digits and . _ + - / in the path: nothing the shell would expand before the file is found. On Windows
# also a drive (C:) and backslashes, as PowerShell runs it, and its nsit.ps1; Git Bash's /c/... is the same drive.
OWN_PATH = re.compile(r"^\s*(?:(?:sh|bash)\s+)?((?:[A-Za-z]:)?[\w.+/\\-]*[/\\]nsit)(\.ps1)?(?=\s|$)")


def _by_name(command):
    """`/path/to/the/plugin/bin/nsit retire ...` (or `sh` it) is the plugin's own nsit: read it as `nsit retire ...`.
    Only this plugin's own file counts, after links are followed; another program named nsit is just a command."""
    m = OWN_PATH.match(command or "")
    if not m:
        return command
    path = m.group(1)
    if os.name == "nt":
        path = re.sub(r"^/([A-Za-z])/", r"\1:/", path)
    elif "\\" in path or DRIVE.match(path):
        return command  # a Windows path means nothing here
    try:
        same = os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(OWN_BIN))
    except (OSError, ValueError):
        same = False
    return "nsit" + command[m.end():] if same else command


def _words(command):
    """The words of a command that is one plain `nsit` call and nothing else, or None."""
    command = _by_name(command)
    if not NSIT_START.match(command or ""):
        return None
    text = plain(STDERR_TO_STDOUT.sub("", command))
    if text is None:
        return None
    try:
        words = shlex.split(text)
    except ValueError:
        return None
    return words if words and words[0] == "nsit" else None


def only_nsit(command):
    """True when nothing but one plain `nsit` call runs: no second command, pipe, redirect or substitution.

    The hooks skip such a call when they look for rule breaks and failures, so an `nsit add` that quotes a
    rule's own pattern isn't a break. Anything chained to it (`nsit list; supabase db reset`) is checked
    like any other command.
    """
    return _words(command) is not None


# `nsit` as a command: at the start, after a separator or a substitution, or after a shell keyword.
NSIT_RUN = re.compile(r"(?:^|[;&|(){}\n`]|\$\(|\b(?:then|do|else|exec|time|xargs)\s)\s*nsit\b")
SINGLE_QUOTED = re.compile(r"'[^']*'")
DOUBLE_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')

CHAINED = ("never-say-it-twice: nothing in this command ran. Run the nsit command on its own: one call with "
           "no &&, ;, pipe, redirect to a file or heredoc (2>&1 is fine), and each value in single quotes (no $(...) or backticks inside "
           "double quotes). Then it runs without a permission prompt, which nobody may be there to answer. "
           "Run the rest as a separate command.")


def chained_nsit(command):
    """True when a command runs `nsit` together with something else, or in a form the shell expands.

    Such a call needs a permission prompt, and a rule must never depend on someone answering one: the
    PreToolUse hook refuses it at once with CHAINED, and Claude runs the `nsit` part plainly. Text that only
    mentions nsit inside quotes (`git commit -m "nsit list; ls"`) is not a call.
    """
    if not command or only_nsit(command):
        return False
    return runs_nsit(command)


def unquoted(command):
    """The command with its quoted values blanked: what is left is what the shell runs."""
    return DOUBLE_QUOTED.sub('""', SINGLE_QUOTED.sub("''", command or ""))


def runs_nsit(command):
    """True when nsit runs anywhere in the command, not only when it is mentioned inside quotes."""
    return bool(NSIT_RUN.search(unquoted(command)))


def own_call(command, root=None):
    """True when the whole command is one plain `nsit` call that stays in this project's rule files. With root,
    a FILE:LINE given as an absolute path inside the project counts too (a model copies grep's path)."""
    words = _words(command)
    if words is None:
        return False
    from .cli import REF_LINE, build_parser  # the real parser, so its abbreviations count too
    sink = io.StringIO()
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            args = build_parser().parse_args(words[1:])
    except SystemExit:
        # --help, or flags that don't parse: nsit prints its usage and exits before it touches anything. Run it,
        # so a model that guessed a flag learns the right one instead of waiting for an approval nobody gives.
        return True
    if args.project or getattr(args, "install", False):
        return False
    if not getattr(args, "func", None):
        return True  # bare `nsit` or `nsit --dry-run`: prints the help
    if getattr(args, "file", None) and not inside(args.file, ".md"):
        return False
    if getattr(args, "out", None) and not inside(args.out, ".md"):  # report --out: the CLI also refuses CLAUDE.md
        return False
    if getattr(args, "json", None) not in (None, "-") and not inside(args.json):
        return False
    m = REF_LINE.match(getattr(args, "ref", None) or "")
    return not m or inside(m.group(1), ".md", root)
