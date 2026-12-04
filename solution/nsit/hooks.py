"""Hook entry point: `nsit-hook <Event>` reads the event's JSON on stdin and prints the hook's JSON answer.

A hook must never break the session. Any error is reported on stderr and the hook exits 0, so
Claude Code carries on as if the plugin were not there. Every handler works on local files and
local git only, and stays well inside its timeout.
"""

import json
import os
import sys

from . import capture, enforce, failures, state
from . import places as P
from . import rules as R
from . import similar as S
from .redact import Redactor
from .util import now_iso, project_root

HANDLERS = {}


def handler(event):
    def register(fn):
        HANDLERS[event] = fn
        return fn
    return register


def _candidates(root, files, index):
    for rec in index.active():
        yield rec["id"], rec["text"], rec.get("file") or ""
    for ref, text, f in P.human_lines(root, files):
        yield ref, text, f


@handler("SessionStart")
def session_start(data, root):
    """Tidy pass (jobs 2 and 5, still to come): retire ended rules, flag stale and duplicate lines."""
    return None


@handler("UserPromptSubmit")
def user_prompt_submit(data, root):
    """Job 1: save the prompt as the default source, and note a rule-like prompt so Claude keeps it."""
    prompt = data.get("prompt") or ""
    sid = data.get("session_id")
    redactor = Redactor(root)
    state.save_last_prompt(root, redactor.text(prompt), sid, redactor)
    found = capture.classify(prompt)
    files = P.Files(root)
    index = R.Index(root, files)
    sess = state.session(root, sid)
    if found["strength"] == "strong":
        sess["pending"] = {"prompt": prompt[:300], "cue": found["cue"], "revision": index.revision, "when": now_iso()}
    else:
        sess.pop("pending", None)
    state.save_session(root, sid, sess, redactor)
    if not found["strength"]:
        return None
    related = [(ref, text, where) for ref, text, where, _, _ in S.find(prompt, _candidates(root, files, index), limit=3)]
    note = capture.nudge(redactor.text(found["cue"]), found["correction"], related)
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": note}}


@handler("PreToolUse")
def pre_tool_use(data, root):
    """Job 6: remind on the first break of a rule, block from the second."""
    return enforce.check(root, data.get("tool_name") or "", data.get("tool_input") or {})


@handler("PostToolUse")
def post_tool_use(data, root):
    """Job 4: while a failure is open, remember the commands that worked after it."""
    failures.record_success(root, data.get("session_id"), data.get("tool_name") or "", data.get("tool_input") or {})
    return None


@handler("PostToolUseFailure")
def post_tool_use_failure(data, root):
    """Job 4: save the failed command and its error, through the secret filter, so its fix can become a rule."""
    if data.get("is_interrupt"):
        return None
    revision = R.Index(root, P.Files(root)).revision
    item = failures.record_failure(root, data.get("session_id"), data.get("tool_name") or "",
                                   data.get("tool_input") or {}, data.get("error") or "", revision, Redactor(root))
    if not item or item["code"]:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUseFailure", "additionalContext": failures.failure_note(item)}}


@handler("Stop")
def stop(data, root):
    """Jobs 1 and 4: hold the turn open once if a rule-like prompt or a failure and its fix were not kept."""
    sid = data.get("session_id")
    sess = state.session(root, sid)
    pending = sess.pop("pending", None)
    revision = R.Index(root, P.Files(root)).revision
    found = failures.pairs(sess, revision)
    if found:
        failures.mark_asked(sess)
    if not pending and not found:
        return None
    state.save_session(root, sid, sess, Redactor(root))
    if data.get("stop_hook_active"):
        return None  # never hold a turn twice in a row
    reasons = []
    if pending and revision == pending.get("revision"):  # nothing was kept, replaced or counted this turn
        reasons.append(
            'never-say-it-twice: the last prompt read like a lasting rule or decision (it says "%s"), and nothing '
            "was kept with `nsit` this turn. If it is one, keep it now with `nsit add` (or `nsit replace`, or "
            "`nsit break --correction` for a correction), then finish. If it was a one-off request, end the turn "
            "with a one-line note saying so." % pending.get("cue", ""))
    if found:
        reasons.append(failures.stop_reason(found))
    if not reasons:
        return None
    return {"decision": "block", "reason": " ".join(reasons)}


def _read_input(stream):
    raw = stream.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def main(argv, stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    event = argv[0] if argv else ""
    data = _read_input(stdin)
    fn = HANDLERS.get(event)
    if fn is None or not data:
        return 0  # nothing to act on: never guess a project folder and write into it
    try:
        root = project_root(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or None)
        out = fn(data, root)
    except Exception as e:  # never break the session
        print("never-say-it-twice: the %s hook failed: %s" % (event, e), file=sys.stderr)
        return 0
    if out:
        stdout.write(json.dumps(out) + "\n")
    return 0
