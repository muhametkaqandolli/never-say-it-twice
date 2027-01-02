"""Hook entry point: `nsit-hook <Event>` reads the event's JSON on stdin and prints the hook's JSON answer.

A hook must never break the session. Any error is reported on stderr and the hook exits 0, so
Claude Code carries on as if the plugin were not there. Every handler works on local files and
local git only, and stays well inside its timeout.
"""

import importlib
import json
import os
import re
import sys

from .shell import SHELL_TOOLS, commands_of
from .util import STATE_DIR, below, has_rules, locked, now_iso, one_line, one_walk, nsit_root, project_root, session_key


class _Lazy:
    """A module imported the first time it is used. A hook runs in a fresh Python each time, and starting
    and importing are most of its time, so each event loads only the modules it needs."""

    def __init__(self, name):
        self._name, self._module = name, None

    def __getattr__(self, attr):  # only for names the proxy itself doesn't have
        if self._module is None:
            self._module = importlib.import_module("." + self._name, __package__)
        return getattr(self._module, attr)


capture, draft, ending, enforce, failures, generated, moved, nested, own, stale, state, tidy, triggers, weaker = (
    _Lazy(n) for n in ("capture", "draft", "ending", "enforce", "failures", "generated", "moved", "nested", "own", "stale",
                       "state", "tidy", "triggers", "weaker"))
P, R, S = _Lazy("places"), _Lazy("rules"), _Lazy("similar")


def Redactor(root):
    """The secret filter for this project. Its patterns take longer to load than the rest of the plugin together, so
    a hook that writes nothing doesn't load it."""
    from . import redact
    return redact.Redactor(root)


HANDLERS = {}


def handler(event):
    def register(fn):
        HANDLERS[event] = fn
        return fn
    return register


def _candidates(root, files, index):
    for rec in index.active():
        yield rec["id"], rec["text"], rec.get("file") or ""
    for ref, text, f in P.whole_lines(root, files):
        yield ref, text, f


@handler("SessionStart")
def session_start(data, root):
    """Job 2: retire rules whose end came, show ends in words next to the log, and list stale instructions.

    Job 3: after a compaction, rules may come up again.
    """
    sid = data.get("session_id")
    state.clear_last_prompt(root, sid, ending=False)  # an earlier session's prompt goes with it
    redactor = Redactor(root)
    if data.get("source") == "compact":
        triggers.forget_shown(root, sid, redactor)
    if P.instruction_files(root) or os.path.isdir(os.path.join(root, ".claude")):
        state.note_session(root, sid, redactor)  # extension: rules that never come up, counted in sessions
    notes, out = [], {}
    converted = R.convert_once(root)  # before anything reads the rules
    if converted:  # the person hears of it now, not after the next tool call
        state.take_announcements(root)
        out["systemMessage"] = "never-say-it-twice: " + converted
    retired = ending.retire_ended_now(root, redactor)
    if retired:
        notes.append(ending.retired_note(retired))
        said = redactor.text(ending.retired_message(retired))
        out["systemMessage"] = out["systemMessage"] + "\n" + said if out.get("systemMessage") else said
    files = P.Files(root)
    index = R.Index(root, files)
    found = ending.judged(root, files, index, mark=True, redactor=redactor)
    if found:
        notes.append(ending.judged_note(found))
        kept = [ref for ref, _, _, _ in found if R.ID_RE.fullmatch(ref)]  # kept rules only, not a person's lines
        if kept:
            sess = state.session(root, sid)
            sess["judged"] = {"keys": kept, "revision": index.revision, "asked": False}
            state.save_session(root, sid, sess, redactor)
    left = _drafts_left(root, sid, redactor, files, index)
    if left:
        notes.append(left[0])
        if left[1]:
            out["systemMessage"] = (out.get("systemMessage", "") + "\n" if out.get("systemMessage") else "") + left[1]
    items = _stale_for_session(root, sid, files, index, redactor)
    if items:
        notes.append(stale.note(items))
    untidy = _for_session("tidy", root, sid, files, index, redactor)  # job 5
    if untidy:
        notes.append(tidy.note(untidy))
    if not notes:
        return out or None
    out["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": redactor.text("\n\n".join(notes))}
    return out


def _drafts_left(root, sid, redactor, files, index):
    """A draft an earlier session left open is asked about once more, and dropped when a session that had a turn left it
    open again. Nothing is kept here, however sure its words sound: they may come from an issue the person pasted.
    Returns (note for Claude, message for the person), the message for drafts whose words say they last."""
    waiting = [d for d in draft.open_drafts(root) if d.get("session") != sid and d.get("asked_in") != sid]
    if not waiting:
        return None
    asked = [d for d in waiting if int(d.get("asked") or 0) < 1]
    dropped = [d for d in waiting if int(d.get("asked") or 0) >= 1]
    if dropped:
        with locked(root):
            for d in dropped:
                draft.close(root, d["id"], redactor)
    if asked:
        candidates = list(_candidates(root, files, index))
        for d in asked:  # looked up again: the lines have moved or changed since the prompt
            d["outdated"] = draft.outdated(d["words"], candidates)
        draft.mark_asked(root, asked, sid, redactor)
    return redactor.text(draft.start_note(asked, dropped)), redactor.text(draft.start_message(asked, dropped))


# What the session-start pass reports, and Stop checks was seen to.
FINDINGS = ("stale", "tidy")


def _finding(kind):
    """(scan, key, stop reason, state file, sessions) for one kind of finding."""
    if kind == "stale":
        return stale.scan, stale.key, stale.stop_reason, stale.REPORTED, stale.MAX_REPORTS
    return (lambda root, files, index: tidy.scan(root, files, index, everything=False),
            tidy.key, tidy.stop_reason, tidy.REPORTED, tidy.MAX_REPORTS)


def _for_session(kind, root, sid, files, index, redactor):
    """Findings not yet reported in this session; the ones to fix now are remembered for the Stop check."""
    if not P.instruction_files(root) and not index.active():
        return []
    scan, key, _, where, most = _finding(kind)
    sess = state.session(root, sid)
    known = (sess.get(kind) or {}).get("keys") or []
    everything = scan(root, files, index)
    if kind == "stale":
        gone = moved.found(everything)
        if gone != (sess.get("gone") or []):
            sess["gone"] = gone  # the first use of each is held once (moved.py)
            state.save_session(root, sid, sess, redactor)
    items = stale.fresh(root, sid, everything, redactor, already=known, where=where, keyfn=key, most=most)
    now = [it["id"] for it in items if it.get("fix_now", True)]
    if now:
        sess[kind] = {"keys": known + now, "revision": index.revision, "asked": False}
        state.save_session(root, sid, sess, redactor)
    return items


def _stale_for_session(root, sid, files, index, redactor):
    return _for_session("stale", root, sid, files, index, redactor)


def _left_as_they_were(sess, root, files, index):
    """Stop's check: findings reported for fixing now, untouched since, and still there. Asks once per session."""
    reasons = []
    for kind in FINDINGS:
        st = sess.get(kind) or {}
        if not st.get("keys") or st.get("asked"):
            continue
        scan, key, stop_reason, _, _ = _finding(kind)
        st["asked"] = True
        if st.get("revision") != index.revision:
            continue  # something was kept, updated or retired since: Claude saw to it
        keys = set(st["keys"])
        left = [it for it in scan(root, files, index) if key(it) in keys]
        if left:
            reasons.append(stop_reason(left))
    return reasons


@handler("SessionEnd")
def session_end(data, root):
    """The raw prompt never outlives its session: the last one, kept as the default source of a rule, goes now."""
    state.clear_last_prompt(root, data.get("session_id"), ending=True)
    return None


def _unblocked_breaks(index, since):
    """A rule broken twice, the second time this turn, with no pattern: the next break would go through unblocked.
    Haiku counted both breaks of the --force line and never ran the `nsit enforce` the break's note asked for."""
    out = []
    for rec in index.active():
        breaks = rec.get("breaks") or []
        if rec.get("enforce") or len(breaks) < 2 or (breaks[-1].get("when") or "") < since:
            continue
        pattern = enforce.suggest_pattern(rec.get("text"))
        if not pattern:
            continue  # the rule names no command: whether a pattern fits is not for a hook to guess
        out.append(
            "never-say-it-twice: %s has been broken %d times, the last time this turn, and has no pattern, so the "
            "hooks cannot block the next break. The rule names a command, so add one now, without asking first: "
            "`nsit enforce %s --tool Bash --pattern '%s'`. If the breaks were not that command, finish."
            % (rec["id"], len(breaks), rec["id"], pattern))
        break
    return out


@handler("UserPromptSubmit")
def user_prompt_submit(data, root):
    """Job 1: save the prompt as the default source, and note a rule-like prompt so Claude keeps it."""
    prompt = data.get("prompt") or ""
    sid = data.get("session_id")
    redactor = Redactor(root)
    state.save_last_prompt(root, redactor.text(prompt), sid, redactor)
    typed = capture.typed(prompt)  # what the person said; a pasted log or mail states no rule of theirs
    found = capture.classify(prompt)
    about = prompt if found.get("pasted") else typed
    files = P.Files(root)
    index = R.Index(root, files)
    sess = state.session(root, sid)
    drafts = []
    if not found["correction"]:  # a correction is counted with `nsit break`, as before
        from .util import person
        found_drafts = draft.find(prompt, root, here=below(root, os.environ.get("CLAUDE_PROJECT_DIR")))
        if found_drafts:
            candidates = list(_candidates(root, files, index))
            for d in found_drafts:
                d["outdated"] = [list(hit) for hit in draft.outdated(d["words"], candidates)]
        drafts = draft.save_found(root, found_drafts, person(root), sid, index.revision, redactor)
    related = []
    if found["strength"] or drafts:
        related = [(ref, text, where) for ref, text, where, _, _ in S.find(about, _candidates(root, files, index), limit=3)]
    if found["strength"] == "strong" or drafts:
        sess["pending"] = {"cue": found["cue"] or drafts[0]["words"][:80], "revision": index.revision,
                           "when": now_iso(),  # never the prompt itself
                           # with drafts, a reason the draft found; the whole prompt's shape says too little
                           "reason": any(d.get("why") for d in drafts) if drafts else capture.gives_reason(typed),
                           "known": sorted(index.rules),  # a rule not among them was kept after this prompt
                           "drafts": [d["id"] for d in drafts]}
        if related and not found["correction"]:
            sess["pending"]["related"] = related[0][0]  # its ref only: the Stop hold names the line to keep it with
    else:
        sess.pop("pending", None)
    state.save_session(root, sid, sess, redactor)
    notes = []
    task_rules = triggers.for_prompt(root, files, sid, prompt)  # job 3: rules for the task this prompt names
    if task_rules:
        triggers.mark(root, sid, [rec for rec, _ in task_rules], "prompt", redactor)
        notes.append(triggers.prompt_note(task_rules))
    if capture.asks_tidy(typed):
        notes.append(capture.TIDY_NOTE)
    if drafts:
        notes.append(redactor.text(draft.prompt_note(
            drafts, related, capture.FILTERED, capture.SAME_LINE % {"ref": related[0][0]} if related else "",
            draft.for_now_only(prompt))))
    elif found["strength"]:
        note = capture.nudge(redactor.text(found["cue"]), found["correction"], related)
        who = capture.relayed(typed)
        if who:
            note += "\n" + capture.RELAYED_NOTE % (who, who, who)
        notes.append(note)
    if drafts and capture.relayed(typed):
        who = capture.relayed(typed)
        notes.append(capture.RELAYED_NOTE % (who, who, who))
    if (drafts or found["strength"] == "strong") and not found["correction"]:
        changed = draft.changes(prompt)
        lines = list(_candidates(root, files, index)) if changed else []
        if lines:
            shown = {ref for ref, _, _ in related} | {hit[0] for d in drafts for hit in d.get("outdated") or []}
            near = draft.closest(changed, lines, skip=shown)
            if near or not shown:
                notes.append(redactor.text(draft.old_line_note(near, drafts[0]["id"] if len(drafts) == 1 else None)))
    if not notes:
        return None
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n\n".join(notes)}}


@handler("PreToolUse")
def pre_tool_use(data, root):
    """Jobs 3 and 6 below; and the plugin's own plain `nsit` call runs without a permission prompt.

    In a normal interactive session nothing is allowed in advance, so without this every rule Claude
    keeps would wait at a prompt. A call that a rule holds or blocks stays held or blocked, and in plan
    mode, where nothing should be written, the call gets Claude Code's normal flow.

    An `nsit` call chained to other commands would need a prompt that nobody may answer (an unattended run),
    so it is refused at once with how to rerun it plainly. A rule never depends on an approval.

    The one thing that does is taking a block away: a call that weakens a rule that blocks asks the person, in every
    mode. With nobody to answer, Claude Code refuses it and the block holds.
    """
    command = (data.get("tool_input") or {}).get("command") if data.get("tool_name") in SHELL_TOOLS else None
    mode = data.get("permission_mode")
    if command and mode not in ("plan", "bypassPermissions") and own.chained_nsit(command, data["tool_name"]):
        # Refused before the rules look at it: nothing in it runs, so it breaks no rule and uses up no hold.
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": own.CHAINED}}
    held = _moved_first(data, root)
    if held:  # before the rules look at it: a held call has not run, so it must not count as a break
        return held
    out = all_rules_before(data, root)
    spec = (out or {}).get("hookSpecificOutput") or {}
    asked = weaker.ask(command, root, data["tool_name"], data.get("cwd") or root) \
        if command and "nsit" in command.lower() and spec.get("permissionDecision") != "deny" else None
    if asked:
        spec = dict(spec, hookEventName="PreToolUse", permissionDecision="ask", permissionDecisionReason=asked)
        out = dict(out or {}, hookSpecificOutput=spec)
    elif command and mode != "plan" and spec.get("permissionDecision") != "deny" \
            and own.own_call(command, nsit_root(root, data.get("cwd")), data["tool_name"], data.get("cwd")):
        spec = dict(spec, hookEventName="PreToolUse", permissionDecision="allow", permissionDecisionReason=own.REASON)
        out = dict(out or {}, hookSpecificOutput=spec)
    if command and spec.get("permissionDecision") != "deny":
        try:
            generated.started(root, data)  # job 4: what a project script rewrites is generated
        except Exception:  # never cost the call its decision
            pass
    return out


def _moved_first(data, root):
    """Hold a call once per session for each thing it uses that an instruction names and that has moved or gone."""
    sid = data.get("session_id")
    sess = state.session(root, sid)
    if not sess.get("gone"):
        return None
    tool, tool_input = data.get("tool_name") or "", data.get("tool_input") or {}
    if tool in SHELL_TOOLS and own.only_nsit(str(tool_input.get("command") or ""), tool):
        return None
    done = sess.get("gone_held") or []
    hits = [i for i in moved.first_use(root, sess["gone"], tool, tool_input, data.get("cwd")) if moved.name(i) not in done]
    if not hits:
        return None
    redactor = Redactor(root)
    with locked(root):
        sess = state.session(root, sid)
        sess["gone_held"] = sorted(set(sess.get("gone_held") or []) | {moved.name(i) for i in hits})
        state.save_session(root, sid, sess, redactor)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": redactor.text(moved.hold_reason(hits))}}


def all_rules_before(data, root):
    """The project's rules for this call, and then those of each repository inside it that the call touches: a session
    started in a folder with several repositories is held to the rules each one keeps."""
    out = rules_before(data, root)
    said = [out] if out else []
    # A blocked call never runs, so its other rules can wait. One that is only held runs next time: say them all now.
    if not _blocked(out):
        for top, paths in nested.touched(root, data.get("tool_name") or "", data.get("tool_input") or {}, data.get("cwd")).items():
            found = rules_before(data, top, paths)
            if found:
                spec = found["hookSpecificOutput"]
                key = "permissionDecisionReason" if _denied(found) else "additionalContext"
                spec[key] += " (Kept in the repository %s. To change it, name that: `nsit --project \"%s\" <command>`.)" \
                    % (below(root, top), top.replace(os.sep, "/"))
                said.append(found)
                if _blocked(found):
                    break
    if len(said) < 2:
        return said[0] if said else None
    specs = [one["hookSpecificOutput"] for one in said]
    text = " ".join(s.get("permissionDecisionReason") or s.get("additionalContext") or "" for s in specs)
    spec = {"permissionDecision": "deny", "permissionDecisionReason": text} if any(_denied(one) for one in said) \
        else {"additionalContext": text}
    return {"hookSpecificOutput": dict(spec, hookEventName="PreToolUse")}


def _denied(out):
    return bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"


def _blocked(out):
    return _denied(out) and not out["hookSpecificOutput"]["permissionDecisionReason"].startswith(triggers.HELD)


def rules_before(data, root, paths=None):
    """paths: what the call names in this repository, when that is one inside the session's folder (nested.py).

    Job 6: remind on the first break of a rule, block from the second.

    Job 3: bring up the moment rules for this call and the folder rules for its paths, once per session.
    A note reaches Claude only after the call has run, so a rule that must come first (a moment rule,
    or a folder rule before a write) holds the call once instead.
    """
    if not has_rules(root):
        return None  # no kept rule yet: nothing to check or bring up, so nothing more to load
    tool, tool_input, sid = data.get("tool_name") or "", data.get("tool_input") or {}, data.get("session_id")
    command = tool_input.get("command") if tool in SHELL_TOOLS else None
    if command and not own.only_nsit(command, tool):
        known = failures.missing_base(root, R.Index(root, P.Files(root)).active(), command, tool)
        if known:  # a range on a base branch a kept rule says this repo doesn't have: it can only fail
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": failures.missing_base_reason(*known)}}
    out = enforce.check(root, tool, tool_input, data.get("cwd"))
    if out and out["hookSpecificOutput"].get("permissionDecision") == "deny":
        return out  # a blocked call never runs, so its other rules can wait for the next one
    reminder = out["hookSpecificOutput"].get("additionalContext", "") if out else ""
    files = P.Files(root)
    moment = triggers.for_tool(root, files, sid, tool, tool_input)
    notes, holds = triggers.for_folder(root, files, sid, tool, tool_input, below(root, data.get("cwd")), paths)
    if not (moment or notes or holds):
        return out
    redactor = Redactor(root)
    triggers.mark(root, sid, [rec for rec, _ in moment], "before " + tool, redactor)
    triggers.mark(root, sid, [rec for rec, _ in notes + holds], "file", redactor)
    if moment or holds:
        reason = " ".join(x for x in (triggers.hold_reason(moment + holds),
                                      triggers.folder_note(notes) if notes else "", reminder) if x)
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "additionalContext": " ".join(x for x in (triggers.folder_note(notes), reminder) if x)}}


MAY_END = re.compile(r"\bgit\s+(?:merge|pull|tag|rebase|cherry-pick|mv|rm|branch\s+-[dD]|switch|checkout|reset)\b|"
                     r"(?:^|[\s;&|(])(?:mv|rm|rmdir|mkdir|touch|cp)\s")
MOVES = re.compile(r"\bgit\s+(?:mv|rm|merge|pull|rebase|checkout|switch|reset)\b|(?:^|[\s;&|(])(?:mv|rm|rmdir)\s")


@handler("PostToolUse")
def post_tool_use(data, root):
    """Job 4: while a failure is open, remember the commands that worked after it.

    Job 2: after a command or write that could end a rule or move what an instruction points at, check again.
    """
    sid, tool, tool_input = data.get("session_id"), data.get("tool_name") or "", data.get("tool_input") or {}
    command = str(tool_input.get("command") or "") if tool in SHELL_TOOLS and isinstance(tool_input, dict) else ""
    if own.only_nsit(command, tool):
        failures.record_success(root, sid, tool, tool_input)
        return kept_message(root, sid, nsit_root(root, data.get("cwd")))
    hidden = failures.masked_error(command, data.get("tool_response"), tool) if command else None
    if hidden:  # it failed, but the chain made it look like success: the same as a failure, never a fix
        return _failure_note(data, root, hidden, "PostToolUse", MASKED)
    failures.record_success(root, sid, tool, tool_input)
    made = _generated(data, root, sid) if command else None
    # PowerShell's Remove-Item, Move-Item and their aliases are read as the rm and mv they are.
    seen = command if tool != "PowerShell" else "; ".join(commands_of(command, tool) or [command])
    may_end = tool in ("Write", "NotebookEdit") or bool(command and MAY_END.search(seen))
    if not may_end:
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": Redactor(root).text(made)}} \
            if made else None
    redactor = Redactor(root)
    notes = [made] if made else []
    retired = ending.retire_ended_now(root, redactor)
    for top in nested.touched(root, tool, tool_input, data.get("cwd")):
        retired = retired + ending.retire_ended_now(top, Redactor(top))
    if retired:
        notes.append(ending.retired_note(retired))
    if command and MOVES.search(seen):
        files = P.Files(root)
        items = _stale_for_session(root, sid, files, R.Index(root, files), redactor)
        if items:
            notes.append(stale.note(items, after="with that command"))
    if not notes:
        return None
    out = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": redactor.text("\n\n".join(notes))}}
    if retired:
        out["systemMessage"] = redactor.text(ending.retired_message(retired))
    return out


def _generated(data, root, sid):
    """Job 4 with no failure: a tracked file changed while a project script ran, so it is probably generated
    (generated.py). The note that offers Claude the rule, once a session for each file, or None. Nothing is kept here:
    someone may have saved the file by hand meanwhile."""
    found = generated.written(root, data)
    if not found:
        return None
    command, files = found
    index = R.Index(root, P.Files(root))
    with locked(root):
        sess = state.session(root, sid)
        offered = sess.get("generated") or []
        files = [(made, source) for made, source in files if made not in offered and not generated.covered(index, made)]
        if not files:
            return None
        sess["generated"] = offered + [made for made, _ in files]
        state.save_session(root, sid, sess, Redactor(root))
    return generated.note(command, files, data.get("tool_name"))


def kept_message(root, sid, at):
    """at: the project folder the call worked in, when Claude had moved into another repository.

    After an `nsit` call that changed the rules, tell the person what changed, not only Claude: an own call
    runs without a prompt, so this is where a rule nobody asked for (text Claude read, say) becomes visible."""
    said = state.take_announcements(root)
    if below(root, at):
        said = said + state.take_announcements(at)
    if not said:
        return None
    sess = state.session(root, sid)
    if sess.get("pending"):  # Stop can't tell by this folder's rules when it was kept in a repository inside
        sess["pending"]["kept"] = True
        state.save_session(root, sid, sess, Redactor(root))
    lines = "; ".join(one.rstrip(".") for one in said)
    undo = "`nsit retire <id> --reason '...'` takes a rule back"
    ended = re.match(r"Retired (\S+?)\.?$", said[-1])
    if ended and R.ID_RE.fullmatch(ended.group(1)):
        undo = "`nsit restore %s` brings it back" % ended.group(1)
    return {"systemMessage": "never-say-it-twice: %s. %s." % (lines, undo)}


@handler("PostToolUseFailure")
def post_tool_use_failure(data, root):
    """Job 4: save the failed command and its error, through the secret filter, so its fix can become a rule."""
    if data.get("is_interrupt"):
        return None
    return _failure_note(data, root, data.get("error") or "", "PostToolUseFailure")


MASKED = (" It looked like success because the chain hid its exit code (`; echo`, `|| true`, or a pipe into `head`): "
          "run a command on its own when you need to know whether it failed.")


def _failure_note(data, root, error, event, extra=""):
    index = R.Index(root, P.Files(root))
    redactor = Redactor(root)
    item = failures.record_failure(root, data.get("session_id"), data.get("tool_name") or "", data.get("tool_input") or {},
                                   error, index.revision, redactor, index=index)
    if not item or failures.no_lesson(item):
        return None
    return {"hookSpecificOutput": {"hookEventName": event,
                                   "additionalContext": redactor.text(failures.failure_note(item) + extra)}}


@handler("Stop")
def stop(data, root):
    """Jobs 1, 2, 4 and 5: hold the turn open once if a rule-like prompt, a failure and its fix, or a stale or
    untidy instruction reported at session start was left as it was."""
    sid = data.get("session_id")
    draft.had_a_turn(root, sid, Redactor)
    sess = state.session(root, sid)
    pending = sess.pop("pending", None)
    mine = (pending or {}).get("drafts") or []
    left_open = [d for d in draft.open_drafts(root) if d["id"] in mine] if mine else []
    files = P.Files(root)
    index = R.Index(root, files)
    revision = index.revision
    found = []
    for f, fixes in failures.pairs(sess, revision):
        other = [fix for fix in fixes if not generated.says(index, fix)]
        if other or not fixes:  # else a rule for a generated file already holds the one fix
            found.append((f, other))
    if found:
        failures.mark_asked(sess)
    asked_now = any((sess.get(kind) or {}).get("keys") and not (sess.get(kind) or {}).get("asked") for kind in FINDINGS)
    left = _left_as_they_were(sess, root, files, index) if asked_now else []
    judged = sess.get("judged") or {}
    judge_now = bool(judged.get("keys")) and not judged.get("asked")
    if judge_now:
        judged["asked"] = True
        if judged.get("revision") == revision:  # nothing was retired or kept since the session began
            again = ending.judge_again(root, index, judged["keys"])
            left = left + [again] if again else left
    if not (pending or found or asked_now or judge_now):
        return None
    state.save_session(root, sid, sess, Redactor(root))
    if data.get("stop_hook_active"):
        return None  # never hold a turn twice in a row
    reasons = []
    if left_open:
        reasons.append(draft.stop_reason(left_open, capture.FILTERED))
        if pending.get("related"):
            reasons.append(capture.SAME_LINE % {"ref": pending["related"]})
    elif mine and revision == pending.get("revision"):
        pass  # every draft was dropped: a decision, not something left as it was
    elif pending and revision == pending.get("revision") and not pending.get("kept"):  # nothing was kept, replaced or counted this turn
        reasons.append(
            'never-say-it-twice: the last prompt read like a lasting rule or decision (it says "%s"), and nothing '
            "was kept with `nsit` this turn. If it is one, keep it now with `nsit add` (or `nsit replace`, or "
            "`nsit break --correction` for a correction), then finish. If it was a one-off request, end the turn "
            "with a one-line note saying so. %s" % (pending.get("cue", ""), capture.FILTERED))
        if pending.get("related"):
            # Haiku saw the person's line said it already and kept nothing, afraid a replace would change its words.
            reasons.append(capture.SAME_LINE % {"ref": pending["related"]})
    elif pending and pending.get("reason"):
        # Haiku kept Ana's date rule with no --why and passed over nsit's "no reason given" note, though the prompt
        # said why (customers misread the dates). A rule kept with its reason is followed better.
        bare = [rec for rec in index.active() if not rec.get("why") and rec.get("origin") != "person"
                and "known" in pending and rec["id"] not in pending["known"]]
        if bare:
            # Held once, Haiku answered "you didn't give a reason": it took the cause, a sentence of its own, for
            # background. So the hold quotes the prompt (saved as the rule's source, through the secret filter).
            said = (bare[0].get("source") or {}).get("text") or ""
            reasons.append(
                "never-say-it-twice: %s was kept this turn with no reason.%s A reason is often a sentence of its own, "
                "with no \"because\": the problem the rule prevents (\"customers misread the dates\", \"the build broke\"). "
                "If the person said one, keep it with the rule in their words: `nsit replace %s --why '...'`. If they "
                "gave none, finish." % (", ".join(r["id"] for r in bare),
                                        (" It came from: %s." % one_line(said)[:400]) if said else "", bare[0]["id"]))
    if pending:
        reasons += _unblocked_breaks(index, pending.get("when") or "")
    if found:
        reasons.append(failures.stop_reason(found))
    reasons += left
    if not reasons:
        return None
    return {"decision": "block", "reason": " ".join(reasons)}


def _read_input(stream):
    raw = stream.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


@one_walk()
def main(argv, stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    event = argv[0] if argv else ""
    data = _read_input(stdin)
    fn = HANDLERS.get(event)
    if fn is None or not data:
        return 0  # nothing to act on: never guess a project folder and write into it
    # Session ids are long random strings, which the secret filter rightly removes from anything kept.
    # A short hash of the id survives it and still tells sessions apart.
    data["session_id"] = session_key(data.get("session_id"))
    try:
        root = project_root()
        out = fn(data, root)
    except Exception as e:  # never break the session
        print("never-say-it-twice: the %s hook failed: %s" % (event, e), file=sys.stderr)
        return 0
    if out:
        stdout.write(json.dumps(out) + "\n")
    return 0
