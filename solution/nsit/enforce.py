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
from .own import only_nsit, runs_nsit, unquoted
from .util import locked, now_iso, one_line, read_text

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
        command = str(ti.get("command") or "")
        # An nsit call quotes a rule's words (`--what 'ran npm install --force'`): only what runs around it counts.
        return unquoted(command) if runs_nsit(command) else command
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


def _matches(rec, tool, text, added=()):
    return _found(rec, tool, text, added) is not None


def _live(root, rec):
    """A rule whose checkable end has come never blocks, even before a hook retires it."""
    from . import ending
    return not (ending.checkable(rec) and ending.ended(root, rec))


def _where(rec):
    return "%s, %s" % (rec.get("file") or "kept rules", R.scope_label(rec))


def check(root, tool, tool_input, cwd=None):
    """Return the PreToolUse hook output for this call, or None when it breaks no rule."""
    text = subject(tool, tool_input, root)
    if not text or (tool in shell.SHELL_TOOLS and only_nsit(text)):
        return None  # the plugin's own command is never a break; anything chained to it is checked
    files = P.Files(root)
    active = R.Index(root, files).active()
    added = added_lines(root, tool, tool_input) if tool in EDIT_TOOLS and \
        any((r.get("enforce") or {}).get("content") for r in active) else []
    frozen = {r["id"] for r in active if FZ.breaks(r, root, tool, text, cwd)}
    if not any((r["id"] in frozen or _matches(r, tool, text, added)) and _live(root, r) for r in active):
        return None
    with locked(root):
        files = P.Files(root)
        index = R.Index(root, files)
        from .redact import Redactor  # here, not at the top: a call that breaks no rule writes nothing
        redactor = Redactor(root)
        denied, reminded = [], []
        for rec in index.active():
            if rec["id"] in frozen:
                FZ.apply(rec, root)  # a rule kept before the block existed gets it written down here
            what = text if rec["id"] in frozen else _found(rec, tool, text, added)
            if what is None or not _live(root, rec):
                continue
            e = rec["enforce"]
            if e.get("since"):
                rec["blocked"] = int(rec.get("blocked") or 0) + 1
                denied.append(rec)
                if rec["id"] in frozen:
                    P.refresh(files, rec)
                continue
            rec.setdefault("breaks", []).append({"when": now_iso(), "what": redactor.text(one_line(what))[:200], "kind": "action"})
            if len(rec["breaks"]) >= 2:
                e["since"] = now_iso()
                denied.append(rec)
            else:
                reminded.append(rec)
            P.refresh(files, rec)
        index.save(redactor)
        for path in [p for p in files.pending if not files.writable(p)]:
            del files.pending[path]  # its comment is behind for now; the block has to hold
        files.commit()
    if denied:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": deny_reason(denied)}}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": reminder(reminded)}}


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


def reminder(recs):
    parts = []
    for rec in recs:
        why = (" Why: " + rec["why"]) if rec.get("why") else ""
        parts.append('never-say-it-twice: this call goes against rule %s (%s): "%s"%s It goes ahead this once and is '
                     "counted as a break (1 so far); the next break of this rule is blocked."
                     % (rec["id"], _where(rec), rec["text"], why))
    return " ".join(parts)
