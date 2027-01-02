"""The rule records: one JSON file per rule, in .claude/never-say-it-twice/records/<id>.json.

A record is the machine-readable side of a rule. Each rule also carries the same facts in the file it
lives in (a comment under a CLAUDE.md line, or frontmatter), so a person or a grader can read them there.

There is no shared index: every run reads the records, so two people can keep, change or retire
different rules on their own branches and merge without a conflict. A new rule's id is a few of its
words plus three random letters (no-db-reset-k4f), so ids from two branches never clash. Projects
from before keep their r1, r2 ids; their old index.json is converted the first time it is read.
"""

import hashlib
import json
import os
import re

from .util import (PLACEHOLDER, RULES_DIR, STATE_DIR, atomic_write, clean_text, one_line, read_text, real_rel,
                   sentence)

RECORDS = STATE_DIR + "/records"
OLD_INDEX = STATE_DIR + "/index.json"
OLD_INDEX_KEPT = STATE_DIR + "/index-before-rule-files"  # + .json, or -2.json when one is already there

ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")   # r7 (before rule files) or no-db-reset-k4f
OLD_ID = re.compile(r"r\d+")
COMMENT_RE = re.compile(r"^\s*<!--\s*nsit:([a-z0-9]+(?:-[a-z0-9]+)*)(?![\w-]).*-->\s*$")
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"     # no 0/o, 1/l/i: an id is read and typed
ID_WORDS, ID_CHARS, WORD_CHARS = 5, 32, 14
SHORT_ID = re.compile(r"-([%s]{3})$" % LETTERS)


def short_id(rid):
    """The random letters of an id (no-db-reset-k4f -> k4f), used in the CLAUDE.md comment: the whole id there says
    the rule's words a second time, so a search finds the rule twice. An old r7 stays r7."""
    m = SHORT_ID.search(rid or "")
    return m.group(1) if m else rid


def names(comment, rec):
    """Whether a rule's comment line belongs to this record: by its whole id (comments from before short ids), or by
    its short id and time, as two branches can draw the same letters."""
    m = COMMENT_RE.match(comment)
    if not m:
        return False
    return m.group(1) == rec["id"] or (m.group(1) == short_id(rec["id"]) and "| when: %s " % rec.get("when") in comment)


def _letter():
    import secrets  # here, not at the top: only a new rule needs one
    return secrets.choice(LETTERS)


_NO = re.compile(r"^\s*(?:never|don['\u2019]?t|do\s+not)\b", re.I)
_SMALL = {"a", "an", "the", "to", "of", "for", "in", "on", "at", "by", "with", "and", "or", "is", "are", "be", "it",
          "its", "this", "that", "our", "we", "you", "your", "any", "all", "from", "into", "as", "so", "than", "then",
          "always", "every", "each", "instead", "please", "must", "should", "here", "project"}

UNTIL_KINDS = {
    "branch-merged": "branch `{}` is merged",
    "tag": "tag or release `{}` exists",
    "path-exists": "`{}` exists",
    "path-gone": "`{}` is gone",
    "date": "{} has passed",
}

RELAYED_BY = ", relayed by "  # "Dana, finance, relayed by Sam": Dana asked for the rule, Sam typed it
_TYPING = {"the user", "user", "the person", "me"}  # no one else, so nothing to show


def asked_by(rec):
    """"Asked by Dana, finance." for a rule passed on from someone else, else "". Claude Code strips a rule's comment
    and front matter before Claude reads the file, so this goes with the rule's own words. The person typing isn't
    named there: that would cost context on every rule."""
    name, relayed, _ = one_line(rec.get("who")).partition(RELAYED_BY)
    return "Asked by " + sentence(name) if relayed and name.lower() not in _TYPING else ""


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


def id_words(text, redactor=None):
    """The readable part of a new id: a few words of the rule, small words left out ("Never ..." starts "no").

    An id is a name: the secret filter can't take a value back out of it once it is in a file name, a comment
    and git. So it is made from the filtered text, and only of plain words: letters only, none longer than 14.
    A token, a hash or a random-looking value is never one of them."""
    text = clean_text(text)
    if redactor is not None:
        text = redactor.text(text).replace(PLACEHOLDER, " ")
    text = _NO.sub("no ", text.lower(), count=1)
    out = []
    for word in re.split(r"[^a-z0-9]+", text):
        if (not word.isalpha() or len(word) > WORD_CHARS or word in _SMALL or len(out) >= ID_WORDS
                or len("-".join(out + [word])) > ID_CHARS):
            continue
        if redactor is not None and redactor.text(word) != word:
            continue
        out.append(word)
    return "-".join(out) or "rule"


def record_path(rid):
    return "%s/%s.json" % (RECORDS, rid)


def order(rec):
    """Oldest first; rules from before rule files by their number."""
    rid = rec.get("id") or ""
    return (str(rec.get("when") or ""), int(rid[1:]) if OLD_ID.fullmatch(rid) else 0, rid)


def _own_place(rec):
    """Put right a record that says its rule lives where nsit never puts one: a record comes with the repo, and nsit
    deletes and rewrites the file it names. A folder, task or moment rule has a file of its own, named by its id."""
    folder = {"rules": RULES_DIR, "store": STATE_DIR + "/store"}.get(str(rec.get("place")))
    if not folder:
        rec["place"] = "inline" if rec.get("file") else rec.get("place")
        return
    ids = [i for i in (rec["id"], rec.get("was")) if isinstance(i, str) and ID_RE.fullmatch(i)]
    named = r"%s/(?:%s)(?:-[a-z0-9-]+)?\.md" % (re.escape(folder), "|".join(map(re.escape, ids)))
    if not re.fullmatch(named, str(rec.get("file"))):
        rec["file"] = "%s/%s.md" % (folder, rec["id"])


def _dump(rec):
    return json.dumps(rec, indent=2, ensure_ascii=False) + "\n"


def _parse(where, raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as e:
        if "<<<<<<<" in raw:
            raise IndexError_("%s has git conflict markers: two branches changed this rule. Keep one side, "
                              "then make sure it is valid JSON" % where)
        raise IndexError_("%s is not valid JSON (%s); fix or move it before writing rules" % (where, e))
    if not isinstance(data, dict):
        raise IndexError_("%s holds no rule record; fix or move it before writing rules" % where)
    return data


def _pattern_parts(part):
    return {k: v for k, v in part.items() if k != "since"} if isinstance(part, dict) else part


class Index:
    """Every rule's record, read from the records folder each time.

    A record that can't be read stops `nsit`, which would write beside it. A hook passes skip_broken: it goes on with
    the others, so their blocks hold, and finds what was wrong in broken."""

    def __init__(self, root, files, skip_broken=False):
        self.root = root
        self.files = files
        self.broken = {}  # {the file: what is wrong with it}
        skip = Exception if skip_broken else ()
        self.converted = None
        try:
            self.converted = convert_once(root)
        except skip as e:
            self.broken[OLD_INDEX] = str(e)
        self._raw, recs = {}, []
        for name in files.listdir(RECORDS):
            rid = name[:-5]
            if not name.endswith(".json") or not ID_RE.fullmatch(rid):
                continue
            try:
                raw = files.read(record_path(rid))
                if not raw.strip():
                    continue
                rec = _parse(record_path(rid), raw)
            except skip as e:
                self.broken[record_path(rid)] = str(e)
                continue
            rec["id"] = rid  # the file name is the id
            self._raw[rid] = raw
            recs.append(rec)
        if not self.converted and (self.broken.get(OLD_INDEX) or not convertible(root)):  # its blocks still hold
            try:
                old = _parse(OLD_INDEX, files.read(OLD_INDEX) or "{}").get("rules")
            except skip as e:
                old = self.broken[OLD_INDEX] = str(e)
            if isinstance(old, dict):
                self.broken.pop(OLD_INDEX, None)  # not converted, but read
            recs += [dict(rec, id=rid) for rid, rec in (old if isinstance(old, dict) else {}).items()
                     if isinstance(rec, dict) and ID_RE.fullmatch(rid) and rid not in self._raw]
        for rec in recs:
            _own_place(rec)
        self.rules = {rec["id"]: rec for rec in sorted(recs, key=order)}

    def new_id(self, text=""):
        from .redact import Redactor
        redactor = Redactor(self.root)
        words = id_words(text, redactor)
        taken = {short_id(r) for r in self.rules}
        for _ in range(200):
            rid = "%s-%s" % (words, "".join(_letter() for _ in range(3)))
            if short_id(rid) not in taken and not self.files.exists(record_path(rid)) and redactor.text(rid) == rid:
                return rid
        raise IndexError_("no free id for %r" % words)

    def get(self, rid):
        return self.rules.get(rid)

    def with_short(self, short):
        """The rules whose id ends in these letters: one, unless two branches drew the same."""
        return [r for r in self.rules.values() if short_id(r["id"]) == short]

    def of_comment(self, line):
        """The rule a comment line belongs to, or None. Its letters alone will do when only one rule has them."""
        found = next((r for r in self.rules.values() if names(line, r)), None)
        m = COMMENT_RE.match(line)
        same = self.with_short(m.group(1)) if m and not found else []
        return same[0] if len(same) == 1 else found

    def drop(self, rec, error):
        """Leave out a record that turned out not to be one, so it isn't used or written back."""
        self.broken[record_path(rec["id"])] = "%s holds no rule record that nsit can use (%s: %s)" % (
            record_path(rec["id"]), type(error).__name__, error)
        self.rules.pop(rec["id"], None)

    def put(self, rec):
        self.rules[rec["id"]] = rec

    def active(self):
        return [r for r in self.rules.values() if r.get("status") == "active"]

    @property
    def revision(self):
        """Changes whenever a record does, so a hook can tell whether anything was kept since a moment. A rule the
        hooks offered for a generated file is left out as long as it stands as it was added: it answers nothing the
        person said, and no failure."""
        h = hashlib.sha1()
        for rid in sorted(self._raw):
            rec = self.rules.get(rid) or {}
            if of_command(rec) and rec.get("status") == "active" \
                    and not rec.get("breaks") and not rec.get("enforce"):
                continue
            h.update(("%s\0%s\0" % (rid, self._raw[rid])).encode("utf-8"))
        return h.hexdigest()[:12]

    def as_saved(self):
        """Every rule as the last save wrote it, after the secret filter: {id: record}."""
        return {rid: dict(_parse(record_path(rid), raw), id=rid) for rid, raw in self._raw.items()}

    def save(self, redactor):
        """Write each record that changed, and only those: a record nobody touched stays as it is in git."""
        clean = {}
        for rid, rec in self.rules.items():
            clean[rid] = redactor.obj(rec)
            was = json.loads(self._raw[rid]) if rid in self._raw else {}
            for key in ("enforce", "scope"):  # what it blocks, and where
                if was.get(key) and _pattern_parts(was[key]) == _pattern_parts(rec.get(key)):
                    clean[rid][key] = redactor.kept(rec[key])
            text = _dump(clean[rid])
            if self._raw.get(rid) != text:
                self.files.write(record_path(rid), text)
                self._raw[rid] = text
        from . import guard as G  # here, as most hooks write no rule
        G.refresh(self.files, clean)  # the commit check is written once a rule has a pattern


def of_command(rec):
    """True for a rule the hooks offered for a generated file. A record comes with the repo, so its source may be odd."""
    source = (rec or {}).get("source")
    return isinstance(source, dict) and source.get("kind") == "command"


def scope_paths(rec):
    """The paths a record's rule is about, [] when it has none or they are odd."""
    scope = rec.get("scope")
    paths = scope.get("paths") if isinstance(scope, dict) else None
    return paths if isinstance(paths, list) else []


def made_file(rec):
    """The file a generated-file rule is about, or None for any other rule. Two such rules about different files say
    nearly the same words, and both are needed."""
    return (scope_paths(rec) or [None])[0] if of_command(rec) else None


def convertible(root):
    """False when converting would write outside the project, through a link."""
    return None not in (real_rel(root, OLD_INDEX), real_rel(root, RECORDS), real_rel(root, STATE_DIR + "/.state"))


def convert_once(root):
    """Convert an old shared index if there is one. The note is kept for the person, so the next hook shows it
    whichever command or hook converted. Returns the note, or None."""
    if not os.path.isfile(os.path.join(root, *OLD_INDEX.split("/"))) or not convertible(root):
        return None
    note = convert(root)
    if note:
        from . import state
        from .redact import Redactor
        state.announce(root, note, Redactor(root))
    return note


def convert(root):
    """Move each rule of the old shared index into its own record file, once. Nothing is dropped: a rule whose
    id already has a record with other contents (an old branch merged in after converting) gets a new id. The
    old index is kept beside the records. Safe to run twice at once: both write the same files. Returns a note
    for the person, or None."""
    old = os.path.join(root, *OLD_INDEX.split("/"))
    raw = read_text(old)
    if not raw.strip():
        return None
    data = _parse(OLD_INDEX, raw)
    rules = data.get("rules")
    if not isinstance(rules, dict):
        raise IndexError_("%s has no rules list; fix or move it before writing rules" % OLD_INDEX)
    folder = os.path.join(root, *RECORDS.split("/"))
    taken = set(n[:-5] for n in os.listdir(folder)) if os.path.isdir(folder) else set()
    moved, renamed = 0, []
    for rid, rec in rules.items():
        if not isinstance(rec, dict) or not ID_RE.fullmatch(str(rid)):
            continue
        rec = dict(rec, id=rid)
        path = os.path.join(folder, rid + ".json")
        have = read_text(path)
        if have.strip():
            try:
                if json.loads(have) == rec:
                    continue
            except ValueError:
                pass
            words = id_words(rec.get("text"))
            new = rid
            while new in taken:
                new = "%s-%s" % (words, "".join(_letter() for _ in range(3)))
            renamed.append((rid, new))
            rec = dict(rec, id=new, was=rid)
            path = os.path.join(folder, new + ".json")
        taken.add(rec["id"])
        atomic_write(path, _dump(rec))
        moved += 1
    kept, n = os.path.join(root, *OLD_INDEX_KEPT.split("/")) + ".json", 1
    while os.path.exists(kept):
        n += 1
        kept = "%s-%d.json" % (os.path.join(root, *OLD_INDEX_KEPT.split("/")), n)
    try:
        os.replace(old, kept)
    except FileNotFoundError:  # another hook converted it at the same moment
        return None
    note = ("each kept rule now has its own file (%d moved to %s/), so rules kept on two "
            "branches no longer clash. The old index is in %s; delete it once the rules look right, and commit "
            "the change." % (moved, RECORDS, os.path.relpath(kept, root).replace(os.sep, "/")))
    for rid, new in renamed:
        note += (" Two different rules were both %s: the one from the old index is now %s, so check its file."
                 % (rid, new))
    return note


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
