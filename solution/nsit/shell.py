"""Job 6: read a Bash command the way the shell runs it, so a rule's pattern sees each command on its own.

A pattern used to be searched across the raw command. That missed `"npm" install --force` and an anchored
`^npm` after `cd app &&`, and it matched text that is only data: a commit message, an `echo`, a grep pattern,
a heredoc. `simple_commands` splits the command at `&&`, `||`, `;`, `|` and new lines, reads `$(...)`,
backticks, `bash -c` and `eval` as commands of their own, takes quotes and wrappers (`sudo`, `env`, `VAR=1`)
away, and leaves out the arguments that are only data. It returns None when it can't read the command, and
the caller then matches the raw command, as before: nothing gets weaker.

The PowerShell tool's commands are read by pwsh.py into the same simple commands, so one rule holds in both
shells: `commands_of`, `matches` and `writes` take the tool. From Bash, `powershell -Command ...`, `cmd /c ...`
and `wsl ...` are read as the commands they run, and `git.exe` is `git`.
"""

import os
import posixpath
import re
import shlex

from . import unpack

OPERATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")", "{", "}"}
# Programs that run the rest of their line, each with its options that take the next word: `sudo -u deploy npm ci`.
WRAPPERS = {
    "sudo": "-u -g -h -p -r -t -C -D -R -T -U --user --group --host --prompt --role --type --chdir --chroot",
    "doas": "-u -C", "env": "-u -C --unset --chdir", "command": "", "exec": "-a", "builtin": "", "nohup": "", "setsid": "",
    "time": "-f -o --format --output", "nice": "-n --adjustment", "ionice": "-c -n -p --class --classdata",
    "timeout": "-s -k --signal --kill-after", "gtimeout": "-s -k --signal --kill-after",
    "stdbuf": "-i -o -e --input --output --error",
    "xargs": "-I -n -P -L -d -s -a -E --max-args --max-procs --max-lines --max-chars --delimiter --arg-file",
}
RUNNERS = {"npx": "-p --package", "pnpx": "-p --package", "bunx": "-p --package"}  # they run a package's program
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!"}  # a command follows
GIT_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source"}
SHELLS = {"bash", "sh", "zsh", "dash"}
PRINTS = {"echo", "printf"}  # every argument is text to print
SEARCHES = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}  # the first argument is a pattern to look for
# A heredoc: the rest of the line it starts on, which stays (`cat <<EOF > file` writes that file), and its body.
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1([^\n]*)\n((?:.*?\n)?)[ \t]*\2[ \t]*(?=\n|$)", re.S)
# A backslash that ends a line joins the next one to it, but not in a comment and not when it is escaped itself.
JOINED = re.compile(r"(\\[^\r\n])|\\\r?\n")
QUOTED_OR_COMMENT = re.compile(r"""\\.|('[^']*'|"(?:\\.|[^"\\])*")|(?:^|(?<=[\s;&|()]))#[^\n]*""", re.S)
# A command in $( ) or backticks, or what tells whether the shell runs it: an escape, a quote, single-quoted text.
SUBSHELL = re.compile(r"""\\.|\$'(?:\\.|[^'\\])*'|'[^']*'|"|\$\(([^()]*)\)|`([^`]*)`""", re.S)
RUN_LATER = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
# Quoted or escaped text, a sum such as $((1+2)) (a number, no command), or a run of operators.
QUOTED_SUM_OR_RUN = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*"|"""
                               r"""(\$\(\((?:[^()$'"\\;]|\$(?!\()|\((?:[^()$'"\\;]|\$(?!\())*\))*\)\))|([();<>|&]+)""", re.S)
OPERATOR = re.compile(r"&&|\|\||;;|\|&|&>>|&>|<<<|<<|<>|>>|>\||[<>]&|[();<>|&]")
REDIRECT = re.compile(r"^[<>&]+$")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
MAX_DEPTH = 4
# gh's options that hold a text: the long ones anywhere, the short ones only where they mean it (-b is a branch in
# `gh pr checkout -b`), also behind a switch (`-dt`) or with the text attached.
GH_TEXT = {"--title", "--body", "--subject", "--notes"}
GH_GROUPS = {"pr", "issue", "release"}
GH_WRITES = {"create", "new", "edit", "comment", "review", "merge", "revert"}
GH_SHORT = re.compile(r"(-[dfesw]*[tbn])(.*)", re.S)
SHELL_TOOLS = ("Bash", "PowerShell")  # a rule for one shell's commands holds in the other too


def substitutions(text):
    """(the text with an `x` for each command in $( ) or backticks, those commands). In single quotes, or behind a
    backslash, they are only text; in double quotes the shell runs them."""
    out, inner, at, pos, double = [], [], 0, 0, False
    while True:
        m = SUBSHELL.search(text, pos)
        if m is None:
            return "".join(out) + text[at:], inner
        pos = m.end()
        if m.group(0) == '"':
            double = not double
        elif m.group(0)[0] == "'" or m.group(0)[:2] == "$'":
            pos = m.start() + 1 if double else pos  # an apostrophe in double quotes opens nothing
        elif m.group(0)[0] != "\\":
            inner.append(m.group(1) if m.group(1) is not None else m.group(2))
            out += [text[at:m.start()], " x "]
            at = pos


def unescaped(script):
    """A script as the shell that runs it gets it: `bash -c "x=\\$(date)"` hands on `x=$(date)`."""
    return re.sub(r"\\([`$])", r"\1", script)


def handed_on(args):
    """The commands in $( ) or backticks in a command's words. The shell left them as text, but the program may run
    them: `find -exec sh -c '...'`, `ssh host '...'`."""
    return [a or b for word in args for a, b in RUN_LATER.findall(unescaped(word))]


def split(text):
    """The words and operators of a command line. shlex gives a run such as `);` as one word, which hides the command
    after it, so the operators in a run are set apart first. Raises ValueError for an unclosed quote."""
    text = QUOTED_SUM_OR_RUN.sub(
        lambda m: "0" if m.group(1) else " ".join(OPERATOR.findall(m.group(2))) if m.group(2) else m.group(0), text)
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    return list(lex)


def lines(command, bodies):
    """The command without its heredocs and with its wrapped lines joined. A heredoc's body is data, unless a shell
    reads it: `bash <<EOF` and `cat <<EOF | sh` run it, so it is read as `sh -c`. `bodies` gets such a body as it is
    written, under the name that stands for it in the text."""
    def heredoc(m):
        if not _shell_reads(_joined(m.string[:m.start()]).rpartition("\n")[2], m.group(3)):
            return m.group(3)
        name = "\0%d" % len(bodies)
        bodies[name] = m.group(4)
        return m.group(3) + " ; sh -c " + name
    return _joined(HEREDOC.sub(heredoc, command or ""))


def _joined(text):
    """The text with its wrapped lines joined. A comment ends with its line, and a quote in it (`# don't`) is no quote."""
    out, at = [], 0
    for m in QUOTED_OR_COMMENT.finditer(text):
        if m.group(0).startswith("\\"):
            continue
        out.append(JOINED.sub(r"\1", text[at:m.start()]))
        out.append(JOINED.sub(r"\1", m.group(0)) if m.group(1) else re.sub(r"[\\'\"]", "", m.group(0)))
        at = m.end()
    return "".join(out) + JOINED.sub(r"\1", text[at:])


def _shell_reads(before, after):
    """Does a shell run the heredoc that stands between these two parts of a line, or get it through a pipe?"""
    try:
        before, after = split(before), split(after)
    except ValueError:  # inside quotes: `git commit -m "$(cat <<EOF`
        return False
    words = before[max([i + 1 for i, tok in enumerate(before) if tok in OPERATORS] or [0]):]
    for tok in after + [";"]:
        if tok not in OPERATORS:
            words.append(tok)
            continue
        words = _unwrapped(_without_redirects(words))
        if words and _base(words[0]) in SHELLS and _script(words[1:]) is None:
            plain = [a for i, a in enumerate(words[1:]) if a[:1] not in "-+" and words[i] not in ("-o", "+o", "-O", "+O")]
            if not plain or "-s" in words:  # `bash run.sh <<EOF` runs the file, and the text is its input
                return True
        if tok not in ("|", "|&"):
            return False
        words = []
    return False


def _unwrapped(words, also=()):
    """The words without what stands before the program: `then`, `!`, VAR=1, and wrappers with their options."""
    words = list(words)
    while words:
        name = os.path.basename(words[0])
        values = WRAPPERS.get(name, RUNNERS.get(name) if name in also else None)
        if values is None and words[0] not in KEYWORDS and not ASSIGNMENT.match(words[0]):
            break
        words.pop(0)
        if values is None or name == "command" and words[:1] in (["-v"], ["-V"]):  # -v only asks where it is
            continue
        while words and words[0].startswith("-"):
            flag = words.pop(0)
            if flag == "--":
                break
            if _takes_next(flag, values.split()) and words:
                words.pop(0)
        if name in ("timeout", "gtimeout") and words:
            words.pop(0)  # how long
    return words


def _takes_next(flag, values):
    """Is the word after this option its value: `-u bob`, `-Eu bob`, `--user bob`, and not `-ubob` or `--user=bob`?"""
    if flag.startswith("--"):
        return flag in values
    first = next((i for i, c in enumerate(flag) if i and "-" + c in values), None)
    return first is not None and first == len(flag) - 1


def _script(args):
    """What a shell started with these arguments runs from its -c: `-c '...'`, `-lc '...'`; None without one."""
    i = next((i for i, a in enumerate(args) if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", a)), None)
    return None if i is None else next((a for a in args[i + 1:] if not a.startswith("-")), "")


def commands_of(command, tool="Bash", both=False):
    """The simple commands a Bash or PowerShell call runs, or None if it can't be read."""
    if tool == "PowerShell":
        from . import pwsh
        return pwsh.simple_commands(command, both=both)
    return simple_commands(command, both=both)


def writes(command, tool="Bash", base=""):
    """The paths a Bash or PowerShell call changes, as [(path, whole)]."""
    if tool == "PowerShell":
        from . import pwsh
        return pwsh.written(command, base)
    return written(command, base)


def _base(word):
    """A program's name: any folder left out, and .exe on Windows (`/c/Program Files/Git/cmd/git.exe` is git)."""
    return re.sub(r"\.exe$", "", re.split(r"[\\/]", word)[-1], flags=re.I)


def _runs_line(program, args):
    """("pwsh" or "bash", the command line) when a Windows shell is started from Bash with one, or None."""
    low = program.lower()
    if low in ("powershell", "pwsh"):
        return "pwsh", args
    if low == "cmd":
        i = next((i for i, a in enumerate(args) if a.lower() in ("/c", "/k", "/r", "//c", "//k")), None)
        return ("bash", " ".join(args[i + 1:])) if i is not None else None
    if low == "wsl":
        from .pwsh import wsl_line
        return "bash", wsl_line(args)
    return None


def simple_commands(command, _depth=0, both=False, _bodies=None):
    """The simple commands `command` runs, each as one normalised string, or None if it can't be read. With both,
    a cmdlet in a PowerShell command line it starts is also listed by its full name (see pwsh.py), and a git command
    also without git's own options."""
    if _depth > MAX_DEPTH:
        return None
    bodies = {} if _bodies is None else _bodies
    text, nested = substitutions(lines(command, bodies))
    inner = []
    for one in nested:
        found = simple_commands(one, _depth + 1, both, bodies)
        if found is None:
            return None
        inner += found
    text = text.replace("\n", " ; ")
    try:
        tokens = split(text)
    except ValueError:  # an unclosed quote: the shell itself wouldn't run it as written
        return None
    out, words = [], []
    for tok in tokens + [";"]:
        if tok in OPERATORS:
            found = _one(words, _depth, both, bodies)
            if found is None:
                return None
            out += found
            words = []
        else:
            words.append(tok)
    return [c for c in out + inner if c]


def _one(words, depth, both, bodies):
    """Normalise one simple command's words; a shell `-c` script or an `eval` is read as commands of its own."""
    words = _unwrapped(_without_redirects(words))
    if not words:
        return []
    program = _base(words[0])
    args = words[1:]
    line = _runs_line(program, args)
    if line is not None:
        if line[0] == "pwsh":
            from . import pwsh
            return pwsh.from_bash(program, args, depth, both)
        return simple_commands(line[1], depth + 1, both)
    script = _script(args) if program in SHELLS else None
    if script is not None:
        return simple_commands(unescaped(bodies.get(script, script)), depth + 1, both)
    if program == "eval":
        return simple_commands(unescaped(" ".join(args)), depth + 1, both)
    kept = _data_left_out(program, args)
    out = [" ".join([program] + kept)]
    for one in handed_on(kept):
        found = simple_commands(one, depth + 1, both)
        if found is None:
            return None
        out += found
    return out + git_command(program, args) if both else out


def _git_options(args):
    """How many of git's arguments stand before its command: two in `git -C app push`."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_VALUES else 1
    return i


def git_command(program, args):
    """`git -C app push` also as `git push`, the way a rule's pattern names it."""
    i = _git_options(args) if program == "git" else 0
    return [" ".join(["git"] + _data_left_out("git", args[i:]))] if i else []


def _without_redirects(words):
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
            continue
        if REDIRECT.match(w):
            if out and out[-1].isdigit():
                out.pop()  # the fd number of `2>&1`
            skip = True
            continue
        out.append(w)
    return out


def _data_left_out(program, args):
    """The arguments that run something, without the ones that are only text: a message, a search pattern."""
    if program in PRINTS:
        return []
    if program in SEARCHES:
        return _without_pattern(args)
    if program == "git" and args:
        i = _git_options(args)
        sub = args[i] if i < len(args) else ""
        if sub in ("commit", "tag", "merge", "stash"):
            return args[:i] + _without_message(args[i:])
        if sub == "grep":
            return args[:i + 1] + _without_pattern(args[i + 1:])
        if sub == "log":
            return _without_text(args, {"--grep"})
    if program == "gh":
        where = next((i for i, a in enumerate(args) if a in GH_GROUPS), None)
        short = GH_SHORT if where is not None and GH_WRITES & set(args[where + 1:where + 2]) else None
        return _without_text(args, GH_TEXT, short)
    return args


def _without_text(args, names, short=None):
    """The arguments with each of these options left without its value."""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        name, inline, _ = a.partition("=")
        m = short.fullmatch(a) if short else None
        if name in names:
            skip = not inline
            a = name + inline
        elif m:
            skip = not m.group(2)
            a = m.group(1)
        out.append(a)
    return out


def _without_message(args):
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-m", "--message", "-F", "--file") or (a.startswith("-") and not a.startswith("--") and a.endswith("m")
                                                         and len(a) > 2):  # -am, -sm
            out.append(a)
            skip = True
            continue
        if a.startswith("--message="):
            out.append("--message=")
            continue
        out.append(a)
    return out


def _without_pattern(args):
    out, taken, skip = [], False, False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-e", "--regexp", "-f", "--file"):
            out.append(a)
            skip, taken = True, True
            continue
        if not a.startswith("-") and not taken:
            taken = True  # the pattern
            continue
        out.append(a)
    return out


def matches(pattern, command, tool="Bash"):
    """The simple command `pattern` finds among those `command` runs (the raw command when it can't be read),
    or None. A PowerShell cmdlet is tried by its Unix name and by its own full name."""
    pieces = commands_of(command, tool, both=True)
    for text in (pieces if pieces is not None else [command]):
        if re.search(pattern, text):
            return text
    return None


# ---------- what a command writes ----------

ALL_ARGS = {"rm", "touch", "mkdir", "rmdir", "truncate", "tee", "unlink", "shred", "mv"}
LAST_ARG = {"cp", "install", "ln", "rsync"}
WHOLE = {"rm", "mv", "rmdir"}                      # a folder named here goes with everything in it
GIT_WRITES = {"mv", "rm", "checkout", "restore", "clean"}
IN_PLACE = {"sed": r"-[A-Za-z]*i|--in-place", "gsed": r"-[A-Za-z]*i|--in-place", "perl": r"-[A-Za-z0-9]*i"}
WRITE_FLAGS = {"--write", "--fix", "--in-place", "--overwrite"}  # prettier --write, eslint --fix
W_WRITES = {"prettier", "gofmt", "goimports", "shfmt"}   # -w is --write here; for grep it is something else
PACKAGE_RUNNERS = {"pnpm", "yarn", "bun"}  # `yarn prettier -w`; for npm itself -w names a workspace
FILE_WORD = re.compile(r"^\.|/$|\.(?!x$)[A-Za-z]\w*$")  # a file or a folder rather than a branch or a tag (v1.2, 2.x)
NO_FILE = re.compile(r"^(?:-|&?\d+|/dev/.*)$")
PATHLIKE = re.compile(r"[\w.@~+-]*/[\w.@~+*/-]*")
WRITER = re.compile(r">|\b(?:rm|mv|cp|tee|touch|truncate|sed\s+-\w*i|perl\s+-\w*i)\b")


def written(command, base="", _depth=0, _bodies=None):
    """The paths a command changes, as [(path, whole)]: the files it redirects to, removes, moves, creates or edits
    in place, downloads or unpacks, joined to the folder a `cd` went to. `whole` marks a path taken away with
    everything in it. Best effort, from the command's words: a path a script or a variable builds is not seen."""
    if _depth > MAX_DEPTH:
        return []
    bodies = {} if _bodies is None else _bodies
    text, nested = substitutions(lines(command, bodies))
    found = []
    for one in nested:
        found += written(one, base, _depth + 1, bodies)
    text = text.replace("\n", " ; ")
    try:
        tokens = split(text)
    except ValueError:  # it can't be read: when it writes at all, any path it names may be the one
        return found + [(p, False) for p in PATHLIKE.findall(text)] if WRITER.search(text) else found
    stack = []  # the folders `pushd` left, for `popd`
    words, named = [], []  # named: what the commands before a pipe named, for `grep -l x src | xargs sed -i`
    for tok in tokens + [";"]:
        if tok not in OPERATORS:
            words.append(tok)
            continue
        args, targets = _redirect_targets(words)
        found += [(_join(base, t), False) for t in targets]
        piped = any(os.path.basename(w) == "xargs" for w in args[:1])
        program, args = _program(args)
        line = _runs_line(program, args) if program else None
        if program == "pushd":
            stack.append(base)
            base = _join(base, args[0]) if args and not re.match(r"[~$+-]", args[0]) else base
        elif program == "popd":
            base = stack.pop() if stack else base
        elif program == "cd":
            base = _join(base, args[0]) if args and not re.match(r"[~$-]", args[0]) else base
        elif line is not None:
            if line[0] == "pwsh":
                from . import pwsh
                found += pwsh.bash_written(args, base, _depth)
            else:
                found += written(line[1], base, _depth + 1)
        elif program in SHELLS and _script(args) is not None:
            script = _script(args)
            found += written(unescaped(bodies.get(script, script)), base, _depth + 1)
        elif program == "eval":
            found += written(unescaped(" ".join(args)), base, _depth + 1)
        elif program:
            for one in handed_on(_data_left_out(program, args)):
                found += written(one, base, _depth + 1)
            paths, whole = _changes(program, args)
            if paths is not None:
                handed = piped and not unpack.writes_elsewhere(program) and not (program == "git" and "apply" in args)
                found += [(_join(base, p), whole) for p in paths + (named if handed else [])]
        named = named + [a for a in args if not a.startswith("-")] if tok in ("|", "|&") else []
        words = []
    return found


def _join(base, path):
    return posixpath.normpath(posixpath.join(base, path.replace("\\", "/")))


def _redirect_targets(words):
    """(the words without redirects, the files written to)."""
    out, targets, i = [], [], 0
    while i < len(words):
        w = words[i]
        if REDIRECT.match(w) or w == ">|":
            if out and out[-1].isdigit():
                out.pop()  # the fd number of `2>&1`
            target = words[i + 1] if i + 1 < len(words) else ""
            if ">" in w and target and not NO_FILE.match(target):
                targets.append(target)
            i += 2
            continue
        out.append(w)
        i += 1
    return out, targets


def _program(words):
    """(program, arguments) of one command, without VAR=1 and wrappers such as sudo, env or xargs."""
    words = _unwrapped(words, also=RUNNERS)
    return (_base(words[0]), words[1:]) if words else ("", [])


def _changes(program, args):
    """(the paths this command changes, whether they go whole), or (None, False) for one that only reads."""
    plain = [a for a in args if not a.startswith("-")]
    if program in ALL_ARGS:
        return plain, program in WHOLE
    if program in LAST_ARG:
        for i, a in enumerate(args):
            if a in ("-t", "--target-directory") and i + 1 < len(args):
                return [args[i + 1]], False
        return plain[-1:], False
    if program == "git":
        return _git_changes(args)
    if program in IN_PLACE:
        return (plain, False) if any(re.match(IN_PLACE[program], a) for a in args) else (None, False)
    if program == "dd":
        return [a[3:] for a in args if a.startswith("of=")], False
    if program == "find":
        if "-delete" in args:
            return _before_flags(args), True
        for flag in ("-exec", "-execdir", "-ok"):
            if flag in args:
                run, rest = _program([a for a in args[args.index(flag) + 1:] if a != "+"])
                paths, whole = _changes(run, rest)
                if paths is not None:
                    return (paths, whole) if unpack.writes_elsewhere(run) else (_before_flags(args), True)
        return None, False
    if WRITE_FLAGS & set(args):
        return plain, False
    if program in PACKAGE_RUNNERS:
        at = next((i for i, a in enumerate(args) if a in W_WRITES), len(args))
        program, args = (args[at:] or [""])[0], args[at + 1:]
    if program in W_WRITES and "-w" in args:
        return [a for a in args if not a.startswith("-")], False
    return unpack.targets(program, args), False


def _git_changes(args):
    """What a git command changes, from the folder its own `-C` options go to."""
    at = _git_options(args)
    own, sub, rest = args[:at], (args[at:] or [""])[0], args[at + 1:]
    folder = "."
    for flag, value in zip(own, own[1:]):
        if flag == "-C":
            folder = unpack.inside(folder, [value])[0]
    plain = [a for a in rest if not a.startswith("-")]
    whole = sub in ("mv", "rm", "clean")
    if sub == "apply":
        if {"--check", "--stat", "--numstat", "--summary", "--cached"} & set(rest):
            return None, False
        into = [a[len("--directory="):] for a in rest if a.startswith("--directory=")]
        into += [b for a, b in zip(rest, rest[1:]) if a == "--directory"]
        plain = into[-1:] or ["."]
    elif sub not in GIT_WRITES:
        return None, False
    elif sub == "clean":
        if any(re.match(r"--dry-run$|-[dfqxXi]*n", a) for a in rest):
            return None, False
        if not plain:
            plain, whole = ["."], False
    elif sub == "checkout":
        if {"-b", "-B", "--orphan"} & set(rest):
            return None, False
        if folder != "." and "--" not in rest and plain and not FILE_WORD.search(plain[0]):
            plain = plain[1:]  # `git -C app checkout main`: a branch, or a tag (v1.2)
    return unpack.inside(folder, plain), whole


def _before_flags(args):
    out = []
    for a in args:
        if a.startswith("-"):
            break
        out.append(a)
    return out
