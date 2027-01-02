"""The "ask before keeping" setting: whether the person is asked before new words become a rule.

By default `nsit` keeps a rule at once, because an unattended run has nobody to answer. Someone who works along can be
asked for words they didn't type, or each time. The value comes from Claude Code's own plugin settings, which a project
can't set (only the person's or their organization's settings count).

As in weaker.py, the call runs here as a dry run first. The words it would put into a rule are what the question is
about, whichever command or flag brings them. A call that fails, or that stops at a related rule, adds none and runs.
"""

import os
import re

from . import cli, own, state, weaker
from . import places as P
from . import rules as R
from .capture import typed
from .redact import Redactor
from .similar import STOP, _stem
from .util import _repo_top, one_line, project_root

AT_ONCE, UNTYPED, ALWAYS = "at once", "ask for text I did not type", "always ask"  # as plugin.json lists them
OPTION = "CLAUDE_PLUGIN_OPTION_ASK_BEFORE_KEEPING"

VERBS = ("add", "keep", "replace", "restore", "why", "update")
WITH_WORDS = ("break", "enforce", "move")  # these add words only with one of:
WORDS = re.compile(r"\s--(?:w(?:h(?:y)?)?(?![a-z])|l|j)")  # --why, --leave and --json, or the start of one
MOST_SHOWN, MOST_NAMED = 1000, 12

NO_ANSWER = ("If nobody is there to answer, or the answer is no, nothing is kept: don't look for another way, drop the "
             "draft if there is one, and tell the person what was not kept.")


def setting():
    value = one_line(os.environ.get(OPTION)).lower()
    if value in ("", AT_ONCE):
        return AT_ONCE
    return UNTYPED if value == UNTYPED.lower() else ALWAYS  # a value nobody knows asks


def _words_in(rec):
    """The words of a rule that later sessions read, apart from where it applies."""
    until = rec.get("until") or {}
    end = until.get("text")
    if until.get("kind") in R.UNTIL_KINDS and end == "until " + R.UNTIL_KINDS[until["kind"]].format(until.get("value")):
        end = None  # the plugin's own words for an end it can check
    return [one_line(w) for w in (rec.get("text"), rec.get("why"), R.asked_by(rec), end, rec.get("left")) if w]


def _same(text):
    """A text to compare by: nsit ends a rule with a full stop, which is no new word."""
    return one_line(text).rstrip(".").lower()


def _hidden(text):
    """The lines that hold an HTML comment, or a part of one: Claude Code takes it out before Claude reads the file."""
    out = set()
    for m in re.finditer(r"<!--.*?(?:-->|\Z)", text, re.S):
        out.update(range(text.count("\n", 0, m.start()), text.count("\n", 0, m.end()) + 1))
    return out


def _here(ctx, ref):
    """What the rules and the lines a person wrote say now, and each part of a line: the rule and its reason. Only what
    Claude reads counts: a line of any other file, or in a comment, would be new to it."""
    out = set()
    for rec in ctx.index.active():
        out.update(_same(w) for w in _words_in(rec))
    hidden = {f: _hidden(ctx.files.read(f)) for f in P.instruction_files(ctx.root)}
    lines = [(text, f, int(at.rpartition(":")[2]) - 1) for at, text, f in P.whole_lines(ctx.root, ctx.files)]
    m = cli.REF_LINE.match((ref or "").strip())
    if m:  # the line the call names, which may be too short to be among them
        f, n = ctx.in_project(m.group(1)), int(m.group(2)) - 1
        lines += [(P.strip_mark(line), f, n) for line in ctx.files.read(f).split("\n")[n:n + 1]]
    for text, f, n in lines:
        if f in hidden and n not in hidden[f] and "<!--" not in text:
            out.update([_same(text)] + [_same(part) for part in text.partition(" Why: ")])
    return out


# What Claude Code puts around text that reaches a prompt without being typed: <task-notification>,
# <cross-session-message from="...">, <ide_selection>. It ends at the last such closing tag, or never, so that the
# text inside can't end it early.
WRAPPED = re.compile(r"<([a-z]+(?:[-_][a-z]+)+)\b[^>]*>(?:.*</\1\b[^>]*>|.*)", re.S)
CLOSED = re.compile(r"^.*</[a-z]+(?:[-_][a-z]+)+\b[^>]*>", re.S)  # its start was cut from a long prompt


def _typed(root, sid):
    """What the person typed in this session's last prompt."""
    last = state.last_prompt(root, sid)
    return CLOSED.sub(" ", WRAPPED.sub(" ", typed(last)))


NOT = re.compile(r"\b(?:\w+n['’]t|dont|cannot|never|no|without|avoid|stop|instead)\b")
COUNTS = {"not", "never", "no", "before", "after", "until", "unless", "only", "instead"}  # a rule turns on these
FILLER = STOP - COUNTS


def _tokens(text):
    """Each word once, by its stem: {stem: the word}. Every way to say no is one word."""
    words = re.findall(r"[^\W_]+", NOT.sub("not", (text or "").lower()))
    return {_stem(w): w for w in words if w not in FILLER}


def _new_words(ctx, args, cwd, named):
    """The words the call would put into the rules, as [text]; [] when it adds none."""
    try:
        before = _here(ctx, getattr(args, "ref", None))
    except cli.Fail:
        return []  # a file outside the project: nsit refuses it too
    if not weaker._after(ctx, args, cwd, named):
        return []
    if args.command == "update":  # one reference swapped for another, in a rule or in a person's line
        return [ctx.redactor.text(one_line(t)) for t in (args.from_text, args.to_text)]
    out = []
    for rec in ctx.index.as_saved().values():
        if rec.get("status") == "active":
            out += [w for w in _words_in(rec) if _same(w) not in before and w not in out]
    return out


def _cut(text):
    """What the person is asked about, and how much of it isn't shown."""
    left = len(text) - MOST_SHOWN
    return '"%s"' % text if left <= 0 else '"%s" (and %d more characters, not shown here)' % (text[:MOST_SHOWN], left)


def _adds(said):
    return said[0] in VERBS or said[0] in WITH_WORDS and WORDS.search(" " + " ".join(said[1:])) is not None


def ask(command, root, sid, tool="Bash", cwd=None):
    """Why the person should be asked before this command keeps something, or None."""
    mode = setting()
    if mode == AT_ONCE:
        return None
    words = own._words(command, tool)
    if words is None:
        return _reason(root, mode, "This form of the call can't be checked first.") \
            if weaker._other_form(command, tool, _adds, VERBS + WITH_WORDS) else None
    args = weaker._parsed(words[1:])
    if args is None or args.dry_run or args.command not in VERBS + WITH_WORDS:
        return None
    cwd, named = cwd or root, bool(args.project)
    # without --project, nsit works on the repository it runs in, which may be another one than the session's
    args.project = project_root(os.path.join(cwd, args.project)) if named else _repo_top(os.path.abspath(cwd))
    try:
        new = _new_words(cli.Ctx(args), args, cwd, named)
    except Exception:  # what it would keep can't be told, so it is not let through unseen
        return _reason(root, mode, "What it would keep can't be told first.")
    if not new:
        return None
    what = "It would keep: %s." % "; ".join(_cut(w) for w in new)
    if mode == UNTYPED:
        said = _tokens(_typed(root, sid))
        missing = [word for stem, word in _tokens(" ".join(new)).items() if stem not in said]
        if not missing:
            return None
        more = " and %d more" % (len(missing) - MOST_NAMED) if len(missing) > MOST_NAMED else ""
        what += " Not in your last prompt: %s%s." % (", ".join(missing[:MOST_NAMED]), more)
    return _reason(args.project, mode, what)


def _reason(root, mode, what):
    why = "this rule has words you didn't type" if mode == UNTYPED else "a rule is about to be kept"
    return Redactor(root).text("never-say-it-twice asks first, as its \"ask before keeping\" setting says, because %s. %s %s"
                               % (why, what, NO_ANSWER))
