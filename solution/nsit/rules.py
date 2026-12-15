"""The rule record and the index: one JSON file listing every rule the plugin wrote.

The index is the machine-readable record. Each rule also carries the same facts in the file it
lives in (a comment under a CLAUDE.md line, or frontmatter), so a person or a grader can read them there.
"""

import json
import os
import re

from . import guard as G
from .util import STATE_DIR, clean_text, read_text, sentence

INDEX = STATE_DIR + "/index.json"

UNTIL_KINDS = {
    "branch-merged": "branch `{}` is merged",
    "tag": "tag or release `{}` exists",
    "path-exists": "`{}` exists",
    "path-gone": "`{}` is gone",
    "date": "{} has passed",
}

SOURCE_KINDS = ("prompt", "correction", "failure", "commit", "file", "conversation", "command")


class IndexError_(Exception):
    pass


def new_record(rid, text, why, who, when, source, paths=None, words=None, tools=None,
               until=None, anchors=None, enforce=None, origin="plugin"):
    return {
        "id": rid,
        "text": sentence(clean_text(text)),
        "why": sentence(clean_text(why)) if why else "",
        "who": clean_text(who),
        "when": when,
        "source": source,                     # {"kind": ..., "text": ...}
        "scope": {
            "paths": list(paths or []),       # globs: a .claude/rules file with paths:
            "words": list(words or []),       # prompt words: a store rule
            "tools": list(tools or []),       # [{"tool": "Bash", "pattern": "git push"}]: a store rule
        },
        "until": until,                       # {"kind", "value", "text"} or None
        "anchors": list(anchors or []),
        "enforce": enforce,                   # {"tool", "pattern", "content"?, "block_first", "since"} or None
        "breaks": [],                         # [{"when", "what", "kind"}]
        "status": "active",                   # active | retired | superseded | stale
        "place": None,                        # inline | rules | store
        "file": None,
        "origin": origin,                     # plugin | person (a line a person wrote, adopted)
        "supersedes": None,
        "superseded_by": None,
        "ended": None,                        # {"when", "reason"}
        "fired": {"count": 0, "last": None},
    }


def parse_until(spec, text=None):
    """--until kind:value (checkable) or --until-text (judged at session start)."""
    if spec:
        kind, _, value = spec.partition(":")
        kind = kind.strip().lower()
        value = value.strip()
        if kind not in UNTIL_KINDS or not value:
            raise ValueError("--until takes one of %s, as kind:value" % ", ".join(sorted(UNTIL_KINDS)))
        if kind == "date" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("--until date:YYYY-MM-DD")
        return {"kind": kind, "value": value, "text": clean_text(text) or "until " + UNTIL_KINDS[kind].format(value)}
    if text:
        return {"kind": "text", "value": "", "text": clean_text(text)}
    return None


def scope_label(rec):
    s = rec["scope"]
    parts = []
    if s["paths"]:
        parts.append("files: " + ", ".join(s["paths"]))
    if s["words"]:
        parts.append("prompt words: " + ", ".join(s["words"]))
    if s["tools"]:
        parts.append("before: " + ", ".join("%s %s" % (t["tool"], t["pattern"]) for t in s["tools"]))
    return "; ".join(parts) or "project-wide"


def enforce_label(rec, what=True):
    """How the hooks enforce a rule; what=False leaves out the pattern (the CLAUDE.md comment, which would say the
    rule's own words again)."""
    e = rec.get("enforce")
    if not e:
        return ""
    n = len(rec.get("breaks") or [])
    if e.get("since"):
        how = "blocked since %s" % e["since"]
        how += " (blocks from the first time)" if e.get("block_first") else " after %d breaks" % n
    else:
        how = "reminds on a break (%d so far); blocks from the second" % n
    return "%s: %s" % (enforce_what(e), how) if what else how


def enforce_what(e):
    """What a rule's pattern catches: a command or path, or a line an edit adds."""
    if e.get("frozen"):
        what = "any change to files matching /%s/" % e["frozen"]
        given = e.get("given") or {}
        return what + (", and %s matching /%s/" % (given["tool"], given["pattern"]) if given.get("pattern") else "")
    if e.get("content"):
        what = "%s adding a line matching /%s/" % (e["tool"], e["content"])
        return what + (" in paths matching /%s/" % e["pattern"] if e.get("pattern") else "")
    return "%s matching /%s/" % (e["tool"], e["pattern"])


class Index:
    def __init__(self, root, files):
        self.root = root
        self.files = files
        raw = files.read(INDEX)
        if raw.strip():
            try:
                self.data = json.loads(raw)
            except ValueError as e:
                raise IndexError_("%s is not valid JSON (%s); fix or move it before writing rules" % (INDEX, e))
        else:
            self.data = {"version": 1, "next_id": 1, "rules": {}}

    @property
    def rules(self):
        return self.data["rules"]

    def new_id(self):
        n = int(self.data.get("next_id", 1))
        while "r%d" % n in self.rules:
            n += 1
        self.data["next_id"] = n + 1
        return "r%d" % n

    def get(self, rid):
        return self.rules.get(rid)

    def put(self, rec):
        self.rules[rec["id"]] = rec

    def active(self):
        return [r for r in self.rules.values() if r.get("status") == "active"]

    @property
    def revision(self):
        """Grows by one on every save, so a hook can tell whether anything was kept since a moment."""
        return int(self.data.get("revision", 0))

    def save(self, redactor):
        self.data["revision"] = self.revision + 1
        clean = redactor.obj(self.data)
        self.files.write(INDEX, json.dumps(clean, indent=2, ensure_ascii=False) + "\n")
        G.refresh(self.files, clean["rules"])  # the commit check follows the rules it is built from


def load_last_prompt(root):
    """The prompt the UserPromptSubmit hook saved last, if any: used as a rule's default source."""
    raw = read_text(os.path.join(root, STATE_DIR, ".state", "last-prompt.json"))
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    prompt = data.get("prompt") if isinstance(data, dict) else None
    return prompt if isinstance(prompt, str) and prompt.strip() else None
