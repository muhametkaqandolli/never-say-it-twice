"""Job 3: bring a rule up where it belongs, and leave it out everywhere else.

Folder rules live in .claude/rules/ files with `paths:`, which Claude Code loads by itself when the
Read tool opens a matching file. Claude often looks with a shell command instead, or writes a new
file without reading, so the hooks back that up (see for_folder). Task and moment rules live in the
plugin's store, which Claude Code never loads; these hooks bring one up when its trigger matches:

- words: the prompt names the task ("release", "deploy"), so UserPromptSubmit adds the rule to it;
- tools: a command or path pattern ("Bash:git push", "Edit:supabase/migrations/"). A note added
  before a tool call reaches Claude only after the call has run, which is too late for "before you
  push", so the first matching call is held once with the rule as the reason, then let through.

Each rule comes up at most once per session, and again after the context is compacted. The plugin
also counts when a rule came up (and when Claude touched a file a folder rule covers), in local
state, so rules that never matter can be found later.
"""

import fnmatch
import os
import posixpath
import re

from . import ending
from . import rules as R
from .enforce import subject, tool_matches
from .own import only_nsit
from .shell import SHELL_TOOLS, matches
from .state import STATE, _path, _safe, read_json, write_json
from .util import expand_braces, locked, now_iso

FIRED = STATE + "/fired.json"
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def _stem(part):
    """release -> releas, so "releasing" matches too; short words stay whole."""
    return part[:-1] if len(part) >= 5 and part.endswith("e") else part


def word_pattern(word):
    """A trigger word matches at a word start: "release" finds releases, released and releasing."""
    parts = [re.escape(_stem(p)) for p in str(word).lower().split()]
    return re.compile(r"\b" + r"\s+".join(parts), re.I) if parts else None


def _words_hit(rec, prompt):
    for w in rec["scope"].get("words") or []:
        p = word_pattern(w)
        if p and p.search(prompt):
            return w
    return None


def _tool_hit(rec, tool, text):
    for t in rec["scope"].get("tools") or []:
        if not tool_matches(t.get("tool"), tool):
            continue
        try:
            pattern = t.get("pattern") or ""
            if re.search(pattern, text) or (tool == "PowerShell" and matches(pattern, text, tool) is not None):
                return "%s:%s" % (t.get("tool"), t.get("pattern"))
        except re.error:
            continue
    return None


def _live(root, rec):
    """A rule whose checkable end has come is not brought up, even before a hook retires it."""
    return not (ending.checkable(rec) and ending.ended(root, rec))


def _store_rules(root, files):
    return [r for r in R.Index(root, files).active() if r.get("place") == "store"]


def _shown(root, sid):
    return set(read_json(_path(root, "sessions", _safe(sid) + ".json")).get("shown") or [])


# Programs and helpers a command starts with: the word after them names what the command does.
PROGRAMS = {"git", "npm", "npx", "pnpm", "yarn", "bun", "bunx", "run", "sudo", "python", "python3", "node", "sh",
            "bash", "make", "docker", "uv", "pip", "cargo", "go", "gh", "supabase", "vercel", "kubectl", "terraform"}


def command_word(pattern):
    """The action a Bash moment pattern names: `\\bgit\\s+push\\b` -> push, `npm publish` -> publish."""
    text = re.sub(r"\\[bBsSdDwW][+*?]?|[\^$()\[\]{}|+*?.]", " ", str(pattern or "")).lower()
    words = [w for w in re.findall(r"[a-z][a-z-]{2,}", text)]
    rest = [w for w in words if w not in PROGRAMS]
    return rest[0] if rest else None


def _command_hit(rec, prompt):
    """A moment rule on a command also comes up with a prompt that asks for that command ("push this
    branch"): Claude may answer without running it, and the rule belongs in that answer too."""
    for t in rec["scope"].get("tools") or []:
        if (t.get("tool") or "Bash") not in SHELL_TOOLS + ("*",):
            continue
        word = command_word(t.get("pattern"))
        p = word_pattern(word) if word else None
        if p and p.search(prompt):
            return word
    return None


def for_prompt(root, files, sid, prompt):
    """Store rules whose words (or whose command) the prompt names and that were not shown this session:
    [(rec, word)]. A moment rule shown this way is not held again before its call in this session."""
    if not (prompt or "").strip():
        return []
    shown = _shown(root, sid)
    found = []
    for rec in _store_rules(root, files):
        hit = rec["id"] not in shown and (_words_hit(rec, prompt) or _command_hit(rec, prompt))
        if hit and _live(root, rec):
            found.append((rec, hit))
    return found


def for_tool(root, files, sid, tool, tool_input):
    """Store rules whose tool pattern this call matches and that were not shown this session: [(rec, trigger)]."""
    text = subject(tool, tool_input, root)
    if not text or (tool in SHELL_TOOLS and only_nsit(text, tool)):
        return []
    shown = _shown(root, sid)
    found = []
    for rec in _store_rules(root, files):
        hit = rec["id"] not in shown and _tool_hit(rec, tool, text)
        if hit and _live(root, rec):
            t, _, pattern = hit.partition(":")
            found.append((rec, "Before a %s call matching `%s`" % (t, pattern)))
    return found


def _strip_dot(path):
    path = path.strip().strip("'\"")
    return path[2:] if path.startswith("./") else path


def _rel(path, root):
    p = _strip_dot(path)
    try:
        if os.path.isabs(p) and os.path.abspath(p).startswith(os.path.abspath(root) + os.sep):
            p = os.path.relpath(p, root)
    except ValueError:
        pass
    return p.replace(os.sep, "/")


def _both(here, paths):
    """Each path as a project path, and as one from the subfolder the call runs in. Which one is meant isn't always
    plain (`cd .. && cat x`, `git show HEAD:x`, a whole path), and these calls only bring up a note."""
    return paths + [posixpath.normpath(posixpath.join(here, p)) for p in paths if here and p and not p.startswith("/")
                    and not os.path.isabs(p)]


def _paths_in(tool, tool_input, root, here=""):
    """The project paths a call works with: a file tool's path, a search's folder, or paths named in a command.
    here is the folder a search or a command runs in, when that is a subfolder of the project."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if tool in WRITE_TOOLS or tool == "Read":
        p = subject(tool, ti, root)
        return [p] if p else []
    if tool in ("Glob", "Grep", "LS"):
        return _both(here, [_rel(v, root) for v in (ti.get("path"), ti.get("pattern"), ti.get("glob"))
                            if isinstance(v, str) and v])
    if tool in SHELL_TOOLS:
        command = subject(tool, ti, root)  # an nsit call's quoted values are blanked: they name no folder
        if only_nsit(command, tool):
            return []
        if tool == "PowerShell":
            command = command.replace("\\", "/")  # src\app is the folder src/app
        named = re.findall(r"[\w.@~+*-]*/[\w.@~+*/-]*", command)
        # A bare folder name is a path too (`grep -rn ... src`), when the project has that folder.
        named += [t for t in re.findall(r"(?<![\w/.=-])([A-Za-z_][\w.-]*)(?![\w/=-])", command)
                  if t not in named and any(os.path.isdir(os.path.join(root, d, t)) for d in ("", here))]
        return _both(here, [_rel(t, root) for t in named])
    return []


def _each(pattern):
    """The plain globs a rule's path stands for. `**/` is any number of folders, so also none: `src/**/*.ts`
    covers src/a.ts."""
    return expand_braces(re.sub(r"(?<![^/{},])\*\*/", "{**/,}", _strip_dot(pattern)))


def _glob(path, pattern):
    return any(_matches(path, p) for p in _each(pattern))


def _matches(path, pattern):
    if fnmatch.fnmatch(path, pattern):
        return True
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-3].rstrip("/") + "/")
    return fnmatch.fnmatch(path, pattern.rstrip("/") + "/*")


def _covers(path, pattern, strict):
    """A write must fall under the glob. Looking at the glob's folder, or searching a folder it is in
    (`grep -rn ... src/pages` for a rule on `src/pages/PublicBookingPage.tsx`), is enough to bring the rule up."""
    if _glob(path, pattern):
        return True
    looked = path.rstrip("/")
    if strict or not looked:
        return False
    bases = [re.split(r"[*?\[]", p)[0].rstrip("/") for p in _each(pattern)]
    return any(b and (looked == b or looked.startswith(b + "/") or b.startswith(looked + "/")) for b in bases)


def for_folder(root, files, sid, tool, tool_input, here="", named=None):
    """Folder rules for the paths this call works with, not yet shown this session: (notes, holds).

    Claude Code loads a `paths:` rule by itself when the Read tool opens a matching file, but not when
    Claude looks with a shell command or writes a new file without reading first. So looking at the
    folder brings the rule up as a note, and writing there first holds the write once with the rule.

    named: the paths the call names here, when it runs in a folder above this repository, whose paths are others.
    """
    found = named if named is not None and not here and tool not in WRITE_TOOLS else \
        _paths_in(tool, tool_input, root, here) + (named or [] if tool not in WRITE_TOOLS else [])
    paths = [p for p in found if p and not os.path.isabs(p) and not p.startswith("..")]
    if not paths:
        return [], []
    shown = _shown(root, sid)
    write = tool in WRITE_TOOLS
    notes, holds = [], []
    for rec in R.Index(root, files).active():
        if rec.get("place") != "rules" or rec["id"] in shown:
            continue
        for glob in rec["scope"].get("paths") or []:
            if any(_covers(p, glob, strict=write) for p in paths) and _live(root, rec):
                (holds if write else notes).append((rec, "For files in `%s`" % glob))
                break
    return notes, holds


def mark(root, sid, recs, how, redactor, when=None):
    """Count that these rules came up, and do not bring them up again this session."""
    if not recs:
        return
    with locked(root):
        path = _path(root, "sessions", _safe(sid) + ".json")
        sess = read_json(path)
        sess["shown"] = sorted(set(sess.get("shown") or []) | {r["id"] for r in recs})
        write_json(root, path, sess, redactor)
        path = os.path.join(root, *FIRED.split("/"))
        fired = read_json(path)
        for rec in recs:
            entry = fired.get(rec["id"]) or {"count": 0, "sessions": []}
            sessions = [s for s in entry.get("sessions", []) if s != sid] + [sid]
            entry.update(count=int(entry.get("count") or 0) + 1, last=when or now_iso(), how=how, sessions=sessions[-20:])
            fired[rec["id"]] = entry
        write_json(root, path, fired, redactor)


def forget_shown(root, sid, redactor):
    """After a compaction the earlier notes are gone from the context, so rules may come up again."""
    path = _path(root, "sessions", _safe(sid) + ".json")
    sess = read_json(path)
    if sess.pop("shown", None) is not None:
        write_json(root, path, sess, redactor)


def fired(root):
    return read_json(os.path.join(root, *FIRED.split("/")))


def _describe(rec):
    why = (" Why: " + rec["why"]) if rec.get("why") else ""
    return '%s (kept by %s on %s): "%s"%s' % (rec["id"], rec.get("who"), (rec.get("when") or "")[:10], rec["text"], why)


def prompt_note(found):
    """Added to a prompt that names a task a store rule is for. Written as project facts."""
    parts = ["never-say-it-twice: this project has %s for this kind of task (the prompt says %s):"
             % ("a rule" if len(found) == 1 else "rules", ", ".join('"%s"' % w for _, w in found))]
    parts += [_describe(rec) for rec, _ in found]
    return " ".join(parts)


def folder_note(found):
    """Added when Claude looks at a folder a rule is for. Written as project facts."""
    parts = ["never-say-it-twice: this project has %s for the files this call works with:"
             % ("a rule" if len(found) == 1 else "rules")]
    parts += ["%s: %s" % (label, _describe(rec)) for rec, label in found]
    return " ".join(parts)


HELD = "never-say-it-twice held this call once"


def hold_reason(found):
    """Why the first matching call of the session is held: the rules for this moment or these files."""
    parts = [HELD + ", because this project has %s for it:" % ("a rule" if len(found) == 1 else "rules")]
    parts += ["%s: %s" % (label, _describe(rec)) for rec, label in found]
    parts.append("Follow it, then run the call again; it goes through from now on in this session.")
    return " ".join(parts)
