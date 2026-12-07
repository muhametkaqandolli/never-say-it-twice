"""The plugin's own calls: one plain `nsit` command, as Claude runs it to keep a rule.

The PreToolUse hook lets such a call run without a permission prompt, so a rule can be kept in a normal
interactive session where nothing is allowed in advance. `nsit` writes only the project's markdown
instruction files and .claude/, and every record goes through the secret filter first.

An `nsit` call with more around it (a second command, a pipe, a redirect, a substitution) is refused at
once with how to rerun it plainly, so keeping a rule never waits for an approval. A plain call that
reaches further gets Claude Code's normal prompt: another project (--project), a file outside this one
or not markdown, and `nsit guard --install`, which writes a git hook.
"""

import contextlib
import io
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


def inside(path, suffix=""):
    """A relative path that stays in the project, ending in suffix."""
    p = (path or "").replace("\\", "/")
    if not p or p.startswith(("/", "~")) or DRIVE.match(p) or not p.lower().endswith(suffix):
        return False
    return ".." not in p.split("/")


NSIT_START = re.compile(r"^\s*nsit\b")


def _words(command):
    """The words of a command that is one plain `nsit` call and nothing else, or None."""
    if not NSIT_START.match(command or ""):
        return None
    text = plain(command)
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
           "no &&, ;, pipe, redirect or heredoc, and each value in single quotes (no $(...) or backticks inside "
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
    bare = DOUBLE_QUOTED.sub('""', SINGLE_QUOTED.sub("''", command))
    return bool(NSIT_RUN.search(bare))


def own_call(command):
    """True when the whole command is one plain `nsit` call that stays in this project's rule files."""
    words = _words(command)
    if words is None:
        return False
    from .cli import REF_LINE, build_parser  # the real parser, so its abbreviations count too
    sink = io.StringIO()
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            args = build_parser().parse_args(words[1:])
    except SystemExit:
        return False
    if args.project or not getattr(args, "func", None) or getattr(args, "install", False):
        return False
    if getattr(args, "file", None) and not inside(args.file, ".md"):
        return False
    if getattr(args, "out", None) and not inside(args.out, ".md"):  # report --out: the CLI also refuses CLAUDE.md
        return False
    if getattr(args, "json", None) not in (None, "-") and not inside(args.json):
        return False
    m = REF_LINE.match(getattr(args, "ref", None) or "")
    return not m or inside(m.group(1), ".md")
