"""Where rules live, and the code that writes them there.

- inline: a list line in CLAUDE.md (or another instruction file), with a block HTML comment under it
  holding who, when and source. Claude Code strips block comments before Claude reads the file.
- rules:  one file in .claude/rules/never-say-it-twice/ with a `paths:` field, so Claude Code loads
  it only when Claude works with a matching file. A project-wide rule goes there too, without that
  field (so it loads in every session), when a new CLAUDE.md would switch off the project's AGENTS.md.
- store:  one file in .claude/never-say-it-twice/store/. Claude Code never loads it; the plugin's
  hooks inject it when its prompt words or tool pattern match.

A private rule has the same places in a private/ folder that git ignores, or is a line in CLAUDE.local.md.

All writes go through Files, which buffers them so a command writes everything or nothing,
and --dry-run can show the change without making it.
"""

import json
import os
import re

from . import rules as R
from .capture import shorten_pastes
from .util import (PRIVATE_RULES, PRIVATE_STATE, RULES_DIR, STATE_DIR, NotUtf8, Outside, atomic_write, changed, git,
                   is_utf8, now_iso, one_line, once_a_run, person, read_text, real_rel, remove_file, sentence, slugify, through_link, walk)

STORE_DIR = STATE_DIR + "/store"
ARCHIVE = STATE_DIR + "/archive.md"
ATTRIBUTES = STATE_DIR + "/.gitattributes"
ATTRIBUTES_TEXT = ("# never-say-it-twice: the archive only grows, so a merge keeps the entries of both sides\n"
                   "# (git's built-in union merge: no setup on any computer).\n"
                   "archive.md merge=union\n")
PRIVATE_ARCHIVE = PRIVATE_STATE + "/archive.md"
IGNORE_ALL = "# never-say-it-twice: one person's own rules. Nothing in this folder is committed.\n*\n"

SECTION = "## Agreed rules"
SECTION_NOTE = (
    "<!-- Kept by the never-say-it-twice plugin. Each rule gives its reason; the comment under it says who "
    "said it, when, and where it came from. Change these through the plugin so the record stays true. -->"
)
COMMENT_RE = R.COMMENT_RE
HEADING_RE = re.compile(r"^#{1,2}\s")
LIST_MARK_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
WRAPS_FROM = 50   # a line shorter than this was ended by the person, not wrapped
WRAPS_AT = 72     # the narrowest width files are usually wrapped at
BULLET_RE = re.compile(r"^\s*[\u2022\u2023\u25e6\u25aa]")  # typed bullets, which Markdown doesn't read as a list
# A line that ends like this has more to come on the next one, however short it is.
UNFINISHED_RE = re.compile(r"(?:,|\b(?:a|an|the|and|or|but|so|to|of|in|on|at|by|for|with|from|into|as|than|that|which|when|if))$", re.I)
CLAUDE_MDS = ("CLAUDE.md", "CLAUDE.local.md")
PRUNE = {".git", "node_modules", "vendor", ".venv", "venv", "dist", "build", "target", "__pycache__", ".next"}


class Files:
    """Buffered file access relative to the project root."""

    def __init__(self, root):
        self.root = root
        self.pending = {}

    def _abs(self, relpath):
        return os.path.join(self.root, *relpath.split("/"))

    def read(self, relpath):
        if relpath in self.pending:
            return self.pending[relpath] or ""
        return read_text(self._abs(relpath))

    def exists(self, relpath):
        if relpath in self.pending:
            return self.pending[relpath] is not None
        return os.path.exists(self._abs(relpath))

    def write(self, relpath, text):
        for folder in (PRIVATE_STATE, PRIVATE_RULES):  # git ignores it before anything is in there
            if relpath.startswith(folder + "/") and self.read(folder + "/.gitignore") != IGNORE_ALL:
                self.pending[folder + "/.gitignore"] = IGNORE_ALL
        self.pending[relpath] = text

    def listdir(self, relpath):
        """The names in a folder, as they will be once the pending writes land."""
        prefix = relpath.rstrip("/") + "/"
        try:
            names = set(os.listdir(self._abs(relpath)))
        except OSError:
            names = set()
        for path, text in self.pending.items():
            name = path[len(prefix):] if path.startswith(prefix) else ""
            if name and "/" not in name:
                (names.add if text is not None else names.discard)(name)
        return sorted(names)

    def delete(self, relpath):
        self.pending[relpath] = None

    def inside(self, relpath):
        """False when the file is really outside the project: behind a link, or a path that climbs out. In the
        plugin's own two folders a link to another place in the project counts too: the files there aren't its own."""
        real = real_rel(self.root, self._abs(relpath))
        if real is None or not relpath.startswith((STATE_DIR + "/", RULES_DIR + "/")):
            return real is not None
        own = relpath[relpath.index("/never-say-it-twice/"):]
        return os.path.normcase("/" + real).endswith(os.path.normcase(own))

    def writable(self, relpath):
        """False when the file is outside the project, or isn't saved as UTF-8, so writing it would damage it."""
        return self.inside(relpath) and is_utf8(self._abs(relpath))

    def require(self, relpath):
        """Raise when the file can't be written."""
        if not self.inside(relpath):
            raise Outside("%s is a link, or outside this project once links are followed, so nsit doesn't write to it. "
                          "Nothing was changed." % relpath)
        if not self.writable(relpath):
            raise NotUtf8("%s is not saved as UTF-8, so writing to it would damage its text. Nothing was changed. "
                          "Ask the person to save it as UTF-8, then run this again." % relpath)

    def check(self):
        """Raise, before anything is written, when a pending write would damage a file or land outside the project."""
        for relpath, text in self.pending.items():
            if text is not None or not self.inside(relpath):
                self.require(relpath)

    def commit(self):
        self.check()
        for relpath, text in self.pending.items():
            if text is None:
                remove_file(self._abs(relpath))
            else:  # through a link (CLAUDE.md -> AGENTS.md), not over it
                atomic_write(self._abs(through_link(self.root, relpath)), text)
            changed(self.root, relpath)
        self.pending = {}


class Change:
    def __init__(self, path, action, before=(), after=()):
        self.path = path
        self.action = action
        self.before = list(before)
        self.after = list(after)


def _split(text):
    nl = "\r\n" if "\r\n" in text else "\n"
    return text.splitlines(), nl


def _join(lines, nl):
    return nl.join(lines).rstrip("\r\n") + nl if lines else ""


# ---------- rendering ----------

def source_text(src):
    if not src:
        return "not recorded"
    kind = src.get("kind") or "prompt"
    text = shorten_pastes(one_line(src.get("text")), 240)
    if len(text) > 240:
        text = text[:237] + "..."
    if kind in ("prompt", "correction"):
        return '%s "%s"' % (kind, text)
    if kind == "failure":
        return "learned from a failed command: %s" % text
    return "%s: %s" % (kind, text)


def applies_text(rec):
    """Where a rule with no folder, task or moment applies: the folder its CLAUDE.md is loaded for. A file rule
    says the same with paths: or triggers:, so a reader sees the scope of every rule where it is written."""
    path = (rec.get("file") or "CLAUDE.md").replace(os.sep, "/")
    folder = os.path.dirname(path).strip("/")
    if folder in ("", ".", RULES_DIR, PRIVATE_RULES):
        return "the whole project, in every session"
    if os.path.basename(path) not in CLAUDE_MDS:  # a file that a CLAUDE.md imports, maybe one of another folder
        return "every session that loads %s" % path
    return "work in %s/, whose CLAUDE.md Claude Code loads there" % folder


def meta_items(rec):
    """The bookkeeping shown next to a rule, as (key, value) pairs."""
    items = [("who", rec["who"]), ("when", rec["when"]), ("source", source_text(rec.get("source")))]
    scope = rec.get("scope") or {}
    if not (scope.get("paths") or scope.get("words") or scope.get("tools")):
        items.append(("applies", applies_text(rec)))
    if rec.get("until"):
        items.append(("until", rec["until"]["text"]))
    if rec.get("anchors"):
        items.append(("anchors", ", ".join(rec["anchors"])))
    if rec.get("enforce"):
        items.append(("enforced", R.enforce_label(rec)))
    elif rec.get("breaks"):
        items.append(("breaks", str(len(rec["breaks"]))))
    sup = rec.get("supersedes")
    if sup:
        items.append(("replaces", sup.get("id") or sup.get("ref") or ""))
    if rec.get("updates"):
        last = rec["updates"][-1]
        items.append(("updated", "%s: %s -> %s" % (last["when"][:10], last["from"], last["to"])))
    return items


SOURCE_KINDS_SAID = {"prompt": "the person's words", "correction": "a correction", "failure": "a failed command",
                     "commit": "a commit", "file": "a line a person wrote", "conversation": "the conversation",
                     "command": "a command that rewrote a file"}


def comment_line(rec):
    # The source by its kind only: its words are in the rule's record (`nsit show`). Quoted here, they said the rule's
    # key words a second time in CLAUDE.md ("we're on 2-space indent now" under "Indent with 2 spaces"), read in
    # every session.
    # The same for what repeats the rule's own words: its anchors, its pattern, an update's old and new text, and the
    # readable part of an id, its own or the one it replaced.
    kind = (rec.get("source") or {}).get("kind") or "prompt"
    shown = {
        "source": "%s (nsit show %s)" % (SOURCE_KINDS_SAID.get(kind, kind), R.short_id(rec["id"])),
        "enforced": R.enforce_label(rec, what=False),
        "updated": (rec.get("updates") or [{}])[-1].get("when", "")[:10],
    }
    if (rec.get("supersedes") or {}).get("id"):
        shown["replaces"] = R.short_id(rec["supersedes"]["id"])
    items = [(k, shown.get(k, v)) for k, v in meta_items(rec) if k != "anchors"]
    if rec.get("origin") == "person" and rec.get("why") and rec["why"] not in rec["text"]:
        items = [("why", rec["why"])] + items  # a person's line keeps their words; the reason given later goes here
    body = " | ".join(["nsit:" + R.short_id(rec["id"])] + ["%s: %s" % kv for kv in items])
    return "<!-- %s -->" % one_line(body).replace("-->", "->")


def rule_line(rec):
    line = "- " + rec["text"]
    if rec.get("why"):
        line += " Why: " + rec["why"]
    asked = R.asked_by(rec)
    return line + " " + asked if asked else line


def _jd(value):
    return json.dumps(value, ensure_ascii=False)


def render_file(rec, kind):
    lines = ["---"]
    if kind == "rules" and rec["scope"]["paths"]:  # an empty field could keep a project-wide rule from loading
        lines.append("paths:")
        lines += ["  - " + _jd(p) for p in rec["scope"]["paths"]]
    lines.append("nsit-id: " + _jd(rec["id"]))
    for key, value in meta_items(rec):
        lines.append("%s: %s" % (key, _jd(value)))
    lines.append("status: " + _jd(rec["status"]))
    if kind == "store":
        lines.append("triggers:")
        lines.append("  words: " + _jd(rec["scope"]["words"]))
        lines.append("  tools: " + _jd(["%s: %s" % (t["tool"], t["pattern"]) for t in rec["scope"]["tools"]]))
    lines += ["---", "", rec["text"]]
    if rec.get("why"):
        lines += ["", "Why: " + rec["why"]]
    if R.asked_by(rec):
        lines += ["", R.asked_by(rec)]
    return "\n".join(lines) + "\n"


def store_body(rec):
    """What a hook injects for a store rule."""
    out = rec["text"]
    if rec.get("why"):
        out += " Why: " + rec["why"]
    return out


# ---------- finding things ----------

def claude_md_target(files):
    """The CLAUDE.md for project-wide rules, or None when it is a link to a file outside the project, or when creating
    one would switch off an AGENTS.md: Claude Code reads those, in subfolders too, only while the project has no
    CLAUDE.md."""
    for cand in ("CLAUDE.md", ".claude/CLAUDE.md"):
        outside = not files.inside(cand)
        if files.exists(cand) or outside and os.path.islink(os.path.join(files.root, cand)):  # its target may be missing here
            return None if outside else cand
    return None if any(os.path.basename(f) == "AGENTS.md" for f in _claude_mds(files.root)) else "CLAUDE.md"


def is_private(root, path):
    """True for a file that is one person's own: a CLAUDE.local.md, or one in the plugin's private folders. What nsit
    keeps about its lines is private too. A link to a shared file is shared. Asked for every line of a file, so each
    file is looked up once a run."""
    real = once_a_run(("real path", root, path), lambda: real_rel(root, path)) or ""
    return os.path.basename(real).lower() == "claude.local.md" or real.startswith((PRIVATE_STATE + "/", PRIVATE_RULES + "/"))


def find_comment(lines, rec):
    """The line of a rule's comment. One with its letters but another time (edited by hand) is still its own when the
    line above says the rule; otherwise it may be a rule from another branch that drew the same letters."""
    ci = next((i for i, line in enumerate(lines) if R.names(line, rec)), None)
    if ci is not None:
        return ci
    for i, line in enumerate(lines):
        m = COMMENT_RE.match(line)
        if m and m.group(1) == R.short_id(rec["id"]):
            li = rule_line_above(lines, i)
            if li is not None and strip_mark(lines[li]).startswith(rec["text"]):
                return i
    return None


def rule_line_above(lines, ci):
    """The rule line a comment belongs to: the nearest non-blank, non-comment line above it."""
    i = ci - 1
    while i >= 0 and (not lines[i].strip() or COMMENT_RE.match(lines[i])):
        if COMMENT_RE.match(lines[i]):
            return None
        i -= 1
    return i if i >= 0 else None


def comment_below(lines, i):
    """The nsit id in the comment right under line i, if there is one."""
    if i + 1 < len(lines):
        m = COMMENT_RE.match(lines[i + 1])
        if m:
            return m.group(1)
    return None


HEADING_RE = re.compile(r"^\s{0,3}#{1,6}(?:\s|$)")
FENCE_RE = re.compile(r"^\s{0,3}(?:```|~~~)")
TABLE_RULE_RE = re.compile(r"^\s*\|?\s*:?-{3,}")


def not_a_rule(lines, i):
    """What line i is when it can't be a rule (a heading, a code fence, front matter, a comment), else None.

    A line a person points at by FILE:LINE gets adopted as a rule; a wrong number must fail, not turn
    `# CLAUDE.md` into one."""
    line = lines[i]
    if lines and lines[0].strip() == "---":
        end = next((k for k in range(1, len(lines)) if lines[k].strip() == "---"), None)
        if end is not None and i <= end:
            return "the file's front matter"
    if HEADING_RE.match(line):
        return "a heading"
    if FENCE_RE.match(line):  # a line inside a code block can be retired in a tidy-up: only the fence itself is refused
        return "a code fence"
    if line.strip().startswith("<!--"):
        return "a comment"
    if TABLE_RULE_RE.match(line) and set(line.strip()) <= set("|-: "):
        return "a table border"
    return None


def strip_mark(line):
    return LIST_MARK_RE.sub("", line.strip(), count=1).strip()


IMPORT_RE = re.compile(r"(?:^|\s)@((?:\\ |[^\s\\])+)")
CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")
IMPORT_DEPTH = 4  # hops, as in Claude Code
REPORT_START = "<!-- nsit report:"


def _imports(text):
    """The paths a file imports with `@path`, read as Claude Code does: not in code or in a comment."""
    if "@" not in text:
        return []
    kept, at = [], 0
    while True:  # not a regex: a text with many unclosed comments would take it seconds
        start = text.find("<!--", at)
        end = text.find("-->", start) if start >= 0 else -1
        if end < 0:
            break
        kept.append(text[at:start])
        at = end + 3
    out, in_fence = [], False
    for line in " ".join(kept + [text[at:]]).splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
        elif not in_fence and "@" in line:
            out += [m.replace("\\ ", " ") for m in IMPORT_RE.findall(CODE_SPAN_RE.sub(" ", line))]
    return out


def _imported(root, by, target):
    """The markdown file in the project that `@target` in the file `by` names, or None. A README is written for
    people and a dependency's file by others: a tidy-up must not take lines out of those."""
    if target.startswith("~") or "\0" in target:  # a zero byte: the file isn't UTF-8
        return None
    top, target = os.path.realpath(root), target.split("#")[0]
    inside = tuple(os.path.normcase(t) + os.sep for t in (os.path.abspath(root), top))
    for name in (target, target.rstrip(".,;:!?)")):
        path = os.path.abspath(os.path.join(root, os.path.dirname(by), name))
        if not os.path.normcase(path).startswith(inside):  # before the disk is asked: it may be another machine's
            continue
        path = os.path.realpath(path)
        if not path.startswith(top + os.sep) or not os.path.isfile(path):
            continue
        rel = os.path.relpath(path, top).replace(os.sep, "/")
        base = rel.rsplit("/", 1)[-1].lower()
        if (not base.endswith(".md") or base == "readme.md" or PRUNE & set(rel.split("/")) or
                rel.startswith((STATE_DIR + "/", RULES_DIR + "/")) or read_text(path).startswith(REPORT_START)):
            return None
        return rel
    return None


def loaded_for(root):
    """{file: the folder it is loaded for ("" is the whole project)} for each CLAUDE.md, or AGENTS.md read in its
    place, and what it imports."""
    return once_a_run(("loaded for", root), lambda: _loaded_for(root, _claude_mds(root)))


def _both(a, b):
    """The folder that holds two others: what a file loaded for both of them is loaded for."""
    return os.path.commonpath([a, b]).replace(os.sep, "/") if a and b else ""


def _loaded_for(root, claude_mds):
    folders, names = {}, {}  # names, by real path: CLAUDE.md may be a link to the file another one imports
    for f in claude_mds:  # a second link to a file is left out: its lines are no duplicates, and there is one to change
        folder = "" if f.startswith(".claude/") else os.path.dirname(f)
        first = names.setdefault(through_link(root, f), f)
        folders[first] = _both(folders[first], folder) if first in folders else folder
    todo = [(f, 0) for f in folders]
    depths = dict(todo)
    for by, depth in todo:  # grows as imports are found
        if depth == IMPORT_DEPTH:
            continue
        for target in _imports(read_text(os.path.join(root, by))):
            path = _imported(root, by, target)
            if not path:
                continue
            f = names.setdefault(path, path)
            folder = "" if f.startswith(".claude/") else folders[by]  # a rules file loads without the import too
            if f in folders:  # loaded for both: for the folder that holds the two
                folder = _both(folders[f], folder)
            if folder != folders.get(f) or depth + 1 < depths[f]:
                folders[f], depths[f] = folder, min(depth + 1, depths.get(f, IMPORT_DEPTH))
                todo.append((f, depths[f]))
    return folders


def instruction_files(root):
    """Every instruction file a person might have written: CLAUDE.md at any depth (or AGENTS.md, where Claude Code
    reads that instead), the markdown files in the project that it imports (`@AGENTS.md`), and .claude/rules/."""
    found = list(loaded_for(root))
    return found + [f for f in _rules_files(root) if f not in found]


def is_instruction_file(root, path):
    """True for a file Claude Code loads as instructions, judged by what it really is after links are followed, or one
    that will be when it is created: a CLAUDE.md, an AGENTS.md, a file in .claude/rules/, or one a CLAUDE.md imports.
    Without root, only the name is known."""
    rel = real_rel(root, path) if root else os.path.normpath(path).replace(os.sep, "/")
    if rel is None:
        return False
    if rel.startswith(".claude/rules/") or os.path.basename(rel) in CLAUDE_MDS + ("AGENTS.md",):
        return not PRUNE & set(rel.split("/"))
    return bool(root) and rel in [real_rel(root, f) for f in instruction_files(root)]


def _claude_mds(root):
    """Every CLAUDE.md, and every AGENTS.md that Claude Code reads by itself: while the project has no CLAUDE.md, and
    in a subfolder that has none of its own. A CLAUDE.local.md switches them off too, but only for the person whose
    it is, so they still count as the project's."""
    found = []
    for cand in CLAUDE_MDS + (".claude/CLAUDE.md",):
        if os.path.isfile(os.path.join(root, cand)):
            found.append(cand)
    agents = "CLAUDE.md" not in found and ".claude/CLAUDE.md" not in found
    if agents:
        found += [f for f in ("AGENTS.md", ".claude/AGENTS.md") if os.path.isfile(os.path.join(root, f))]
    base = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in walk(root):
        depth = dirpath.rstrip(os.sep).count(os.sep) - base
        dirnames[:] = [] if depth >= 5 else sorted(d for d in dirnames if d not in PRUNE and d != ".claude")
        if dirpath == root:
            continue
        names = [name for name in CLAUDE_MDS if name in filenames]
        if (agents and "AGENTS.md" in filenames and "CLAUDE.md" not in names and
                not os.path.isfile(os.path.join(dirpath, ".claude", "CLAUDE.md"))):
            names.append("AGENTS.md")
        found += [os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/") for name in names]
    return found


def _rules_files(root):
    found = []
    rules_root = os.path.join(root, ".claude", "rules")
    ours = os.path.join(root, *RULES_DIR.split("/"))
    for dirpath, dirnames, filenames in os.walk(rules_root):
        if os.path.abspath(dirpath).startswith(os.path.abspath(ours)):
            dirnames[:] = []
            continue
        for name in sorted(filenames):
            if name.endswith(".md"):
                found.append(os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/"))
    return found


def human_lines(root, files):
    """(ref, text, file) for each instruction-like line a person wrote, i.e. one without an nsit comment."""
    out = []
    for f in instruction_files(root):
        lines, _ = _split(files.read(f))
        in_fence = False
        start = 0
        if lines and lines[0].strip() == "---":
            for j in range(1, len(lines)):
                if lines[j].strip() == "---":
                    start = j + 1
                    break
        for i in range(start, len(lines)):
            s = lines[i].strip()
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence or not s or s.startswith(("#", "<!--", "|", ">")) or COMMENT_RE.match(s):
                continue
            if comment_below(lines, i):
                continue
            text = strip_mark(s)
            if len(text) >= 12:
                out.append(("%s:%d" % (f, i + 1), text, f))
    return out


def _goes_on(lines, i):
    """True when line i continues the sentence or list item above it, because the file wraps its lines."""
    line, prev = lines[i], lines[i - 1].strip() if i else ""
    if not line.strip() or not prev or LIST_MARK_RE.match(line) or BULLET_RE.match(line):
        return False
    if not_a_rule(lines, i) or not_a_rule(lines, i - 1):
        return False
    if prev.startswith(("|", ">")) or line.strip().startswith(("|", ">")):
        return False
    if line[0] in " \t":
        return True
    # Unindented, it may be a line of its own: one rule per line, with no bullets.
    if UNFINISHED_RE.search(prev):
        return True
    if line[0].islower():
        return len(prev) >= WRAPS_FROM
    if re.search(r"[.!?:][\"')*`]*$", prev):
        return False
    # A wrapped line breaks where its next word (or code span) no longer fits; a line of its own ends where it ends.
    word = re.match(r"`[^`]*`\S*|\S+", line).group(0)
    return len(prev) + 1 + len(word) > max(WRAPS_AT, len(line))


def human_items(root, files):
    """human_lines with wrapped lines read as one: (ref of the first line, whole text, file, last line number).

    A line kept as a rule (an nsit comment under it) is that rule's text, so it ends the item and is left out of
    the text. It still counts in the last line number: the lines above it are half a sentence without it."""
    out, seen, read = [], set(), {}
    for ref, text, f in human_lines(root, files):
        lines = read[f] if f in read else read.setdefault(f, _split(files.read(f))[0])
        first = last = int(ref.rpartition(":")[2]) - 1
        while _goes_on(lines, first):
            first -= 1
        if (f, first) in seen:
            continue
        seen.add((f, first))
        kept = False
        while not kept and last + 1 < len(lines) and _goes_on(lines, last + 1):
            last += 1
            kept = bool(comment_below(lines, last))
        if last > first:
            text = " ".join([strip_mark(lines[first])] + [x.strip() for x in lines[first + 1:last + (not kept)]])
        out.append(("%s:%d" % (f, first + 1), text, f, last + 1))
    return out


def _is_fence(line):
    return line.strip().startswith(("```", "~~~"))


def item_at(lines, i):
    """(first, last) line of the list item or sentence line i is part of: just (i, i) unless the person wrapped it."""
    if sum(map(_is_fence, lines[:i + 1])) % 2:
        return i, i  # in a code block each line stands on its own
    return _span(lines, i)


def is_item(line):
    """True when the line opens a list item, so the wrapped lines under it are surely part of it."""
    return bool(LIST_MARK_RE.match(line) or BULLET_RE.match(line))


def whole_lines(root, files):
    """human_lines with a wrapped list item given once and whole, as the commands that take FILE:LINE change it."""
    out, seen, read = [], set(), {}
    for ref, text, f in human_lines(root, files):
        lines = read[f] if f in read else read.setdefault(f, _split(files.read(f))[0])
        first, last = _span(lines, int(ref.rpartition(":")[2]) - 1)
        if last > first and is_item(lines[first]) and not comment_below(lines, last):
            if (f, first) in seen:
                continue
            seen.add((f, first))
            ref, text = "%s:%d" % (f, first + 1), strip_mark(item_text(lines, first, last))
        out.append((ref, text, f))
    return out


def _span(lines, i):
    first = last = i
    while _goes_on(lines, first) and not _is_fence(lines[first - 1]):
        first -= 1
    while last + 1 < len(lines) and _goes_on(lines, last + 1) and not _is_fence(lines[last + 1]):
        last += 1
    return first, last


def item_text(lines, first, last):
    """A wrapped item on one line, its words and its list mark as written."""
    return " ".join([lines[first].rstrip()] + [x.strip() for x in lines[first + 1:last + 1]]) if last > first else lines[first]


def blame(root, relpath, lineno):
    """(author, date) of one line from git blame, or None when it is not committed."""
    relpath = through_link(root, relpath)  # git blames a link's own text, not the lines it shows
    out = git(["blame", "-L", "%d,%d" % (lineno, lineno), "--porcelain", "--", relpath], root)
    if not out:
        return None
    author, when = None, None
    for line in out.splitlines():
        if line.startswith("author "):
            author = line[len("author "):]
        elif line.startswith("author-time "):
            import datetime
            ts = int(line.split()[1])
            when = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d")
    if not author or author == "Not Committed Yet":
        return None
    return author, when


# ---------- writing ----------

def place(files, rec, target=None):
    """Write a new rule where its scope says. Sets rec place and file. Returns the changes."""
    scope = rec["scope"]
    scoped = scope["paths"] or scope["words"] or scope["tools"]
    private = rec.get("private")
    path = None if scoped else target or (None if private else claude_md_target(files))
    if not path:
        kind = "store" if scope["words"] or scope["tools"] else "rules"
        folder = {"rules": PRIVATE_RULES if private else RULES_DIR,
                  "store": PRIVATE_STATE + "/store" if private else STORE_DIR}[kind]
        # an id already holds a few of the rule's words; one from before rule files (r7) gets them added
        path = "%s/%s%s.md" % (folder, rec["id"], "-" + slugify(rec["text"]) if R.OLD_ID.fullmatch(rec["id"]) else "")
        rec["place"], rec["file"] = kind, path
        text = render_file(rec, kind)
        files.write(path, text)
        return [Change(path, "created", [], text.splitlines())]
    rec["place"], rec["file"] = "inline", path
    return [_insert_inline(files, path, [rule_line(rec), comment_line(rec)])]


def _agents_import(files, path):
    """The line a new CLAUDE.md starts with, so that the AGENTS.md it takes the place of still loads."""
    folder, name = os.path.split(path)
    up = "../" if os.path.basename(folder) == ".claude" else ""
    beside = (os.path.dirname(folder) if up else folder) + "/AGENTS.md"
    if name in CLAUDE_MDS and not files.exists(path) and files.exists(beside.lstrip("/")):
        return ["@%sAGENTS.md" % up]
    return []


def _insert_inline(files, path, new_lines):
    text = files.read(path)
    lines, nl = _split(text)
    imports = _agents_import(files, path)
    lines += imports
    head = next((i for i, l in enumerate(lines) if l.strip() == SECTION), None)
    if head is None:
        while lines and not lines[-1].strip():
            lines.pop()
        if lines:
            lines.append("")
        lines += [SECTION, "", SECTION_NOTE, ""]
        pos = len(lines)
        lines += new_lines
    else:
        end = next((i for i in range(head + 1, len(lines)) if HEADING_RE.match(lines[i])), len(lines))
        pos = end
        while pos > head + 1 and not lines[pos - 1].strip():
            pos -= 1
        if lines[pos - 1].strip() in (SECTION, SECTION_NOTE):
            lines.insert(pos, "")
            pos += 1
        lines[pos:pos] = new_lines
        after = pos + len(new_lines)
        if after < len(lines) and lines[after].strip():
            lines.insert(after, "")
    files.write(path, _join(lines, nl))
    return Change(path, "added" if text else "created", [], imports + new_lines)


def unplace(files, rec):
    """Take a rule out of its live file. Returns the changes (empty if it was already gone)."""
    path = rec.get("file")
    if not path:
        return []
    if rec.get("place") in ("rules", "store"):
        if not files.exists(path):
            return []
        before = files.read(path).splitlines()
        files.delete(path)
        return [Change(path, "deleted", before, [])]
    files.require(path)  # in UTF-16 the rule's line would not be found, and would stay
    lines, nl = _split(files.read(path))
    ci = find_comment(lines, rec)
    if ci is None:
        return []
    li = rule_line_above(lines, ci)
    lo = li if li is not None else ci
    removed = lines[lo:ci + 1]
    del lines[lo:ci + 1]
    files.write(path, _join(lines, nl))
    return [Change(path, "removed", removed, [])]


def give_reason(files, rec, why):
    """Set a rule's reason, also on its own line: Claude Code strips the comment, so Claude reads only the line.
    A line a person wrote keeps their words (its reason goes in the comment), unless nsit put a reason on it before.
    A reason written there by hand stays, and one that is replaced goes to the archive."""
    old, person = rec.get("why"), rec.get("origin") == "person"
    rec["why"] = one_line(why) if person else sentence(why)
    out = []
    if old and old.rstrip(".") != rec["why"].rstrip("."):
        out.append(archive_update(files, rec["id"], "Why: " + old, "Why: " + rec["why"], "The reason changed.",
                                  rec.get("private")))
    if rec.get("place") != "inline" or not files.exists(rec.get("file") or ""):
        return out
    lines, nl = _split(files.read(rec["file"]))
    ci = find_comment(lines, rec)
    li = rule_line_above(lines, ci) if ci is not None else None
    if li is None:
        return out
    line, asked = lines[li].rstrip(), R.asked_by(rec)
    asked = " " + asked if asked and line.endswith(" " + asked) else ""
    line = line[:len(line) - len(asked)]
    if old and line.endswith(" Why: " + old):
        line = line[:-len(" Why: " + old)]
    elif person or " Why: " in line:
        return out
    before, lines[li] = lines[li], line + " Why: " + rec["why"] + asked
    if before == lines[li]:
        return out
    files.write(rec["file"], _join(lines, nl))
    return [Change(rec["file"], "updated", [before], [lines[li]])] + out


def refresh(files, rec):
    """Rewrite a rule's bookkeeping in its file after the record changed (breaks, enforcement)."""
    path = rec.get("file")
    if not path or not files.exists(path):
        return []
    if rec.get("place") in ("rules", "store"):
        before = files.read(path)
        after = render_file(rec, rec["place"])
        if before == after:
            return []
        files.write(path, after)
        return [Change(path, "updated", [], [l for l in after.splitlines() if l.startswith(("enforced:", "breaks:"))])]
    lines, nl = _split(files.read(path))
    ci = find_comment(lines, rec)
    if ci is None:
        return []
    old = lines[ci]
    lines[ci] = comment_line(rec)
    if old == lines[ci]:
        return []
    files.write(path, _join(lines, nl))
    return [Change(path, "updated", [old], [lines[ci]])]


def replace_inline(files, path, line_index, rec, last):
    """Put a new rule in place of an existing one: line_index to last, its comment included if it had one."""
    lines, nl = _split(files.read(path))
    before = lines[line_index:last + 1]
    rec["place"], rec["file"] = "inline", path  # before the comment: it says where the rule applies
    new = [rule_line(rec), comment_line(rec)]
    lines[line_index:last + 1] = new
    files.write(path, _join(lines, nl))
    return Change(path, "replaced", before, new)


def remove_item(files, path, first, last, leave=None):
    """Take an item's lines out; with `leave`, put that text in their place instead (the part that still belongs there)."""
    lines, nl = _split(files.read(path))
    removed = lines[first:last + 1]
    lines[first:last + 1] = [leave] if leave else []
    files.write(path, _join(lines, nl))
    return Change(path, "updated" if leave else "removed", removed, [leave] if leave else [])


def adopt(root, files, index, path, line_index, last):
    """Give a line a person wrote an id and bookkeeping, so it can be counted and enforced. A wrapped one is put on
    one line, its words unchanged: the comment would otherwise stand in the middle of the sentence."""
    lines, nl = _split(files.read(path))
    lines[line_index:last + 1] = [item_text(lines, line_index, last)]
    text = strip_mark(lines[line_index])
    b = blame(root, path, line_index + 1)
    who, when = (b if b else (person(root), now_iso()))
    rec = R.new_record(
        index.new_id(text), text, "", who, when,
        {"kind": "file", "text": "%s:%d, written %s" % (path, line_index + 1, "by " + b[0] if b else "before the plugin")},
        origin="person",
    )
    rec["text"] = text  # keep the person's words exactly
    rec["place"], rec["file"] = "inline", path
    if is_private(root, path):
        rec["private"] = True
    lines.insert(line_index + 1, comment_line(rec))
    files.write(path, _join(lines, nl))
    index.put(rec)
    return rec, Change(path, "adopted", [], [lines[line_index + 1]])


ARCHIVE_HEAD = "# Retired rules\n\nRules that ended or changed, with when and why. Kept by the never-say-it-twice plugin.\n"


def _archived(files, private, entry):
    """Add an entry at the end of the archive: the shared one, or one person's own."""
    path = PRIVATE_ARCHIVE if private else ARCHIVE
    if not private and not files.exists(ATTRIBUTES):
        files.write(ATTRIBUTES, ATTRIBUTES_TEXT)  # two branches that each retire a rule both add here: git keeps both
    files.write(path, (files.read(path) or ARCHIVE_HEAD).rstrip("\n") + "\n" + "\n".join(entry) + "\n")
    return path


def archive(files, rec, reason, by=None, old_text=None, private=False):
    """Append an ended rule (or a replaced line a person wrote) to the archive. private: for a line with no record."""
    title = old_text or (rec or {}).get("text", "")
    entry = ["", "## %s%s" % (("%s: " % rec["id"]) if rec else "", one_line(title)), ""]
    entry.append("- Ended: %s. %s" % (now_iso(), one_line(reason)))
    if rec:
        entry.append("- Why it was kept: %s" % (rec.get("why") or "not given"))
        entry.append("- Who and when: %s, %s" % (rec.get("who"), rec.get("when")))
        entry.append("- Source: %s" % source_text(rec.get("source")))
        entry.append("- Where it lived: %s (%s)" % (rec.get("file"), R.scope_label(rec)))
    if by:
        entry.append("- Replaced by: %s" % by)
    return Change(_archived(files, private or (rec or {}).get("private"), entry), "archived", [], [entry[1]])


def archive_update(files, ref, before, after, reason, private=False):
    """Record a reference updated in place: the line before and after, and why."""
    entry = ["", "## Updated %s" % ref, "",
             "- When: %s. %s" % (now_iso(), one_line(reason)),
             "- Before: %s" % one_line(before),
             "- After: %s" % one_line(after)]
    return Change(_archived(files, private, entry), "recorded", [], [entry[1]])
