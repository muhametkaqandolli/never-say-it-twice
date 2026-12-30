"""Where a download, an unpacked archive or a patch lands, from the command's own options (`curl -o`, `tar -x -C`).

shell.py asks for it, for a block on a folder. A path here is as the command names it, from the folder it runs in."""

import posixpath
import re

# Each program's options that take a value: the letters, and the long names.
VALUES = {
    "curl": ("AbcCdDeEFHKmoPQrtTuUwxXyYz", "output output-dir cookie-jar dump-header request header data data-raw "
             "data-binary data-urlencode form json user user-agent referer cookie proxy url max-time connect-timeout "
             "retry retry-delay range config cacert cert key write-out upload-file resolve"),
    "wget": ("oaeiBtOTwQPUlARDIX", "output-document directory-prefix output-file append-output input-file header tries "
             "timeout user-agent user password post-data post-file level accept reject domains wait"),
    "tar": ("fCTXbgHIKLNVF", "file directory exclude exclude-from files-from transform strip-components "
            "use-compress-program owner group mode format"),
    "unzip": ("dP", ""),
    "zip": ("btPnxi", "out"),
    "gzip": ("ST", "suffix threads"),
    "patch": ("BDdFgioprVxYz", "directory input output strip reject-file prefix suffix fuzz"),
}
SAME = {"gtar": "tar", "bsdtar": "tar", "7za": "7z", "7zr": "7z", "7zz": "7z", "gunzip": "gzip", "bzip2": "gzip",
        "bunzip2": "gzip", "xz": "gzip", "unxz": "gzip"}
ELSEWHERE = {"curl", "wget", "tar", "unzip", "zip", "7z", "patch"}  # they write where an option says, not what they are given
NO_FILE = re.compile(r"^(?:-|/dev/.*|nul|\$null)$", re.I)


def writes_elsewhere(program):
    return SAME.get(program, program) in ELSEWHERE


def targets(program, args):
    """The paths this command writes to, or None when it is none of these programs or only reads. An empty list means
    that it writes, and names nothing itself: `xargs gunzip`."""
    program = SAME.get(program, program)
    found = READERS[program](args) if program in READERS else None
    return None if found is None else [p.replace("\\", "/") for p in found if p and not NO_FILE.match(p)]


def _options(program, args):
    """(the plain words, {option without its dashes: [its values]})."""
    letters, names = VALUES[program]
    plain, given, i = [], {}, 0
    while i < len(args):
        word, i = args[i], i + 1
        if word == "--":
            return plain + args[i:], given
        if word.startswith("--"):
            name, inline, value = word[2:].partition("=")
            given.setdefault(name, [])
            if inline:
                given[name].append(value)
            elif name in names.split() and i < len(args):
                given[name].append(args[i])
                i += 1
        elif word.startswith("-") and len(word) > 1:
            for k, letter in enumerate(word[1:], 2):
                given.setdefault(letter, [])
                if letter in letters:  # the rest of the word is its value, or the next word
                    if word[k:]:
                        given[letter].append(word[k:])
                    elif i < len(args):
                        given[letter].append(args[i])
                        i += 1
                    break
        else:
            plain.append(word)
    return plain, given


def _all(given, *names):
    return [v for n in names for v in given.get(n, [])]


def inside(folder, paths):
    """The paths, which the command names from `folder`, as named from where the command runs."""
    paths = [p.replace("\\", "/") for p in paths]
    return [p if folder == "." or re.match(r"[A-Za-z]:/", p) else posixpath.join(folder, p) for p in paths]


def _url_name(url):
    return re.sub(r"^\w+://[^/]*|[?#].*$", "", url).rpartition("/")[2]


def _curl(args):
    urls, given = _options("curl", args)
    folder = (_all(given, "output-dir") or ["."])[-1]
    named = [p for p in _all(given, "o", "output") if not NO_FILE.match(p)]
    out = inside(folder, named) + _all(given, "c", "cookie-jar", "D", "dump-header")
    if {"O", "remote-name", "remote-name-all"} & set(given):
        out += inside(folder, [_url_name(u) or "." for u in urls + _all(given, "url")] or ["."])
    return out


def _wget(args):
    urls, given = _options("wget", args)
    logs = _all(given, "o", "output-file", "a", "append-output")
    if {"spider", "help", "version", "h", "V"} & set(given):
        return logs
    one = _all(given, "O", "output-document")
    if one:
        return logs + one
    folder = (_all(given, "P", "directory-prefix") or ["."])[-1]
    return logs + inside(folder, [_url_name(u) or "index.html" for u in urls] or ["."])


def _tar(args):
    if args and not args[0].startswith("-"):  # `tar xfC a.tar dir`: the values follow the letters, in their order
        rest, first = list(args[1:]), []
        for letter in args[0]:
            first.append("-" + letter)
            if letter in VALUES["tar"][0] and rest:
                first.append(rest.pop(0))
        args = first + rest
    plain, given = _options("tar", args)
    if {"x", "extract", "get"} & set(given):
        if {"O", "to-stdout"} & set(given):
            return []
        folders = []
        for name in _all(given, "C", "directory"):  # each one starts from the one before
            folders += inside(folders[-1] if folders else ".", [name])
        folders = folders or ["."]
        return folders + inside(folders[-1], plain)
    if {"c", "create", "r", "append", "u", "update", "A", "catenate", "concatenate", "delete"} & set(given):
        return _all(given, "f", "file")
    return []


def _unzip(args):
    kept, left_out = [], False
    for word in args:
        left_out = word == "-x" or left_out and not word.startswith("-")
        if not left_out:
            kept.append(word)
    plain, given = _options("unzip", kept)
    if not plain or set("ltvzZpc") & set(given):
        return []
    folder = (given.get("d") or ["."])[-1]
    return [folder] + inside(folder, plain[1:])


def _zip(args):
    plain, given = _options("zip", args)
    if "out" in given:  # a repaired copy: `zip -FF a.zip --out b.zip`
        return given["out"]
    if {"sf", "show-files"} & {a.lstrip("-") for a in args} or "T" in given and len(plain) < 2:
        return []
    return plain[:1]


def _7z(args):
    plain = [a for a in args if not a.startswith("-")]
    if "-so" in args or len(plain) < 2:
        return []
    if plain[0] in ("x", "e"):
        folder = next((a[2:] for a in args if a.startswith("-o") and len(a) > 2), ".")
        return [folder] + inside(folder, plain[2:])
    return plain[1:2] if plain[0] in ("a", "u", "d", "rn") else []


def _gzip(args):
    plain, given = _options("gzip", args)
    return None if {"c", "stdout", "to-stdout", "t", "test", "l", "list"} & set(given) else plain


def _patch(args):
    plain, given = _options("patch", args)
    if {"dry-run", "C", "check"} & set(given):
        return []
    folder = (_all(given, "d", "directory") or ["."])[-1]
    return inside(folder, _all(given, "o", "output") or plain[:1] or ["."])


READERS = {"curl": _curl, "wget": _wget, "tar": _tar, "unzip": _unzip, "zip": _zip, "7z": _7z, "gzip": _gzip,
           "patch": _patch}
