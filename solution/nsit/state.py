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


MAX_PROMPT = 1000


def _short(prompt):
    """The prompt as it is saved: long pastes are cut first, then the middle, since a rule often stands at the end."""
    from .capture import CUT, shorten_pastes
    text = shorten_pastes(prompt, MAX_PROMPT)
    if len(text) <= MAX_PROMPT:
        return text
    half = (MAX_PROMPT - len(CUT) - 1) // 2
    return text[:half] + CUT + " " + text.rstrip()[-half:]


def save_last_prompt(root, prompt, session_id, redactor):
    write_json(root, _path(root, "last-prompt.json"),
               {"prompt": _short(redactor.text(prompt)), "when": now_iso(), "session_id": session_id}, redactor)


def last_prompt(root, session_id):
    """This session's last prompt, or "" when the saved one is another session's."""
    data = read_json(_path(root, "last-prompt.json"))
    return str(data.get("prompt") or "") if data.get("session_id") == session_id else ""


ANNOUNCE = "announce.json"


def announce(root, line, redactor):
    """Note a change `nsit` just made, so the PostToolUse hook can show it to the person, not only to Claude.
    The CLI already holds the lock when it writes."""
    import time
    path = _path(root, ANNOUNCE)
    items = read_json(path).get("items") or []
    items.append({"at": time.time(), "text": line})
    write_json(root, path, {"items": items[-10:]}, redactor)


def take_announcements(root, max_age=600):
    """The changes noted since the last call, newest last; the note is used up. Older ones are dropped."""
    path = _path(root, ANNOUNCE)
    if not os.path.exists(path):
        return []
    import time
    from .util import remove_file
    items = read_json(path).get("items") or []
    remove_file(path)
    now = time.time()
    return [str(i.get("text") or "") for i in items if isinstance(i, dict) and now - float(i.get("at") or 0) <= max_age]


def clear_last_prompt(root, session_id, ending):
    """The raw prompt never outlives its session: it goes when its session ends (ending=True), or when another
    session starts (ending=False; a resume or compaction of the same session keeps it)."""
    path = _path(root, "last-prompt.json")
    if not os.path.exists(path):
        return False
    owner = read_json(path).get("session_id")
    if (owner == session_id) != ending:
        return False
    from .util import remove_file
    remove_file(path)
    return True


SEEN = "seen.json"
MAX_SEEN = 500


def note_session(root, session_id, redactor, when=None):
    """Count a session once (a resume or a compaction is the same session), so the plugin can tell which
    rules have not come up in many sessions."""
    from .util import locked
    with locked(root):
        path = _path(root, SEEN)
        items = read_json(path).get("sessions") or []
        if any(s.get("id") == session_id for s in items[-50:]):
            return
        items.append({"id": session_id, "when": when or now_iso()})
        write_json(root, path, {"sessions": items[-MAX_SEEN:]}, redactor)


def seen(root):
    """The sessions counted so far, oldest first: [{id, when}]."""
    return read_json(_path(root, SEEN)).get("sessions") or []


def session(root, session_id):
    return read_json(_path(root, "sessions", _safe(session_id) + ".json"))


def save_session(root, session_id, data, redactor):
    write_json(root, _path(root, "sessions", _safe(session_id) + ".json"), data, redactor)
