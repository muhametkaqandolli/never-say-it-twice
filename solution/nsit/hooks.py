"""Hook entry point: `nsit-hook <Event>` reads the event's JSON on stdin and prints the hook's JSON answer.

A hook must never break the session. Any error is reported on stderr and the hook exits 0, so
Claude Code carries on as if the plugin were not there. Every handler works on local files and
local git only, and stays well inside its timeout.

The handlers are a skeleton today; each docstring says what it will do.
"""

import json
import os
import sys

from .util import project_root

HANDLERS = {}


def handler(event):
    def register(fn):
        HANDLERS[event] = fn
        return fn
    return register


@handler("SessionStart")
def session_start(data, root):
    """Tidy pass: retire rules whose end condition is met, flag stale and duplicate lines."""
    return None


@handler("UserPromptSubmit")
def user_prompt_submit(data, root):
    """Save the prompt as the default source; nudge Claude to record a rule; inject task rules by word."""
    return None


@handler("PreToolUse")
def pre_tool_use(data, root):
    """Inject command rules before the matching tool call; remind on a first break, block from the second."""
    return None


@handler("PostToolUse")
def post_tool_use(data, root):
    """Pair a success with an earlier failure of the same task; rescan after files move."""
    return None


@handler("PostToolUseFailure")
def post_tool_use_failure(data, root):
    """Save the failed call (through the secret filter) so its fix can become a rule."""
    return None


@handler("Stop")
def stop(data, root):
    """Refuse to end the turn while a rule-like prompt or a fixed failure went unrecorded."""
    return None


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
    if fn is None:
        return 0
    try:
        root = project_root(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or None)
        out = fn(data, root)
    except Exception as e:  # never break the session
        print("never-say-it-twice: the %s hook failed: %s" % (event, e), file=sys.stderr)
        return 0
    if out:
        stdout.write(json.dumps(out) + "\n")
    return 0
