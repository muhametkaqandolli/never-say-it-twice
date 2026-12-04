"""Job 6: stop a rule being broken again.

A rule with an enforcement pattern is checked before every matching tool call. The first break
goes through with a reminder and is counted; from the second break, in any session, the call is
denied with the rule and its reason. A rule marked block-first is denied from the first time.
"""

import os
import re

from . import places as P
from . import rules as R
from .redact import Redactor
from .util import locked, now_iso, one_line

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
NSIT_CALL = re.compile(r"^\s*(?:\S*/)?nsit\b")


def tool_matches(rule_tool, tool):
    rule_tool = (rule_tool or "Bash").strip()
    if rule_tool in ("*", tool):
        return True
    return rule_tool == "Edit" and tool in EDIT_TOOLS


def subject(tool, tool_input, root):
    """The text a pattern is matched against: the command, or the project-relative path."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool == "Bash":
        return str(ti.get("command") or "")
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


def _matches(rec, tool, text):
    e = rec.get("enforce") or {}
    if not e.get("pattern") or not tool_matches(e.get("tool"), tool):
        return False
    try:
        return re.search(e["pattern"], text) is not None
    except re.error:
        return False


def _live(root, rec):
    """A rule whose checkable end has come never blocks, even before a hook retires it."""
    from . import ending
    return not (ending.checkable(rec) and ending.ended(root, rec))


def _where(rec):
    return "%s, %s" % (rec.get("file") or "kept rules", R.scope_label(rec))


def check(root, tool, tool_input):
    """Return the PreToolUse hook output for this call, or None when it breaks no rule."""
    text = subject(tool, tool_input, root)
    if not text or (tool == "Bash" and NSIT_CALL.match(text)):
        return None  # the plugin's own command is never a break
    files = P.Files(root)
    if not any(_matches(r, tool, text) and _live(root, r) for r in R.Index(root, files).active()):
        return None
    with locked(root):
        files = P.Files(root)
        index = R.Index(root, files)
        redactor = Redactor(root)
        denied, reminded = [], []
        for rec in index.active():
            if not _matches(rec, tool, text) or not _live(root, rec):
                continue
            e = rec["enforce"]
            if e.get("since"):
                rec["blocked"] = int(rec.get("blocked") or 0) + 1
                denied.append(rec)
                continue
            rec.setdefault("breaks", []).append({"when": now_iso(), "what": redactor.text(one_line(text)[:200]), "kind": "action"})
            if len(rec["breaks"]) >= 2:
                e["since"] = now_iso()
                denied.append(rec)
            else:
                reminded.append(rec)
            P.refresh(files, rec)
        index.save(redactor)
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
        how = "it is marked to block from the first time" if rec["enforce"].get("block_first") and n < 2 else \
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
