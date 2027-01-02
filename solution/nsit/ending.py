"""Job 2, part one: know when a rule stops applying.

A rule kept with an end (`--until`) carries it as a machine check where it can:

- branch-merged:NAME  the branch's work is on the main branch, or, once the branch is deleted, a merge
                      commit there names it;
- tag:NAME            the tag exists;
- path-exists:P       the path exists (a glob works too);
- path-gone:P         the path is gone;
- date:YYYY-MM-DD     the day has passed.

The hooks check these at session start and after any command or write that could meet one, and retire
an ended rule themselves: it leaves its live file and goes to the archive with the date and the
evidence. A path that only comes or goes with a checkout ends nothing: git would carry the retired rule
back to the main branch, so the main branch must agree. A check never guesses. A condition it cannot
confirm leaves the rule alone, and a rule kept on a branch with nothing new on it yet does not count as
merged.

An end in words (`--until-text`) is not a machine check, and neither is a line a person wrote with
"until" or "for now" in it. At session start Claude sees those next to the commits made since they were
kept, once for each new commit, and retires one with `nsit retire` when the log shows it ended.
"""

import fnmatch
import glob
import hashlib
import os
import re

from . import places as P
from . import rules as R
from .state import STATE, read_json, write_json
from .util import RULES_DIR, STATE_DIR, git, locked, now_iso, one_line, today

JUDGED = STATE + "/judged.json"
# A line a person wrote reads as temporary when it says "for now" or "temporarily", or "until" some
# event ("until v2 ships", "until the migration lands"), not "wait until the build finishes".
END_WORDS = re.compile(
    r"\b(?:for now|for the time being|temporar(?:y|ily)|(?:until|till)\b[^.;]{0,50}?"
    r"\b(?:ships?|shipped|lands?|landed|merges?|merged|releases?|released|launch(?:es|ed)?|is out|goes live|"
    r"is done|is finished|is decided|is approved|is removed|is gone|migrat\w*|v\d[\w.]*))\b", re.I)
LOG_LINES = 10


class AlreadyMet(ValueError):
    pass


# ---------- git ----------

def _commit(root, ref):
    return git(["rev-parse", "-q", "--verify", ref + "^{commit}"], root)


def _short(root, ref):
    return git(["rev-parse", "--short=12", ref], root)


def _branch_tip(root, name):
    for ref in ("refs/heads/" + name, "refs/remotes/origin/" + name):
        sha = _commit(root, ref)
        if sha:
            return sha
    return None


def main_branch(root):
    """The branch work is merged into: origin's HEAD, else main, master, trunk or develop."""
    ref = git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], root)
    if ref and "/" in ref:
        return ref.split("/", 1)[1]
    for name in ("main", "master", "trunk", "develop"):
        if _branch_tip(root, name):
            return name
    return None


def _is_ancestor(root, a, b):
    return git(["merge-base", "--is-ancestor", a, b], root) is not None


def _names(subject, name):
    return re.search(r"(?:^|[\s'\"/])%s(?:$|[\s'\"])" % re.escape(name), subject) is not None


# ---------- checks: each returns the evidence when the end has come, else None ----------

def _branch_merged(root, until):
    name = until["value"]
    main = main_branch(root)
    if name == main:
        return None
    target = _branch_tip(root, main) if main else _commit(root, "HEAD")
    if not target:
        return None
    into = "`%s`" % main if main else "the current branch"
    base = until.get("base")
    tip = _branch_tip(root, name)
    if tip:
        if not _is_ancestor(root, tip, target):
            return None
        if base and _is_ancestor(root, tip, base):
            return None  # nothing on the branch was new when the rule was kept
        if not base and tip == target:
            return None
        merge = git(["log", "--merges", "--ancestry-path", "--reverse", "--format=%h%x09%s", "%s..%s" % (tip, target)], root)
        first = (merge or "").splitlines()[:1]
        if first:
            h, _, subject = first[0].partition("\t")
            return 'branch `%s` was merged into %s in %s ("%s")' % (name, into, h, one_line(subject)[:100])
        return "branch `%s` is merged into %s" % (name, into)
    rng = ("%s..%s" % (base, target)) if base else target
    for line in (git(["log", rng, "--merges", "--format=%h%x09%s", "-n", "300"], root) or "").splitlines():
        h, _, subject = line.partition("\t")
        if _names(subject, name):
            return 'branch `%s` was merged into %s in %s ("%s")' % (name, into, h, one_line(subject)[:100])
    return None


def _tag(root, until):
    sha = _commit(root, "refs/tags/" + until["value"])
    return "tag `%s` exists (%s)" % (until["value"], sha[:7]) if sha else None


def _matches(root, pattern):
    if any(c in pattern for c in "*?["):
        return bool(glob.glob(os.path.join(root, pattern), recursive=True))
    return os.path.exists(os.path.join(root, *pattern.strip("/").split("/")))


def _path_exists(root, until):
    return "`%s` exists" % until["value"] if _matches(root, until["value"]) else None


def _deletion(root, until):
    """The commit that deleted the path since the rule was kept. Rules from before that commit was noted look at all."""
    look, path = ["log", "-1", "--full-history", "--no-renames", "--diff-filter=D", "--format=%h%x09%s"], until["value"].rstrip("/")
    found = git(look + [until["base"] + "..HEAD", "--", path], root) if until.get("base") else None
    return git(look + ["--", path], root) if found is None else found  # None: git doesn't know that commit here


def _path_gone(root, until):
    if _matches(root, until["value"]):
        return None
    gone = _deletion(root, until)
    if gone:
        h, _, subject = gone.partition("\t")
        return '`%s` is gone (deleted in %s, "%s")' % (until["value"], h, one_line(subject)[:100])
    return "`%s` is gone" % until["value"]


def _date(root, until):
    return "%s has passed" % until["value"] if today() > until["value"] else None


CHECKS = {"branch-merged": _branch_merged, "tag": _tag, "path-exists": _path_exists,
          "path-gone": _path_gone, "date": _date}


def checkable(rec):
    return (rec.get("until") or {}).get("kind") in CHECKS


# ---------- a path on one branch only ----------

def _newest_main(root, main):
    """The main branch here, or on the remote when that is ahead: merged there and not pulled yet."""
    here, there = _commit(root, "refs/heads/" + main), _commit(root, "refs/remotes/origin/" + main)
    return there if there and (not here or _is_ancestor(root, here, there)) else here


def _fits(names, parts):
    """Do a path's names fit a glob's parts, as glob.glob reads them?"""
    if not parts:
        return not names
    if parts[0] == "**":
        return any(_fits(names[i:], parts[1:]) for i in range(len(names) + 1))
    return bool(names) and fnmatch.fnmatch(names[0], parts[0]) and _fits(names[1:], parts[1:])


def _in_commit(root, sha, pattern):
    """Is the path in this commit? None when git doesn't say."""
    pattern = pattern.strip("/")
    wild = any(c in pattern for c in "*?[")
    names = git(["ls-tree", "--name-only"] + (["-r", "-t", sha] if wild else [sha, "--", pattern]), root) if sha else None
    if names is None or not wild:
        return None if names is None else bool(names)
    return any(_fits(name.split("/"), pattern.split("/")) for name in names.splitlines())


def only_here(root, rec):
    """Why a path that exists or is gone in this checkout is no end yet, or None when it is one."""
    until = rec.get("until") or {}
    kind, value = until.get("kind"), until.get("value")
    main = main_branch(root) if kind in ("path-exists", "path-gone") else None
    if not main:
        return None
    on_main = git(["symbolic-ref", "--short", "-q", "HEAD"], root) == main
    if kind == "path-exists":
        if on_main or _in_commit(root, _newest_main(root, main), value) or git(["check-ignore", "-q", value], root) is not None:
            return None
        return "`%s` exists here, but not on `%s` yet" % (value, main)
    if not on_main and _in_commit(root, _newest_main(root, main), value) is not False:
        return "`%s` is gone here, but still on `%s`" % (value, main)
    if _in_commit(root, "HEAD", value) or _deletion(root, until):
        return None
    # Never here: it is on another branch, unless git never saw it at all. No answer from git counts as the first.
    elsewhere = _in_commit(root, until.get("base"), value)
    if elsewhere is None:
        elsewhere = git(["log", "--all", "-1", "--format=%h", "--", value.rstrip("/")], root) != ""
    if not elsewhere:
        return None
    return "`%s` was never on this branch, only on another one" % value


def ended(root, rec):
    """The evidence that a rule's checkable end has come in this checkout, or None."""
    until = rec.get("until") or {}
    fn = CHECKS.get(until.get("kind"))
    if not fn:
        return None
    try:
        return fn(root, until)
    except Exception:  # a check never breaks a hook; an unknown state leaves the rule alone
        return None


def waits(root, rec):
    """Why a rule whose end has come in this checkout stays all the same, or None."""
    return only_here(root, rec) if checkable(rec) and ended(root, rec) else None


def start(root, until):
    """Called when a rule is kept with an end: remember where the code was, and refuse an end that already came."""
    if not until:
        return until
    kind, value = until.get("kind"), until.get("value")
    if kind == "branch-merged":
        main = main_branch(root)
        if value == main:
            raise AlreadyMet("--until branch-merged:%s names the main branch itself; name the branch the work is on" % value)
        base = _branch_tip(root, main) if main else _commit(root, "HEAD")
        if base:
            until["base"] = base[:12]
    elif kind == "text":
        head = _short(root, "HEAD")
        if head:
            until["base"] = head
    met = ended(root, {"until": until}) if kind in CHECKS else None
    if met:
        raise AlreadyMet("the end you gave has already come (%s), so the rule would end at once. "
                         "Check the condition, or keep the rule without --until." % met)
    if kind == "path-gone" and _short(root, "HEAD"):
        until["base"] = _short(root, "HEAD")
    return until


def again(root, rec):
    """Called when a retired rule is brought back: refuse one whose end is still met, as the hooks would retire it at
    once, and look for its end from here on. What ended it before is done with."""
    until = rec.get("until") or {}
    kind = until.get("kind")
    evidence = ended(root, rec)
    if evidence and not only_here(root, rec):
        raise AlreadyMet("the end of %s is still met (%s), so the rule would end again at once. If it applies all the "
                         "same, keep it anew without that end: `nsit add --rule '...'`." % (rec["id"], evidence))
    if evidence or kind not in ("branch-merged", "path-gone", "text"):
        return
    main = main_branch(root) if kind == "branch-merged" else None
    base = _branch_tip(root, main) if main else _commit(root, "HEAD")
    if base:
        until["base"] = base[:12]


# ---------- retiring ----------

def retire(files, index, rec, reason, redactor):
    """Take a rule out of its live file and into the archive, with the date and why it ended."""
    changes = P.unplace(files, rec)
    rec["status"] = "retired"
    rec["ended"] = {"when": now_iso(), "reason": redactor.text(reason)}
    changes.append(P.archive(files, rec, redactor.text(reason)))
    index.put(rec)
    return changes


def retire_ended(root, redactor, files, index):
    """Retire every active rule whose checkable end has come. The caller holds the lock and saves. A rule in a file
    nsit can't write waits, so it doesn't stop the others."""
    done = []
    for rec in list(index.active()):
        if not checkable(rec) or not all(files.writable(f) for f in (
                rec.get("file"), R.path_of(rec), P.PRIVATE_ARCHIVE if rec.get("private") else P.ARCHIVE) if f):
            continue
        evidence = ended(root, rec)
        if evidence and not only_here(root, rec):
            retire(files, index, rec, "Its end came: %s." % evidence, redactor)
            done.append((rec, evidence))
    return done


def save(root, files, index, redactor):
    index.save(redactor)
    for path, text in list(files.pending.items()):
        if text and path.startswith((STATE_DIR, RULES_DIR)) and not path.endswith(".json"):
            files.pending[path] = redactor.text(text)
    files.commit()


def retire_ended_now(root, redactor):
    """For the hooks: check, and retire what ended, under the lock. Returns [(rec, evidence)]."""
    files = P.Files(root)
    if not any(checkable(r) for r in R.Index(root, files).active()):
        return []  # nothing to check: never touch the project
    with locked(root):
        files = P.Files(root)
        index = R.Index(root, files)
        done = retire_ended(root, redactor, files, index)
        if done:
            save(root, files, index, redactor)
    return done


def retired_note(done):
    parts = ["never-say-it-twice retired %s, because %s end came:"
             % ("a rule" if len(done) == 1 else "%d rules" % len(done), "its" if len(done) == 1 else "their")]
    for rec, evidence in done:
        parts.append('%s "%s" (kept until %s): %s.' % (rec["id"], rec["text"], _end_text(rec), evidence))
    parts.append("It no longer applies, so don't follow it; it is in %s with the date and the reason."
                 % " and ".join(sorted({P.PRIVATE_ARCHIVE if rec.get("private") else P.ARCHIVE for rec, _ in done})))
    return " ".join(parts)


def retired_message(done):
    """Shown to the person: the plugin changed their files without being asked, so it says so."""
    return "never-say-it-twice retired " + "; ".join('%s ("%s"): %s' % (rec["id"], one_line(rec["text"])[:60], ev)
                                                   for rec, ev in done)


def _end_text(rec):
    text = (rec.get("until") or {}).get("text") or ""
    return text[6:] if text.lower().startswith("until ") else text


# ---------- ends in words, for Claude to judge ----------

def _log(root, since=None):
    rng = ["%s..HEAD" % since] if since and _commit(root, since) else []
    out = git(["log"] + rng + ["-n", str(LOG_LINES), "--date=short", "--format=%h %ad%d %s"], root)
    return [one_line(line)[:140] for line in (out or "").splitlines()]


def judged(root, files, index, mark=True, redactor=None, everything=False):
    """Rules whose end is in words and that new commits may have met: [(ref, text, end, log lines)].

    Each is listed once for each new commit, so a session that leaves one alone does not see it again
    until the code moves on. everything=True lists them all, for `nsit check`.
    """
    head = _short(root, "HEAD")
    if not head:
        return []
    path = os.path.join(root, *JUDGED.split("/"))
    seen = read_json(path)
    found = []
    for rec in index.active():
        until = rec.get("until") or {}
        if until.get("kind") != "text":
            continue
        if not everything and (until.get("base") == head or (mark and seen.get(rec["id"]) == head)):
            continue
        log = _log(root, until.get("base"))
        if log or everything:
            found.append((rec["id"], rec["text"], _end_text(rec), log, rec["id"]))
    for ref, text, f in P.whole_lines(root, files):
        if not END_WORDS.search(text):
            continue
        key = "%s|%s" % (f, hashlib.sha1(text.encode("utf-8")).hexdigest()[:12])
        if mark and seen.get(key) == head:
            continue
        found.append((ref, text, "", _log(root), key))
    if mark and found and redactor is not None:
        for item in found:
            seen[item[4]] = head
        write_json(root, path, seen, redactor)
    return [item[:4] for item in found]


def judged_note(found):
    parts = ["never-say-it-twice: %s an end in words, and the code has moved on since %s kept. "
             "Judge from the commits whether each has ended:"
             % ("this rule has" if len(found) == 1 else "these rules have", "it was" if len(found) == 1 else "they were")]
    for ref, text, end, log in found:
        parts.append('- %s: "%s"%s Commits since: %s.' % (ref, text, (" Ends: %s." % end) if end else "", " | ".join(log[:LOG_LINES])))
    parts.append("If one has ended, retire it with `nsit retire <id or FILE:LINE> --reason '<what in the log ended it>'`. "
                 "Whoever kept it set that end, so retiring it once the end has come does what they asked; it needs no "
                 "new go-ahead, and the archive keeps it. If it still applies, leave it; it comes up again after the "
                 "next commit.")
    return "\n".join(parts)


def judge_again(root, index, ids):
    """Stop's line for rules shown at session start with an end in words and still active: judged or not, once."""
    left = [rec for rec in index.active() if rec["id"] in ids]
    if not left:
        return None
    # Haiku saw the commit that ended a rule, said so, and left it for the person: "the decision is yours".
    return ("never-say-it-twice: %s an end in words (%s), shown at session start next to commits that may have "
            "ended %s, and %s still active. Whoever kept it set that end, so if the log shows it has come, retire it "
            "now: `nsit retire %s --reason '<the commit that ended it>'`; that does what they asked and needs no new "
            "go-ahead. If it still applies, say so in one line."
            % (", ".join(r["id"] for r in left) + (" has" if len(left) == 1 else " have"),
               "; ".join('"%s"' % _end_text(r) for r in left), "it" if len(left) == 1 else "them",
               "it is" if len(left) == 1 else "they are", left[0]["id"]))
