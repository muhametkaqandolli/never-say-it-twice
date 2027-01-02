"""Job 5: keep the instructions clean.

`nsit add` already stops on a rule that looks like one already there, so Claude replaces the old line
instead of adding a second. The tidy pass looks at what is already there, across all three places
(CLAUDE.md at any depth and a person's .claude/rules/ files, the plugin's rules files, its store), at
session start:

- duplicates: two lines that say nearly the same thing;
- contradictions: two lines on the same subject that name different tools (npm and pnpm, jest and
  vitest, main and master), with what the code itself says when it can tell: a lockfile, package.json,
  the branches;
- a CLAUDE.md over 200 lines, the length Claude Code's guidance gives;
- a CLAUDE.md line that is a rule for one folder only. As a `paths:` rule it would load only there.

The plugin flags; Claude fixes through the CLI (`retire`, `replace`, `move`), or asks the person when
nothing shows which of two lines holds.
"""

import hashlib
import itertools
import json
import os
import posixpath
import re
import subprocess

from . import places as P
from . import rules as R
from . import similar as S
from . import stale as ST
from . import state
from .ending import main_branch
from .state import STATE
from .triggers import _glob, fired
from .util import one_line

REPORTED = STATE + "/tidy.json"
MAX_REPORTS = 2        # a finding comes up in at most this many sessions: the plugin flags, the person decides
LONG = 200
MAX_LINES = 600        # lines compared pairwise at most: a hook stays well inside its timeout
PER_KIND = 3           # findings of one kind shown at a time; fixing them brings up the next
CLASHES = 30           # contradicting pairs looked at, so each wrong line is named once, with its best match
STEP = re.compile(r"^\s*\d+[.)]\s")
UNUSED_AFTER = 30      # sessions a folder, task or moment rule may go without coming up before it is flagged
DIRECTIVE = S.DIRECTIVE
LOCKFILES = {"npm": ["package-lock.json", "npm-shrinkwrap.json"], "pnpm": ["pnpm-lock.yaml"], "yarn": ["yarn.lock"],
             "bun": ["bun.lockb", "bun.lock"], "poetry": ["poetry.lock"], "uv": ["uv.lock"], "pipenv": ["Pipfile.lock"]}
PACKAGES = {"biome": "@biomejs/biome", "postgres": "pg", "drizzle": "drizzle-orm", "playwright": "@playwright/test"}


# ---------- what the code says ----------

def _deps(root):
    try:
        with open(os.path.join(root, "package.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return set()
    names = set()
    for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        names |= set((data.get(key) or {}) if isinstance(data, dict) else {})
    return names


def code_says(root, family, names):
    """(names the code uses, evidence) for one family, or (set(), "") when the code doesn't tell."""
    if family == "package manager":
        found = {n: f for n in names for f in LOCKFILES.get(n, []) if os.path.exists(os.path.join(root, f))}
        if found:
            return set(found), "the repo has " + ", ".join("`%s`" % f for f in sorted(found.values()))
        return set(), ""
    if family == "base branch":
        main = main_branch(root)
        return ({main}, "the main branch is `%s`" % main) if main in names else (set(), "")
    deps = _deps(root)
    used = {n for n in names if n in deps or PACKAGES.get(n) in deps}
    if used and used != set(names):
        return used, "package.json lists %s" % ", ".join("`%s`" % (PACKAGES.get(n) if PACKAGES.get(n) in deps else n)
                                                         for n in sorted(used))
    return set(), ""


# ---------- the lines ----------

def _lines(root, files, index):
    """(ref, text, file, kind, wrapped) for every rule-like line in every place: a person's lines and kept rules.

    wrapped is "lines 6-7 of CLAUDE.md" for a sentence or list item that runs over several lines, else ""."""
    out = [(ref, text, f, "person", _wrapped(ref, f, last)) for ref, text, f, last in P.human_items(root, files)]
    out += [(r["id"], r["text"], r.get("file") or "", "kept", "") for r in index.active()]
    return out


def _wrapped(ref, f, last):
    first = int(ref.rpartition(":")[2])
    return "lines %d-%d of %s" % (first, last, f) if last > first else ""


def _retire(wrong, reason):
    """The fix for a line to take out. A wrapped text often says more than what is wrong, and `nsit retire` takes out
    all of it."""
    if wrong[4]:
        return ("ask the person first, then take only what is wrong or said twice out of %s with a normal edit; it is one "
                "wrapped text, so `nsit retire` would take out all of it (%s)" % (wrong[4], reason))
    return "nsit retire %s --reason %s" % (wrong[0], _q(reason))


def _steps(files, lines):
    """A person's lines that are steps of a numbered list ("1. `pnpm run format`"): part of a procedure, so
    a note elsewhere naming the same command does not make the step a duplicate to retire."""
    raw, out = {}, set()
    for ref, _, _, kind, _ in lines:
        path, _, n = ref.rpartition(":")
        if kind == "person" and n.isdigit():
            text = raw.setdefault(path, files.read(path).splitlines())
            if int(n) <= len(text) and STEP.match(text[int(n) - 1]):
                out.add(ref)
    return out


def _apart(folders, a_file, b_file):
    """Lines in the CLAUDE.md files of two sibling folders, or in what those import, never load together: packages/a
    and packages/b may each use their own test runner, and each may describe itself in the same words."""
    da, db = folders.get(a_file), folders.get(b_file)
    if not da or not db:
        return False
    return da != db and not da.startswith(db + "/") and not db.startswith(da + "/")


def _words(text):
    """Plain words, commands split up: breaks ties between two lines that each contradict a third."""
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in S.STOP}


def _one_per_line(found):
    """Contradictions, one per line to retire: the pair whose lines have the most in common explains it best."""
    best, order = {}, []
    for score, item in found:
        m = re.match(r"nsit retire (\S+)", item["fix"])
        key = m.group(1) if m else tuple(item["refs"])
        if key not in best:
            order.append(key)
        if key not in best or score > best[key][0]:
            best[key] = (score, item)
    return [best[k][1] for k in order]


def _when(root, ref, index):
    rec = index.get(ref)
    if rec:
        return (rec.get("when") or "")[:10]
    path, _, line = ref.rpartition(":")
    b = P.blame(root, path, int(line)) if line.isdigit() else None
    return b[1] if b else ""


def _private(root, index, line):
    """True when a line is one person's own rule: the project's rules are never changed because of it."""
    return bool((index.get(line[0]) or {}).get("private")) or P.is_private(root, line[2])


def _keep_first(root, index, a, b):
    """Of two duplicates, the one to keep: the project's, a kept rule with a why, then a kept rule, then the longer."""
    def weight(item):
        rec = index.get(item[0])
        return (not _private(root, index, item), bool(rec and rec.get("why")), bool(rec), len(item[1]))
    return (a, b) if weight(a) >= weight(b) else (b, a)


def _left_on_purpose(index, a, b):
    """A rule moved out of a line that also described the project, and the description left in its place."""
    for rule, line in ((a, b), (b, a)):
        rec = index.get(rule[0]) if rule[3] == "kept" else None
        if rec and line[3] == "person" and rec.get("left") and rec["left"] == line[1].strip():
            return True
    return False


def _made_apart(index, a, b):
    """Two rules that each say how another file is generated."""
    made = [R.made_file(index.get(line[0])) if line[3] == "kept" else None for line in (a, b)]
    return None not in made and made[0] != made[1]


def _q(text):
    return "'%s'" % str(text).replace("'", "'\\''")


def scan(root, files, index, everything=True):
    """Everything worth tidying, worst first: [{kind, refs, texts, evidence, fix, fix_now}].

    everything=False is the session-start view: one-folder lines only in a CLAUDE.md that is too long.
    """
    lines = _lines(root, files, index)[:MAX_LINES]
    toks = [S.tokens(line[1]) for line in lines]          # each line read once, so a long file stays quick
    stances = [_stances(line[1]) for line in lines]
    steps = _steps(files, lines)
    folders = P.loaded_for(root)
    clashes, dups, dropped = [], [], set()
    for i, j in itertools.combinations(range(len(lines)), 2):
        a, b = lines[i], lines[j]
        if a[0] == b[0] or _apart(folders, a[2], b[2]):
            continue
        clash = _opposed(stances[i], stances[j])
        if clash:
            if len(clashes) < CLASHES:
                clashes.append(((S.overlap(toks[i], toks[j]), len(_words(a[1]) & _words(b[1]))), a, b, clash))
        elif (len(dups) < PER_KIND and not {a[0], b[0]} & steps and S.overlap(toks[i], toks[j]) >= S.DUPLICATE_SCORE
              and not S.distinct_commands(a[1], b[1]) and not _left_on_purpose(index, a, b)
              and not _made_apart(index, a, b)):
            keep, drop = _keep_first(root, index, a, b)
            if not {keep[0], drop[0]} & dropped:  # three copies: retiring one copy at a time, each named once
                dropped.add(drop[0])
                dups.append((keep, drop))
        if len(clashes) >= CLASHES and len(dups) >= PER_KIND:
            break  # enough to fix for now; fixing them brings up the next ones
    items = _one_per_line([(score, _contradiction(root, index, a, b, clash)) for score, a, b, clash in clashes])[:PER_KIND]
    items += [{"kind": "duplicate", "refs": [keep[0], drop[0]], "texts": [keep[1], drop[1]], "fix_now": True,
               "evidence": '%s and %s say nearly the same: "%s" / "%s"' % (keep[0], drop[0], keep[1][:100], drop[1][:100]),
               "fix": _retire(drop, "duplicate of %s" % keep[0])} for keep, drop in dups]
    long = _long(root, files)
    # A one-folder line costs every session one line. At session start that is worth raising only when the
    # file is over the limit; `nsit check`, run when the person asks to tidy up, always lists them.
    items += [it for it in _one_folder(root, files)
              if everything or any(it["refs"][0].rsplit(":", 1)[0] == big["refs"][0] for big in long)]
    items += long
    items += _unused(root, index)
    return items  # contradictions, duplicates, one-folder lines, long files, unused rules: worst first, a few of each


def _contradiction(root, index, a, b, clash):
    family, (pa, na), (pb, nb) = clash
    used, why = code_says(root, family, ({pa, pb} | na | nb) - {None})
    dates = "%s written %s, %s written %s" % (a[0], _when(root, a[0], index) or "?", b[0], _when(root, b[0], index) or "?")
    evidence = '%s and %s disagree on the %s (%s / %s): "%s" / "%s" (%s)' % (
        a[0], b[0], family, _stance(pa, na), _stance(pb, nb), a[1][:100], b[1][:100], dates)
    right = [x for x, p, n in ((a, pa, na), (b, pb, nb)) if (p in used if p else bool(n) and not n & used)] if used else []
    mine = [x for x in (a, b) if _private(root, index, x)]
    wrong = (b if right[0] is a else a) if len(right) == 1 else None
    if len(mine) == 1 and wrong is not mine[0]:
        evidence += "; %s is this person's own rule, the other one the project's" % mine[0][0]
        fix = ("ask the person, and leave the project's rule as it is: " +
               _retire(mine[0], "the project's rule says otherwise") + ", or `nsit replace` it with what holds for them")
    elif wrong:
        evidence += "; %s, which agrees with %s" % (why, right[0][0])
        fix = _retire(wrong, "contradicted %s; %s" % (right[0][0], why))
    else:
        fix = "ask the person which one holds, then `nsit retire` the other, or `nsit replace` it with what holds now"
        long = [x[4] for x in (a, b) if x[4]]
        if long:  # a line number names only the first line of a wrapped text
            fix = ("ask the person which one holds, then change the other. Change %s with a normal edit: wrapped text, so "
                   "`nsit retire` or `nsit replace` would change all of it" % " and ".join(long))
    return {"kind": "contradiction", "refs": [a[0], b[0]], "texts": [a[1], b[1]], "evidence": evidence,
            "fix": fix, "fix_now": True}


def _stances(text):
    """{family: (the member it says to use, the members it says not to)} for each kind of tool a line names."""
    return {family: (S.prefers(text, family), S.negates(text, family)) for family in S.members(text)}


def _opposed(sa, sb):
    """(family, (uses, not) of a, (uses, not) of b) when two lines say opposite things about one kind of tool."""
    for family in sorted(set(sa) & set(sb)):
        (pa, na), (pb, nb) = sa[family], sb[family]
        if (pa and pb and pa != pb) or (pa and pa in nb) or (pb and pb in na):
            return family, (pa, na), (pb, nb)
    return None  # "Use pnpm, not npm" and "Never use npm" agree


def _clash(a, b):
    return _opposed(_stances(a), _stances(b))


def _stance(uses, nots):
    return uses or "not " + "/".join(sorted(nots))


def _folder_of(paths):
    """The one folder every path is in, at least one level down; None for a top-level file or none in common."""
    dirs = []
    for p in paths:
        last = p.rstrip("/").rsplit("/", 1)[-1]
        d = p.rstrip("/") if p.endswith("/") or "." not in last else (p.rsplit("/", 1)[0] if "/" in p else "")
        if not d:
            return None
        dirs.append(d)
    common = posixpath.commonpath(dirs) if dirs else ""
    return common or None


def _names_command(text):
    """True when a backticked span is a command (`supabase db reset`, `npm install`), not a path."""
    for tick in re.findall(r"`([^`\n]+)`", text):
        words = tick.split()
        if len(words) > 1 and "/" not in words[0] and not words[0].startswith("."):
            return True
    return False


def _one_folder(root, files):
    code = ST.Code(root)
    out = []
    for ref, text, f, last in P.human_items(root, files):
        if _wrapped(ref, f, last):
            continue  # a wrapped text often says more than the rule, and `nsit move` would move all of it
        if os.path.basename(f) not in ("CLAUDE.md", "CLAUDE.local.md") or "/" in f.replace(".claude/", ""):
            continue  # a nested CLAUDE.md or a rules file is already scoped to its folder
        if not DIRECTIVE.search(text):
            continue  # a fact for orientation belongs where every session reads it
        if _names_command(text):
            continue  # "apply migrations with `supabase migration up`" is about running a command, anywhere
        paths = [v for k, v in ST.refs_in(text) if k == "path" and code.exists(v)]
        # A line that names a file ("calls go through `src/lib/api.ts`") says what to use everywhere; only a
        # line about a folder ("never edit `src/components/ui/`") is a rule for working in that folder.
        if not paths or not all(os.path.isdir(os.path.join(root, *p.rstrip("/").split("/"))) for p in paths):
            continue
        folder = _folder_of(paths)
        if folder:
            fix = "nsit move %s --paths %s" % (ref, _q(folder + "/**"))
            said = _described(text)
            if said:  # "`ui/` — the shadcn primitives; do not modify these": the description stays in CLAUDE.md
                fix += " --leave %s" % _q(said)
            out.append({"kind": "one folder", "refs": [ref], "texts": [text], "fix_now": False,
                        "evidence": "%s is a rule only for `%s/`, but CLAUDE.md loads it in every session" % (ref, folder),
                        "fix": fix})
    return out[:3]


def _described(text):
    """The part of a line that describes the project, ahead of the rule in it, or "" when the whole line is a rule."""
    body = re.sub(r"^\s*[-*+]\s+", "", text or "").strip()
    clauses = re.split(r"\s*;\s+|(?<=[^.\s]\.)\s+", body)
    lead = []
    for clause in clauses:
        if DIRECTIVE.search(clause):
            break
        lead.append(clause.rstrip(" .;"))
    return "; ".join(c for c in lead if c) if 0 < len(lead) < len(clauses) else ""


def _long(root, files):
    out = []
    for f in P.instruction_files(root):
        if os.path.basename(f) not in ("CLAUDE.md", "CLAUDE.local.md"):
            continue
        n = len(files.read(f).splitlines())
        if n > LONG:
            out.append({"kind": "long", "refs": [f], "texts": [f], "fix_now": False,
                        "evidence": "%s has %d lines; Claude Code's guidance is under %d, and every line loads in every session" % (f, n, LONG),
                        "fix": "move rules for one folder into `paths:` rules with `nsit move`, and retire lines that are stale or said twice"})
    return out


def _unused(root, index):
    """Extension: rules that never matter. A folder, task or moment rule comes up only when its folder, words
    or command do, and each time is counted; one that has not come up in UNUSED_AFTER sessions is probably
    dead weight. Never a project-wide rule (it is always loaded, so there is nothing to count), a rule with
    an end (it retires itself) or one with a pattern (it guards against a break, which is rare by design)."""
    sessions = [s.get("when") or "" for s in state.seen(root)]
    if len(sessions) < UNUSED_AFTER:
        return []
    counts = fired(root)
    tracked = None
    out = []
    for rec in index.active():
        scope = rec.get("scope") or {}
        if rec.get("place") == "inline" or rec.get("until") or rec.get("until_text") or rec.get("enforce"):
            continue
        if not (scope.get("paths") or scope.get("words") or scope.get("tools")):
            continue
        last = (counts.get(rec["id"]) or {}).get("last") or ""
        restored = max([u.get("when") or "" for u in rec.get("updates") or [] if u.get("from") == "retired"] or [""])
        since = max(rec.get("when") or "", last, restored)
        n = sum(1 for when in sessions if when >= since)
        if n < UNUSED_AFTER:
            continue
        evidence = "%s (%s, kept %s) has %s in the %d sessions since%s" % (
            rec["id"], R.scope_label(rec), (rec.get("when") or "?")[:10],
            "not come up again" if last else "never come up", n, " it last came up on " + last[:10] if last else "")
        if scope.get("paths"):
            if tracked is None:
                tracked = _files(root)
            if not any(_glob(f, g) for f in tracked for g in scope["paths"]):
                evidence += "; no file in the repo matches %s" % ", ".join("`%s`" % g for g in scope["paths"])
        out.append({"kind": "unused", "refs": [rec["id"]], "texts": [rec["text"]], "fix_now": False,
                    "evidence": evidence + ': "%s"' % one_line(rec["text"])[:100],
                    # Retiring comes first: a smaller model, asked to tidy up, still asked before it retired.
                    "fix": "if the person asked you to tidy up or to retire what no longer earns its place, retire it: "
                           "`nsit retire %s --reason 'did not come up in %d sessions'`; otherwise ask them whether "
                           "it still matters (some tasks are rare, like a release)" % (rec["id"], n)})
    return out[:PER_KIND]


def _files(root):
    try:
        out = subprocess.run(["git", "-C", root, "ls-files", "-co", "--exclude-standard"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return out.splitlines()[:20000]


# ---------- reporting ----------

def key(item):
    """Names a finding across sessions by what the lines say, so a shifted line number is the same finding."""
    return "%s|%s" % (item["kind"], hashlib.sha1(chr(10).join(item["texts"]).encode("utf-8")).hexdigest()[:12])


def _fix(item):
    """A command to run goes in backticks; advice in words stays as it is."""
    return "`%s`" % item["fix"] if item["fix"].startswith("nsit ") else item["fix"]


def note(items):
    parts =["never-say-it-twice: the project's instructions could be cleaner:"]
    for it in items:
        parts.append("- %s: %s. Fix: %s" % (it["kind"], it["evidence"], _fix(it)))
    now = any(it["fix_now"] for it in items)
    parts.append(("Fix the duplicates and contradictions now, one `nsit` command at a time, before you go on; "
                  "the rest are suggestions for when it fits the task. " if now else
                  "These are suggestions: do them when they fit the task, or when the person asks to tidy up. ")
                 + "If one should stay as it is, say so in one line.")
    if any(it["fix_now"] and it["fix"].startswith("nsit ") for it in items):
        parts.append(SETTLED)
    return "\n".join(parts)


# Said wherever a fix is an `nsit` command the code already settles, so a smaller model doesn't wait for a go-ahead.
SETTLED = ("Where the fix is an `nsit` command, the code already settles which line holds: run it without asking. "
           "`nsit` only edits the project's instruction files, so a request not to run anything (\"don't run it\") "
           "is about the person's task, not this.")


def stop_reason(items):
    parts = ["never-say-it-twice: %s reported at the start of this session %s still there, and nothing was changed:"
             % ("an untidy instruction" if len(items) == 1 else "%d untidy instructions" % len(items),
                "is" if len(items) == 1 else "are")]
    for it in items:
        parts.append("%s (fix: %s)." % (it["evidence"], _fix(it)))
    parts.append("Fix them now, one `nsit` command at a time, then finish. If one should stay, or only the person can "
                 "say which line holds, end with a one-line note saying so.")
    if any(it.get("fix_now") and str(it.get("fix", "")).startswith("nsit ") for it in items):
        parts.append(SETTLED)
    return " ".join(parts)
