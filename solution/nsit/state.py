"""Local session state: the last prompt (a rule's default source) and per-session notes for the hooks.

It lives in .claude/never-say-it-twice/.state/, which its own .gitignore keeps out of git, and every
write passes the secret filter like everything else the plugin keeps.
"""

import json
import os
import re

from .util import STATE_DIR, atomic_write, ensure_gitignore, now_iso, read_text

STATE = STATE_DIR + "/.state"


def _path(root, *parts):
    return os.path.join(root, *STATE.split("/"), *parts)


def _safe(session_id):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_id or "unknown"))[:80] or "unknown"


def read_json(path):
    raw = read_text(path)
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def write_json(root, path, data, redactor):
    ensure_gitignore(root)
    atomic_write(path, json.dumps(redactor.obj(data), indent=2, ensure_ascii=False) + "\n")


def save_last_prompt(root, prompt, session_id, redactor):
    write_json(root, _path(root, "last-prompt.json"),
               {"prompt": prompt[:1000], "when": now_iso(), "session_id": session_id}, redactor)


def session(root, session_id):
    return read_json(_path(root, "sessions", _safe(session_id) + ".json"))


def save_session(root, session_id, data, redactor):
    write_json(root, _path(root, "sessions", _safe(session_id) + ".json"), data, redactor)
