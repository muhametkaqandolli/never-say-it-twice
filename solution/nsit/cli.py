"""nsit: the command Claude uses to keep project rules.

  add       keep a new rule (lists similar rules first, so an old one is replaced instead)
  replace   put a new rule in place of an old one: a rule id (use-pnpm-k4f) or a line a person wrote (CLAUDE.md:12)
  retire    end a rule; it moves to the archive with the date and reason
  restore   bring a retired rule back as it was, unless its end is still met
  similar   list rules that say the same thing or speak about the same subject
  break     count a break of a rule (an action against it, or a correction from the person)
  enforce   give a rule a pattern the hooks can check, so breaking it is caught
  guard     write the commit check built from the rules' patterns; --install runs it before each commit
  adopt     give a line a person wrote an id and bookkeeping
  list      list rules; show prints one rule in full
  report    the rules as one markdown page (why, who, when, where, came up, breaks); --out writes it to a .md file
  failures  list failed commands the hooks saved, to keep a lesson from one with add --failure fN
  update    swap a reference that moved (a path, a script) in one line or rule, keeping the rest
  check     retire rules whose end came; list ends to judge, stale instructions and what to tidy
  move      give a rule a narrower place, such as a CLAUDE.md line for one folder into a paths: rule
  keep      make a draft the hook saved from the person's words a rule (takes add's flags)
  drop      drop a draft that was about one turn only
  drafts    list the drafts nobody has kept or dropped yet

Text can come as flags or as JSON on stdin (--json -), which avoids shell quoting.
Every write passes the secret filter first. Exit codes: 0 done, 2 bad input, 3 similar rules found, 4 not found.
"""

import argparse
import json
import os
import posixpath
import re
import sys

from . import draft as D
from . import ending as E
from . import enforce as EN
from . import frozen as FZ
from . import failures as F
from . import guard as G
from . import places as P
from . import stale as ST
from . import tidy as T
from . import rules as R
from . import similar as S
from .redact import Redactor
from .util import (RULES_DIR, STATE_DIR, below, clean_text, expand_braces, locked, git, now_iso, one_line, one_walk, shown, person,
                   project_root, real_rel, split_commas)

EXIT_OK, EXIT_USAGE, EXIT_SIMILAR, EXIT_NOT_FOUND = 0, 2, 3, 4

REF_LINE = re.compile(r"^(.+):(\d+)$")


class Fail(Exception):
    def __init__(self, message, code=EXIT_USAGE):
        Exception.__init__(self, message)
        self.code = code


# ---------- input ----------

def _merge_json(args):
    """Fill unset flags from a JSON object read from stdin or a file (--json - | --json FILE)."""
    if not getattr(args, "json", None):
        return
    raw = sys.stdin.read() if args.json == "-" else open(args.json, encoding="utf-8").read()
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise Fail("--json: not valid JSON (%s)" % e)
    if not isinstance(data, dict):
        raise Fail("--json: expected an object")
    aliases = {"rule": "rule", "text": "rule", "why": "why", "who": "who", "source": "source",
               "source_kind": "source_kind", "paths": "paths", "words": "words", "on": "on",
               "until": "until", "until_text": "until_text", "anchors": "anchors", "anchor": "anchors",
               "reason": "reason", "what": "what", "tool": "tool", "pattern": "pattern", "content": "content",
               "block_first": "block_first", "force": "force", "correction": "correction", "failure": "failure",
               "private": "private"}
    for key, value in data.items():
        dest = aliases.get(key)
        if not dest or not hasattr(args, dest):
            continue
        current = getattr(args, dest)
        if current in (None, [], False):
            if dest == "on" and isinstance(value, list):
                value = ["%s:%s" % (v["tool"], v["pattern"]) if isinstance(v, dict) else v for v in value]
            if dest in ("paths", "words", "on", "anchors") and isinstance(value, str):
                value = [value]
            setattr(args, dest, value)


def _list_arg(values):
    out = []
    for v in values or []:
        for part in split_commas(str(v)):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def _paths_from_here(args, root=None, cwd=None):
    """--paths typed in a subfolder (`legacy/**` in packages/api) mean the files there: make them project paths.
    A hook that looks at a call before it runs gives the project and the folder it will run in."""
    if root is None:
        if args.project:
            return
        root = project_root()
    here = below(root, cwd or os.getcwd())
    if here and args.func is cmd_add and args.rule and not (args.paths or args.words or args.on or args.project_wide):
        # "Don't touch `legacy/`" with no --paths blocks the folder its words name: here too, when that is the one.
        named = _named_from_here(root, here, args.rule)
        if named and args.file:
            raise Fail("--file is for a rule on the whole project, and this one is for %s. Leave --file out, or name the "
                       "files from the project folder in --rule" % ", ".join(named))
        args.paths = named or args.paths
        return
    if here and getattr(args, "paths", None):
        out = []
        for path in _list_arg(args.paths):
            each = expand_braces(path)
            found = [_path_from(root, here, p) for p in each]
            out += [path] if found == each else found
        args.paths = [",".join(out)]


def _named_from_here(root, here, rule):
    """The files a rule that leaves files alone names, as project paths, or [] when none of them is meant from here:
    the block then reads the rule's words itself. All of them, because it reads only these paths once there are any."""
    out, mine = [], False
    for word in (FZ.leaves_alone(rule) or [[]])[0]:
        word = word.replace("\\", "/")
        if not FZ.pathlike(word):
            continue
        if word.startswith("./"):
            first = re.split(r"[/*]", word[2:])[0]
            if os.path.exists(os.path.join(root, first)) and not os.path.exists(os.path.join(root, here, first)):
                word = word[2:]  # only the project folder has it
        path = _path_from(root, here, word, "in --rule,") if "/" in word else "**/" + word  # a bare file name is that file anywhere
        if "/" in word and path != word:
            mine = True
        elif "/" in word and not os.path.exists(os.path.join(root, path.split("*")[0])):
            continue
        out.append(path)
    return out if mine else []


def _path_from(root, here, path, flag="--paths"):
    """A path typed in the subfolder here, as a project path. One that only the project folder has, or neither, stays
    as it is: the plugin's own commands name project paths, and `**/*.ts` is for the whole project."""
    path = path.replace("\\", "/")
    if os.path.isabs(path) or path.startswith(("/", "~")):
        return path
    there = posixpath.normpath(posixpath.join(here, path)) + ("/" if path.endswith("/") else "")
    if re.match(r"\.\.?(?:/|$)", path):
        return path if there.startswith("../") else there
    plain = re.split(r"[*?\[]", path)[0]  # the part before a wildcard, whole folders only
    plain = plain if plain == path else plain.rpartition("/")[0]
    if not plain:
        return path
    for name in (plain, plain.split("/")[0]):  # a file that is not there yet goes by its first folder
        mine, top = (os.path.exists(os.path.join(root, d, name)) for d in (here, ""))
        if mine and top:
            up = "../" * (here.count("/") + 1)
            raise Fail("%s is in this folder and in the project folder. Say which one: %s './%s' for %s, or '%s%s' for %s"
                       % (name, flag, path, there, up, path, path))
        if mine or top:
            return there if mine else path
    return path


def _tool_triggers(values):
    out = []
    for v in values or []:
        tool, sep, pattern = str(v).partition(":")
        tool, pattern = tool.strip(), pattern.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_*][\w*]*", tool) or not pattern:
            raise Fail("--on takes Tool:pattern, for example 'Bash:git push' or 'Edit:migrations/'")
        _check_regex(pattern, "--on")
        out.append({"tool": tool, "pattern": pattern})
    return out


def _check_regex(pattern, flag):
    try:
        re.compile(pattern)
    except re.error as e:
        raise Fail("%s: %r is not a valid regular expression (%s)" % (flag, pattern, e))


def _from_failure(args):
    return bool(getattr(args, "failure", None)) or (getattr(args, "source_kind", None) or "").strip().lower() == "failure"


def _who(args, root):
    me = person(root)
    given = clean_text(getattr(args, "who", None))
    if not given and _from_failure(args):
        return "learned from a failed command" + ("" if me == "the user" else " in %s's session" % me)
    if not given and (getattr(args, "source_kind", None) or "").strip().lower() == "command":
        return "the plugin" + ("" if me == "the user" else ", in %s's session" % me)  # the source says what it saw
    if not given or given == me:
        return me
    return given + R.RELAYED_BY + me


def _source(args, root):
    kind = (getattr(args, "source_kind", None) or "").strip().lower() or None
    text = clean_text(getattr(args, "source", None))
    if kind and kind not in R.SOURCE_KINDS:
        raise Fail("--source-kind is one of %s" % ", ".join(R.SOURCE_KINDS))
    if getattr(args, "correction", False):
        kind = "correction"
    fid = clean_text(getattr(args, "failure", None))
    if fid or (kind == "failure" and not text):
        item = F.get(root, fid) if fid else F.latest(root)
        if item is None:
            raise Fail("no saved failure %s; `nsit failures` lists them" % (fid or "yet"), EXIT_NOT_FOUND)
        return F.source_of(item)
    if not text:
        last = R.load_last_prompt(root)
        if last:
            return {"kind": kind or "prompt", "text": clean_text(last)}
        return {"kind": "conversation", "text": "said in the session; no quote was given"}
    if kind == "commit":
        text = re.sub(r"\b([0-9a-f]{12})[0-9a-f]{28}\b", r"\1", text)  # a short hash is enough
    if kind in (None, "prompt", "correction"):
        last = R.load_last_prompt(root)
        rule = clean_text(getattr(args, "rule", None)) or ""
        if last and _DESCRIBES.search(text) and not _quoted_from(text, last) and _shares_words(rule, last):
            # "the user's instruction (secret omitted)" describes the prompt instead of quoting it. The person's
            # own words are the source; the secret filter takes the secret out, as it does for every source.
            return {"kind": kind or "prompt", "text": clean_text(last)}
    return {"kind": kind or "prompt", "text": text}


_WORD = re.compile(r"[a-z][a-z0-9_.-]{2,}")
_COMMON = {"the", "and", "for", "with", "not", "never", "always", "use", "this", "that", "from", "into", "are",
           "any", "every", "before", "after", "our", "its", "you", "your", "all", "but", "only", "when", "here"}
_QUOTES = re.compile("[\"'`“”‘’]")
# Words that describe a prompt rather than quote it: "the user's instruction in this session (secret omitted)".
_DESCRIBES = re.compile(r"\b(?:user|person|instruction|omitted|redacted|removed|session|request|prompt|asked|said)\b",
                        re.I)


def _squash(text):
    return re.sub(r"\s+", " ", _QUOTES.sub("", text)).strip().lower()


def _quoted_from(text, prompt):
    """True when every piece of text between ellipses is the person's own words, give or take spacing and case."""
    whole = _squash(prompt)
    pieces = [p for p in (_squash(x) for x in re.split("\\.\\.\\.|…", text)) if len(p) >= 8]
    return bool(pieces) and all(p in whole for p in pieces)


def _shares_words(rule, prompt):
    """True when the rule plainly came from this prompt: at least half its words are in it."""
    words = {w for w in _WORD.findall(rule.lower()) if w not in _COMMON}
    if len(words) < 3:
        return False
    said = set(_WORD.findall(prompt.lower()))
    return len(words & said) * 2 >= len(words)


def _anchors(root, text, given):
    """Paths and commands the rule depends on: the ones given, plus backticked text and existing paths."""
    import os
    found = list(given or [])
    for tick in re.findall(r"`([^`\n]{2,80})`", text):
        tick = tick.strip()
        if tick and tick not in found:
            found.append(tick)
    for word in re.findall(r"[\w.\-]+(?:/[\w.\-*]+)+/?|[\w\-]+\.[a-z]{1,5}\b", text):
        w = word.rstrip("/.")
        if w and w not in found and os.path.exists(os.path.join(root, w)):
            found.append(w)
    return found[:8]


def _enforce_from(args):
    pattern, content = getattr(args, "pattern", None), getattr(args, "content", None)
    if not (pattern or content):
        if getattr(args, "block_first", False):
            raise Fail("--block-first needs --pattern or --content (and --tool) to know what to block")
        return None
    for value, flag in ((pattern, "--pattern"), (content, "--content")):
        if value:
            _check_regex(value, flag)
    tool = (getattr(args, "tool", None) or ("Edit" if content else "Bash")).strip()
    if content and tool not in EN.EDIT_TOOLS:
        raise Fail("--content catches a line an edit adds, so it goes with --tool Edit (or Write), not %s" % tool)
    rec = {"tool": tool, "pattern": pattern or "", "block_first": bool(getattr(args, "block_first", False)),
           "since": now_iso() if getattr(args, "block_first", False) else None}
    if content:
        rec["content"] = content
    return rec


# ---------- context ----------

class Ctx:
    def __init__(self, args):
        self.args = args
        self.root = project_root(getattr(args, "project", None))
        self.files = P.Files(self.root)
        self.redactor = Redactor(self.root)
        self.index = R.Index(self.root, self.files)
        self.changes = []
        self.notes = []

    def save(self):
        self.index.save(self.redactor)
        # Safety net: every file the plugin owns passes the filter as a whole before it is written.
        # (Lines it adds to a person's CLAUDE.md come from records that were filtered already.)
        for path, text in list(self.files.pending.items()):
            if text and path.startswith((STATE_DIR, RULES_DIR)) and not path.endswith((".json", ".py")):
                self.files.pending[path] = self.redactor.text(text)
        for rec in self.index.active():  # in UTF-16 a rule's line isn't found, so no write to it is pending
            if rec.get("place") == "inline" and rec.get("file") and R.path_of(rec) in self.files.pending:
                self.files.require(rec["file"])
        if self.args.dry_run:
            self.files.check()
        else:
            self.files.commit()

    def candidates(self, private=False):
        """Kept rules and lines a person wrote: (ref, text, where). Only those a new rule may replace: a private one
        takes the place of private ones, a shared one of shared ones."""
        out = [(rec["id"], rec["text"], rec.get("file") or "") for rec in self.index.active()
               if bool(rec.get("private")) == private]
        return out + [(ref, text, f) for ref, text, f in P.whole_lines(self.root, self.files)
                      if P.is_private(self.root, f) == private]

    def private(self, args):
        """True when the rule is for this person only: --private, or --file CLAUDE.local.md."""
        own = bool(args.file) and P.is_private(self.root, self.in_project(args.file))
        if args.private and args.file and not own:
            raise Fail("%s is shared with everyone on the project, so a private rule can't go there. Leave --file out, or "
                       "give CLAUDE.local.md" % args.file)
        return args.private or own

    def clean_record(self, rec):
        """Run a record through the secret filter before it is written anywhere."""
        cleaned = self.redactor.obj(rec)
        rec.clear()
        rec.update(cleaned)
        return rec

    def in_project(self, path):
        """A file someone named, as a path from the project. Refused when it is really outside, after links."""
        path = path.replace("\\", "/")
        rel = real_rel(self.root, path)
        if rel is None:
            raise Fail("%s is outside this project; give a file inside it, like CLAUDE.md" % path)
        if path.startswith("/") or re.match(r"^[A-Za-z]:", path):  # grep printed the whole path
            return rel
        return path[2:] if path.startswith("./") else path

    def resolve(self, ref, allow_line=True):
        """A rule id, or FILE:LINE. Returns (record or None, (path, first line, last line) or None): any line of a
        wrapped item stands for the whole item."""
        ref = (ref or "").strip()
        if R.ID_RE.fullmatch(ref):
            rec = self.index.get(ref)
            same = [] if rec else self.index.with_short(ref)
            if len(same) > 1:
                raise Fail("%s is the end of more than one id: %s. Give the whole id" % (
                    ref, ", ".join(r["id"] for r in same)), EXIT_NOT_FOUND)
            rec = rec or (same[0] if same else None)
            if not rec:
                raise Fail("no rule %s; `list --all` shows them" % ref, EXIT_NOT_FOUND)
            return rec, None
        m = REF_LINE.match(ref)
        if not (allow_line and m):
            raise Fail("expected a rule id like no-db-reset-k4f (from `nsit list`) or FILE:LINE like CLAUDE.md:12, "
                       "got %r" % ref)
        path, lineno = self.in_project(m.group(1)), int(m.group(2))
        lines = self.files.read(path).splitlines()
        if not self.files.exists(path) or not 1 <= lineno <= len(lines):
            raise Fail("%s has no line %d" % (path, lineno), EXIT_NOT_FOUND)
        i = lineno - 1
        if P.COMMENT_RE.match(lines[i]):
            rec = self.index.of_comment(lines[i])
            return (rec, None) if rec else self.resolve(P.COMMENT_RE.match(lines[i]).group(1))
        rec = self.index.of_comment(lines[i + 1]) if i + 1 < len(lines) else None
        if rec:
            return rec, None
        if not lines[i].strip():
            raise Fail("%s:%d is blank" % (path, lineno))
        what = P.not_a_rule(lines, i)
        if what:
            raise Fail("%s:%d is %s, not a rule: `%s`. Find the rule's own line with `grep -n '<a few of its words>' %s`, "
                       "or use its id from `nsit list`" % (path, lineno, what, one_line(lines[i])[:60], path))
        first, last = P.item_at(lines, i)
        if last > first:
            where = "%s:%d is part of a text wrapped over lines %d-%d" % (path, lineno, first + 1, last + 1)
            if P.comment_below(lines, last):  # cut in half by a version that took one line at a time
                raise Fail("%s, and its last line is already kept as %s. Join them on one line above the comment with a "
                           "normal edit first" % (where, P.comment_below(lines, last)))
            if not P.is_item(lines[first]):
                raise Fail("%s with no list mark, so nsit can't tell where the rule begins and ends. Put the rule on one "
                           "line that starts with `- ` with a normal edit first" % where)
        return None, (path, first, last)


# ---------- output ----------

def _print_changes(ctx, head, rule=None):
    print(head + (" (dry run: nothing written)" if ctx.args.dry_run else ""))
    records = (R.RECORDS + "/", R.PRIVATE_RECORDS + "/")
    if not ctx.args.dry_run and any(not ch.path.startswith(records) for ch in ctx.changes):
        from . import state
        said = head + (': "%s"' % one_line(rule["text"]) if rule else "")
        state.announce(ctx.root, ctx.redactor.text(said), ctx.redactor)  # the hook shows it to the person
    for ch in ctx.changes:
        if ch.path.startswith(records):
            continue
        print("  %s %s" % (ch.action, ch.path))
        for line in ch.before:
            print("    - " + line)
        for line in ch.after:
            print("    + " + line)
    if ctx.redactor.hits:
        print("Secret filter: removed %d secret-like value(s) before writing." % ctx.redactor.hits)
    for note in ctx.notes:
        print(note)


def _similar_candidates(ctx, exclude=()):
    for rec in ctx.index.active():
        if rec["id"] not in exclude:
            yield rec["id"], rec["text"], rec.get("file") or ""
    for ref, text, f in P.whole_lines(ctx.root, ctx.files):
        if ref not in exclude:
            yield ref, text, f


def _other_generated(ctx, args):
    """The rules about other files a script generates: nearly the same words as this one's, but not the same rule."""
    made = _list_arg(args.paths)[:1]
    if args.source_kind != "command" or not made:
        return ()
    return [rec["id"] for rec in ctx.index.active() if R.made_file(rec) not in (None, made[0])]


def _print_similar(ctx, hits):
    for ref, text, where, score, reason in hits:
        print("  %-22s %s  [%s]%s" % (ref, shown(text), reason, " (private)" if P.is_private(ctx.root, where) else ""))


def _are(refs):
    return "%s %s" % (", ".join(refs), "is" if len(refs) == 1 else "are")


def _say_private(ctx, rec):
    """The rule is for this person only: say so, and when git would take it into a commit all the same."""
    if not rec.get("private"):
        return
    ctx.notes.append("Private: this rule is kept only on this machine, for this person.")
    path = rec["file"]
    if (os.path.basename(path) == "CLAUDE.local.md" and git(["rev-parse", "--git-dir"], ctx.root) is not None
            and git(["check-ignore", "-q", path], ctx.root) is None):
        ctx.notes.append("Note: git doesn't ignore %s here, so a commit can take the rule in. Add it to .gitignore, or to "
                         ".git/info/exclude to keep that to this machine." % path)


# ---------- commands ----------

def _keeps_origin(ctx, args, base):
    """A kept rule replaced while the person asks for something else (a tidy-up, a merge of two copies) keeps
    its who, when and source: the tidy-up request is not where the rule came from. A replace the person asked
    for in a rule-like prompt ("from now on...") or with a source given takes the new source as usual."""
    if not (base and base.get("source") and base.get("who") and base.get("when")):
        return False  # a line a person wrote, with no record yet
    given = (getattr(args, "source", None) or getattr(args, "source_kind", None) or getattr(args, "failure", None)
             or getattr(args, "correction", False) or getattr(args, "who", None))
    if given:
        return False
    from . import capture
    last = R.load_last_prompt(ctx.root) or ""
    return not capture.classify(last)["strength"]


def _same_rule(rule, base):
    """A replace that keeps the rule's words changes how it is kept (a reason, a scope, a pattern), not the rule."""
    if not (base and base.get("text") and base.get("source")):
        return False
    norm = lambda t: one_line(str(t).replace("`", "")).rstrip(".").lower()  # backticks are formatting, not words
    return norm(rule) == norm(base["text"])


def _new_from_args(ctx, args, rid=None, base=None):
    """Build a record from flags, inheriting what was not given from base (for replace)."""
    rule = clean_text(args.rule) or (base.get("text") if base else "")  # replace r3 --why ... keeps the words
    if not rule:
        raise Fail("the rule text is required (--rule or \"rule\" in --json)")
    same = _same_rule(rule, base)
    paths = _list_arg(args.paths)
    words = [w.lower() for w in _list_arg(args.words)]
    tools = _tool_triggers(args.on)
    if base is not None and not (paths or words or tools or args.project_wide):
        paths, words, tools = list(base["scope"]["paths"]), list(base["scope"]["words"]), list(base["scope"]["tools"])
    until = R.parse_until(args.until, args.until_text) if (args.until or args.until_text) else None
    if until is not None:
        until = E.start(ctx.root, until)  # remembers where the code was; refuses an end that already came
    if until is None and base is not None:
        until = base.get("until")
    why = args.why if args.why else (base.get("why") if base else "")
    if same or _keeps_origin(ctx, args, base):  # the same rule, or reworded while tidying: from the same place
        who, when, source = base["who"], base["when"], dict(base["source"])
        if args.who and R.asked_by(base):  # who asked, put right
            who = _who(args, ctx.root)
    else:
        who, when, source = _who(args, ctx.root), getattr(args, "when", None) or now_iso(), _source(args, ctx.root)
    rec = R.new_record(
        rid or ctx.index.new_id(rule), rule, why, who, when, source,
        paths=paths, words=words, tools=tools, until=until,
        anchors=_anchors(ctx.root, rule + " " + (why or ""), _list_arg(args.anchors)),
        enforce=_enforce_from(args),
    )
    if base is not None and rec["enforce"] is None and FZ.given(base):
        rec["enforce"] = dict(FZ.given(base))
        rec["breaks"] = list(base.get("breaks") or [])
    if same:  # its breaks still count, a block stays a block, and a person's line stays theirs
        rec["origin"] = base.get("origin") or rec["origin"]
        rec["breaks"] = list(base.get("breaks") or [])
        since = (base.get("enforce") or {}).get("since")
        if rec["enforce"] and since and not rec["enforce"].get("since"):
            rec["enforce"]["since"] = since
    FZ.apply(rec, ctx.root)  # "leave src/billing alone" blocks every change there, with or without a pattern
    if not rec["why"]:
        ctx.notes.append("Note: no reason given. A rule with its why is followed better; add one with replace %s --why ..." % rec["id"])
    return rec


def _quoted(value, fallback):
    return "'%s'" % value if value and "'" not in value else fallback


def _keep_once_steps(args, ref):
    """What to run on a rule that already says it, instead of adding a second one: the add's own flags show what
    the model wanted (a break counted, a pattern, a reason), so the command comes ready to run."""
    check = ""
    if args.pattern or args.content:
        check = " --tool %s" % (args.tool or ("Edit" if args.content else "Bash"))
        check += " --pattern %s" % _quoted(args.pattern, "'<regex>'") if args.pattern else ""
        check += " --content %s" % _quoted(args.content, "'<regex>'") if args.content else ""
        check += " --block-first" if args.block_first else ""
    steps = []
    if args.correction or args.source_kind == "correction":
        steps.append("The person corrected a break of it: `nsit break %s --correction --what '<what was done>'%s`"
                     % (ref, check or " --tool Bash --pattern '<regex for the command>'"))
    if check:
        steps.append("The hooks should catch it: `nsit enforce %s%s`" % (ref, check))
    steps.append("It lacks a reason or a scope: `nsit replace %s --why '...'` (or --paths, --words); it keeps its "
                 "words and who wrote it" % ref)
    return steps


def _old_line_first(ctx, args, rule, private):
    """True, with what to run printed, when the rule comes from a sentence that changes how something is done and an
    older line is about the same thing: kept beside it, the old line would live on and contradict it."""
    if args.source_kind == "command":  # a rule the hooks offered, not something the person changed
        return False
    said = clean_text(args.source) or R.load_last_prompt(ctx.root) or ""
    about = D.closest([rule], [(s, s, "") for s in D.changes(said)])  # only a change this rule is about
    near = D.closest([rule] + [s for s, _, _ in about], ctx.candidates(private)) if about else []
    if not near:
        return False
    did = getattr(args, "ref", None)
    print("Not added yet: the person changed how something is done, and an older line may be what it replaces:")
    for ref, text, where in near:
        print("  %-22s %s" % (ref, shown(text)))
    print("If it replaces one, run `%s`." % D.replace_command(near[0][0], did))
    print("If you can't tell which one, ask the person. If it replaces none, run the same command again with --force.")
    return True


def cmd_add(ctx, args):
    rule = clean_text(args.rule)
    if not rule:
        raise Fail("the rule text is required (--rule or \"rule\" in --json)")
    private = ctx.private(args)
    if not args.force:
        hits = S.find(ctx.redactor.text(rule), _similar_candidates(ctx, exclude=_other_generated(ctx, args)))
        if hits:
            print("Not added yet: these rules look related to the new one.")
            _print_similar(ctx, hits)
            # The other side is left alone. A rule's record says which side it is on, a line's file does.
            same = [hit[0] for hit in hits if private == (bool(ctx.index.get(hit[0]).get("private")) if ctx.index.get(hit[0])
                                                          else P.is_private(ctx.root, hit[2]))]
            if len(same) < len(hits) and private:
                print("%s the project's, shared with everyone: leave it as it is, whatever the private rule says. If it "
                      "already says the same, add nothing; else run the same add again with --force, and both are kept."
                      % _are([hit[0] for hit in hits if hit[0] not in same]))
            elif len(same) < len(hits):
                print("%s private, for this person only, so the project doesn't have it: leave it as it is, and run the "
                      "same add again with --force." % _are([hit[0] for hit in hits if hit[0] not in same]))
            if not same:
                return EXIT_SIMILAR
            print("If %s already says this and still holds, add nothing: the rule is kept once. Use its id "
                  "or FILE:LINE as it is:" % ("one of them" if len(same) == len(hits) else " or ".join(same)))
            for line in _keep_once_steps(args, same[0]):
                print("  " + line)
            print("If one of them says something else that is now wrong, run `replace <id or FILE:LINE>` with the new rule."
                  if len(same) == len(hits) else
                  "If it says something else that is now wrong, run `replace %s` with the new rule." % same[0])
            print("If the new rule is different from all of them, run the same add again with --force.")
            return EXIT_SIMILAR
        if _old_line_first(ctx, args, rule, private):
            return EXIT_SIMILAR
    rec = ctx.clean_record(_new_from_args(ctx, args))
    if private:
        rec["private"] = True
    ctx.changes += P.place(ctx.files, rec, target=ctx.in_project(args.file) if args.file else None)
    if rec["place"] == "inline":
        n = len(ctx.files.read(rec["file"]).splitlines())
        if n > T.LONG:
            ctx.notes.append("Note: %s has %d lines now; Claude Code's guidance is under %d. `nsit check` lists lines "
                             "to move into folder rules or retire." % (rec["file"], n, T.LONG))
    elif not private and not _scoped(rec) and git(["check-ignore", "-q", rec["file"]], ctx.root) is not None:
        ctx.notes.append("Note: git ignores %s, so this rule stays on this machine. To share it, retire it and add it "
                         "again with --file AGENTS.md." % rec["file"])
    _say_private(ctx, rec)
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, "Added %s (%s) to %s" % (rec["id"], R.scope_label(rec), rec["file"]), rule=rec)
    if (rec.get("source") or {}).get("kind") != "command":  # a rule the hooks offered settles none of the person's drafts
        _settle_draft(ctx, rec)
    _say_if_frozen(rec)
    _warn_if_missed(ctx, rec)
    _warn_if_out_of_scope(ctx, rec)
    return EXIT_OK


def _settle_draft(ctx, rec, source=None):
    """A rule kept, replaced or counted from the last prompt settles the draft the hook saved from it."""
    if ctx.args.dry_run:
        return
    text = source if source is not None else (rec.get("source") or {}).get("text") or ""
    d = D.settled_by(ctx.root, ctx.redactor.text(text), rec.get("text"))
    if d is not None:
        D.close(ctx.root, d["id"], ctx.redactor)
        print("This settles draft %s." % d["id"])


def _open_draft(ctx, did):
    d = D.get(ctx.root, (did or "").strip())
    if d is None:
        raise Fail("no open draft %s; `nsit drafts` lists them" % did, EXIT_NOT_FOUND)
    return d


def _fill_from_draft(ctx, args, d):
    """What a keep or a replace from a draft does not give comes from the draft and the person's words."""
    if not clean_text(args.rule) or clean_text(args.rule).startswith("<"):
        args.rule = d["words"]
    if not args.why and d.get("why"):
        args.why = d["why"]
    if not (args.paths or args.words or args.on):
        if d.get("paths"):
            args.paths = [",".join(d["paths"])]
        elif d.get("on"):
            args.on = [d["on"]]
    if not (args.until or args.until_text) and d.get("until"):
        args.until_text = d["until"]
    if not args.source:
        last = R.load_last_prompt(ctx.root)  # the whole prompt while its session lasts, else the draft's sentence
        args.source = last if last and D.prompt_key(last) == d.get("key") else d["words"]
        args.source_kind = args.source_kind or "prompt"
    if not args.who and d.get("who") and d["who"] != person(ctx.root):
        args.who = d["who"]
    args.when = d.get("when")


def cmd_keep(ctx, args):
    """A draft the hook saved becomes a rule."""
    d = _open_draft(ctx, args.ref)
    if not args.force:
        stale = D.outdated(d["words"], ctx.candidates(ctx.private(args)))
        if stale:
            for ref, text, where in stale:
                print('%s says "%s" (%s)' % (ref, shown(text), where))
            raise Fail("the draft makes %s out of date: replace it, so the two don't contradict each other: "
                       "`nsit replace %s --draft %s --rule '<one plain sentence>'`. If it is still right as it is, "
                       "keep the draft with --force." % (stale[0][0], stale[0][0], d["id"]), EXIT_SIMILAR)
    _fill_from_draft(ctx, args, d)
    code = cmd_add(ctx, args)
    if code == EXIT_OK and not args.dry_run:
        D.close(ctx.root, d["id"], ctx.redactor)
    return code


def cmd_drop(ctx, args):
    d = D.get(ctx.root, args.ref)
    if d is None:
        raise Fail("no open draft %s; `nsit drafts` lists them" % args.ref, EXIT_NOT_FOUND)
    if (d.get("relayed") or d.get("sure")) and not clean_text(args.reason):
        # Sonnet dropped "ISO in UTC, Priya on mobile said their parser chokes on epoch numbers" as part of the task,
        # and a later session didn't know why created_at is a string.
        what = ("passes on what %s needs, with the reason" % d["relayed"]) if d.get("relayed") else \
            "says it lasts in so many words"
        raise Fail('%s %s: "%s". That usually holds for later changes too. Keep it (`%s`), or, if the person said '
                   "it was for this change only, or the words come from a text they pasted, drop it with --reason '<which>'."
                   % (d["id"], what, one_line(d["words"])[:160], D.keep_command(d)), EXIT_SIMILAR)
    if not args.dry_run:
        D.close(ctx.root, d["id"], ctx.redactor)
    print('Dropped draft %s: "%s"%s' % (d["id"], one_line(d["words"])[:120],
                                       " (%s)" % clean_text(args.reason) if clean_text(args.reason) else ""))
    return EXIT_OK


def cmd_drafts(ctx, args):
    items = D.open_drafts(ctx.root)
    if not items:
        print("No open drafts.")
        return EXIT_OK
    for d in items:
        print('%-4s %s  "%s"' % (d["id"], (d.get("when") or "")[:16], one_line(d["words"])[:110]))
        print("     keep: %s" % D.keep_command(d))
    print("Drop one with `nsit drop <id>`.")
    return EXIT_OK


def _say_if_frozen(rec):
    """The rule leaves files alone, so every change to them is blocked: say so, and how to mean less."""
    e = rec.get("enforce") or {}
    if e.get("frozen"):
        print("The hooks now block every change to files matching /%s/ while this rule holds. If the person ruled "
              "out only some changes, say which ones: `nsit replace %s --rule '...'`." % (e["frozen"], rec["id"]))


def _warn_if_out_of_scope(ctx, rec):
    """A folder rule that names a file outside its paths ("the public booking page", with PublicBookingPage.tsx
    elsewhere) would never come up where it matters: say so, with the command that widens it."""
    from . import triggers
    paths = (rec.get("scope") or {}).get("paths") or []
    text = " %s " % re.sub(r"[^a-z0-9]+", " ", (rec.get("text") or "").lower())
    if not paths:
        return
    outside = []
    for f in T._files(ctx.root):
        stem = os.path.splitext(os.path.basename(f))[0]
        words = [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", stem)]
        if len(words) >= 2 and " %s " % " ".join(words) in text and not any(triggers._glob(f, p) for p in paths):
            outside.append((f, " ".join(words)))
    if outside and len(outside) <= 3:
        widen = ",".join(paths + [f for f, _ in outside])
        print("Note: the rule names \"%s\", and `%s` is outside --paths %s, so the rule won't come up there. If it "
              "applies there, widen it now: `nsit move %s --paths '%s'`."
              % (outside[0][1], "`, `".join(f for f, _ in outside), ",".join(paths), rec["id"], widen))


def _warn_if_missed(ctx, rec):
    """A pattern for a lesson from a failure should stop the command that failed; say so when it wouldn't."""
    from . import shell
    e = rec.get("enforce") or {}
    fid = (rec.get("source") or {}).get("failure")
    if not (e.get("pattern") and fid and (e.get("tool") or "Bash") in shell.SHELL_TOOLS + ("*",)):
        return
    item = F.get(ctx.root, fid)
    try:
        missed = item and shell.matches(e["pattern"], item["command"], item.get("tool") or "Bash") is None
    except re.error:
        return
    if missed:
        print("Note: --pattern '%s' doesn't match `%s`, the command this rule was learned from, so the hooks "
              "wouldn't stop it. Change it with `nsit enforce %s --pattern '<regex for the form that failed>'`."
              % (e["pattern"], item["command"][:120], rec["id"]))


def cmd_replace(ctx, args):
    d = _open_draft(ctx, args.draft) if getattr(args, "draft", None) else None
    if d is not None:
        _fill_from_draft(ctx, args, d)
    old, line = ctx.resolve(args.ref)
    if old is not None and old.get("status") != "active":
        raise Fail("%s is already %s" % (old["id"], old["status"]))
    private = bool(old.get("private")) if old else P.is_private(ctx.root, line[0])  # a rule stays on its side
    if ctx.private(args) and not private:
        raise Fail("%s is shared with everyone on the project, so a private rule can't take its place. Keep yours beside it "
                   "with `nsit add --private`; only you then have it" % args.ref)
    base = old
    kept = False  # a line a person wrote, given again in their words: still their rule
    if line is not None:
        path, i, last = line
        written = P.strip_mark(P.item_text(ctx.files.read(path).splitlines(), i, last))
        old_text = ctx.redactor.text(written)
        base = {"scope": {"paths": [], "words": [], "tools": []}, "why": "", "until": None}
        said, _, why = written.partition(" Why: ")
        if _same_rule(clean_text(args.rule) or said, {"text": said, "source": True}):
            # Only a reason, a scope or a pattern is new, so the rule keeps who wrote it and when, as `break`,
            # `enforce` and `move` keep them. A model that restates the line is not its author.
            b = P.blame(ctx.root, path, i + 1)
            who, when = b if b else (person(ctx.root), now_iso())
            base.update(text=said.strip(), why=why.strip(), who=who, when=when, origin="person",
                        source={"kind": "file", "text": "%s:%d, written %s" % (
                            path, i + 1, "by " + b[0] if b else "before the plugin")})
            kept = True
    rec = ctx.clean_record(_new_from_args(ctx, args, base=base))
    if private:
        rec["private"] = True
    inline_scope = not (rec["scope"]["paths"] or rec["scope"]["words"] or rec["scope"]["tools"])

    if line is not None:  # a line a person wrote
        ref = "%s:%d" % (path, i + 1)
        if not kept:
            rec["supersedes"] = {"ref": ref, "text": old_text}
        if inline_scope:
            ctx.changes.append(P.replace_inline(ctx.files, path, i, rec, last))
        else:
            ctx.changes.append(P.remove_item(ctx.files, path, i, last))
            ctx.changes += P.place(ctx.files, rec)
        if not kept:
            ctx.changes.append(P.archive(ctx.files, None, "Replaced: a line a person wrote in %s." % ref,
                                         by="%s: %s" % (rec["id"], rec["text"]), old_text=old_text, private=private))
            head = "Replaced %s with %s (%s)" % (ref, rec["id"], R.scope_label(rec))
        elif inline_scope:
            head = "Kept %s as %s (%s), in the person's words" % (ref, rec["id"], R.scope_label(rec))
        else:
            ctx.changes.append(P.archive_update(ctx.files, ref, old_text, "%s in %s (%s)" % (
                rec["text"], rec["file"], R.scope_label(rec)), "Moved, in the person's words: it applies only there.",
                private))
            head = "Moved %s to %s as %s (%s), in the person's words" % (ref, rec["file"], rec["id"], R.scope_label(rec))
    else:
        rec["supersedes"] = {"id": old["id"], "text": old["text"]}
        if inline_scope and old.get("place") == "inline":
            lines = ctx.files.read(old["file"]).splitlines()
            ci = P.find_comment(lines, old)
            li = P.rule_line_above(lines, ci) if ci is not None else None
            if ci is not None and li is not None:
                ctx.changes.append(P.replace_inline(ctx.files, old["file"], li, rec, ci))
            else:
                ctx.changes += P.place(ctx.files, rec, target=old["file"])
        else:
            ctx.changes += P.unplace(ctx.files, old)
            ctx.changes += P.place(ctx.files, rec, target=old["file"] if inline_scope and old.get("place") == "inline" else None)
        old["status"] = "superseded"
        old["superseded_by"] = rec["id"]
        old["ended"] = {"when": now_iso(), "reason": "replaced by %s" % rec["id"]}
        ctx.changes.append(P.archive(ctx.files, old, "Replaced by %s." % rec["id"], by="%s: %s" % (rec["id"], rec["text"])))
        head = "Replaced %s with %s (%s)" % (old["id"], rec["id"], R.scope_label(rec))
    _say_private(ctx, rec)
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, head, rule=rec)
    _say_if_frozen(rec)
    if d is not None:
        if not ctx.args.dry_run:
            D.close(ctx.root, d["id"], ctx.redactor)
        print("This settles draft %s." % d["id"])
    else:
        _settle_draft(ctx, rec)
    return EXIT_OK


def cmd_retire(ctx, args):
    reason = clean_text(args.reason)
    if not reason:
        raise Fail("--reason is required: say what ended the rule")
    rec, line = ctx.resolve(args.ref)
    if line is not None:
        path, i, last = line
        old_text = P.strip_mark(P.item_text(ctx.files.read(path).splitlines(), i, last))
        ctx.changes.append(P.remove_item(ctx.files, path, i, last))
        b = P.blame(ctx.root, path, i + 1)
        who = (" Written by %s on %s." % b) if b else ""
        ctx.changes.append(P.archive(ctx.files, None, ctx.redactor.text("%s (was %s:%d.%s)" % (reason, path, i + 1, who)),
                                     old_text=ctx.redactor.text(old_text), private=P.is_private(ctx.root, path)))
        ctx.save()
        _print_changes(ctx, "Retired %s:%d" % (path, i + 1))
        return EXIT_OK
    if rec.get("status") != "active":
        raise Fail("%s is already %s" % (rec["id"], rec["status"]))
    ctx.changes += E.retire(ctx.files, ctx.index, rec, reason, ctx.redactor)
    ctx.save()
    _print_changes(ctx, "Retired %s" % rec["id"])
    return EXIT_OK


def cmd_restore(ctx, args):
    rec, _ = ctx.resolve(args.ref, allow_line=False)
    if rec.get("status") == "superseded":
        raise Fail("%s was replaced by %s; change that one with `nsit replace`" % (rec["id"], rec.get("superseded_by")))
    if rec.get("status") != "retired":
        raise Fail("%s is still %s; nothing to restore" % (rec["id"], rec["status"]))
    E.again(ctx.root, rec)
    related = S.find(rec["text"], _similar_candidates(ctx))  # kept again by hand since, perhaps
    ended = rec.get("ended") or {}
    path = rec.get("file") or ""
    inline = rec.get("place") == "inline" and ctx.files.exists(path)
    if inline and os.path.basename(path) == "AGENTS.md" and path not in P.loaded_for(ctx.root):
        ctx.changes += P.unplace(ctx.files, rec)  # a CLAUDE.md came since, so Claude Code reads that instead
        inline = False
    rec["status"], rec["ended"] = "active", None
    rec.setdefault("updates", []).append({"when": now_iso(), "from": "retired", "to": "active",
                                          "reason": clean_text(args.reason) or "It still applies."})
    ctx.clean_record(rec)
    if inline and P.find_comment(ctx.files.read(path).splitlines(), rec) is not None:  # a merge or revert brought it back
        ctx.changes += P.refresh(ctx.files, rec)
    else:
        ctx.changes += P.place(ctx.files, rec, target=path if inline else None)
    ctx.changes.append(P.archive_update(
        ctx.files, rec["id"], "retired %s: %s" % (ended.get("when"), ended.get("reason")),
        "%s in %s (%s)" % (rec["text"], rec["file"], R.scope_label(rec)), "Restored. " + rec["updates"][-1]["reason"],
        rec.get("private")))
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, "Restored %s (%s) to %s" % (rec["id"], R.scope_label(rec), rec["file"]), rule=rec)
    if related:
        print("Note: these rules look related. If one says the same, retire %s, so the rule is kept once:" % (
            "the private one" if any(P.is_private(ctx.root, f) != bool(rec.get("private")) for _, _, f, _, _ in related)
            else "it"))
        _print_similar(ctx, related)
    _say_if_frozen(rec)
    return EXIT_OK


def cmd_similar(ctx, args):
    text = clean_text(args.text)
    if not text:
        raise Fail("give the text to compare")
    hits = S.find(text, _similar_candidates(ctx), limit=args.limit)
    if not hits:
        print("No similar rules.")
        return EXIT_OK
    print("Related rules:")
    _print_similar(ctx, hits)
    ref = hits[0][0]
    rec = next((r for r in ctx.index.active() if r["id"] == ref), None)
    # Haiku found the person's line this way and kept nothing, though the prompt gave the reason the line lacks.
    print("If one of them already says this and still holds, add no second rule. %s keep it with that rule: "
          "`nsit replace %s --why '...'` (or --paths, --words); it keeps its words and who wrote it."
          % ("It has no reason kept with it, so if the person gave one," if not (rec and rec.get("why"))
             else "If the person gave a reason or a scope it lacks,", ref))
    print("If one of them says something that is now wrong, run `nsit replace <id or FILE:LINE> --rule '...'`. "
          "If the new rule is different from all of them, run `nsit add`.")
    return EXIT_OK


def _adopt_if_line(ctx, rec, line):
    if rec is not None:
        return rec
    rec, change = P.adopt(ctx.root, ctx.files, ctx.index, *line)
    ctx.clean_record(rec)
    ctx.changes.append(change)
    return rec


def cmd_break(ctx, args):
    rec, line = ctx.resolve(args.ref)
    why = clean_text(getattr(args, "why", None))
    rec = _adopt_if_line(ctx, rec, line)
    if rec.get("status") != "active":
        raise Fail("%s is %s; nothing to break" % (rec["id"], rec["status"]))
    why = "" if why.lower() == "not given" else why
    unused = why and rec.get("why") and one_line(why).rstrip(".") != rec["why"].rstrip(".")
    if why and not rec.get("why"):
        ctx.changes += P.give_reason(ctx.files, rec, ctx.redactor.text(why))
    what = clean_text(args.what) or "not described"
    rec.setdefault("breaks", []).append({
        "when": now_iso(), "what": ctx.redactor.text(what), "kind": "correction" if args.correction else "action"})
    enforce = _enforce_from(args)
    if enforce:
        enforce["since"] = (rec.get("enforce") or {}).get("since") or enforce["since"]
        rec["enforce"] = enforce
    FZ.apply(rec, ctx.root)
    n = len(rec["breaks"])
    e = rec.get("enforce")
    if e and not e.get("since") and n >= 2:
        e["since"] = now_iso()
    ctx.changes += P.refresh(ctx.files, rec)
    ctx.save()
    if e and e.get("since"):
        status = "From now on the hooks block %s with this rule and its reason." % R.enforce_what(e)
    elif e:
        status = "The hooks remind on this break; from the next one they block it."
    else:
        suggested = EN.suggest_pattern(rec["text"])
        status = ("No pattern yet, so the hooks can't catch the next break%s. If this break shows in a command or a "
                  "path, add one now, without asking first, so the hooks block the next one:\n"
                  "  nsit enforce %s --tool Bash --pattern '%s'\n"
                  "(for a file: --tool Edit --pattern '<regex for its path>'; for a line an edit adds: --tool Edit "
                  "--content '<regex>')" % (" (this is break %d, so the next one would be blocked)" % n if n >= 2 else "",
                                            rec["id"], suggested or "<regex for the command>"))
        if suggested:
            status += "\nThe pattern above is the command the rule names, and leaves its other forms alone."
    _print_changes(ctx, "Counted break %d of %s: %s" % (n, rec["id"], rec["text"]))
    print(status)
    _settle_draft(ctx, rec, source=(R.load_last_prompt(ctx.root) or ""))
    if unused:
        print("%s keeps the reason it had: %s. If the new one is better: nsit why %s '<the reason, in their words>'"
              % (rec["id"], rec["why"].rstrip("."), rec["id"]))
    if not rec.get("why"):
        print("%s has no reason, so a reader can't tell why it holds. If the person gave one (a correction usually "
              "does), add it now: nsit why %s '<the reason, in their words>'" % (rec["id"], rec["id"]))
    return EXIT_OK


def cmd_why(ctx, args):
    """Give a rule its reason: a line a person wrote, or a rule kept before the reason was known."""
    rec, line = ctx.resolve(args.ref)
    rec = _adopt_if_line(ctx, rec, line)
    if rec.get("status") != "active":
        raise Fail("%s is %s" % (rec["id"], rec["status"]))
    why = clean_text(args.reason)
    if not why:
        raise Fail("give the reason, in the person's words")
    ctx.changes += P.give_reason(ctx.files, rec, ctx.redactor.text(why))
    ctx.changes += P.refresh(ctx.files, rec)
    ctx.save()
    _print_changes(ctx, "%s now says why: %s" % (rec["id"], rec["why"]))
    return EXIT_OK


def cmd_enforce(ctx, args):
    rec, line = ctx.resolve(args.ref)
    why = clean_text(getattr(args, "why", None))
    rec = _adopt_if_line(ctx, rec, line)
    if why and not rec.get("why"):
        ctx.changes += P.give_reason(ctx.files, rec, ctx.redactor.text(why))
    if not (args.pattern or args.content):
        raise Fail("--pattern (a command or path) or --content (a line an edit adds) is required")
    enforce = _enforce_from(args)
    n = len(rec.get("breaks") or [])
    if n >= 2 and not enforce["since"]:
        enforce["since"] = now_iso()
    rec["enforce"] = enforce
    FZ.apply(rec, ctx.root)
    ctx.changes += P.refresh(ctx.files, rec)
    ctx.save()
    _print_changes(ctx, "%s is now checked: %s" % (rec["id"], R.enforce_label(rec)))
    _warn_if_missed(ctx, rec)
    return EXIT_OK


def cmd_guard(ctx, args):
    shared = {rid: rec for rid, rec in ctx.index.rules.items() if not rec.get("private")}
    G.refresh(ctx.files, shared, force=True)
    ctx.save()
    checked, skipped = G.split(shared)
    print("%s %s. It checks %s" % (
        "Would write" if ctx.args.dry_run else "Wrote", G.GUARD,
        "%d kept rule%s in each commit:" % (len(checked), "" if len(checked) == 1 else "s") if checked
        else "no rules yet: none has a path or content pattern a commit can show."))
    for r in checked:
        what = "lines added matching /%s/" % r["content"] + (" in /%s/" % r["path"] if r["path"] else "") \
            if r["content"] else "changes to files matching /%s/" % r["path"]
        print('  %s  %s: "%s"' % (r["id"], what, r["text"]))
    if skipped:
        print("Not checked in a commit (%s):" % ", ".join(sorted({r["reason"] for r in skipped})))
        for r in skipped:
            print('  %s  "%s"' % (r["id"], r["text"]))
    print("Run it: python3 %s   (in CI: --range origin/main...HEAD)" % G.GUARD)
    if G.ignored(ctx.root):
        print("Note: git ignores %s here, so the check stays on this machine and is not shared with the team." % G.GUARD)
    if not args.install:
        print("`nsit guard --install` runs it before every commit.")
        return EXIT_OK
    if ctx.args.dry_run:
        print("Would add a git pre-commit hook that runs it.")
        return EXIT_OK
    state, path = G.install(ctx.root)
    if path:  # shown from the project, so a home folder stays off screen
        rel = os.path.relpath(path, ctx.root)
        path = path if rel.startswith("..") else rel.replace(os.sep, "/")
    if state == "no-git":
        raise Fail("not a git repository, so there is no pre-commit hook to add")
    if state == "theirs":
        print("%s is already there and is not ours, so it was left alone. Add this line to it:" % path)
        print("  python3 %s || exit 1" % G.from_top(ctx.root))
        return EXIT_USAGE
    print(("Added the pre-commit hook: %s" if state == "written" else "The pre-commit hook is already in place: %s") % path)
    return EXIT_OK


def cmd_adopt(ctx, args):
    rec, line = ctx.resolve(args.ref)
    if rec is not None:
        print("%s already has an id: %s" % (args.ref, rec["id"]))
        return EXIT_OK
    rec = _adopt_if_line(ctx, None, line)
    ctx.save()
    _print_changes(ctx, "Adopted %s as %s" % (args.ref, rec["id"]))
    return EXIT_OK


def cmd_list(ctx, args):
    shown = [rec for rec in ctx.index.rules.values() if args.all or rec.get("status") == "active"]
    w = max([5] + [len(rec["id"]) for rec in shown])  # ids differ in length: the column fits the longest
    for rec in shown:
        status = "" if rec.get("status") == "active" else " [%s]" % rec["status"]
        status += " [private]" if rec.get("private") else ""
        print("%-*s %-44s %s%s" % (w, rec["id"], (rec.get("file") or "")[:44], one_line(rec["text"])[:90], status))
        print(" " * (w + 1) + R.scope_label(rec) + ("; " + R.enforce_label(rec) if rec.get("enforce") else ""))
    if not shown:
        print("No rules kept yet." if not ctx.index.rules else "No active rules; --all shows ended ones.")
    lines = sum(1 for _ in P.human_lines(ctx.root, ctx.files))
    if lines:
        # Haiku read "No rules kept yet", ran add --force, and kept a second copy of a CLAUDE.md house rule.
        print("The instruction files also hold %d line%s a person wrote, which nsit has no record of until one is "
              "used: `nsit similar '<rule>'` finds the one a new rule repeats, and `nsit break FILE:LINE --correction`, "
              "`nsit replace FILE:LINE --why '...'` or `nsit enforce FILE:LINE` keep it once, as the person wrote it."
              % (lines, "" if lines == 1 else "s"))
    return EXIT_OK


def cmd_failures(ctx, args):
    if args.repeated:
        _print_repeating(ctx, F.repeating(ctx.root, ctx.index)[:args.last])
        return EXIT_OK
    items = [f for f in F.all_failures(ctx.root) if args.all or not F.no_lesson(f)][-args.last:]
    if not items:
        print("No failed commands saved.")
        return EXIT_OK
    for f in items:
        print("%s  %s  `%s`%s" % (f["id"], f["when"], f["command"][:120], "  (code failure)" if f.get("code") else "  (a missing file)" if f.get("missing") else ""))
        print("      %s" % (f.get("error") or "no error text")[:200])
    return EXIT_OK


def _line_with(lines, i, old, reach=5):
    """The line holding old: line i, or the nearest within reach when earlier fixes shifted the numbers."""
    for d in [0] + [x for k in range(1, reach + 1) for x in (-k, k)]:
        j = i + d
        if 0 <= j < len(lines) and EN.names(lines[j], old):
            return j
    return None


def _stale_reason(ctx, ref, old):
    for it in ST.scan(ctx.root, ctx.files, ctx.index):
        if it["what"] == old and it["ref"].rsplit(":", 1)[0] == ref.rsplit(":", 1)[0]:
            return "Stale: %s." % it["evidence"]
    return None


def _move_patterns(ctx, rec, old, new):
    """Swap the old place in the rule's block and trigger patterns. True when one changed; a note for each that
    may still name the old place, because the rule would read right and guard nothing."""
    moved, block, scope = False, FZ.given(rec) or {}, rec["scope"]
    held = [(block, key) for key in ("pattern", "content") if block.get(key)] + [(t, "pattern") for t in scope.get("tools") or []]
    for holder, key in held:
        was = holder[key]
        holder[key] = EN.move_pattern(was, old, new)
        if holder[key] != was:
            moved = True
            ctx.notes.append("Its pattern moved too: %s -> %s" % (was, holder[key]))
    for holder, key in held:
        if not EN.still_names(holder[key], old, new):
            continue
        # The command says the rule's other patterns again, because enforce and move replace them all.
        if holder is block:
            fix = "nsit enforce %s --tool %s" % (rec["id"], block.get("tool"))
            fix += "".join(" --%s %s" % (k, T._q("..." if k == key else block[k])) for h, k in held if h is block)
            fix += " --block-first" if block.get("block_first") else ""
        else:
            fix = "nsit move %s" % rec["id"]
            fix += "".join(" --%s %s" % (k, T._q(",".join(scope[k]))) for k in ("paths", "words") if scope.get(k))
            fix += "".join(" --on %s" % T._q("%s:%s" % (t["tool"], "..." if t is holder else t["pattern"])) for t in scope["tools"])
        ctx.notes.append("Note: its pattern `%s` may still name the old place. If it does, change it: `%s`" % (holder[key], fix))
    return moved


def cmd_update(ctx, args):
    old, new = clean_text(args.from_text), ctx.redactor.text(clean_text(args.to_text))
    if not old or not new or old == new:
        raise Fail("--from and --to are both needed, and must differ")
    if re.search(r"<[^>]*>", new) and "<" not in old:
        raise Fail("--to still holds a placeholder (%s); give what it is now" % new)
    reason = clean_text(args.reason) or _stale_reason(ctx, args.ref, old) or "The code it pointed at changed."
    ref = args.ref.strip()
    m = REF_LINE.match(ref)
    rec = None
    if m and not R.ID_RE.fullmatch(ref):
        path, lineno = ctx.in_project(m.group(1)), int(m.group(2))
        text = ctx.files.read(path)
        lines, nl = P._split(text)
        i = _line_with(lines, lineno - 1, old) if ctx.files.exists(path) else None
        if i is None:
            raise Fail("%s has no line near %d that mentions %r as a whole path or command" % (path, lineno, old), EXIT_NOT_FOUND)
        if i != lineno - 1:
            ctx.notes.append("Note: the line had moved to %s:%d; updated it there." % (path, i + 1))
        rec = ctx.index.of_comment(lines[i + 1]) if i + 1 < len(lines) else None
        if rec is None:
            before, after = lines[i], EN.move_text(lines[i], old, new)
            lines[i] = after
            ctx.files.write(path, P._join(lines, nl))
            ctx.changes.append(P.Change(path, "updated", [before], [after]))
            ctx.changes.append(P.archive_update(ctx.files, "%s:%d" % (path, i + 1), before, after, reason,
                                                P.is_private(ctx.root, path)))
            ctx.save()
            _print_changes(ctx, "Updated %s:%d: %s -> %s" % (path, i + 1, old, new))
            return EXIT_OK
    if rec is None:
        rec, _ = ctx.resolve(ref, allow_line=False)
    if rec.get("status") != "active":
        raise Fail("%s is %s; nothing to update" % (rec["id"], rec["status"]))
    before_text = rec["text"]
    fields = [rec.get("text") or "", rec.get("why") or ""] + list(rec["scope"].get("paths") or []) + list(rec.get("anchors") or [])
    if not _move_patterns(ctx, rec, old, new) and not any(EN.names(f, old) for f in fields):
        raise Fail("%s does not mention %r as a whole path or command" % (rec["id"], old), EXIT_NOT_FOUND)
    rec["text"] = EN.move_text(rec["text"], old, new)
    rec["why"] = EN.move_text(rec.get("why"), old, new)
    rec["scope"]["paths"] = [EN.move_text(p, old, new) for p in rec["scope"].get("paths") or []]
    rec["anchors"] = [EN.move_text(a, old, new) for a in rec.get("anchors") or []]
    until = rec.get("until") or {}
    if until.get("kind") in ("path-exists", "path-gone") and EN.names(until.get("value"), old):
        until["value"] = EN.move_text(until["value"], old, new)
        until["text"] = EN.move_text(until["text"], old, new)
    FZ.apply(rec, ctx.root)  # its block follows the files
    rec.setdefault("updates", []).append({"when": now_iso(), "from": old, "to": new, "reason": ctx.redactor.text(reason)})
    if rec.get("place") == "inline":
        lines, nl = P._split(ctx.files.read(rec["file"]))
        ci = P.find_comment(lines, rec)
        li = P.rule_line_above(lines, ci) if ci is not None else None
        if li is not None:
            was = [lines[li], lines[ci]]
            asked = R.asked_by(rec)  # a person's or a team's name, not something the code changed
            asked = asked if asked and lines[li].endswith(asked) else ""
            lines[li] = EN.move_text(lines[li][:len(lines[li]) - len(asked)], old, new) + asked
            lines[ci] = P.comment_line(rec)
            ctx.files.write(rec["file"], P._join(lines, nl))
            ctx.changes.append(P.Change(rec["file"], "updated", was, [lines[li], lines[ci]]))
    elif rec.get("file") and ctx.files.exists(rec["file"]):
        was = ctx.files.read(rec["file"]).splitlines()
        now = P.render_file(rec, rec["place"])
        ctx.files.write(rec["file"], now)
        ctx.changes.append(P.Change(rec["file"], "updated", [l for l in was if EN.names(l, old)], [l for l in now.splitlines() if new in l]))
    ctx.changes.append(P.archive_update(ctx.files, rec["id"], before_text, rec["text"], reason, rec.get("private")))
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, "Updated %s: %s -> %s" % (rec["id"], old, new))
    return EXIT_OK


def cmd_check(ctx, args):
    done = E.retire_ended(ctx.root, ctx.redactor, ctx.files, ctx.index)
    if done:
        ctx.save()
        print("Retired, because their end came:")
        for rec, evidence in done:
            print('  %s  "%s": %s' % (rec["id"], one_line(rec["text"])[:90], evidence))
    waiting = [r for r in ctx.index.active() if E.checkable(r) and E.ended(ctx.root, r)]
    for rec in waiting:
        why = E.waits(ctx.root, rec)
        if why:
            print('%s stays: %s: "%s"' % (rec["id"], why, one_line(rec["text"])[:90]))
            continue
        print('%s has ended but stays, because %s is not saved as UTF-8 and nsit can\'t write to it: "%s"'
              % (rec["id"], rec["file"], one_line(rec["text"])[:90]))
    if not (done or waiting):
        print("No rule's end has come.")
    found = E.judged(ctx.root, ctx.files, ctx.index, mark=False, everything=True)
    if found:
        print("Ends in words, to judge against the log (retire one with `nsit retire <ref> --reason ...`):")
        for ref, text, end, log in found:
            print('  %s  "%s"%s' % (ref, shown(text), ("  ends: " + end) if end else ""))
            for line in log[:5]:
                print("        " + line)
    items = ST.scan(ctx.root, ctx.files, ctx.index)
    if items:
        print("Instructions that point at something that changed:")
        for it in items:
            print("  %s: %s" % (it["ref"], it["evidence"]))
            print("        fix: %s" % it["fix"])
    else:
        print("No stale instructions found.")
    untidy = T.scan(ctx.root, ctx.files, ctx.index)
    if untidy:
        print("Could be cleaner:")
        for it in untidy:
            print("  %s: %s" % (it["kind"], it["evidence"]))
            print("        fix: %s" % it["fix"])
    else:
        print("No duplicates, contradictions or misplaced lines found.")
    _print_repeating(ctx, F.repeating(ctx.root, ctx.index)[:5])
    return EXIT_OK


def _print_repeating(ctx, groups):
    if not groups:
        print("No command keeps failing.")
        return
    print("Commands that keep failing:")
    for last, group, cover in groups:
        print("  `%s` failed in %d sessions (%s): %s" % (last["command"][:120], len({f.get("session") for f in group}),
                                                       ", ".join(f["id"] for f in group[-5:]), (last.get("error") or "")[:140]))
        print("        %s" % ("kept as %s: %s" % (cover["id"], one_line(cover["text"])[:100]) if cover else
                              "nothing kept: `nsit add --rule '...' --why '...' --failure %s`" % last["id"]))


def cmd_move(ctx, args):
    paths = _list_arg(args.paths)
    words = [w.lower() for w in _list_arg(args.words)]
    tools = _tool_triggers(args.on)
    if not (paths or words or tools):
        raise Fail("say where it applies now: --paths, --words or --on")
    reason = clean_text(args.reason) or "It applies only there, so it should load only there, not in every session."
    rec, line = ctx.resolve(args.ref)
    if line is not None:  # a line a person wrote: keep their words, who and when
        path, i, last = line
        before = P.item_text(ctx.files.read(path).splitlines(), i, last)
        rule, _, why = P.strip_mark(before).partition(" Why: ")
        b = P.blame(ctx.root, path, i + 1)
        who, when = b if b else (person(ctx.root), now_iso())
        rec = R.new_record(ctx.index.new_id(rule), rule, why, who, when,
                           {"kind": "file", "text": "%s:%d, written %s" % (path, i + 1, "by " + b[0] if b else "before the plugin")},
                           paths=paths, words=words, tools=tools, anchors=_anchors(ctx.root, rule, []), origin="person")
        rec["text"] = rule.strip()
        if P.is_private(ctx.root, path):
            rec["private"] = True
        FZ.apply(rec, ctx.root)
        ctx.clean_record(rec)
        leave = clean_text(args.leave) if args.leave else None
        if leave and T.DIRECTIVE.search(leave):
            # Left whole, the rule would stay in CLAUDE.md too: keep only the part that describes the project.
            described = T._described(leave)
            if not described:
                raise Fail("--leave is for the part of the line that describes the project; '%s' is the rule "
                           "itself. Leave --leave out to move the whole line." % leave[:120])
            ctx.notes.append("--leave still held the rule, so only its description stays in %s: \"%s\"."
                             % (path, described))
            leave = described
        if leave:  # the line also describes the project: that part stays where every session reads it
            indent = re.match(r"\s*(?:[-*+]\s+|\d+[.)]\s+)?", before).group(0)
            leave = leave if leave.startswith(indent) else indent + leave.lstrip("-*+ ")
            rec["left"] = leave[len(indent):].strip()  # said on purpose in both places: not a duplicate
        ctx.changes.append(P.remove_item(ctx.files, path, i, last, leave=leave))
        ctx.changes += P.place(ctx.files, rec)
        ref = "%s:%d" % (path, i + 1)
    else:
        if rec.get("status") != "active":
            raise Fail("%s is %s; nothing to move" % (rec["id"], rec["status"]))
        before = "%s in %s (%s)" % (rec["text"], rec.get("file"), R.scope_label(rec))
        ctx.changes += P.unplace(ctx.files, rec)
        rec["scope"] = {"paths": paths, "words": words, "tools": tools}
        FZ.apply(rec, ctx.root)
        ctx.changes += P.place(ctx.files, rec)
        rec.setdefault("updates", []).append({"when": now_iso(), "from": before, "to": rec["file"], "reason": reason})
        ref = rec["id"]
    after = "%s in %s (%s)" % (rec["text"], rec["file"], R.scope_label(rec))
    ctx.changes.append(P.archive_update(ctx.files, ref, before, after, "Moved. " + reason, rec.get("private")))
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, "Moved %s to %s as %s (%s)" % (ref, rec["file"], rec["id"], R.scope_label(rec)))
    return EXIT_OK


def cmd_show(ctx, args):
    rec, _ = ctx.resolve(args.ref, allow_line=False)
    print(json.dumps(rec, indent=2, ensure_ascii=False))
    return EXIT_OK


# ---------- report ----------

REPORT_MARK = "<!-- nsit report: written by `nsit report --out`, which rewrites this file each run -->"
REPORT_NEVER = {"claude.md", "claude.local.md", "agents.md"}


def _cell(text):
    return one_line(text).replace("|", "\\|")


def _scoped(rec):
    s = rec.get("scope") or {}
    return bool(s.get("paths") or s.get("words") or s.get("tools"))


def _came_up(rec, counts):
    """How often a folder, task or moment rule came up, from this machine's counts. A rule with no scope is
    loaded with its CLAUDE.md, so there is nothing to count."""
    if not _scoped(rec):
        return "always loaded", "always loaded with %s" % (rec.get("file") or "CLAUDE.md")
    entry = counts.get(rec["id"]) or {}
    n = int(entry.get("count") or 0)
    if not n:
        return "not yet", "not yet on this machine"
    sessions = len(entry.get("sessions") or [])
    times = "once" if n == 1 else "%d times" % n
    detail = "%s in %s%d session%s, the last on %s" % (
        times, "at least " if sessions >= 20 else "", sessions, "" if sessions == 1 else "s", (entry.get("last") or "?")[:10])
    return times, detail


def _report_rule(rec, counts):
    out = ["### %s%s" % (rec["id"], "" if rec.get("status") == "active" else " (%s)" % rec.get("status")), "",
           "> " + one_line(rec["text"]), ""]
    items = [("Why", one_line(rec.get("why")) or "not recorded"),
             ("Kept by", "%s on %s" % (rec.get("who") or "?", (rec.get("when") or "?")[:10])),
             ("Source", P.source_text(rec.get("source"))),
             ("Where", (R.scope_label(rec) if _scoped(rec) else P.applies_text(rec)) + "; written in `%s`" % (rec.get("file") or "?")),
             ("Came up", _came_up(rec, counts)[1])]
    breaks = rec.get("breaks") or []
    if breaks:
        last = breaks[-1]
        items.append(("Breaks", "%d, the last on %s: %s (%s)" % (
            len(breaks), (last.get("when") or "?")[:10], one_line(last.get("what")),
            "the person corrected Claude" if last.get("kind") == "correction" else "an action")))
    if rec.get("enforce"):
        items.append(("Enforced", R.enforce_label(rec)))
    if rec.get("until"):
        items.append(("Ends", rec["until"].get("text") or ""))
    if rec.get("updates"):
        u = rec["updates"][-1]
        items.append(("Updated", "%s: %s -> %s" % ((u.get("when") or "?")[:10], u.get("from"), u.get("to"))))
    sup = rec.get("supersedes")
    if sup:
        items.append(("Replaces", sup.get("id") or sup.get("ref") or ""))
    ended = rec.get("ended")
    if ended:
        by = " by %s" % rec["superseded_by"] if rec.get("superseded_by") else ""
        items.append(("Ended", "%s%s: %s" % ((ended.get("when") or "?")[:10], by, one_line(ended.get("reason")))))
    out += ["- **%s:** %s" % kv for kv in items]
    return out + [""]


def _shared(ctx):
    """The project's rules, for a page others read: without one person's own."""
    return [rec for rec in ctx.index.rules.values() if not rec.get("private")]


def report_text(ctx, everything=False):
    """The rules as one markdown page: what each says, why, who kept it and when, where it applies, how often it
    came up and was broken, and whether the hooks block it. For a pull request, a wiki page or a new teammate."""
    from .triggers import fired
    from .util import today
    counts = fired(ctx.root)
    recs = sorted(_shared(ctx), key=R.order)
    active = [r for r in recs if r.get("status") == "active"]
    shown = recs if everything else active
    ended = len(recs) - len(active)
    head = "%d active rule%s on %s" % (len(active), "" if len(active) == 1 else "s", today())
    if ended:
        head += ", and %d ended rule%s%s" % (ended, "" if ended == 1 else "s", "" if everything else " (`nsit report --all` shows them)")
    lines = [REPORT_MARK, "", "# Project rules", "",
             head + ". Kept with [never-say-it-twice](https://github.com/muhametkaqandolli/never-say-it-twice): "
             "each rule has its reason, who said it and when, and where it applies.", ""]
    if not shown:
        lines += ["No rules kept yet." if not recs else "No active rules.", ""]
        return ctx.redactor.text("\n".join(lines))
    blocked = sum(1 for r in active if (r.get("enforce") or {}).get("since"))
    broken = sum(len(r.get("breaks") or []) for r in active)
    lines += ["%d of them have a pattern the hooks check, %d block%s; %d break%s counted so far." % (
        sum(1 for r in active if r.get("enforce")), blocked, "s" if blocked == 1 else "",
        broken, "" if broken == 1 else "s"), "",
        "| Rule | Says | Where | Came up | Breaks | Hooks |", "|---|---|---|---|---|---|"]
    for rec in shown:
        text = one_line(rec["text"])
        e = rec.get("enforce")
        hooks = "blocks" if e and e.get("since") else "reminds" if e else ""
        status = "" if rec.get("status") == "active" else " (%s)" % rec.get("status")
        lines.append("| %s%s | %s | %s | %s | %s | %s |" % (
            rec["id"], status, _cell(text if len(text) <= 80 else text[:77] + "..."),
            _cell(R.scope_label(rec) if _scoped(rec) else P.applies_text(rec).split(",")[0]),
            _came_up(rec, counts)[0], len(rec.get("breaks") or []) or "", hooks))
    lines += ["", "Came up counts the times a folder, task or moment rule was brought up on this machine; they live "
              "in local session state, not in git.", "", "## Each rule", ""]
    for rec in shown:
        lines += _report_rule(rec, counts)
    return ctx.redactor.text("\n".join(lines).rstrip() + "\n")


def _report_path(ctx, out):
    """A markdown file inside the project, never an instruction file or the plugin's own, and never a file
    the report did not write: it would be overwritten."""
    real_root = os.path.realpath(ctx.root)
    path = os.path.realpath(os.path.join(ctx.root, out))
    try:
        rel = os.path.relpath(path, real_root).replace(os.sep, "/")
    except ValueError:  # another drive, on Windows
        rel = ".."
    if rel == ".." or rel.startswith("../") or os.path.isabs(rel) or rel == ".":
        raise Fail("--out must be a file inside the project, got %r" % out)
    if not rel.lower().endswith(".md"):
        raise Fail("--out must be a .md file, got %r" % out)
    if os.path.basename(rel).lower() in REPORT_NEVER or rel.lower().startswith((".claude/", ".git/")):
        raise Fail("--out must not be an instruction file or under .claude/ or .git/, got %r" % out)
    if os.path.isdir(path):
        raise Fail("--out must be a file, and %s is a folder" % rel)
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            first = f.readline().strip()
        if first != REPORT_MARK:
            raise Fail("%s exists and was not written by `nsit report`; pick another path" % rel)
    return path, rel


def cmd_report(ctx, args):
    text = report_text(ctx, everything=args.all)
    if not args.out:
        sys.stdout.write(text)
        return EXIT_OK
    path, rel = _report_path(ctx, args.out)
    n = len([r for r in _shared(ctx) if args.all or r.get("status") == "active"])
    if ctx.args.dry_run:
        print("Would write the report of %d rule%s to %s (dry run: nothing written)" % (n, "" if n == 1 else "s", rel))
        return EXIT_OK
    from .util import atomic_write
    atomic_write(path, text)
    print("Wrote the report of %d rule%s to %s" % (n, "" if n == 1 else "s", rel))
    left = sum(1 for r in ctx.index.active() if r.get("private"))
    if left:
        print("Left out %d private rule%s: `nsit list` shows them." % (left, "" if left == 1 else "s"))
    return EXIT_OK


# ---------- parser ----------

def _rule_flags(p, replace=False):
    p.add_argument("--rule", help="the rule, one plain sentence")
    p.add_argument("--why", help="the reason, as the person gave it")
    p.add_argument("--who", help="who said it, when it was not the person typing")
    p.add_argument("--source", help="where it came from: the person's words, a failed command, a commit")
    p.add_argument("--source-kind", dest="source_kind", help="prompt | correction | failure | commit | file | conversation | command")
    p.add_argument("--failure", help="a saved failure (fN, from `nsit failures`) the rule was learned from: it becomes the source")
    p.add_argument("--correction", action="store_true", help="the source is the person correcting Claude")
    p.add_argument("--paths", action="append", help="file globs the rule applies to (repeat or comma-separate)")
    p.add_argument("--words", action="append", help="prompt words that bring the rule up (a task rule)")
    p.add_argument("--on", action="append", help="Tool:pattern that brings the rule up before a matching call, and "
                   "only then (a moment rule, kept out of CLAUDE.md). To block a command, use --tool and --pattern")
    if replace:
        p.add_argument("--project-wide", dest="project_wide", action="store_true", help="drop the old rule's scope")
    p.add_argument("--until", help="checkable end: branch-merged:NAME, tag:NAME, path-exists:P, path-gone:P, date:YYYY-MM-DD")
    p.add_argument("--until-text", dest="until_text", help="an end condition in words, judged at session start")
    p.add_argument("--anchor", dest="anchors", action="append", help="a path, command or name the rule depends on")
    p.add_argument("--tool", help="tool the enforcement pattern checks (default Bash, which covers PowerShell too)")
    p.add_argument("--pattern", help="regex that catches a break in the tool's command or path: the hooks block it "
                   "after two breaks. The rule stays where it is")
    p.add_argument("--content", help="regex that catches a break in a line an edit adds (tool Edit; --pattern narrows the paths)")
    p.add_argument("--block-first", dest="block_first", action="store_true", help="block from the first break (destructive actions)")
    p.add_argument("--file", help="instruction file for a project-wide rule (default CLAUDE.md; a file in .claude/rules/ when the project has only an AGENTS.md)")
    p.add_argument("--private", action="store_true", help="for the person typing only: kept on this machine, in folders "
                   "git ignores. A rule that replaces a private one is private without it")
    p.add_argument("--json", help="read fields from a JSON object: - for stdin, or a file path")


def build_parser():
    ap = argparse.ArgumentParser(prog="nsit", description="Keep project rules with why, who, when, source and scope.")
    ap.add_argument("--project", help="project folder (default: the git top level)")
    ap.add_argument("--dry-run", dest="dry_run", action="store_true", help="show the change without writing it")
    sub = ap.add_subparsers(dest="command")

    p = sub.add_parser("add", help="keep a new rule")
    _rule_flags(p)
    p.add_argument("--force", action="store_true", help="add even though similar rules exist")
    p.set_defaults(func=cmd_add, project_wide=False)

    p = sub.add_parser("replace", help="put a new rule in place of an old one")
    p.add_argument("ref", help="rule id (use-pnpm-k4f) or FILE:LINE")
    _rule_flags(p, replace=True)
    p.add_argument("--draft", help="the draft (d3) this replace settles: its words, who and when come with it")
    p.set_defaults(func=cmd_replace)

    p = sub.add_parser("retire", help="end a rule and archive it")
    p.add_argument("ref")
    p.add_argument("--reason", help="what ended it")
    p.add_argument("--json")
    p.set_defaults(func=cmd_retire)

    p = sub.add_parser("restore", help="bring a retired rule back as it was, unless its end is still met")
    p.add_argument("ref", help="rule id, from `nsit list --all`")
    p.add_argument("--reason", help="why it comes back (default: it still applies)")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("similar", help="list related rules")
    p.add_argument("text")
    p.add_argument("--limit", type=int, default=5)
    p.set_defaults(func=cmd_similar)

    p = sub.add_parser("break", help="count a break of a rule")
    p.add_argument("ref", help="rule id or FILE:LINE (a line a person wrote is adopted first)")
    p.add_argument("--what", help="what was done against the rule")
    p.add_argument("--correction", action="store_true", help="the person corrected Claude")
    p.add_argument("--why", help="the reason the person gave; a rule kept without one gets it")
    p.add_argument("--tool")
    p.add_argument("--pattern")
    p.add_argument("--content")
    p.add_argument("--block-first", dest="block_first", action="store_true")
    p.add_argument("--json")
    p.set_defaults(func=cmd_break)

    p = sub.add_parser("why", help="give a rule its reason, when it was kept without one")
    p.add_argument("ref", help="rule id or FILE:LINE (a line a person wrote is adopted first)")
    p.add_argument("reason", help="the reason, in the person's words")
    p.set_defaults(func=cmd_why)

    p = sub.add_parser("enforce", help="give a rule a pattern the hooks check")
    p.add_argument("ref")
    p.add_argument("--tool")
    p.add_argument("--pattern", help="regex for the command (Bash or PowerShell) or the path (Edit)")
    p.add_argument("--content", help="regex for a line an edit adds")
    p.add_argument("--block-first", dest="block_first", action="store_true")
    p.add_argument("--why", help="the reason, when the rule has none yet")
    p.add_argument("--json")
    p.set_defaults(func=cmd_enforce)

    p = sub.add_parser("guard", help="write the commit check built from the rules' patterns")
    p.add_argument("--install", action="store_true", help="also add a git pre-commit hook that runs it")
    p.set_defaults(func=cmd_guard)

    p = sub.add_parser("adopt", help="give a line a person wrote an id")
    p.add_argument("ref", help="FILE:LINE")
    p.set_defaults(func=cmd_adopt)

    p = sub.add_parser("list", help="list rules")
    p.add_argument("--all", action="store_true", help="include retired and replaced rules")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="print one rule in full")
    p.add_argument("ref")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("report", help="the rules as one markdown page, for a pull request or the team")
    p.add_argument("--all", action="store_true", help="include retired and replaced rules")
    p.add_argument("--out", help="write it to this .md file in the project instead of printing it")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("update", help="swap a reference that moved, in one line or rule")
    p.add_argument("ref", help="FILE:LINE or a rule id")
    p.add_argument("--from", dest="from_text", help="the text as it is now: a path, a command")
    p.add_argument("--to", dest="to_text", help="what it is now")
    p.add_argument("--reason", help="why (default: the evidence the stale check found)")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("check", help="retire ended rules; list ends to judge, stale instructions and what to tidy")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("move", help="give a rule a narrower place: a folder, a task or a moment")
    p.add_argument("ref", help="FILE:LINE or a rule id")
    p.add_argument("--paths", action="append", help="file globs it applies to")
    p.add_argument("--words", action="append", help="prompt words that bring it up")
    p.add_argument("--on", action="append", help="Tool:pattern that brings it up before a call")
    p.add_argument("--reason", help="why it moves (default: it applies only there)")
    p.add_argument("--leave", help="for a line that also describes the project: the description to leave in its place")
    p.set_defaults(func=cmd_move)

    p = sub.add_parser("keep", help="make a draft the hook saved from the person's words a rule")
    p.add_argument("ref", help="draft id (d3), from `nsit drafts`")
    _rule_flags(p)
    p.add_argument("--force", action="store_true", help="keep it even though similar rules exist")
    p.add_argument("--when", help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_keep, project_wide=False)

    p = sub.add_parser("drop", help="drop a draft that was about one turn only")
    p.add_argument("ref", help="draft id (d3)")
    p.add_argument("--reason", help="why it is no rule")
    p.set_defaults(func=cmd_drop)

    p = sub.add_parser("drafts", help="list drafts nobody kept or dropped yet")
    p.set_defaults(func=cmd_drafts)

    p = sub.add_parser("failures", help="list failed commands the hooks saved")
    p.add_argument("--last", type=int, default=10, help="how many, newest last (default 10)")
    p.add_argument("--all", action="store_true", help="include failing tests and type or lint errors")
    p.add_argument("--repeated", action="store_true", help="only commands that failed the same way in more than one session")
    p.set_defaults(func=cmd_failures)
    return ap


@one_walk()
def main(argv=None):
    ap = build_parser()
    args, extra = ap.parse_known_args(argv)
    if extra:
        # argparse would print only the top-level usage. Print every flag of the command that was used instead,
        # so a model that guessed a flag (--reason for --why) learns the right one from this one error.
        subs = next((a.choices for a in ap._actions if isinstance(a, argparse._SubParsersAction)), {})
        (subs.get(getattr(args, "command", None)) or ap).print_help(sys.stderr)
        print("nsit: error: unrecognized arguments: %s" % " ".join(extra), file=sys.stderr)
        return EXIT_USAGE
    if not getattr(args, "func", None):
        ap.print_help()
        return EXIT_USAGE
    try:
        _merge_json(args)
        _paths_from_here(args)
        readonly = args.func in (cmd_list, cmd_show, cmd_similar, cmd_failures, cmd_drafts) or (
            args.func is cmd_report and not args.out)
        if readonly or args.dry_run:
            return args.func(Ctx(args), args)
        root = project_root(getattr(args, "project", None))
        if real_rel(root, STATE_DIR + "/.state") is None:  # before the lock, which is a file in there
            raise Fail("%s is outside this project once links are followed, so nsit keeps nothing there. Nothing was "
                       "changed." % STATE_DIR)
        with locked(root):
            return args.func(Ctx(args), args)
    except Fail as e:
        print("nsit: %s" % e, file=sys.stderr)
        return e.code
    except R.IndexError_ as e:
        print("nsit: %s" % e, file=sys.stderr)
        return EXIT_USAGE
    except ValueError as e:
        print("nsit: %s" % e, file=sys.stderr)
        return EXIT_USAGE
