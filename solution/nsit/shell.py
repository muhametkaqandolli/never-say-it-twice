"""Job 6: read a Bash command the way the shell runs it, so a rule's pattern sees each command on its own.

A pattern used to be searched across the raw command. That missed `"npm" install --force` and an anchored
`^npm` after `cd app &&`, and it matched text that is only data: a commit message, an `echo`, a grep pattern,
a heredoc. `simple_commands` splits the command at `&&`, `||`, `;`, `|` and new lines, reads `$(...)`,
backticks, `bash -c` and `eval` as commands of their own, takes quotes and wrappers (`sudo`, `env`, `VAR=1`)
away, and leaves out the arguments that are only data. It returns None when it can't read the command, and
the caller then matches the raw command, as before: nothing gets weaker.
"""

import os
import re
import shlex

OPERATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")", "{", "}"}
WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "builtin", "nice", "xargs", "stdbuf", "doas"}
SHELLS = {"bash", "sh", "zsh", "dash"}
PRINTS = {"echo", "printf"}  # every argument is text to print
SEARCHES = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}  # the first argument is a pattern to look for
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)", re.S)
SUBSHELL = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
REDIRECT = re.compile(r"^[<>&]+$")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
MAX_DEPTH = 4


def simple_commands(command, _depth=0):
    """The simple commands `command` runs, each as one normalised string, or None if it can't be read."""
    if _depth > MAX_DEPTH:
        return None
    text = HEREDOC.sub(" ", command or "")  # a heredoc body is data
    inner = []
    for m in SUBSHELL.finditer(text):
        found = simple_commands(m.group(1) if m.group(1) is not None else m.group(2), _depth + 1)
        if found is None:
            return None
        inner += found
    text = SUBSHELL.sub(" x ", text).replace("\n", " ; ")
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:  # an unclosed quote: the shell itself wouldn't run it as written
        return None
    out, words = [], []
    for tok in tokens + [";"]:
        if tok in OPERATORS:
            found = _one(words, _depth)
            if found is None:
                return None
            out += found
            words = []
        else:
            words.append(tok)
    return [c for c in out + inner if c]


def _one(words, depth):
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
    program = os.path.basename(words[0])
    args = words[1:]
    if program in SHELLS and "-c" in args:
        i = args.index("-c")
        return simple_commands(args[i + 1], depth + 1) if i + 1 < len(args) else []
    if program == "eval":
        return simple_commands(" ".join(args), depth + 1)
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


def matches(pattern, command):
    """True when `pattern` finds a simple command `command` runs, or the raw command when it can't be read."""
    pieces = simple_commands(command)
    for text in (pieces if pieces is not None else [command]):
        if re.search(pattern, text):
            return text
    return None
