"""Job 6 on Windows: read a PowerShell command the way PowerShell runs it, into the same simple commands as
shell.py reads from Bash.

Claude Code on Windows also runs commands through its PowerShell tool, and a block that PowerShell can walk
around is worse than none, because people would trust it. So a rule written for Bash holds there too: each
simple command is read into one "program arg arg" string, and a cmdlet or alias that does what a Unix command
does is named as that command. `Remove-Item -Recurse -Force x`, `ri x -r -fo` and `del x` all read as `rm ...`,
`Copy-Item` as `cp`, `Get-Content` as `cat`. For matching, a cmdlet is also listed by its full name with full
parameter names (`Remove-Item x -Recurse -Force`), so a rule written for PowerShell matches every spelling too.

The ways a command can be hidden are read through:

- the call operator and dot sourcing (`& "C:\\Program Files\\Git\\cmd\\git.exe" push`, `. ./x.ps1`);
- backtick escapes (`g`it pu`sh`) and line continuations;
- `Invoke-Expression` / `iex` (also `"..." | iex`), `powershell` / `pwsh` with `-Command` or `-EncodedCommand`;
- `cmd /c`, `wsl ...` and `bash -c` (read as Bash), `Start-Process git -ArgumentList push`, `sudo`;
- script blocks `{ }`, `$( )`, `@( )`, `( )`, and `$( )` inside double quotes and here-strings;
- a variable set to a quoted string earlier in the same command (`$c = 'git push'; iex $c`, `& $git push`).

What only holds text is left out, as in Bash: a string or variable on its own, a here-string, a comment,
`Write-Output`'s words, `Select-String`'s pattern, a commit message, the value `Set-Content` writes. It
returns None when it can't read the command, and the caller then matches the raw command: nothing gets
weaker. A command built at run time (`iex ('gi' + 't push')`, a name read from a file) is not known; that
limit is Bash's too.
"""

import base64
import binascii
import posixpath
import re
import shlex

from . import shell as S
from . import unpack

MAX_DEPTH = S.MAX_DEPTH

# Each cmdlet: the Unix command it does (or its own name in lower case), and its aliases.
TABLE = [
    ("Remove-Item", "rm", "ri rm del erase rd rmdir"),
    ("Move-Item", "mv", "mi mv move"),
    ("Rename-Item", "mv", "rni ren"),
    ("Copy-Item", "cp", "cpi cp copy"),
    ("Get-Content", "cat", "gc cat type"),
    ("Set-Location", "cd", "sl cd chdir"),
    ("Push-Location", "cd", "pushd"),
    ("Get-ChildItem", "ls", "gci ls dir"),
    ("Get-Location", "pwd", "gl pwd"),
    ("Write-Output", "echo", "write echo"),
    ("Write-Host", "echo", ""),
    ("Select-String", "grep", "sls"),
    ("Invoke-WebRequest", "curl", "iwr curl"),
    ("Invoke-RestMethod", "curl", "irm"),
    ("New-Item", "new-item", "ni"),         # touch, or mkdir with -ItemType Directory
    ("mkdir", "mkdir", "md"),               # a function that runs New-Item -ItemType Directory
    ("Set-Content", "set-content", "sc"),
    ("Add-Content", "add-content", "ac"),
    ("Out-File", "out-file", ""),
    ("Clear-Content", "clear-content", "clc"),
    ("Tee-Object", "tee", "tee"),
    ("Invoke-Expression", "iex", "iex"),
    ("Start-Process", "start-process", "saps start"),
]
UNIX, CMDLET = {}, {}
for _cmdlet, _unix, _aliases in TABLE:
    for _alias in [_cmdlet.lower()] + _aliases.split():
        UNIX[_alias], CMDLET[_alias] = _unix, _cmdlet

POWERSHELLS = {"powershell", "pwsh"}
# Words that start a statement and run nothing themselves: the commands are in their blocks.
KEYWORDS = {"if", "elseif", "else", "while", "for", "foreach", "switch", "try", "catch", "finally", "do", "until",
            "function", "filter", "param", "begin", "process", "end", "trap", "return", "break", "continue"}
FILE_OPS = {"rm", "mv", "cp"}
WRITES_TO = {"set-content", "add-content", "out-file", "clear-content", "tee", "new-item", "mkdir"}
# A cmdlet's parameters that take no value; any other known `-Name` takes the next word.
SWITCHES = {"recurse", "force", "whatif", "confirm", "passthru", "nonewline", "append", "verbose", "debug",
            "noclobber", "container", "directory", "hidden", "readonly", "system", "raw", "wait",
            "nonewwindow", "asjob", "simplematch", "casesensitive", "list", "quiet", "notmatch", "allmatches",
            "usebasicparsing"}
# Full parameter names, so that an abbreviation PowerShell accepts (-Recu, -fo, -Dest) is known.
PARAMS = ["path", "literalpath", "lp", "pspath", "filepath", "destination", "newname", "name", "value", "itemtype",
          "argumentlist", "command", "scriptblock", "pattern", "recurse", "force", "inputobject", "uri", "outfile",
          "workingdirectory", "include", "exclude", "filter", "encoding", "erroraction", "ea", "warningaction", "wa",
          "errorvariable", "ev", "outvariable", "ov", "credential", "stream", "verb", "windowstyle"]
# The same names in their usual case, for a cmdlet listed by its full name.
PARAM_CASE = {p.lower(): p for p in (
    "Path", "LiteralPath", "PSPath", "FilePath", "Destination", "NewName", "Name", "Value", "ItemType", "ArgumentList",
    "Command", "ScriptBlock", "Pattern", "Recurse", "Force", "InputObject", "Uri", "OutFile", "WorkingDirectory",
    "Include", "Exclude", "Filter", "Encoding", "ErrorAction", "Verb", "WindowStyle", "WhatIf", "Confirm",
    "PassThru", "NoNewline", "Append", "Raw", "Wait", "Container", "Directory", "Hidden", "NoClobber")}
PATH_PARAMS = ("path", "literalpath", "lp", "pspath", "filepath")
DATA_PARAMS = {"value", "inputobject", "pattern"}  # what a cmdlet writes or looks for: text, not a command
# powershell.exe and pwsh's own options, in the order their abbreviations resolve (-e is -EncodedCommand).
PS_OPTIONS = ["command", "encodedcommand", "ec", "file", "executionpolicy", "noprofile", "nologo", "noninteractive",
              "noexit", "login", "mta", "sta", "interactive", "windowstyle", "version", "inputformat",
              "outputformat", "workingdirectory", "wd", "configurationname", "settingsfile", "custompipename"]
PS_SWITCHES = {"noprofile", "nologo", "noninteractive", "noexit", "login", "mta", "sta", "interactive"}
STATIC = re.compile(r"^\[(?:system\.)?io\.(file|directory)\]::(\w+)\((.*)\)$", re.I | re.S)
STATIC_UNIX = {"delete": "rm", "move": "mv", "copy": "cp", "replace": "mv", "createdirectory": "mkdir"}
STATIC_WRITERS = {"writealltext", "writealllines", "writeallbytes", "appendalltext", "appendalllines", "create",
                  "createtext", "appendtext"} | set(STATIC_UNIX)
REDIRECT = re.compile(r"(?:[1-6*])?>>?(?:&[12])?")
QUOTED = re.compile(r"""'((?:[^']|'')*)'|"((?:[^"`]|`.|"")*)\"""", re.S)
VAR = re.compile(r"\$([\w:]+|\{[^}]*\})")
HERE = re.compile(r"""@['"][^\S\n]*\n""")  # inside a word, `x@'` opens a usual string
# A member, an index or a call behind a value: `$x.y`, `(a)[0]`, `$x.y()`.
MEMBER = r"(?:\.\w+|\[[^\]\n]*\]|\([^()\n]*\))"
BLOCK = "\x00%d\x00"
BLOCK_REF = re.compile(r"\x00(\d+)\x00")


# PowerShell takes a curly quote for a straight one, also to end a string, and a carriage return for a new line.
STRAIGHT = {ord(c): straight for straight, curly in (("'", "\u2018\u2019\u201a\u201b"), ('"', "\u201c\u201d\u201e"))
            for c in curly}


def straight(text):
    """The text with the quotes and line ends PowerShell reads as plain ones written as those. A Windows line end
    behind a backtick stays: what it does depends on where it stands (see _scan)."""
    return re.sub(r"(?<!`)\r\n|\r(?!\n)", "\n", text or "").translate(STRAIGHT)


class Unreadable(Exception):
    """The command can't be read as PowerShell would run it (an unclosed quote or bracket, too deep)."""


# ---------- reading the text into statements ----------

def _single_end(text, i):
    """Index of the quote that closes the single-quoted string opening at text[i] ('' is a quote inside)."""
    k, n = i + 1, len(text)
    while k < n:
        if text[k] == "'":
            if k + 1 < n and text[k + 1] == "'":
                k += 2
                continue
            return k
        k += 1
    raise Unreadable("unclosed quote")


def _double_end(text, i):
    """Index of the quote that closes the double-quoted string opening at text[i]."""
    k, n = i + 1, len(text)
    while k < n:
        c = text[k]
        if c == "`":
            k += 2
            continue
        if c == "$" and k + 1 < n and text[k + 1] == "(":
            k = _closing(text, k + 1, "(", ")") + 1
            continue
        if c == '"':
            if k + 1 < n and text[k + 1] == '"':
                k += 2
                continue
            return k
        k += 1
    raise Unreadable("unclosed quote")


def _closing(text, i, open_ch, close_ch):
    """Index of the bracket that closes the one at text[i], past quotes, comments and nested brackets."""
    depth, j, n = 0, i, len(text)
    while j < n:
        c = text[j]
        if c == "`":
            j += 2
            continue
        if c == "'":
            j = _single_end(text, j) + 1
            continue
        if c == '"':
            j = _double_end(text, j) + 1
            continue
        if c == "#" and close_ch == "}" and text[j - 1] in " \t\n;{":
            end = text.find("\n", j)  # a comment inside a script block
            j = n if end < 0 else end
            continue
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return j
        j += 1
    raise Unreadable("unclosed bracket")


def _subexpressions(body, blocks):
    """The $(...) in an expandable string or here-string run when it is read: note each as a block.
    An escaped one (`$(...)) is only text."""
    k = 0
    while k < len(body):
        if body[k] == "`":
            k += 2
        elif body.startswith("$(", k):
            end = _closing(body, k + 1, "(", ")")
            blocks.append(body[k + 2:end])
            k = end + 1
        else:
            k += 1


def _scan(text):
    """(statements, blocks). A statement is (tokens, piped): tokens are ("w", word, quoted), ("op", "&") or
    ("redir", op); piped when a `|` feeds it. A word keeps a BLOCK marker where a nested block stood, and
    blocks holds the text of each nested script block or subexpression, which runs commands of its own."""
    stmts, cur, blocks = [], [], []
    state = {"word": None, "quoted": False, "piped": False}
    i, n = 0, len(text)
    begin = closed = 0  # where this word, or this item of its list, starts; and where the quote or bracket ends that opens it

    def ended():
        """Has the word ended at i, so that a backtick there joins the next line and is no character of the word?"""
        behind = r"\$(?:[\w:]+|\{[^}]*\})%s+" % MEMBER if closed <= begin else MEMBER + "*"
        return i == begin or bool(re.fullmatch(behind, text[max(begin, closed):i]))  # or not begun: `a,` or `-m:`

    def add(piece, quoted=False):
        if state["word"] is None:
            state["word"], state["quoted"] = "", quoted
        state["word"] += piece

    def end_word():
        if state["word"] is not None:
            cur.append(("w", state["word"], state["quoted"]))
            state["word"] = None

    def end_stmt(piped_next=False):
        end_word()
        if cur:
            stmts.append((list(cur), state["piped"]))
        del cur[:]
        state["piped"] = piped_next

    def block(start, end):
        blocks.append(text[start:end])
        add(BLOCK % (len(blocks) - 1))

    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        fresh = state["word"] is None
        if fresh or text[i - 1] == "," or text[i - 1] == ":" and re.fullmatch(r"-\w+:", state["word"]):
            begin = i
        op = c if c == "=" else c + "=" if c in "+-*/%?" and nxt == "=" else None
        if c != "\n" and c.isspace():  # a comma stays in the word: `a,b` is one list, split where a cmdlet binds it
            end_word()
            i += 1
        elif c in "\n;":
            end_stmt()
            i += 1
        elif c == "`":
            wrap = re.compile(r"\r?\n").match(text, i + 1)
            if wrap and (fresh or ended()):  # a line continuation
                end_word()
                i = wrap.end()
            else:  # in the middle of a word it takes one character, so a Windows line end still ends the command
                add(nxt)
                i += 2
        elif op and (not cur and not fresh and VAR.fullmatch(state["word"]) or
                     fresh and len(cur) == 1 and cur[0][0] == "w" and VAR.fullmatch(cur[0][1])):
            end_word()  # `$x='a'` and `$x ='a'`: the assignment is a word of its own, as in `$x = 'a'`
            cur.append(("w", op, False))
            i += len(op)
        elif c == "<" and nxt == "#" and fresh:
            end = text.find("#>", i + 2)
            i = n if end < 0 else end + 2
        elif c == "#" and fresh:
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif c == "@" and HERE.match(text, i) and (fresh or state["word"][-1:] in (",", ":", "+", "]")):  # a here-string
            end = text.find("\n" + nxt + "@", i + 2)
            if end < 0:
                raise Unreadable("unclosed here-string")
            if nxt == '"':
                _subexpressions(text[i + 2:end], blocks)
            add(text[i + 2:end].strip("\r\n"), quoted=fresh)
            closed = end + 3 if begin == i else closed
            i = end + 3
        elif c == "'":
            end = _single_end(text, i)
            add(text[i + 1:end].replace("''", "'"), quoted=fresh)
            closed = end + 1 if begin == i else closed
            i = end + 1
        elif c == '"':
            end = _double_end(text, i)
            body = text[i + 1:end]
            _subexpressions(body, blocks)
            add(re.sub(r"`(.)", r"\1", body.replace('""', '"')), quoted=fresh)
            closed = end + 1 if begin == i else closed
            i = end + 1
        elif c == "$" and nxt == "{":  # ${env:Path}: a variable's name in braces
            end = text.find("}", i)
            if end < 0:
                raise Unreadable("unclosed variable name")
            add(text[i:end + 1])
            i = end + 1
        elif (c == "$" or c == "@") and nxt == "(" or c == "@" and nxt == "{":
            end = _closing(text, i + 1, nxt, ")" if nxt == "(" else "}")
            block(i + 2, end)
            closed = end + 1 if begin == i else closed
            i = end + 1
        elif c == "(" and not fresh and STATIC.match(state["word"] + "()"):  # [IO.File]::Delete('x')
            end = _closing(text, i, "(", ")")
            add(text[i:end + 1])
            i = end + 1
        elif c in "({":
            end = _closing(text, i, c, ")" if c == "(" else "}")
            block(i + 1, end)
            closed = end + 1 if begin == i else closed
            i = end + 1
        elif c in ")}":
            raise Unreadable("unopened bracket")
        elif c == "|":
            end_stmt(piped_next=nxt != "|")
            i += 2 if nxt == "|" else 1
        elif c == "&":
            if nxt == "&":
                end_stmt()
                i += 2
            elif not cur and fresh:  # the call operator
                cur.append(("op", "&"))
                i += 1
            else:  # a background job: the statement ends there
                end_stmt()
                i += 1
        elif c == ">" or fresh and c in "123456*" and nxt == ">":
            m = REDIRECT.match(text, i)
            end_word()
            cur.append(("redir", m.group(0)))
            i = m.end()
        else:
            add(c)
            i += 1
    end_stmt()
    return stmts, blocks


def _parts(tokens):
    """(words, which words were quoted, called, redirect targets) of one statement: called when `&` or `.` runs it."""
    called = bool(tokens) and tokens[0] == ("op", "&")
    tokens = tokens[1:] if called else tokens
    words, flags, targets, i = [], [], [], 0
    while i < len(tokens):
        t = tokens[i]
        if t[0] == "redir":
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            if "&" not in t[1] and nxt and nxt[0] == "w":
                if nxt[1].lower() not in ("$null", "nul"):
                    targets.append(nxt[1])
                i += 2
            else:
                i += 1
            continue
        if t[0] == "w":
            words.append(t[1])
            flags.append(t[2])
        i += 1
    if len(words) > 1 and words[0] == "." and not flags[0]:  # dot sourcing runs the script it names
        words, flags, called = words[1:], flags[1:], True
    return words, flags, called, targets


def _assignment(words):
    """(the variable's name, where the right side starts), or None when the statement assigns nothing."""
    m = VAR.fullmatch(words[0]) if len(words) > 1 else None
    if m and re.fullmatch(r"[-+*/%?]?=", words[1]):
        return m.group(1).strip("{}").lower(), 2
    return None


class _Reader:
    """One command's text, read into statements, with what its variables were set to along the way."""

    def __init__(self, text, depth, both, known=None):
        if depth > MAX_DEPTH:
            raise Unreadable("too deep")
        self.depth, self.both = depth, both
        self.known = dict(known or {})
        self.stmts, self.blocks = _scan(straight(text))

    def plain(self, word):
        """A word as PowerShell hands it over: a variable that holds a known string is that string."""
        m = VAR.fullmatch(word)
        if m and m.group(1).strip("{}").lower() in self.known:
            return self.known[m.group(1).strip("{}").lower()]
        return BLOCK_REF.sub("x", word)

    def statements(self):
        """Each statement as (words, expression, redirect targets, piped, the string the one before pipes on).

        An expression is a statement that only gives a value: a string or a variable on its own runs nothing."""
        fed = None
        for tokens, piped in self.stmts:
            words, flags, called, targets = _parts(tokens)
            assigned = _assignment(words) if words and not called else None
            if assigned is not None:
                name, at = assigned
                words, flags = words[at:], flags[at:]
                if len(words) == 1 and flags[0] and not BLOCK_REF.search(words[0]):
                    self.known[name] = words[0]  # `$c = 'git push'`: a string the command may run later
            first = words[0] if words else ""
            expr = bool(words) and not called and (flags[0] or first.startswith("$") or bool(BLOCK_REF.fullmatch(first)))
            yield [self.plain(w) for w in words], expr, targets, piped, fed
            fed = self.plain(first) if expr and len(words) == 1 and not BLOCK_REF.fullmatch(first) else None

    def inner(self, text, depth=None):
        return _Reader(text, self.depth + 1 if depth is None else depth, self.both, self.known)


def _fed_to_iex(words, piped, fed):
    return piped and fed is not None and len(words) == 1 and UNIX.get(_key(words[0])) == "iex"


def simple_commands(command, _depth=0, both=False):
    """The simple commands a PowerShell command runs, each one normalised string, or None if it can't be read.
    With both, a cmdlet is listed a second time by its full name (`Remove-Item x -Recurse`), for matching."""
    try:
        return _commands(_Reader(command or "", _depth, both))
    except (Unreadable, RecursionError):
        return None


def _commands(reader):
    out = []
    for words, expr, _targets, piped, fed in reader.statements():
        if _fed_to_iex(words, piped, fed):
            out += _commands(reader.inner(fed))  # "git push" | iex
        elif words and not expr:
            out += _one(words, reader)
    for text in reader.blocks:
        out += _commands(reader.inner(text, reader.depth))
    return [c for c in out if c]


def _key(word):
    """A program as PowerShell finds it, for looking it up: any folder and .exe left out, case ignored."""
    base = re.split(r"[\\/]", word)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat|com)$", "", base)


def _shown(word):
    """A program's name as listed: a native program in lower case, a cmdlet (Verb-Noun) as written."""
    base = re.sub(r"\.(exe|cmd|bat|com)$", "", re.split(r"[\\/]", word)[-1], flags=re.I)
    return base if re.match(r"^[A-Za-z]+-[A-Za-z]", base) else base.lower()


def _param(word, names=PARAMS, switches=SWITCHES):
    """(name, inline value) of a `-Param` or `-Param:value` word, the name in full when it abbreviates a known one."""
    m = re.match(r"^-([A-Za-z][\w-]*)(?::(.*))?$", word, re.S)
    if not m:
        return None, None
    given = m.group(1).lower()
    full = given if given in names or given in switches else \
        next((p for p in list(names) + sorted(switches) if p.startswith(given)), given)
    return full, m.group(2)


def _items(word):
    """The items of a list written with commas (`a,b`), each a value of its own."""
    return [w for w in word.split(",") if w] or [word]


def _bound(args):
    """(positional words, {param: [values]}, [switches], [unknown flags as written]) as PowerShell binds a
    cmdlet's arguments. A flag no known name starts with (`-rf`) is kept as written, taking no value."""
    positional, named, switches, unknown, i = [], {}, [], [], 0
    while i < len(args):
        name, inline = _param(args[i])
        if name is None:
            positional += _items(args[i])
        elif name not in PARAMS and name not in SWITCHES:
            unknown.append(args[i])
        elif inline is not None:
            if inline.lower() not in ("$false", "false", "0"):
                if name in SWITCHES:
                    switches.append(name)
                else:
                    named.setdefault(name, []).extend(_items(inline))
        elif name in SWITCHES:
            switches.append(name)
        elif i + 1 < len(args):
            named.setdefault(name, []).extend(_items(args[i + 1]))
            i += 1
        i += 1
    return positional, named, switches, unknown


def _slashes(paths):
    return [p.replace("\\", "/") for p in paths]


def _without_sudo(words):
    while words and _key(words[0]) == "sudo":  # Windows' sudo runs the rest
        words = words[1:]
        while words and words[0].startswith("-"):
            words = words[1:]
    return words


def _one(words, reader):
    """One simple command's words as the commands it runs, each one normalised string."""
    words = _without_sudo(words)
    if not words or words[0].lower() in KEYWORDS:
        return []  # `if (...) { ... }`: what runs is in its blocks
    static = STATIC.match(words[0])
    if static:
        method = static.group(2).lower()
        if method not in STATIC_WRITERS:
            return []
        named = _slashes([a or b for a, b in QUOTED.findall(static.group(3))])
        unix = STATIC_UNIX.get(method, "set-content")
        flags = ["-rf"] if unix == "rm" and static.group(1).lower() == "directory" else []
        return [" ".join([unix] + flags + named)]
    key, args = _key(words[0]), words[1:]
    unix = UNIX.get(key, key)
    found = _command_line(key, unix, args)
    if found is not None:
        kind, text = found
        if kind == "pwsh":
            return _commands(reader.inner(text))
        inner = S.simple_commands(text, reader.depth + 1)
        if inner is None:
            raise Unreadable("inner Bash")
        return inner
    if unix == "start-process":
        positional, named, _, _ = _bound(args)
        target = (named.get("filepath") or positional[:1] or [""])[0]
        rest = named.get("argumentlist", []) + positional[1:]
        return _one([target] + [w for a in rest for w in _split_list(a)], reader) if target else []
    out = [_unix_form(words[0], key, unix, args)]
    if reader.both and key in CMDLET:
        out.append(_cmdlet_form(key, args))
    return out + S.git_command(key, args) if reader.both else out


def _unix_form(word, key, unix, args):
    """The command named as the Unix command it does, with only the arguments that run something."""
    if key not in CMDLET:
        return " ".join([_shown(word)] + S._data_left_out(unix, args))
    positional, named, switches, unknown = _bound(args)
    paths = [w for p in PATH_PARAMS for w in named.get(p, [])]
    if unix in FILE_OPS:
        flags = ("r" if "recurse" in switches else "") + ("f" if "force" in switches else "")
        dest = named.get("destination", []) + named.get("newname", [])
        return " ".join([unix] + (["-" + flags] if flags else []) + unknown + _slashes(paths + positional + dest))
    if unix in ("new-item", "mkdir"):
        kind = (named.get("itemtype") or ["file"])[0].lower()
        made = "mkdir" if unix == "mkdir" or kind.startswith("d") else "touch"
        return " ".join([made] + _slashes(_made(paths + positional, named)))
    if unix in WRITES_TO:
        return " ".join([unix] + _slashes((paths + positional)[:1]))
    if unix == "grep":
        return " ".join(["grep"] + (positional if "pattern" in named else positional[1:]) + _slashes(paths))
    if unix == "echo":
        return "echo"
    if unix in ("cd", "cat", "ls"):
        return " ".join([unix] + unknown + _slashes(paths + positional))
    return " ".join([unix] + S._data_left_out(unix, args))


def _made(where, named):
    """What New-Item makes: its -Path, or -Name inside it."""
    where, name = where[:1], named.get("name", [])
    if where and name:
        return [posixpath.join(where[0].replace("\\", "/"), name[0])]
    return name or where


def _cmdlet_form(key, args):
    """The command by the cmdlet's full name and full parameter names, without what is only text."""
    positional, named, switches, unknown = _bound(args)
    if UNIX[key] == "echo":
        positional = []
    elif UNIX[key] in ("set-content", "add-content", "out-file", "tee"):
        positional = positional[:1]  # the rest is the value it writes
    elif UNIX[key] == "grep" and "pattern" not in named:
        positional = positional[1:]
    words = [CMDLET[key]] + positional
    for name, values in named.items():
        if name not in DATA_PARAMS:
            for v in values:
                words += ["-" + PARAM_CASE.get(name, name), v]
    return " ".join(words + ["-" + PARAM_CASE.get(s, s) for s in switches] + unknown)


def _split_list(word):
    """`-ArgumentList "push origin"` is one string of arguments, as a process gets its command line."""
    try:
        return shlex.split(word)
    except ValueError:
        return word.split()


def _command_line(key, unix, args):
    """("pwsh" or "bash", the text it runs) when this command runs a command line of its own, or None."""
    if unix == "iex":
        positional, named, _, _ = _bound(args)
        text = " ".join(named.get("command", []) + positional)
        return ("pwsh", text) if text else None
    if key in POWERSHELLS:
        return powershell_line(args)
    if key == "cmd":
        for i, a in enumerate(args):
            if a.lower() in ("/c", "/k", "/r", "//c", "//k"):
                return "bash", " ".join(args[i + 1:])
        return None
    if key == "wsl":
        return "bash", wsl_line(args)
    if key in S.SHELLS:
        i = next((i for i, a in enumerate(args) if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", a)), None)
        return ("bash", args[i + 1]) if i is not None and i + 1 < len(args) else None
    return None


def powershell_line(args):
    """("pwsh", what `powershell` / `pwsh` with these arguments runs): its -Command text, its
    -EncodedCommand decoded, its -File, or the words left after its own options. None when it runs nothing."""
    i = 0
    while i < len(args):
        name, inline = _param(args[i], PS_OPTIONS, PS_SWITCHES)
        if name in ("encodedcommand", "ec"):
            value = inline if inline is not None else (args[i + 1] if i + 1 < len(args) else "")
            try:
                return "pwsh", base64.b64decode(value, validate=True).decode("utf-16-le")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                raise Unreadable("an -EncodedCommand that does not decode")
        if name == "command":
            return "pwsh", " ".join(([inline] if inline else []) + args[i + 1:])
        if name == "file":
            return "pwsh", " ".join(["&"] + ["'" + a.replace("'", "''") + "'" for a in args[i + 1:]])
        if name is None:
            return "pwsh", " ".join(args[i:])
        i += 1 if name in PS_SWITCHES or inline is not None else 2  # -ExecutionPolicy Bypass takes a value
    return None


def wsl_line(args):
    """The Bash command line `wsl` runs, without its own options (-d Ubuntu, -u root, --cd, -e)."""
    i = 0
    takes_value = {"-d", "--distribution", "-u", "--user", "--cd"}
    while i < len(args) and args[i].startswith("-"):
        if args[i] in ("-e", "--exec"):
            return " ".join(shlex.quote(a) for a in args[i + 1:])
        if args[i] == "--":
            i += 1
            break
        i += 2 if args[i] in takes_value else 1
    rest = args[i:]
    # One word is a whole command line; several are the words of one, kept apart as PowerShell passed them.
    return rest[0] if len(rest) == 1 else " ".join(shlex.quote(a) for a in rest)


def from_bash(program, args, depth, both=False):
    """What `powershell -Command ...` run from Bash runs, as simple commands, or None when it can't be read."""
    try:
        found = powershell_line(args)
        if found is None:
            return [" ".join([program] + args)]
        return _commands(_Reader(found[1], depth + 1, both))
    except (Unreadable, RecursionError):
        return None


# ---------- what a command writes ----------

LISTS = {"ls", "get-item", "gi"}  # they hand the files they name to the command after the pipe
PASSES_ON = {"where-object", "where", "?", "sort-object", "sort", "select-object", "select"}
OUT_FILE = re.compile(r"^-outf(?:i(?:le?)?)?(?::(.+))?$", re.I)
ARCHIVE_SWITCHES = {"force", "passthru", "update", "verbose", "whatif", "confirm", "debug"}
WRITERS_IN_TEXT = re.compile(r">|\b(?:remove-item|ri|rm|del|erase|rd|rmdir|move-item|mi|mv|move|copy-item|cpi|cp|"
                             r"copy|set-content|sc|add-content|ac|out-file|clear-content|new-item|ni|md|mkdir|"
                             r"rename-item|ren|rni|tee|writealltext|writealllines|delete)\b", re.I)


def written(command, base="", _depth=0):
    """The paths a PowerShell command changes, as [(path, whole)], as shell.written reads them from Bash."""
    try:
        return _written(_Reader(command or "", _depth, False), base)
    except (Unreadable, RecursionError):
        return _any_path(command or "", base)


def _any_path(text, base):
    """A command that can't be read: when it writes at all, any path it names may be the one."""
    if not WRITERS_IN_TEXT.search(text):
        return []
    return [(S._join(base, p), False) for p in S.PATHLIKE.findall(text.replace("\\", "/"))]


def bash_written(args, base, depth):
    """What `powershell -Command ...` run from Bash writes."""
    try:
        found = powershell_line(args)
        return _written(_Reader(found[1], depth + 1, False), base) if found else []
    except (Unreadable, RecursionError):
        return _any_path(" ".join(args), base)


def _path(base, word):
    p = word.replace("\\", "/")
    if not p or p.startswith(("$", "~")) or BLOCK_REF.search(p):
        return None
    if re.match(r"^[A-Za-z]:/", p):
        return posixpath.normpath(p)
    return S._join(base, p)


def _listed(words, given, base):
    """What a command hands on through a pipe, as [(path, whole)]: the files it lists, or those it was given."""
    key = _key(words[0])
    if key in PASSES_ON:
        return [(p, whole and key.startswith(("sort", "select"))) for p, whole in given]
    if UNIX.get(key, key) not in LISTS:
        return []
    args = [a for a in words[1:] if a.lower() not in ("-file", "-directory")]
    positional, named, switches, _ = _bound(args)
    paths = [w for p in PATH_PARAMS for w in named.get(p, [])] + positional
    some = len(args) < len(words) - 1 or {"filter", "include", "exclude"} & set(named) or "*" in "".join(positional)
    return [(p, "recurse" in switches or not some) for p in (_path(base, w) for w in paths or ["."]) if p]


def _written(reader, base):
    found, stack, listed = [], [], []
    for words, expr, targets, piped, fed in reader.statements():
        found += [(p, False) for p in (_path(base, t) for t in targets) if p]
        if _fed_to_iex(words, piped, fed):
            found += _written(reader.inner(fed), base)
            continue
        words = _without_sudo(words) if not expr else []
        if piped and fed is not None:  # 'src/a.js' | Remove-Item
            listed = [(p, True) for p in (_path(base, w) for w in _items(fed)) if p]
        elif not piped:
            listed = []
        if words:
            key = _key(words[0])
            if key in ("pushd", "push-location"):
                stack.append(base)
            here, after = _changed(words, base, reader, listed)
            listed = _listed(words, listed, base)
            base = stack.pop() if key in ("popd", "pop-location") and stack else after
            found += here
        else:
            listed = []
    for text in reader.blocks:
        found += _written(reader.inner(text, reader.depth), base)
    return found


def _archive(args):
    """Where Expand-Archive or Compress-Archive writes: its -DestinationPath, or the word after the path."""
    args = re.sub(r"\0?,\0?", ",", "\0".join(args)).split("\0")  # `a, b` is one list
    plain, source, i = [], False, 0
    while i < len(args):
        name, inline = _param(args[i], (), ())
        i += 1
        if name is None:
            plain.append(args[i - 1])
        elif name not in ARCHIVE_SWITCHES:
            value = inline if inline is not None else (args[i:] or [""])[0]
            i += inline is None
            if name.startswith("des"):
                return value
            source = source or name.startswith(("p", "l"))
    return (plain[0 if source else 1:] or [""])[0]


def _changed(words, base, reader, listed=()):
    """([(path, whole)] this one command changes, the folder it leaves the shell in). `listed` is what the command
    before a pipe hands it."""
    out = []

    def add(ws, whole):
        out.extend((p, whole) for p in (_path(base, w) for w in ws) if p)

    static = STATIC.match(words[0])
    if static:
        method = static.group(2).lower()
        named = [a or b for a, b in QUOTED.findall(static.group(3))]
        if method in ("move", "replace"):
            add(named[:1], True)
            add(named[1:2], False)
        elif method == "copy":
            add(named[1:2], False)
        elif method in STATIC_WRITERS:
            add(named[:1], method == "delete" and static.group(1).lower() == "directory")
        return out, base
    key, args = _key(words[0]), words[1:]
    unix = UNIX.get(key, key)
    line = _command_line(key, unix, args)
    if line is not None:
        kind, text = line
        return (_written(reader.inner(text), base) if kind == "pwsh" else S.written(text, base, reader.depth + 1)), base
    if unix in ("curl", "wget"):  # Windows PowerShell's names for Invoke-WebRequest, and programs of their own
        at = next((i for i, a in enumerate(args) if OUT_FILE.match(a)), None)
        if at is not None:
            add([OUT_FILE.match(args[at]).group(1) or (args[at + 1:] or [""])[0]], False)
        elif unix == key:
            add(unpack.targets(key, args) or [], False)
        return out, base
    if key in ("expand-archive", "compress-archive"):
        add([_archive(args) or ("." if key == "expand-archive" else "")], False)
        return out, base
    if key not in CMDLET:
        changed, whole = S._changes(_shown(words[0]), args)
        if changed is not None:
            add(changed, whole)
        return out, base
    positional, named, _, _ = _bound(args)
    paths = [w for p in PATH_PARAMS for w in named.get(p, [])]
    if unix == "cd":
        target = (paths + positional or [""])[0]
        moved = _path(base, target) if target and target != "-" else None
        return out, moved or base
    if unix in ("rm", "mv") and not paths + positional:
        out.extend(listed)
    if unix == "rm":
        add(paths + positional, True)
    elif unix == "mv":
        sources = (paths + positional)[:1]
        if CMDLET[key] == "Rename-Item":
            new = named.get("newname", []) + positional[1:2]
            dest = [posixpath.join(posixpath.dirname(sources[0].replace("\\", "/")), new[0])] if sources and new else []
        else:
            dest = named.get("destination", []) + positional[1:2]
        add(sources, True)
        add(dest, False)
    elif unix == "cp":
        add(named.get("destination", []) + positional[1:2], False)
    elif unix in ("new-item", "mkdir"):
        add(_made(paths + positional, named), False)
    elif unix in WRITES_TO:
        add((paths + positional)[:1], False)
    elif unix == "start-process":
        target = (named.get("filepath") or positional[:1] or [""])[0]
        rest = named.get("argumentlist", []) + positional[1:]
        if target:
            return _changed([target] + [x for a in rest for x in _split_list(a)], base, reader)
    return out, base
