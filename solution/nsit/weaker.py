"""Ask the person before an `nsit` call weakens a rule that blocks.

The hooks let the plugin's own plain calls run without a prompt, so that keeping a rule never waits. Without this, a
call could also retire a blocking rule, or give it a pattern that catches nothing, and then run what it blocked.

What a call would do is found by running it here as a dry run and comparing the blocks before and after, so every
way to name a rule or a flag counts. A call that fails would fail for real too, and runs so that its error shows.
"""

import contextlib
import copy
import io
import os
import re

from . import cli
from . import enforce as EN
from . import frozen as FZ
from . import nested, own, shell
from . import places as P
from . import rules as R
from . import stale as ST
from .redact import Redactor
from .util import nsit_root, one_line, project_root

VERBS = ("retire", "replace", "enforce", "break", "move", "update")
# These only keep something. They are looked at too, because the secret filter may cut a rule's words as they are saved.
KEEP = ("add", "keep", "why", "adopt", "restore")
# Another form of the call: bash -c "nsit ...", npx nsit, python3 -m nsit, a path to it. Only a program that runs it.
# Its path may hold spaces; the quotes around it are gone here.
OTHER_FORM = re.compile(r"(?:(?:npx|sh|bash|py|python[\d.]*)\s+(?:-\S+\s+)*(?:.*?[/\\])?|(?:\S*[/\\])?)nsit(?:\.ps1)?\s+(?P<args>.*)", re.S | re.I)
OPTIONS = re.compile(r"(?:--p[a-z]*(?:=\S+|\s+\S+)\s+)*")
TAKES_TEXT = ("cd", "echo", "gh", "grep", "printf", "rg", "sed")  # not git: an alias runs its text
SED_RUNS = re.compile(r"(?:[^\w\s]|\d)[gIimpM\d]*e[gIimpM\d]*(?=[\s;}]|$)|\se(?=[\s;}]|$)")  # sed's own e: `1e date`, `s/a/b/e`
MAYBE = "It may take the block off a rule (this form of the call can't be checked first)."
NO_ANSWER = ("If nobody is there to answer, the rule keeps blocking: don't look for another way, do the task the way the "
             "rule says and tell the person what it held back.")


def _pattern(e):
    return ((e.get("tool") or "Bash").strip(), e.get("pattern") or "", e.get("content") or "")


def block(rec, root):
    """What a rule blocks now, or None when it blocks nothing."""
    e, found = rec.get("enforce") or {}, FZ.of(rec, root)
    if rec.get("status") != "active" or not (e.get("since") or found) or not EN._live(root, rec):
        return None
    by_hand, until = (FZ.given(rec) if found else e) or {}, rec.get("until") or {}
    return {"files": found["pattern"] if found else None,
            "pattern": _pattern(by_hand) if by_hand.get("pattern") or by_hand.get("content") else None,
            "until": (until.get("kind"), until.get("value"), until.get("text")) if until else None}


def _now(rules, rid):
    """The rule as it goes on: itself, or the one that replaced it."""
    rec, seen = rules.get(rid), set()
    while rec and rec.get("status") == "superseded" and rec["id"] not in seen:
        seen.add(rec["id"])
        rec = rules.get(rec.get("superseded_by"))
    return rec if rec and rec.get("status") == "active" else None


def _what(pattern):
    return R.enforce_what(dict(zip(("tool", "pattern", "content"), pattern))) if pattern else "nothing"


def _weaker(was, rec, root, followed):
    """How a rule's block gets weaker, in a sentence, or None. Whether another pattern catches less can't be told,
    so any other pattern counts; one that only follows what moved in git doesn't."""
    if rec is None:
        return "It would end the rule, and its block with it."
    now = block(rec, root)
    if now is None:
        return "It would take the block off."
    if followed:
        return None
    if was["files"] and now["files"] != was["files"]:
        return "The files it leaves alone would change from /%s/ to /%s/." % (was["files"], now["files"] or "")
    if was["pattern"] and now["pattern"] != was["pattern"]:
        return "What it blocks would change from %s to %s." % (_what(was["pattern"]), _what(now["pattern"]))
    if now["until"] and now["until"] != was["until"]:
        return "The rule, and its block, would get an end: %s." % now["until"][2]
    return None


def _followed(ctx, args):
    """True for an update the stale check itself suggests: the code moved in git, and the block moves with it."""
    if args.func is not cli.cmd_update:
        return False
    fix = " --from %s --to %s" % (ST._q(args.from_text), ST._q(args.to_text))
    return any(it["fix"] == "nsit update %s%s" % (it["ref"], fix) for it in ST.scan(ctx.root, ctx.files, ctx.index))


def _parsed(words):
    """The call's arguments, or None when nsit would only print its usage."""
    sink = io.StringIO()
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            args, extra = cli.build_parser().parse_known_args(words)
    except SystemExit:
        return None
    return None if extra or not getattr(args, "func", None) else args


def _where(args, root, cwd):
    """The project folder a call without --project changes: `nsit add` may keep a rule in a repository inside it."""
    args = copy.copy(args)
    try:
        if getattr(args, "json", None):
            args.json = os.path.join(cwd, args.json) if args.json != "-" else None
        cli._merge_json(args)
        cli._paths_from_here(args, root, cwd)
        cli._to_its_repo(args, root)
    except (cli.Fail, OSError, ValueError):  # the dry run fails on it too
        return root
    return args.project or root


def _after(ctx, args, cwd, named, top):
    """Run the call as a dry run. False when it fails, as it then would for real. named: it has a --project. top: the
    folder nsit would start from, which its paths are read from."""
    args.dry_run = True
    if getattr(args, "json", None):
        if args.json == "-":
            raise OSError("what it reads isn't known yet")
        args.json = os.path.join(cwd, args.json)
    sink = io.StringIO()
    try:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            cli._merge_json(args)
            if not named:
                args.project = None
                cli._paths_from_here(args, top, cwd)
                cli._to_its_repo(args, top)
                ctx.home = getattr(args, "home", None) or ctx.root
            args.func(ctx, args)
    except (cli.Fail, R.IndexError_, ValueError):
        return False
    return True


def _only_text(command, tool, parts):
    """True when nsit is only named in single quotes, for programs that take them as text:
    sed 's/x/`nsit retire r1`/'. Anything less sure counts as a call."""
    if own.NOT_QUOTES.search(own.unquoted(command, tool)):  # a quote in a comment or a heredoc opens nothing
        return False
    rest = own.QUOTED[tool].sub(lambda m: "x" if m.group(0)[0] in "$'" else m.group(0), own._as_read(command, tool))
    programs = shell.commands_of(rest, tool)
    takes = TAKES_TEXT + (() if any(p.startswith("git ") and "nsit" in p.lower() for p in parts) else ("git",))
    return bool(programs) and "nsit" not in rest.lower() and all(p.split(" ", 1)[0] in takes for p in programs) \
        and not any(p.startswith("sed ") and SED_RUNS.search(re.sub(r"\s-\w*e(?=\s)", " ", p)) for p in parts)


def _other_form(command, tool):
    """True when a command that is not one plain `nsit` call runs one that may weaken a rule."""
    parts = shell.commands_of(command, tool)
    if parts is None:  # it can't be read
        return own.runs_nsit(command, tool) and re.search(r"\bnsit\b.*\b(?:%s)\b" % "|".join(VERBS), command, re.S) is not None
    if _only_text(command, tool, parts):
        for one in [h for part in parts for h in shell.handed_on([part])]:
            for said in shell.commands_of(one, tool) or []:
                if said in parts:
                    parts.remove(said)
    for part in parts:
        m = OTHER_FORM.match(part)
        said = OPTIONS.sub("", m.group("args"), count=1).split(None, 1) if m else []
        if said and said[0] in VERBS and (said[0] != "break" or re.search(r"\s--(?:p|con|j)", " " + " ".join(said[1:]))):
            return True
    return False


def _blocks(root):
    """Every rule that blocks now: {id: (its text, its block)}."""
    try:
        index = R.Index(root, P.Files(root))
    except R.IndexError_:
        return {}  # nsit stops at that record too, and names the file to put right
    out = {}
    for rec in index.active():
        try:
            b = block(rec, root)
        except (AttributeError, KeyError, TypeError):  # an odd record blocks nothing, and must not hide the others
            continue
        if b:
            out[rec["id"]] = (str(rec.get("text")), b)
    return out


def ask(command, root, tool="Bash", cwd=None):
    """Why the person should be asked about this command first, or None when it weakens no block."""
    words = own._words(command, tool)
    if words is None:
        if not _other_form(command, tool):
            return None
        tops = [root, nsit_root(root, cwd)] + nested.inside(root) + list(nested.touched(root, tool, {"command": command}, cwd, whole=True))
        return _reason(root, [MAYBE]) if any(_blocks(top) for top in tops) else None
    args = _parsed(words[1:])
    if args is None or args.dry_run or args.command not in VERBS + KEEP:
        return None
    top = root = nsit_root(root, cwd)  # where nsit will work, which may be another repository than the session's
    cwd, named = cwd or root, bool(args.project)
    root = project_root(os.path.join(cwd, args.project)) if named else _where(args, top, cwd)
    before = copy.deepcopy(_blocks(root))
    if not before:
        return None
    args.project = root
    ctx = cli.Ctx(args)
    try:
        followed = _followed(ctx, args)
        if not _after(ctx, args, cwd, named, top):
            return None
    except Exception:  # what it would do can't be told, so it is not let through unseen
        return _reason(root, [MAYBE]) if args.command in VERBS else None
    saved = ctx.index.as_saved()
    said = []
    for rid, (text, was) in before.items():
        how = _weaker(was, _now(saved, rid), root, followed)
        if how:
            said.append('Rule %s: "%s" %s' % (rid, one_line(text)[:200], how))
    return _reason(root, said) if said else None


def _reason(root, said):
    return Redactor(root).text("never-say-it-twice asks first, because this call weakens a rule that blocks. %s "
                               "Say yes only if you want that. %s" % (" ".join(said), NO_ANSWER))
