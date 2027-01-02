"""The plugin's own calls: one plain `nsit` command, as Claude runs it to keep a rule.

The PreToolUse hook lets such a call run without a permission prompt, so a rule can be kept in a normal
interactive session where nothing is allowed in advance. Such a call writes only the project's markdown
instruction files and .claude/ (and the page of `nsit report --out`), and every record goes through the secret filter first. A call for help,
or one whose flags don't parse, runs too: it only prints the usage, which is how a model learns the flags.

An `nsit` call with more around it (a second command, a pipe, a redirect to a file, a substitution) is refused at
once with how to rerun it plainly, so keeping a rule never waits for an approval. A plain call that
reaches further gets Claude Code's normal prompt: another project (--project), a file that is really outside
this one once links are followed, a file that holds no instructions (README.md), and `nsit guard --install`, which writes a git hook.
"""

import contextlib
import io
import os
import re
import shlex

from .util import real_rel

REASON = ("never-say-it-twice: its own nsit command, which writes only this project's instruction files "
          "and .claude/, through the secret filter")

# Outside quotes, these make the shell do more than run one program with fixed arguments.
UNQUOTED = set(";&|<>()$`{}~#*?[\n\r")  # * ? [ become file names, so the call is not what it says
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


# In PowerShell these do more too, outside quotes: a comma makes a list, and a list is an argument for each item.
PS_UNQUOTED = UNQUOTED | set(",")
PS_ESCAPED = set("`\"'$")  # what a backtick in double quotes leaves as it is; `n and `u{2e} become something else
# How a word may start: not @splat, not what PowerShell splits (-f.md, -f:x, ]x, .'x'), and not --, which it takes
# away, or --%.
PS_WORD = re.compile(r"""[^-@\].]|\.(?!['"])|--[A-Za-z]|-[A-Za-z]*$""")


def ps_words(command):
    """The words of a command as PowerShell hands them on, or None when it would do more than run it. Its quoting is
    not Bash's: a backslash escapes nothing, a doubled quote is a quote, and a quote that opens a word also ends it
    (`"x"--project=y` is two arguments)."""
    from .pwsh import straight
    text = straight(command)
    words, word, i = [], None, 0
    while i < len(text):
        c = text[i]
        if c in "'\"":
            opened, value, i = word is None, "", i + 1
            while text[i:i + 1] != c or text[i + 1:i + 2] == c:
                if i >= len(text):
                    return None  # never closed
                if c == '"' and text[i] == "$":
                    return None
                if c == '"' and text[i] == "`" and text[i + 1:i + 2] not in PS_ESCAPED:
                    return None
                i += 1 if text[i] == c or c == '"' and text[i] == "`" else 0  # the character after it is meant
                value += text[i]
                i += 1
            if opened and text[i + 1:i + 2] not in ("", " ", "\t"):
                return None
            word = (word or "") + value
        elif c in " \t":
            if word is not None:
                words.append(word)
            word = None
        elif word is None and text.startswith(("`\n", "`\r\n"), i):  # a backtick joins the next line
            i = text.index("\n", i)
        elif c in PS_UNQUOTED or ord(c) < 32 or ord(c) > 127 and not c.isalnum():  # also any other space or dash
            return None
        else:
            if word is None and not PS_WORD.match(re.split(r"\s", text[i:], maxsplit=1)[0]):
                return None
            word = (word or "") + c
        i += 1
    return words if word is None else words + [word]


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
    return real_rel(root, path) not in (None, ".")


NSIT_START = re.compile(r"^\s*nsit\b")
STDERR_TO_STDOUT = re.compile(r"\s+2>&1\s*$")  # a model adds it out of habit; it only merges the two outputs


OWN_BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "nsit")
# Only letters, digits and . _ + - / in the path: nothing the shell would expand before the file is found. On Windows
# also a drive (C:) and backslashes, as PowerShell runs it, and its nsit.ps1; Git Bash's /c/... is the same drive.
OWN_PATH = re.compile(r"^\s*(?:(?:sh|bash)\s+)?((?:[A-Za-z]:)?[\w.+/\\-]*[/\\]nsit)(\.ps1)?(?=\s|$)")


def _by_name(command, tool="Bash"):
    """`/path/to/the/plugin/bin/nsit retire ...` (or `sh` it) is the plugin's own nsit: read it as `nsit retire ...`.
    Only this plugin's own file counts, after links are followed; another program named nsit is just a command."""
    m = OWN_PATH.match(command or "")
    if not m or tool == "PowerShell" and re.match(r"\s*(?:sh|bash)\s", command):
        return command  # from PowerShell, sh may get the arguments split in another way (Windows PowerShell 5.1)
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


def _words(command, tool="Bash"):
    """The words of a command that is one plain `nsit` call and nothing else, or None."""
    command = _by_name(command, tool)
    if not NSIT_START.match(command or ""):
        return None
    command = STDERR_TO_STDOUT.sub("", command)
    if tool == "PowerShell":
        words = ps_words(command)
        return words if words and words[0] == "nsit" else None
    text = plain(command)
    if text is None:
        return None
    try:
        words = shlex.split(text)
    except ValueError:
        return None
    return words if words and words[0] == "nsit" else None


def only_nsit(command, tool="Bash"):
    """True when nothing but one plain `nsit` call runs: no second command, pipe, redirect or substitution.

    The hooks skip such a call when they look for rule breaks and failures, so an `nsit add` that quotes a
    rule's own pattern isn't a break. Anything chained to it (`nsit list; supabase db reset`) is checked
    like any other command.
    """
    return _words(command, tool) is not None


# `nsit` as a command: at the start, after a separator or a substitution, or after a shell keyword.
NSIT_RUN = re.compile(r"(?:^|[;&|(){}\n`]|\$\(|\b(?:then|do|else|exec|time|xargs)\s)\s*nsit\b")
# An escaped character, or a quoted value, as each shell reads it.
QUOTED = {"Bash": re.compile(r"""\\.|\$?'(?:(?<=\$')(?:[^'\\]|\\.)*|[^']*)'|"(?:[^"\\]|\\.)*\"""", re.S),
          "PowerShell": re.compile(r"""`(?:\r\n|.)|'(?:[^']|'')*'|"(?:[^"`]|`.|"")*\"""", re.S)}

CHAINED = ("never-say-it-twice: nothing in this command ran. Run the nsit command on its own: one call with "
           "no &&, ;, pipe, redirect to a file or heredoc (2>&1 is fine), and each value in single quotes (no $(...) or backticks inside "
           "double quotes, no * ? [ outside quotes). Then it runs without a permission prompt, which nobody may be there to answer. "
           "Run the rest as a separate command.")


def chained_nsit(command, tool="Bash"):
    """True when a command runs `nsit` together with something else, or in a form the shell expands.

    Such a call needs a permission prompt, and a rule must never depend on someone answering one: the
    PreToolUse hook refuses it at once with CHAINED, and Claude runs the `nsit` part plainly. Text that only
    mentions nsit inside quotes (`git commit -m "nsit list; ls"`) is not a call.
    """
    if not command or only_nsit(command, tool):
        return False
    return runs_nsit(command, tool)


def _blank(m):
    """An escaped character stays, a quoted value goes."""
    return m.group(0)[-1] * 2 if m.group(0)[0] in "$'\"" else m.group(0)


def _as_read(command, tool):
    if tool == "PowerShell":
        from .pwsh import straight
        return straight(command)
    return command or ""


def unquoted(command, tool="Bash"):
    """The command with its quoted values blanked: what is left is what the shell runs."""
    return QUOTED.get(tool, QUOTED["Bash"]).sub(_blank, _as_read(command, tool))


def runs_nsit(command, tool="Bash"):
    """True when nsit runs anywhere in the command, not only when it is mentioned inside quotes."""
    return bool(NSIT_RUN.search(unquoted(command, tool)))


# A command inside double quotes runs too, and a quote in a comment, a heredoc or a here-string opens nothing.
RUNS_IN_QUOTES = {"Bash": re.compile(r"\$\(|`"), "PowerShell": re.compile(r"\$\(")}
NOT_QUOTES = re.compile(r"#|<<|@['\"]")
ONE_COMMAND = re.compile(r"((?:(?<!>)&|[;|(){}\n])+)")  # what stands between two commands; 2>&1 does not
MARK = re.compile(r"\0(\d+)\0")  # stands for a quoted value or an escaped character
NSIT_FIRST = re.compile(r"\s*(?:(?:then|do|else|exec|time|xargs)\s+)*nsit\b")


def around_nsit(command, tool="Bash"):
    """What a rule is matched against: without the values an `nsit` call in it quotes, as those hold a rule's own
    words. What the other commands quote stays (`bash -c 'git push --force'`), and where a quote may hide a command
    that runs, everything stays as it is written: nothing gets past a block."""
    if not runs_nsit(command, tool):
        return command
    if "\0" in command or NOT_QUOTES.search(unquoted(command, tool)):
        return command
    kept = []

    def mark(m):
        kept.append(m.group(0))
        return "\0%d\0" % (len(kept) - 1)

    quoted, runs = QUOTED.get(tool, QUOTED["Bash"]), RUNS_IN_QUOTES.get(tool, RUNS_IN_QUOTES["Bash"])
    escaped = r"(?s)`." if tool == "PowerShell" else r"(?s)\\."
    text = quoted.sub(mark, _as_read(command, tool))
    if tool == "PowerShell" and ("--%" in text or "`\r\n" in kept):
        return command  # behind --% quotes mean nothing, and a wrapped line may end the command
    parts = ONE_COMMAND.split(text)
    for n, part in enumerate(parts):
        mine = NSIT_FIRST.match(part)
        if mine:
            double = [v for v in (kept[int(at)] for at in MARK.findall(part)) if v[0] == '"']
            if any(runs.search(re.sub(escaped, "", v)) for v in double) or tool != "PowerShell" and "`" in part:
                return command
        parts[n] = MARK.sub(lambda m: quoted.sub(_blank, kept[int(m.group(1))]) if mine else kept[int(m.group(1))], part)
    return "".join(parts)


def own_call(command, root=None, tool="Bash", cwd=None):
    """True when the whole command is one plain `nsit` call that stays in this project's rule files. With root,
    links are followed, and a FILE:LINE given as an absolute path inside the project counts too (a model copies
    grep's path). cwd is where the command runs: nsit reads a --json file from there."""
    words = _words(command, tool)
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
    from .places import is_instruction_file
    if getattr(args, "file", None) and not (inside(args.file, ".md") and is_instruction_file(root, _slashes(args.file))):
        return False
    # report --out: the CLI writes only a new page or its own last one, and refuses CLAUDE.md
    if getattr(args, "out", None) and not (inside(args.out, ".md") and _stays(root, _slashes(args.out))):
        return False
    if getattr(args, "json", None) not in (None, "-") and not (
            inside(args.json) and _stays(root, os.path.join(cwd or root or "", args.json))):
        return False
    ref = (getattr(args, "ref", None) or "").strip()  # as nsit reads it
    m = REF_LINE.match(ref)
    path = _slashes(m.group(1)) if m else None
    if m and not (inside(path, ".md", root) and is_instruction_file(root, path)):
        return False
    return not (ref and root) or _records_stay(root, ref, path)


def _records_stay(root, ref, path):
    """True when the rules a call may change live in instruction files: the one it names by its id, or those with a
    comment in the file it names a line of. A record comes with the repo, and can name any file."""
    from . import rules as R
    from .places import Files, is_instruction_file
    files = Files(root)
    try:
        index = R.Index(root, files)
    except R.IndexError_:
        return False  # nsit stops at it too, and says why
    if path:
        recs = [index.of_comment(line) for line in files.read(real_rel(root, path)).splitlines() if R.COMMENT_RE.match(line)]
    else:
        recs = [index.get(ref)] + index.with_short(ref)
    return all(is_instruction_file(root, rec["file"]) for rec in recs
               if rec and rec.get("place") == "inline" and rec.get("file"))


def _slashes(path):
    return path.replace("\\", "/")  # as nsit reads it


def _stays(root, path):
    return not root or under(root, path)
