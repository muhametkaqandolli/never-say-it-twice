"""Job 6: stop a rule being broken again.

A rule with an enforcement pattern is checked before every matching tool call: a command, a path,
or (with a content pattern) a line an edit adds. The first break goes through with a reminder and
is counted; from the second break, in any session, the call is denied with the rule and its
reason. A rule marked block-first is denied from the first time, and so is every change to files a rule
leaves alone (see frozen.py), with or without a pattern.
"""

import os
import re

from . import frozen as FZ
from . import places as P
from . import rules as R
from . import shell
from .guard_script import SAYS_RULES
from .own import around_nsit, only_nsit
from .util import STATE_DIR, locked, now_iso, one_line, read_text

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


COMMAND_IN_TEXT = re.compile(r"`([a-z][\w.-]*(?:\s+[^`\s]+)+)`")
SPECIAL = re.compile(r"([.^$*+?()\[\]{}|\\])")


def suggest_pattern(text):
    """A Bash pattern for the command a rule names in backticks: `npm install --force` becomes
    \\bnpm\\s+install\\b.*--force, which leaves a plain `npm install` alone. None when it names no command.

    Asked for '<regex for the command>' after a second break, Haiku wrote none, and nothing blocked the third."""
    m = COMMAND_IN_TEXT.search(text or "")
    if not m:
        return None
    tokens = m.group(1).split()
    words = [SPECIAL.sub(r"\\\1", t) for t in tokens if not t.startswith("-")]
    flags = [SPECIAL.sub(r"\\\1", t) for t in tokens if t.startswith("-")]
    if len(words) + len(flags) < 2 or tokens[0].startswith("-"):
        return None
    return r"\b" + r"\s+".join(words) + r"\b" + "".join(r".*" + f for f in flags)


def _whole(old):
    """Finds a path or command in a text where it stands whole: not `src/gen` in `src/general`, `src/gen.md` or
    `lib/src/gen`, and not `npm run test` in `npm run test:unit`. `./src/gen`, `/src/gen`, `**/src/gen` and `@src/gen`
    are the same place."""
    before = after = ""
    if old[0].isalnum() or old[0] in "_./~@-":
        before = (r"(?:(?<![\w./\\-])%s|(?<=(?<![\w./\\-])\./)|(?<=(?<![\w.~$})\]>*/\\-])/)|(?<=(?<![\w.~$})\]>*/\\-])\*\*/))"
                  % ("" if "/" in old else r"(?<!\w:)"))
    if _wordy(old[-1]):
        after = r"(?!\w|-+\w|\.[\w{]%s)" % ("" if "/" in old else r"|:[^\W\d]")
    return re.compile(before + re.escape(old) + after)


def names(text, old):
    return bool(old and _whole(old).search(text or ""))


def move_text(text, old, new):
    """The text with a path or command that moved swapped, only where it stands whole."""
    return _whole(old).sub(lambda m: new, text or "")


def move_pattern(pattern, old, new):
    """The pattern with a path or command that moved swapped, where it stands in it plainly (`^src/gen/`,
    `admin-api\\.ts`, `npm\\s+run\\s+x`). `src/general/`, `src/gen\\.md` and `lib/src/gen/` are other places, and stay.
    So does a pattern that the swap would break."""
    old, new = old.rstrip("/") or old, new.rstrip("/") or new
    plain = "".join(c if c.isalnum() else r"(?:\\s[+*]?|\\? )" if c == " " else r"\\?" + re.escape(c) for c in old)
    ends = r"(?![\w-]|\\?[.:]\w|[?*+{])" if old[-1:].isalnum() else r"(?![?*+{])"
    there = re.compile(r"(?:(?<![\w./\\-])(?<!\w:)|(?<=\\[AbBdDsSwW]))" + plain + ends)
    now = SPECIAL.sub(r"\\\1", new)

    def swap(m):
        # \b before `./gen.sh` never matches where it did before `npm run gen`.
        before, after = m.string[:m.start()], m.string[m.end():]
        if before[-2:] in (r"\b", r"\B") and _wordy(old[0]) != _wordy(new[0]) or \
                after[:2] in (r"\b", r"\B") and _wordy(old[-1]) != _wordy(new[-1]):
            return m.group(0)
        return now.replace(" ", r"\s+") if r"\s" in m.group(0) else now

    out = there.sub(swap, pattern or "")
    try:
        re.compile(out)
    except re.error:
        return pattern
    return out


def _wordy(c):
    return c.isalnum() or c == "_"


def still_names(pattern, old, new):
    """Does the pattern hold a part of the old place that the new one lacks: `gen` in `^src/(gen|old)/`?"""
    text = re.sub(r"\\[AbBdDsSwW]", " ", pattern or "").replace("\\", "")
    kept = re.split(r"[/ ]+", new)
    gone = [re.sub(r"(?<=.)\.\w+$", "", part) for part in re.split(r"[/ ]+", old) if part and part not in kept]
    return any(re.search(r"(?<![\w-])" + re.escape(part) + r"(?![\w-]|:\w)", text) for part in gone)


def tool_matches(rule_tool, tool):
    rule_tool = (rule_tool or "Bash").strip()
    if rule_tool in ("*", tool):
        return True
    if rule_tool in shell.SHELL_TOOLS and tool in shell.SHELL_TOOLS:
        return True  # a rule on a command holds whichever shell runs it: Bash, or PowerShell on Windows
    return rule_tool == "Edit" and tool in EDIT_TOOLS


def subject(tool, tool_input, root):
    """The text a pattern is matched against: the command, or the project-relative path."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool in shell.SHELL_TOOLS:
        # An nsit call quotes a rule's words (`--what 'ran npm install --force'`): only what runs around it counts.
        return around_nsit(str(ti.get("command") or ""), tool)
    path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
    if path:
        p = str(path)
        try:
            if os.path.isabs(p) and os.path.abspath(p).startswith(os.path.abspath(root) + os.sep):
                p = os.path.relpath(p, root)
        except ValueError:
            pass
        return p.replace(os.sep, "/")
    return " ".join(str(v) for v in ti.values() if isinstance(v, (str, int, float)))


def added_lines(root, tool, tool_input):
    """The lines an edit adds, which a content pattern is matched against: new lines, not ones it keeps."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool == "Edit":
        pairs = [(ti.get("old_string"), ti.get("new_string"))]
    elif tool == "MultiEdit":
        pairs = [(e.get("old_string"), e.get("new_string")) for e in ti.get("edits") or [] if isinstance(e, dict)]
    elif tool == "Write":
        path = str(ti.get("file_path") or "")
        old = read_text(path if os.path.isabs(path) else os.path.join(root, path)) if path else ""
        pairs = [(old, ti.get("content"))]
    elif tool == "NotebookEdit":
        pairs = [("", ti.get("new_source"))]
    else:
        return []
    out = []
    for old, new in pairs:
        kept = set(str(old or "").splitlines())
        out += [line for line in str(new or "").splitlines() if line not in kept]
    return out


def _found(rec, tool, text, added):
    """What breaks the rule in this call: the subject, or the first added line its content pattern matches."""
    e = rec.get("enforce") or {}
    if not (e.get("pattern") or e.get("content")) or not tool_matches(e.get("tool"), tool):
        return None
    try:
        if e.get("pattern") and tool in shell.SHELL_TOOLS:
            if shell.matches(e["pattern"], text, tool) is None:  # each command the shell runs, not text that is data
                return None
        elif e.get("pattern") and re.search(e["pattern"], text) is None:
            return None
        if e.get("content"):
            if SAYS_RULES.search(text) or text == rec.get("file"):  # the file that says the rule holds its words
                return None
            line = next((l for l in added if re.search(e["content"], l)), None)
            return None if line is None else "%s: %s" % (text, line.strip())
        return text
    except re.error:
        return None


def _live(root, rec):
    """A rule whose checkable end has come never blocks, even before a hook retires it."""
    from . import ending
    return not (ending.checkable(rec) and ending.ended(root, rec))


def _where(rec):
    return "%s, %s" % (rec.get("file") or "kept rules", R.scope_label(rec))


# What a record with odd values raises: it comes with the repo.
ODD = (AttributeError, KeyError, TypeError, ValueError, re.error)


def _hits(index, tool, tool_input, text, cwd):
    """The rules this call breaks: [(rec, what breaks it, whether it is a file the rule leaves alone)]."""
    root, added, found = index.root, None, []
    for rec in index.active():
        try:
            frozen = FZ.breaks(rec, root, tool, text, cwd) is not None
            if added is None and tool in EDIT_TOOLS and (rec.get("enforce") or {}).get("content"):
                added = added_lines(root, tool, tool_input)
            what = text if frozen else _found(rec, tool, text, added or ())
            if what is not None and _live(root, rec):
                found.append((rec, what, frozen))
        except ODD as e:
            index.drop(rec, e)
    return found


def _count(index, hits, redactor):
    """Count each break in its record: (the rules that block, those that only remind, those whose comment changes)."""
    denied, reminded, changed = [], [], []
    for rec, what, frozen in hits:
        try:
            if frozen:
                FZ.apply(rec, index.root)  # a rule kept before the block existed gets it written down here
            e, blocks = rec["enforce"], True
            counted = not e.get("since")
            if counted:
                rec["breaks"] = (rec.get("breaks") or []) + [
                    {"when": now_iso(), "what": redactor.text(one_line(what))[:200], "kind": "action"}]
                blocks = len(rec["breaks"]) >= 2
                if blocks:
                    e["since"] = now_iso()
            else:
                rec["blocked"] = int(rec.get("blocked") or 0) + 1
            deny_reason([rec])  # an odd record fails here, not once the others are decided
        except ODD as err:
            index.drop(rec, err)
            continue
        (denied if blocks else reminded).append(rec)
        if counted or frozen:
            changed.append(rec)
    return denied, reminded, changed


def _save(root, index, changed, redactor):
    """Write the counts, then the comments beside the rules. A comment that can't be written is behind for now."""
    files = index.files
    index.save(redactor)
    for path in [p for p in files.pending if not p.startswith(R.RECORDS + "/") and not files.writable(p)]:
        del files.pending[path]
    files.commit()
    for rec in changed:
        files = P.Files(root)
        try:
            P.refresh(files, rec)
            files.commit()
        except (OSError, ValueError):
            pass


def check(root, tool, tool_input, cwd=None, index=None):
    """Return the PreToolUse hook output for this call, or None when it breaks no rule.

    It decides from what can be read, and saves the count after: a block holds when nothing can be written."""
    text = subject(tool, tool_input, root)
    if not text or (tool in shell.SHELL_TOOLS and only_nsit(text, tool)):
        return None  # the plugin's own command is never a break; anything chained to it is checked
    index = index or R.Index(root, P.Files(root), skip_broken=True)
    hits = _hits(index, tool, tool_input, text, cwd)
    if not hits:
        return None
    from .redact import Redactor  # here, not at the top: a call that breaks no rule writes nothing
    redactor = Redactor(root)
    denied, reminded, _ = _count(index, hits, redactor)
    unsaved = None
    try:
        with locked(root):  # again, with what another call counted meanwhile
            fresh = R.Index(root, P.Files(root), skip_broken=True)
            denied, reminded, changed = _count(fresh, _hits(fresh, tool, tool_input, text, cwd), redactor)
            _save(root, fresh, changed, redactor)
    except Exception as e:  # the decision stands
        unsaved = e
    if denied:
        spec = {"permissionDecision": "deny", "permissionDecisionReason": deny_reason(denied)}
    elif reminded:
        spec = {"additionalContext": reminder(reminded, counted=unsaved is None)}
    else:
        return None  # retired meanwhile
    out = {"hookSpecificOutput": dict(spec, hookEventName="PreToolUse")}
    if unsaved is not None:
        out["systemMessage"] = redactor.text(
            "never-say-it-twice couldn't save that rule %s was broken (%s). Its block holds, but breaks aren't counted "
            "until %s can be written." % (", ".join(r["id"] for r in denied + reminded),
                                          getattr(unsaved, "strerror", None) or unsaved, STATE_DIR))
    return out


def deny_reason(recs):
    parts = []
    for rec in recs:
        n = len(rec.get("breaks") or [])
        last = (rec.get("breaks") or [{}])[-1].get("what", "")
        why = (" Why: " + rec["why"]) if rec.get("why") else ""
        how = "its files are not to be changed while it holds, so the hooks block from the first time" if rec["enforce"].get("frozen") else \
              "it is marked to block from the first time" if rec["enforce"].get("block_first") and n < 2 else \
              "it has been broken %d times (last: %s), so it is now blocked instead of reminded" % (n, last[:80])
        parts.append('never-say-it-twice blocked this call: it goes against rule %s (%s): "%s"%s Kept by %s on %s; %s.'
                     % (rec["id"], _where(rec), rec["text"], why, rec.get("who"), (rec.get("when") or "")[:10], how))
    parts.append("Do it the way the rule says. If the rule no longer fits, ask the person; "
                 "`nsit replace <id>` or `nsit retire <id> --reason ...` changes it.")
    return " ".join(parts)


def reminder(recs, counted=True):
    parts = []
    for rec in recs:
        why = (" Why: " + rec["why"]) if rec.get("why") else ""
        then = "It goes ahead this once and is counted as a break (1 so far); the next break of this rule is blocked." \
            if counted else "It goes ahead this once, but the break couldn't be saved."
        parts.append('never-say-it-twice: this call goes against rule %s (%s): "%s"%s %s'
                     % (rec["id"], _where(rec), rec["text"], why, then))
    return " ".join(parts)
