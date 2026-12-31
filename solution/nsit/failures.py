"""Job 4: learn from what went wrong.

A failed Bash command is saved with its error, through the secret filter, in the plugin's local
state. When a different but similar command works later in the same session, the pair is the
lesson: "use X, not Y: Y fails because <error>". The Stop guard then asks Claude, once, to keep
it as a rule with the failure as its source, or to say the two calls were different tasks.

A failure that looks like the code being wrong (failing tests, type or lint errors) is still saved,
but never paired: fixing the code and running the same tests again is not a fact about the project.
Nor is a look around that named a file the project doesn't have (`head CHANGELOG.md` with no
changelog): the next look shows what is there anyway.

Extension: a command that keeps failing. When a command fails the way it failed in another session,
nothing kept told this session not to run it, so it becomes an instruction even before a fix is found:
what works instead, or else what not to do here and why.
"""

import os
import re

from .own import only_nsit, unquoted
from .shell import SHELL_TOOLS
from .state import STATE, read_json, write_json
from .util import locked, now_iso, one_line

FAILURES = STATE + "/failures.json"
MAX_SAVED = 300          # across sessions, newest kept
MAX_SESSION = 10         # open failures per session
MAX_LATER = 30           # successful commands remembered after a failure, per session
RELATED = 0.5            # how alike a later success must be to count as the fix
REPEATS = 2              # sessions a command must fail in, the same way, before it "keeps failing"
ALIKE_ERRORS = 0.6       # word overlap of two errors that say the same thing

CODE_FAILURE = re.compile("|".join([
    r"\b\d+ (?:failed|failing)\b", r"^\s*FAIL\b", r"\bTests?:\s.*\bfailed\b", r"AssertionError", r"\bassert(?:ion)?\b.*\bfailed\b",
    r"\berror TS\d{4}\b", r"\b\d+ problems? \(\d+ errors?", r"\bSyntaxError\b", r"\bTypeError\b", r"\bReferenceError\b",
    r"\bexpected\b.+\b(?:to (?:be|equal|have|contain)|but (?:got|received))\b",
]), re.I | re.M)
# A file-reading program saying a file isn't there, and no other error beside it. The output also holds
# what the look printed, so other errors are matched only where an error starts a line.
MISSING_FILE = re.compile(r"^(?:\S*/)?(?:cat|head|tail|ls|wc|file|stat|grep|egrep|rg|sed|awk|less|more|tree|find|du|sort|"
                          r"cut|jq|diff|readlink|xargs): .*(?:No such file or directory|cannot (?:access|open|stat)|"
                          r"can't read)", re.M)
OTHER_ERROR = re.compile(r"^\s*(?:fatal|error|npm ERR!|ERR!)\b|command not found|: not found\b|Permission denied|"
                         r"unknown (?:revision|option|command)|ambiguous argument", re.M | re.I)
COMMON = {"the", "and", "for", "with", "from", "run", "exec", "sudo", "true", "false", "null", "head", "echo"}


def words(command):
    return [w for w in re.split(r"[^a-z0-9_]+", (command or "").lower()) if len(w) > 1]


def program(command):
    """The command's first word, past `cd dir &&`, env assignments and sudo."""
    for part in re.split(r"&&|\|\||;", command or ""):
        tokens = [t for t in part.split() if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t) and t != "sudo"]
        if tokens and tokens[0] != "cd":
            return os.path.basename(tokens[0]).lower()
    return ""


def key(command, error=""):
    """A short signature, so the same command failing in two sessions can be told apart from a new one.

    In a chain it is the step the error points at, when one does: `git branch -vv; git log origin/master..HEAD`
    failed on the git log, whose argument git quotes back. Keyed on the first step, Haiku's chain never matched
    the same git log failing in an earlier session, so no session was told it keeps failing."""
    steps = []
    for part in re.split(r"&&|\|\||;|\|", command or ""):
        tokens = [t for t in part.split() if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t) and t != "sudo"]
        if tokens and tokens[0] != "cd":
            plain = [os.path.basename(tokens[0])] + [t for t in tokens[1:] if not t.startswith("-")]
            steps.append((plain, " ".join(plain[:3]).lower()))
    if not steps:
        return ""
    text = str(error or "")
    best, score = steps[0][1], 0
    for plain, signature in steps if len(steps) > 1 and text else ():
        if plain[0] in PRINTS_ONLY:
            continue
        args = [t.strip("'\"") for t in plain[1:]]
        points = sum(2 for a in args if len(a) >= 3 and re.search(r"['`\"]%s['`\"]" % re.escape(a), text))
        points += sum(1 for a in args[1:] if len(a) >= 4 and a in text)
        if points > score:
            best, score = signature, points
    return best


PRINTS_ONLY = {"echo", "printf", "true", ":"}


# ---- a failure a chain hid: `git diff main...HEAD 2>&1; echo "exit: $?"` exits 0, so no failure hook runs ----

# Programs that print what they read: an error line in their output is the file's text, not a failure.
READERS = {"cat", "grep", "egrep", "rg", "ag", "less", "more", "head", "tail", "sed", "awk", "jq", "find", "ls",
           "echo", "printf", "wc", "sort", "diff", "tree", "file", "stat", "bat", "nl"}
ERROR_LINE = re.compile(
    r"^\s*(?:fatal|error|Error|ERROR)(?:\[[\w-]+\])?:\s|^npm ERR!|: command not found\s*$|"
    r": No such file or directory\s*$|^Traceback \(most recent call last\):|\bunknown revision\b|^E: ")
EXIT_SHOWN = re.compile(r"^\W*(?:exit(?:\s*code|\s*status)?|status|code|rc|returned)\W{0,3}([1-9]\d{0,2})\W*$", re.I)


def _output_of(response):
    """What a Bash call printed, whatever shape Claude Code hands it over in."""
    if isinstance(response, dict):
        return "\n".join(str(response.get(k) or "") for k in ("stdout", "stderr", "output", "content"))
    if isinstance(response, list):
        return "\n".join(str(b.get("text") or "") if isinstance(b, dict) else str(b) for b in response)
    return str(response or "")


def masked_error(command, response, tool="Bash"):
    """The error lines of a command that failed while a chain made it look like success, or None.

    It needs both: a chain that can hide an exit code (`;`, `||`, or a pipe into `head`), and a clear error line
    in the output, or an exit code the command echoed. A command that only reads files is never one.
    """
    shell = unquoted(command, tool)
    if not re.search(r";|\|\||(?<![|>&])\|(?!\|)", shell):
        return None
    if key(shell).split(" ")[0] in READERS:
        return None
    out = _output_of(response)
    lines = [l.strip() for l in out.splitlines() if ERROR_LINE.search(l)]
    if "$?" in command:
        lines += [l.strip() for l in out.splitlines() if EXIT_SHOWN.match(l.strip())]
    return "\n".join(lines[:4]) or None


def error_text(error):
    """The part of an error worth keeping: no exit-code line, one line, at most 400 characters."""
    lines = [l.strip() for l in str(error or "").splitlines()]
    lines = [l for l in lines if l and not re.match(r"^(?:Exit code|exit status) -?\d+$", l, re.I)]
    return one_line(" ".join(lines))[:400]


def looks_like_code(error):
    return bool(CODE_FAILURE.search(str(error or "")))


def looks_like_missing_file(error):
    text = str(error or "")
    return bool(MISSING_FILE.search(text)) and not OTHER_ERROR.search(text)


def no_lesson(item):
    """A failure that says nothing about how the project runs: the code is wrong, a file isn't there, or a
    command that only looked around (ls, cat, grep) found nothing."""
    return bool(item.get("code") or item.get("missing") or item.get("looked"))


# Words that start a step of an `if` or a loop, and what only tests or moves around: none of them runs the project.
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{"}
LOOKS = READERS | {"cd", "pwd", "test", "[", "[[", "true", "which", "type", "x", "fi", "done", "}", "esac"}


CLOSERS = {"fi", "done", "}", "esac"}
# Any of these in the output means something went wrong, not only that a file or a match wasn't there.
ERROR_WORD = re.compile(r"\b(?:errors?|fatal|failed|failure|denied|refused|cannot|can't|could not|unable|invalid|"
                        r"not found|unknown|abort(?:ed)?|panic|exception|traceback|timed out)\b", re.I)


def quiet_look(command, error, tool="Bash"):
    """True when a chain ended on a look (ls, cat, grep, echo, test) and printed no error at all: its exit code is
    that look's, so a file or a match wasn't there (`...; git tag; ls .github/workflows 2>/dev/null`, or
    `git rev-parse --verify -q main && echo yes`). Haiku was held for a lesson from both, and there is none."""
    from .shell import commands_of, substitutions
    # The exit code is the last list item's: what follows the last `;` or new line (quoted text blanked first).
    items = [i for i in re.split(r";|\n", unquoted(substitutions(command or "")[0], tool)) if i.strip()]
    items = [i for i in items if i.split()[0] not in CLOSERS]
    steps = commands_of(items[-1], tool) if items else None
    if not steps:
        return False
    for step in steps:
        words = step.split()
        while words and words[0] in KEYWORDS:
            words = words[1:]
        verify = words[:2] == ["git", "rev-parse"] and "--verify" in words and ("-q" in words or "--quiet" in words)
        if words and os.path.basename(words[0]) not in LOOKS and not verify:
            return False
    text = "\n".join(l for l in str(error or "").splitlines()
                     if not re.match(r"^\s*(?:Exit code|exit status) -?\d+\s*$", l, re.I))
    if "$?" in command:  # it printed an exit code: the step that failed is the one before the echo
        return False
    return not ERROR_WORD.search(text) and not any(ERROR_LINE.search(l) for l in text.splitlines())


def only_looked(command, tool="Bash"):
    """True when every command in it only reads or prints (`ls a; cat .npmrc`, `grep -r foo src`): when such a
    command fails, a file or a match wasn't there. Haiku kept "don't ls files that don't exist" from one."""
    from .shell import commands_of  # a command inside $(...) is listed on its own; "x" stands in for it
    found = commands_of(command or "", tool)
    if not found:
        return False
    for step in found:
        words = step.split()
        while words and words[0] in KEYWORDS:
            words = words[1:]
        if words and os.path.basename(words[0]) not in LOOKS:
            return False
    return True


def alike(failed, worked, error=""):
    """How much a later successful command looks like the fix for a failed one, 0 to about 1.5."""
    if not failed or not worked or failed.strip() == worked.strip():
        return 0.0  # the same command working later means the code was fixed, not that the project works differently
    a, b = set(words(failed)) - COMMON, set(words(worked)) - COMMON
    if not a or not b:
        return 0.0
    score = len(a & b) / len(a | b)
    if program(failed) and program(failed) == program(worked):
        score += 0.3
    err = set(words(error))
    if any(len(w) >= 4 and w in err and w not in a for w in b):
        score += 0.3  # the error names what worked ("use pnpm", "vitest: not found")
    if any(len(x) >= 4 and len(y) >= 4 and x != y and (x in y or y in x) for x in a - b for y in b - a):
        score += 0.2  # python / python3, test / vitest
    return round(score, 2)


def _session_path(root, sid):
    from .state import _path, _safe
    return _path(root, "sessions", _safe(sid) + ".json")


def _load(root):
    data = read_json(os.path.join(root, *FAILURES.split("/")))
    data.setdefault("next_id", 1)
    data.setdefault("items", [])
    return data


def all_failures(root):
    return _load(root)["items"]


def get(root, fid):
    for item in all_failures(root):
        if item.get("id") == fid:
            return item
    return None


def latest(root):
    items = all_failures(root)
    return items[-1] if items else None


def _verb(k):
    return " ".join((k or "").split()[:2])  # `git log`, `npm run`


def same_failure(a, b):
    """Two saved failures of one command failing the same way: the same command, or the same program and
    subcommand with an error that says the same (`git log origin/master` and `git log origin/master..HEAD`)."""
    if no_lesson(a) or no_lesson(b) or not a.get("key") or not b.get("key"):
        return False
    if a["key"] == b["key"]:
        return True
    if _verb(a["key"]) != _verb(b["key"]):
        return False
    ea, eb = set(words(a.get("error"))) - COMMON, set(words(b.get("error"))) - COMMON
    return bool(ea and eb) and len(ea & eb) / len(ea | eb) >= ALIKE_ERRORS


def _covering(index, ids, item):
    """A kept rule that already speaks to this failure: kept from one of these failures, or naming the command."""
    if index is None:
        return None
    for rec in index.active():
        src = rec.get("source") or {}
        if src.get("failure") in ids:
            return rec
        if src.get("kind") == "failure" and item["key"] and item["key"] in (src.get("text") or "").lower():
            return rec
    return None


def record_failure(root, sid, tool, tool_input, error, revision, redactor, index=None):
    """Save a failed Bash command. Returns the saved item, or None when it is not worth keeping.

    The item comes back with `earlier`: the same failure in other sessions, when it now keeps failing
    (REPEATS sessions or more), and `covered_by`: a kept rule that already speaks to it.
    """
    command = str((tool_input or {}).get("command") or "") if isinstance(tool_input, dict) else ""
    if tool not in SHELL_TOOLS or not command.strip() or only_nsit(command, tool):
        return None
    with locked(root):
        data = _load(root)
        fid = "f%d" % data["next_id"]
        data["next_id"] += 1
        item = {"id": fid, "when": now_iso(), "session": sid, "tool": tool,
                # the key is made from the filtered command: `curl deploy:<password>` lower-cased is still the password
                "command": redactor.text(one_line(command))[:300], "key": key(redactor.text(command), error),
                "error": error_text(redactor.text(str(error or ""))), "code": looks_like_code(error)}
        if not item["code"] and looks_like_missing_file(error):
            item["missing"] = True
        elif not item["code"] and (only_looked(command, tool) or quiet_look(command, error, tool)):
            item["looked"] = True
        missing, instead = base_branch_instead(root, command, item["error"])
        if instead:
            item["instead"] = {"missing": missing, "base": instead}
        before = [f for f in data["items"] if f.get("session") != sid and same_failure(f, item)]
        if len({f.get("session") for f in before}) + 1 < REPEATS:
            before = []
        cover = _covering(index, {fid} | {f["id"] for f in before}, item) if before else None
        data["items"] = (data["items"] + [item])[-MAX_SAVED:]
        write_json(root, os.path.join(root, *FAILURES.split("/")), data, redactor)
        if not no_lesson(item):
            sess = read_json(_session_path(root, sid))
            sess["seq"] = int(sess.get("seq") or 0) + 1  # orders failures and successes within the session
            open_ = [f for f in sess.get("failures", []) if f.get("id") != fid]
            if not before:  # a new failure while finding out why another command keeps failing
                pending = [f for f in open_ if f.get("repeats") and f.get("revision") == revision and not f.get("asked")]
                if pending:
                    item["open_repeat"] = {"id": pending[-1]["id"], "command": pending[-1].get("command", "")}
            repeats = [f["id"] for f in before] if not cover else []  # Stop asks about it even with no fix found
            open_.append(dict(item, revision=revision, asked=False, seq=sess["seq"], repeats=repeats))
            sess["failures"] = open_[-MAX_SESSION:]
            write_json(root, _session_path(root, sid), sess, redactor)
    return dict(item, earlier=before, covered_by=cover)


def repeating(root, index=None):
    """Commands that keep failing, newest first: [(latest failure, all its failures, covering rule or None)]."""
    groups = []
    for item in all_failures(root):
        if no_lesson(item):
            continue
        for g in groups:
            if same_failure(g[-1], item):
                g.append(item)
                break
        else:
            groups.append([item])
    out = []
    for g in groups:
        if len({f.get("session") for f in g}) >= REPEATS:
            out.append((g[-1], g, _covering(index, {f["id"] for f in g}, g[-1])))
    out.sort(key=lambda x: x[0].get("when") or "", reverse=True)
    return out


def record_success(root, sid, tool, tool_input):
    """Remember a command that worked, but only while this session has an open failure it might fix.

    This runs after every tool call, so it returns before doing any work when there is nothing open.
    """
    command = str((tool_input or {}).get("command") or "") if isinstance(tool_input, dict) else ""
    if tool not in SHELL_TOOLS or not command.strip() or only_nsit(command, tool):
        return
    sess = read_json(_session_path(root, sid))
    if not any(not f.get("asked") for f in sess.get("failures", [])):
        return
    from .redact import Redactor
    redactor = Redactor(root)
    with locked(root):
        sess = read_json(_session_path(root, sid))
        sess["seq"] = int(sess.get("seq") or 0) + 1
        later = sess.get("later", [])
        later.append({"seq": sess["seq"], "command": redactor.text(one_line(command))[:300]})
        sess["later"] = later[-MAX_LATER:]
        write_json(root, _session_path(root, sid), sess, redactor)


def pairs(sess, revision):
    """Open failures of this session with the later commands that look like their fix.

    A failure counts only if nothing was kept since it (the index revision is unchanged), so a session
    that already kept the lesson is never asked again.
    """
    found = []
    later = sess.get("later", [])
    for f in sess.get("failures", []):
        if f.get("asked") or f.get("revision") != revision:
            continue
        fixes = sorted(((alike(f["command"], l["command"], f.get("error")), l["command"]) for l in later
                        if int(l.get("seq") or 0) > int(f.get("seq") or 0)), reverse=True)
        fixes = [cmd for score, cmd in fixes if score >= RELATED]
        # A command that keeps failing is worth an instruction even with no fix, and so is a missing base branch
        # when the repo has exactly one other: the lesson is known without trying it.
        if fixes or f.get("repeats") or f.get("instead"):
            found.append((f, fixes[:2]))
    return found


def mark_asked(sess):
    for f in sess.get("failures", []):
        f["asked"] = True
    sess.pop("later", None)


def _history(earlier):
    return "; ".join("%s on %s: %s" % (f["id"], (f.get("when") or "")[:10], (f.get("error") or "no error text")[:120])
                     for f in earlier[-3:])


def failure_note(item):
    """Added to Claude's context right after a failure that may teach something about the project."""
    earlier, cover = item.get("earlier") or [], item.get("covered_by")
    if earlier and cover:
        return ("never-say-it-twice: `%s` failed again (%s), and %s was kept from a failure like it: \"%s\". "
                "Follow it. If it no longer holds, change it: `nsit replace %s --rule '...' --why '...' --failure %s`."
                % (item["command"][:160], item["id"], cover["id"], cover["text"], cover["id"], item["id"]))
    if earlier:
        n = len({f.get("session") for f in earlier}) + 1
        return ("never-say-it-twice: `%s` keeps failing: this is the %s session it failed in, the same way (%s). "
                "Nothing kept tells a session how to do this here, so the next one will run it again. Find out why "
                "before you go on, and keep what you learn as an instruction: what works, with `nsit add --rule "
                "'Use ..., not ...' --why '<why this fails here>' --failure %s`, or if nothing works, what not to do: "
                "`nsit add --rule 'Do not run ... here; ...' --why '...' --failure %s`."
                % (item["command"][:160], _nth(n), _history(earlier), item["id"], item["id"]))
    note = ("never-say-it-twice saved this failed command as %s. If a different command or way turns out to "
            "work, that is a fact about this project worth keeping: `nsit add --rule '...' --why '...' --failure %s` "
            "records it with this failure as its source.%s" % (item["id"], item["id"], block_hint(item)))
    other = item.get("open_repeat")
    if other:
        note += (" If what you keep is why `%s` keeps failing, give it `--failure %s` instead: that is the failure "
                 "sessions keep hitting, and this one only helped find out why." % (other["command"][:120], other["id"]))
    return note


RANGE = re.compile(r"(?:^|\s)([\w./-]+?)\.\.\.?HEAD\b")
BASES = ("main", "master", "trunk", "develop")


def failed_range(command, error):
    """The `name..HEAD` range in a command that its error names, else its first one. In
    `git log master..HEAD; git log main..HEAD` only main..HEAD failed: Haiku was told to block master.."""
    found = list(RANGE.finditer(command or ""))
    for m in found:
        if re.search(r"['`\"]%s\.\.\.?HEAD['`\"]" % re.escape(m.group(1)), error or ""):
            return m
    return found[0] if found else None


def base_branch_instead(root, command, error):
    """(missing, base) when a range names a base branch this repo doesn't have and exactly one other base branch
    exists: `main..HEAD` in a repo whose only base is `master`. The lesson is then known before any fix is tried."""
    m = failed_range(command, error)
    if not m or "unknown revision" not in (error or "") or m.group(1) not in BASES:
        return None, None
    have = []
    for b in BASES:
        import subprocess
        try:
            ok = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "-q", "refs/heads/" + b],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return None, None
        if ok:
            have.append(b)
    return (m.group(1), have[0]) if m.group(1) not in have and len(have) == 1 else (None, None)


def _has_branch(root, name):
    import subprocess  # here, not at the top: a hook that runs no git doesn't pay for loading it
    try:
        return subprocess.run(["git", "-C", root, "rev-parse", "--verify", "-q", "refs/heads/" + name],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True  # can't tell: never stop a command on a guess


def missing_base(root, active, command, tool="Bash"):
    """(rule, missing, base) when a kept rule was learned from a range on a base branch this repo doesn't have,
    and this command uses that branch again while it is still missing: such a command can only fail.

    Haiku kept "Use master, not main" in CLAUDE.md, cited it the next session, and still ran main..HEAD beside
    master..HEAD to compare. Stopping it costs nothing: it could not have worked."""
    names = {m.group(1) for m in RANGE.finditer(unquoted(command, tool))}
    if not names & set(BASES):
        return None
    learned = {f["id"]: f["instead"] for f in all_failures(root) if f.get("instead")}
    for rec in active:
        instead = learned.get((rec.get("source") or {}).get("failure"))
        if instead and instead["missing"] in names and not _has_branch(root, instead["missing"]) \
                and _has_branch(root, instead["base"]):
            return rec, instead["missing"], instead["base"]
    return None


def missing_base_reason(rec, missing, base):
    return ('never-say-it-twice blocked this call: rule %s ("%s") was learned when a range on `%s` failed here. '
            "This repo has no `%s` branch, and `%s` is its only base branch, so `%s..HEAD` can only fail. Nothing in "
            "this command ran: run it with `%s` instead." % (rec["id"], one_line(rec["text"])[:120], missing, missing,
                                                             base, missing, base))


def block_hint(item):
    """Ask for a block on the form that failed, when it names something this repo doesn't have."""
    m = failed_range(item.get("command"), item.get("error"))
    if not m or "unknown revision" not in (item.get("error") or ""):
        return ""
    form = re.escape(m.group(1)) + r"\.\."
    known = ""
    instead = item.get("instead")
    if instead:
        known = (" This repo has no `%(missing)s` branch, and `%(base)s` is its only base branch, so the lesson is "
                 "already known: keep `Use %(base)s, not %(missing)s, as the base branch` now, before you answer, "
                 "and use `%(base)s` for the request." % instead)
    # Haiku once read the block as the whole step, decided it was more than it had been asked for, and kept nothing.
    return (known + " Keep the rule either way; a block is a choice on top of it. A ref this repo doesn't have can "
            "never work here, so `--pattern '%s' --block-first` on the same command stops a later session before it "
            "runs that form, and tells it the rule. Match only that form, never a bare word other commands use."
            % form)


def _nth(n):
    return {2: "second", 3: "third", 4: "fourth", 5: "fifth"}.get(n, "%dth" % n)


def stop_reason(found):
    lines = []
    repeated = False
    for f, fixes in found:
        if fixes:
            lines.append("`%s` failed earlier in this session (%s: %s), and later `%s` worked."
                         % (f["command"][:160], f["id"], f["error"][:200] or "no error text", fixes[0][:160]))
        elif f.get("instead") and not f.get("repeats"):
            lines.append("`%s` failed in this session (%s): this repo has no `%s` branch, and `%s` is its only base "
                         "branch." % (f["command"][:160], f["id"], f["instead"]["missing"], f["instead"]["base"]))
        else:
            repeated = True
            lines.append("`%s` keeps failing: it failed in this session (%s: %s) as it did before (%s), and nothing "
                         "kept says how to do it here." % (f["command"][:160], f["id"], f["error"][:200] or "no error text",
                                                           ", ".join(f.get("repeats") or [])))
    fid = found[0][0]["id"]
    # Whether the request comes again doesn't matter: the next session that needs the same thing runs the same
    # command. A smaller model read "a one-off" as "this request won't come again" and kept nothing.
    why = ("Keep it whether or not this request comes again: a branch, script, tool, path or remote that is "
           "different here is a fact about this project, and the next session will run the same command. It needs "
           "no separate go-ahead: keeping what a session learned is what this project has the plugin for, and "
           "`nsit retire` takes a rule back.")
    if repeated:
        why += " A command that failed the same way in an earlier session is never a one-off."
        skip = ""
    elif not any(fixes for _, fixes in found):  # a missing base branch: nothing to tell apart
        skip = ""
    else:
        skip = (" Skip it only when the two commands did different things, or the failure came from a typo or something "
                "passing (a network error, a busy port), and end the turn with a one-line note saying which.")
    return ("never-say-it-twice: %s Keep what it taught, so the next session does not fail the same way: "
            "`nsit add --rule 'Use ..., not ...' --why '<what fails and why>' --failure %s`, or, when nothing works, "
            "what not to do: `nsit add --rule 'Do not run ... here; ...' --failure %s` (or `nsit replace` if a kept "
            "rule says otherwise). %s%s%s" % (" ".join(lines), fid, fid, why, skip, block_hint(found[0][0])))


def source_of(item):
    """A rule's source for a failure: the command and its error, as the CLI writes it."""
    return {"kind": "failure", "text": "`%s` failed: %s" % (item["command"], item["error"] or "no error text"),
            "failure": item["id"]}

