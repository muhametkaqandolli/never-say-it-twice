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

OPERATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")", "{", "}"}
WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "builtin", "nice", "xargs", "stdbuf", "doas"}
SHELLS = {"bash", "sh", "zsh", "dash"}
PRINTS = {"echo", "printf"}  # every argument is text to print
SEARCHES = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}  # the first argument is a pattern to look for
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)", re.S)
SUBSHELL = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
# Quoted or escaped text, a sum such as $((1+2)) (a number, no command), or a run of operators.
QUOTED_SUM_OR_RUN = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*"|"""
                               r"""(\$\(\((?:[^()$'"\\;]|\$(?!\()|\((?:[^()$'"\\;]|\$(?!\())*\))*\)\))|([();<>|&]+)""", re.S)
OPERATOR = re.compile(r"&&|\|\||;;|\|&|&>>|&>|<<<|<<|<>|>>|>\||[<>]&|[();<>|&]")
REDIRECT = re.compile(r"^[<>&]+$")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
MAX_DEPTH = 4
SHELL_TOOLS = ("Bash", "PowerShell")  # a rule for one shell's commands holds in the other too


def split(text):
    """The words and operators of a command line. shlex gives a run such as `);` as one word, which hides the command
    after it, so the operators in a run are set apart first. Raises ValueError for an unclosed quote."""
    text = QUOTED_SUM_OR_RUN.sub(
        lambda m: "0" if m.group(1) else " ".join(OPERATOR.findall(m.group(2))) if m.group(2) else m.group(0), text)
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    return list(lex)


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


def simple_commands(command, _depth=0, both=False):
    """The simple commands `command` runs, each as one normalised string, or None if it can't be read. With both,
    a cmdlet in a PowerShell command line it starts is also listed by its full name (see pwsh.py)."""
    if _depth > MAX_DEPTH:
        return None
    text = HEREDOC.sub(" ", command or "")  # a heredoc body is data
    inner = []
    for m in SUBSHELL.finditer(text):
        found = simple_commands(m.group(1) if m.group(1) is not None else m.group(2), _depth + 1, both)
        if found is None:
            return None
        inner += found
    text = SUBSHELL.sub(" x ", text).replace("\n", " ; ")
    try:
        tokens = split(text)
    except ValueError:  # an unclosed quote: the shell itself wouldn't run it as written
        return None
    out, words = [], []
    for tok in tokens + [";"]:
        if tok in OPERATORS:
            found = _one(words, _depth, both)
            if found is None:
                return None
            out += found
            words = []
        else:
            words.append(tok)
    return [c for c in out + inner if c]


def _one(words, depth, both=False):
    """Normalise one simple command's words; a shell `-c` script or an `eval` is read as commands of its own."""
    words = _without_redirects(words)
    while words and (ASSIGNMENT.match(words[0]) or os.path.basename(words[0]) in WRAPPERS):
        wrapper = os.path.basename(words.pop(0))
        while words and words[0].startswith("-") and wrapper in ("sudo", "env", "nice", "xargs", "stdbuf", "doas"):
            flag = words.pop(0)
            if wrapper == "sudo" and flag in ("-u", "-g") and words:
                words.pop(0)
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
    if program in SHELLS and "-c" in args:
        i = args.index("-c")
        return simple_commands(args[i + 1], depth + 1, both) if i + 1 < len(args) else []
    if program == "eval":
        return simple_commands(" ".join(args), depth + 1, both)
    return [" ".join([program] + _data_left_out(program, args))]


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
        sub = next((a for a in args if not a.startswith("-")), "")
        if sub in ("commit", "tag", "merge", "stash"):
            return _without_message(args)
        if sub == "grep":
            i = args.index("grep")
            return args[:i + 1] + _without_pattern(args[i + 1:])
    return args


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

# The rest of the line a heredoc starts on stays: `cat <<EOF > file` writes that file.
HEREDOC_KEEP = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1([^\n]*)\n(?:.*?\n)?[ \t]*\2[ \t]*(?=\n|$)", re.S)
ALL_ARGS = {"rm", "touch", "mkdir", "rmdir", "truncate", "tee", "unlink", "shred", "mv"}
LAST_ARG = {"cp", "install", "ln", "rsync"}
WHOLE = {"rm", "mv", "rmdir"}                      # a folder named here goes with everything in it
GIT_WRITES = {"mv", "rm", "checkout", "restore", "clean"}
IN_PLACE = {"sed": r"-[A-Za-z]*i|--in-place", "gsed": r"-[A-Za-z]*i|--in-place", "perl": r"-[A-Za-z0-9]*i"}
WRITE_FLAGS = {"--write", "--fix", "--in-place", "--overwrite"}  # prettier --write, eslint --fix
NO_FILE = re.compile(r"^(?:-|&?\d+|/dev/.*)$")
PATHLIKE = re.compile(r"[\w.@~+-]*/[\w.@~+*/-]*")
WRITER = re.compile(r">|\b(?:rm|mv|cp|tee|touch|truncate|sed\s+-\w*i|perl\s+-\w*i)\b")


def written(command, base="", _depth=0):
    """The paths a command changes, as [(path, whole)]: the files it redirects to, removes, moves, creates or edits
    in place, joined to the folder a `cd` went to. `whole` marks a path taken away with everything in it. Best
    effort, from the command's words: a path a script or a variable builds is not seen."""
    if _depth > MAX_DEPTH:
        return []
    text = HEREDOC_KEEP.sub(r"\3", command or "")
    found = []
    for m in SUBSHELL.finditer(text):
        found += written(m.group(1) if m.group(1) is not None else m.group(2), base, _depth + 1)
    text = SUBSHELL.sub(" x ", text).replace("\n", " ; ")
    try:
        tokens = split(text)
    except ValueError:  # it can't be read: when it writes at all, any path it names may be the one
        return found + [(p, False) for p in PATHLIKE.findall(text)] if WRITER.search(text) else found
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
        if program == "cd":
            base = _join(base, args[0]) if args and not re.match(r"[~$-]", args[0]) else base
        elif line is not None:
            if line[0] == "pwsh":
                from . import pwsh
                found += pwsh.bash_written(args, base, _depth)
            else:
                found += written(line[1], base, _depth + 1)
        elif program in SHELLS and "-c" in args:
            found += written(" ".join(args[args.index("-c") + 1:][:1]), base, _depth + 1)
        elif program == "eval":
            found += written(" ".join(args), base, _depth + 1)
        elif program:
            paths, whole = _changes(program, args)
            if paths is not None:
                found += [(_join(base, p), whole) for p in paths + (named if piped else [])]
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
    words = list(words)
    while words and (ASSIGNMENT.match(words[0]) or os.path.basename(words[0]) in WRAPPERS | {"npx", "pnpx", "bunx"}):
        wrapper = os.path.basename(words.pop(0))
        while words and words[0].startswith("-"):
            flag = words.pop(0)
            if (wrapper, flag) in (("sudo", "-u"), ("sudo", "-g"), ("xargs", "-I"), ("xargs", "-n")) and words:
                words.pop(0)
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
        sub = next((a for a in plain), "")
        return (plain[1:], sub in ("mv", "rm", "clean")) if sub in GIT_WRITES else (None, False)
    if program in IN_PLACE:
        return (plain, False) if any(re.match(IN_PLACE[program], a) for a in args) else (None, False)
    if program == "dd":
        return [a[3:] for a in args if a.startswith("of=")], False
    if program == "find":
        if "-delete" in args:
            return _before_flags(args), True
        for flag in ("-exec", "-execdir", "-ok"):
            if flag in args and _changes(*_program(args[args.index(flag) + 1:]))[0] is not None:
                return _before_flags(args), True
        return None, False
    if WRITE_FLAGS & set(args):
        return plain, False
    return None, False


def _before_flags(args):
    out = []
    for a in args:
        if a.startswith("-"):
            break
        out.append(a)
    return out
