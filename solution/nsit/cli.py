"""nsit: the command Claude uses to keep project rules.

  add       keep a new rule (lists similar rules first, so an old one is replaced instead)
  replace   put a new rule in place of an old one: a rule id (r3) or a line a person wrote (CLAUDE.md:12)
  retire    end a rule; it moves to the archive with the date and reason
  similar   list rules that say the same thing or speak about the same subject
  break     count a break of a rule (an action against it, or a correction from the person)
  enforce   give a rule a pattern the hooks can check, so breaking it is caught
  adopt     give a line a person wrote an id and bookkeeping
  list      list rules; show prints one rule in full
  failures  list failed commands the hooks saved, to keep a lesson from one with add --failure fN

Text can come as flags or as JSON on stdin (--json -), which avoids shell quoting.
Every write passes the secret filter first. Exit codes: 0 done, 2 bad input, 3 similar rules found, 4 not found.
"""

import argparse
import json
import re
import sys

from . import failures as F
from . import places as P
from . import rules as R
from . import similar as S
from .redact import Redactor
from .util import RULES_DIR, STATE_DIR, clean_text, locked, now_iso, one_line, person, project_root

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
               "reason": "reason", "what": "what", "tool": "tool", "pattern": "pattern",
               "block_first": "block_first", "force": "force", "correction": "correction", "failure": "failure"}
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
        for part in str(v).split(","):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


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
    if not given or given == me:
        return me
    if me == "the user":
        return given
    return "%s, relayed by %s" % (given, me)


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
    return {"kind": kind or "prompt", "text": text}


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
    if not getattr(args, "pattern", None):
        if getattr(args, "block_first", False):
            raise Fail("--block-first needs --pattern (and --tool) to know what to block")
        return None
    _check_regex(args.pattern, "--pattern")
    tool = (getattr(args, "tool", None) or "Bash").strip()
    return {"tool": tool, "pattern": args.pattern, "block_first": bool(getattr(args, "block_first", False)),
            "since": now_iso() if getattr(args, "block_first", False) else None}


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
            if text and path.startswith((STATE_DIR, RULES_DIR)) and not path.endswith(".json"):
                self.files.pending[path] = self.redactor.text(text)
        if not self.args.dry_run:
            self.files.commit()

    def clean_record(self, rec):
        """Run a record through the secret filter before it is written anywhere."""
        cleaned = self.redactor.obj(rec)
        rec.clear()
        rec.update(cleaned)
        return rec

    def resolve(self, ref, allow_line=True):
        """A rule id, or FILE:LINE. Returns (record or None, (path, line_index) or None)."""
        ref = (ref or "").strip()
        if re.fullmatch(r"r\d+", ref):
            rec = self.index.get(ref)
            if not rec:
                raise Fail("no rule %s; `list --all` shows them" % ref, EXIT_NOT_FOUND)
            return rec, None
        m = REF_LINE.match(ref)
        if not (allow_line and m):
            raise Fail("expected a rule id like r3 or FILE:LINE like CLAUDE.md:12, got %r" % ref)
        path, lineno = m.group(1).replace("\\", "/"), int(m.group(2))
        if path.startswith("./"):
            path = path[2:]
        lines = self.files.read(path).splitlines()
        if not self.files.exists(path) or not 1 <= lineno <= len(lines):
            raise Fail("%s has no line %d" % (path, lineno), EXIT_NOT_FOUND)
        i = lineno - 1
        if P.COMMENT_RE.match(lines[i]):
            rid = P.COMMENT_RE.match(lines[i]).group(1)
            return self.resolve(rid)
        rid = P.comment_below(lines, i)
        if rid and self.index.get(rid):
            return self.index.get(rid), None
        if not lines[i].strip():
            raise Fail("%s:%d is blank" % (path, lineno))
        return None, (path, i)


# ---------- output ----------

def _print_changes(ctx, head):
    print(head + (" (dry run: nothing written)" if ctx.args.dry_run else ""))
    for ch in ctx.changes:
        if ch.path.endswith("index.json"):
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
    for ref, text, f in P.human_lines(ctx.root, ctx.files):
        if ref not in exclude:
            yield ref, text, f


def _print_similar(hits):
    for ref, text, where, score, reason in hits:
        print("  %-22s %s  [%s]" % (ref, one_line(text)[:110], reason))


# ---------- commands ----------

def _new_from_args(ctx, args, rid=None, base=None):
    """Build a record from flags, inheriting what was not given from base (for replace)."""
    rule = clean_text(args.rule)
    if not rule:
        raise Fail("the rule text is required (--rule or \"rule\" in --json)")
    paths = _list_arg(args.paths)
    words = [w.lower() for w in _list_arg(args.words)]
    tools = _tool_triggers(args.on)
    if base is not None and not (paths or words or tools or args.project_wide):
        paths, words, tools = list(base["scope"]["paths"]), list(base["scope"]["words"]), list(base["scope"]["tools"])
    until = R.parse_until(args.until, args.until_text) if (args.until or args.until_text) else None
    if until is None and base is not None:
        until = base.get("until")
    why = args.why if args.why else (base.get("why") if base else "")
    rec = R.new_record(
        rid or ctx.index.new_id(), rule, why, _who(args, ctx.root), now_iso(), _source(args, ctx.root),
        paths=paths, words=words, tools=tools, until=until,
        anchors=_anchors(ctx.root, rule + " " + (why or ""), _list_arg(args.anchors)),
        enforce=_enforce_from(args),
    )
    if base is not None and rec["enforce"] is None and base.get("enforce"):
        rec["enforce"] = dict(base["enforce"])
        rec["breaks"] = list(base.get("breaks") or [])
    if not rec["why"]:
        ctx.notes.append("Note: no reason given. A rule with its why is followed better; add one with replace %s --why ..." % rec["id"])
    return rec


def cmd_add(ctx, args):
    rule = clean_text(args.rule)
    if not rule:
        raise Fail("the rule text is required (--rule or \"rule\" in --json)")
    if not args.force:
        hits = S.find(ctx.redactor.text(rule), _similar_candidates(ctx))
        if hits:
            print("Not added yet: these rules look related to the new one.")
            _print_similar(hits)
            print("If one of them says the same thing or is now wrong, run `replace <id or FILE:LINE>` with the new rule.")
            print("If the new rule is different from all of them, run the same add again with --force.")
            return EXIT_SIMILAR
    rec = ctx.clean_record(_new_from_args(ctx, args))
    ctx.changes += P.place(ctx.files, rec, target=args.file)
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, "Added %s (%s) to %s" % (rec["id"], R.scope_label(rec), rec["file"]))
    return EXIT_OK


def cmd_replace(ctx, args):
    old, line = ctx.resolve(args.ref)
    if old is not None and old.get("status") != "active":
        raise Fail("%s is already %s" % (old["id"], old["status"]))
    base = old
    if line is not None:
        path, i = line
        old_text = ctx.redactor.text(P.strip_mark(ctx.files.read(path).splitlines()[i]))
        base = {"scope": {"paths": [], "words": [], "tools": []}, "why": "", "until": None}
    rec = ctx.clean_record(_new_from_args(ctx, args, base=base))
    inline_scope = not (rec["scope"]["paths"] or rec["scope"]["words"] or rec["scope"]["tools"])

    if line is not None:  # a line a person wrote
        path, i = line
        rec["supersedes"] = {"ref": "%s:%d" % (path, i + 1), "text": old_text}
        if inline_scope:
            ctx.changes.append(P.replace_inline(ctx.files, path, i, rec))
        else:
            ctx.changes.append(P.remove_line(ctx.files, path, i))
            ctx.changes += P.place(ctx.files, rec)
        ctx.changes.append(P.archive(ctx.files, None, "Replaced: a line a person wrote in %s:%d." % (path, i + 1),
                                     by="%s: %s" % (rec["id"], rec["text"]), old_text=old_text))
        head = "Replaced %s:%d with %s (%s)" % (path, i + 1, rec["id"], R.scope_label(rec))
    else:
        rec["supersedes"] = {"id": old["id"], "text": old["text"]}
        if inline_scope and old.get("place") == "inline":
            lines = ctx.files.read(old["file"]).splitlines()
            ci = P.find_comment(lines, old["id"])
            li = P.rule_line_above(lines, ci) if ci is not None else None
            if ci is not None and li is not None:
                ctx.changes.append(P.replace_inline(ctx.files, old["file"], li, rec, old_comment_index=ci))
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
    ctx.index.put(rec)
    ctx.save()
    _print_changes(ctx, head)
    return EXIT_OK


def cmd_retire(ctx, args):
    reason = clean_text(args.reason)
    if not reason:
        raise Fail("--reason is required: say what ended the rule")
    rec, line = ctx.resolve(args.ref)
    if line is not None:
        path, i = line
        old_text = P.strip_mark(ctx.files.read(path).splitlines()[i])
        ctx.changes.append(P.remove_line(ctx.files, path, i))
        b = P.blame(ctx.root, path, i + 1)
        who = (" Written by %s on %s." % b) if b else ""
        ctx.changes.append(P.archive(ctx.files, None, ctx.redactor.text("%s (was %s:%d.%s)" % (reason, path, i + 1, who)),
                                     old_text=ctx.redactor.text(old_text)))
        ctx.save()
        _print_changes(ctx, "Retired %s:%d" % (path, i + 1))
        return EXIT_OK
    if rec.get("status") != "active":
        raise Fail("%s is already %s" % (rec["id"], rec["status"]))
    ctx.changes += P.unplace(ctx.files, rec)
    rec["status"] = "retired"
    rec["ended"] = {"when": now_iso(), "reason": ctx.redactor.text(reason)}
    ctx.changes.append(P.archive(ctx.files, rec, ctx.redactor.text(reason)))
    ctx.save()
    _print_changes(ctx, "Retired %s" % rec["id"])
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
    _print_similar(hits)
    return EXIT_OK


def _adopt_if_line(ctx, rec, line):
    if rec is not None:
        return rec
    path, i = line
    rec, change = P.adopt(ctx.root, ctx.files, ctx.index, path, i)
    ctx.clean_record(rec)
    ctx.changes.append(change)
    return rec


def cmd_break(ctx, args):
    rec, line = ctx.resolve(args.ref)
    rec = _adopt_if_line(ctx, rec, line)
    if rec.get("status") != "active":
        raise Fail("%s is %s; nothing to break" % (rec["id"], rec["status"]))
    what = clean_text(args.what) or "not described"
    rec.setdefault("breaks", []).append({
        "when": now_iso(), "what": ctx.redactor.text(what), "kind": "correction" if args.correction else "action"})
    enforce = _enforce_from(args)
    if enforce:
        enforce["since"] = (rec.get("enforce") or {}).get("since") or enforce["since"]
        rec["enforce"] = enforce
    n = len(rec["breaks"])
    e = rec.get("enforce")
    if e and not e.get("since") and n >= 2:
        e["since"] = now_iso()
    ctx.changes += P.refresh(ctx.files, rec)
    ctx.save()
    if e and e.get("since"):
        status = "From now on the hooks block %s calls matching /%s/ with this rule and its reason." % (e["tool"], e["pattern"])
    elif e:
        status = "The hooks remind on this break; from the next one they block it."
    else:
        status = ("No pattern yet, so the hooks cannot catch it. Run `enforce %s --tool Bash --pattern '<regex>'` "
                  "if the break shows in a command or a path." % rec["id"])
    _print_changes(ctx, "Counted break %d of %s: %s" % (n, rec["id"], rec["text"]))
    print(status)
    return EXIT_OK


def cmd_enforce(ctx, args):
    rec, line = ctx.resolve(args.ref)
    rec = _adopt_if_line(ctx, rec, line)
    if not args.pattern:
        raise Fail("--pattern is required")
    enforce = _enforce_from(args)
    n = len(rec.get("breaks") or [])
    if n >= 2 and not enforce["since"]:
        enforce["since"] = now_iso()
    rec["enforce"] = enforce
    ctx.changes += P.refresh(ctx.files, rec)
    ctx.save()
    _print_changes(ctx, "%s is now checked: %s" % (rec["id"], R.enforce_label(rec)))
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
    shown = 0
    for rec in ctx.index.rules.values():
        if not args.all and rec.get("status") != "active":
            continue
        shown += 1
        status = "" if rec.get("status") == "active" else " [%s]" % rec["status"]
        print("%-5s %-44s %s%s" % (rec["id"], (rec.get("file") or "")[:44], one_line(rec["text"])[:90], status))
        print("      %s" % R.scope_label(rec) + ("; " + R.enforce_label(rec) if rec.get("enforce") else ""))
    if not shown:
        print("No rules kept yet." if not ctx.index.rules else "No active rules; --all shows ended ones.")
    return EXIT_OK


def cmd_failures(ctx, args):
    items = [f for f in F.all_failures(ctx.root) if args.all or not f.get("code")][-args.last:]
    if not items:
        print("No failed commands saved.")
        return EXIT_OK
    for f in items:
        print("%s  %s  `%s`%s" % (f["id"], f["when"], f["command"][:120], "  (code failure)" if f.get("code") else ""))
        print("      %s" % (f.get("error") or "no error text")[:200])
    return EXIT_OK


def cmd_show(ctx, args):
    rec, _ = ctx.resolve(args.ref, allow_line=False)
    print(json.dumps(rec, indent=2, ensure_ascii=False))
    return EXIT_OK


# ---------- parser ----------

def _rule_flags(p, replace=False):
    p.add_argument("--rule", help="the rule, one plain sentence")
    p.add_argument("--why", help="the reason, as the person gave it")
    p.add_argument("--who", help="who said it, when it was not the person typing")
    p.add_argument("--source", help="where it came from: the person's words, a failed command, a commit")
    p.add_argument("--source-kind", dest="source_kind", help="prompt | correction | failure | commit | file | conversation")
    p.add_argument("--failure", help="a saved failure (fN, from `nsit failures`) the rule was learned from: it becomes the source")
    p.add_argument("--correction", action="store_true", help="the source is the person correcting Claude")
    p.add_argument("--paths", action="append", help="file globs the rule applies to (repeat or comma-separate)")
    p.add_argument("--words", action="append", help="prompt words that bring the rule up (a task rule)")
    p.add_argument("--on", action="append", help="Tool:pattern that brings the rule up before a tool call")
    if replace:
        p.add_argument("--project-wide", dest="project_wide", action="store_true", help="drop the old rule's scope")
    p.add_argument("--until", help="checkable end: branch-merged:NAME, tag:NAME, path-exists:P, path-gone:P, date:YYYY-MM-DD")
    p.add_argument("--until-text", dest="until_text", help="an end condition in words, judged at session start")
    p.add_argument("--anchor", dest="anchors", action="append", help="a path, command or name the rule depends on")
    p.add_argument("--tool", help="tool the enforcement pattern checks (default Bash)")
    p.add_argument("--pattern", help="regex that catches a break in the tool's command or path")
    p.add_argument("--block-first", dest="block_first", action="store_true", help="block from the first break (destructive actions)")
    p.add_argument("--file", help="instruction file for a project-wide rule (default CLAUDE.md)")
    p.add_argument("--json", help="read fields from a JSON object: - for stdin, or a file path")


def build_parser():
    ap = argparse.ArgumentParser(prog="nsit", description="Keep project rules with why, who, when, source and scope.")
    ap.add_argument("--project", help="project folder (default: $CLAUDE_PROJECT_DIR, then the git top level)")
    ap.add_argument("--dry-run", dest="dry_run", action="store_true", help="show the change without writing it")
    sub = ap.add_subparsers(dest="command")

    p = sub.add_parser("add", help="keep a new rule")
    _rule_flags(p)
    p.add_argument("--force", action="store_true", help="add even though similar rules exist")
    p.set_defaults(func=cmd_add, project_wide=False)

    p = sub.add_parser("replace", help="put a new rule in place of an old one")
    p.add_argument("ref", help="rule id (r3) or FILE:LINE")
    _rule_flags(p, replace=True)
    p.set_defaults(func=cmd_replace)

    p = sub.add_parser("retire", help="end a rule and archive it")
    p.add_argument("ref")
    p.add_argument("--reason", help="what ended it")
    p.add_argument("--json")
    p.set_defaults(func=cmd_retire)

    p = sub.add_parser("similar", help="list related rules")
    p.add_argument("text")
    p.add_argument("--limit", type=int, default=5)
    p.set_defaults(func=cmd_similar)

    p = sub.add_parser("break", help="count a break of a rule")
    p.add_argument("ref", help="rule id or FILE:LINE (a line a person wrote is adopted first)")
    p.add_argument("--what", help="what was done against the rule")
    p.add_argument("--correction", action="store_true", help="the person corrected Claude")
    p.add_argument("--tool")
    p.add_argument("--pattern")
    p.add_argument("--block-first", dest="block_first", action="store_true")
    p.add_argument("--json")
    p.set_defaults(func=cmd_break)

    p = sub.add_parser("enforce", help="give a rule a pattern the hooks check")
    p.add_argument("ref")
    p.add_argument("--tool")
    p.add_argument("--pattern")
    p.add_argument("--block-first", dest="block_first", action="store_true")
    p.add_argument("--json")
    p.set_defaults(func=cmd_enforce)

    p = sub.add_parser("adopt", help="give a line a person wrote an id")
    p.add_argument("ref", help="FILE:LINE")
    p.set_defaults(func=cmd_adopt)

    p = sub.add_parser("list", help="list rules")
    p.add_argument("--all", action="store_true", help="include retired and replaced rules")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="print one rule in full")
    p.add_argument("ref")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("failures", help="list failed commands the hooks saved")
    p.add_argument("--last", type=int, default=10, help="how many, newest last (default 10)")
    p.add_argument("--all", action="store_true", help="include failing tests and type or lint errors")
    p.set_defaults(func=cmd_failures)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        ap.print_help()
        return EXIT_USAGE
    try:
        _merge_json(args)
        readonly = args.func in (cmd_list, cmd_show, cmd_similar, cmd_failures)
        if readonly or args.dry_run:
            return args.func(Ctx(args), args)
        root = project_root(getattr(args, "project", None))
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
