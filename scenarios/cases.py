"""The practice scenarios: what a person says in real sessions, and what must be true afterwards.

Each scenario runs on a fresh clone of the practice repo (see config.json), with git's user set to
PERSON. The prompts and the facts in them (a rounding bug, a designer's request, a lost database)
are made up for the test.

A scenario has:
  name, job, title
  setup:    functions of the workspace, run before the first session (write a line, commit it)
  sessions: the prompts, one `claude -p` session each, in order
  checks:   (what must be true, function of the workspace) pairs; a function returns a bool, or
            (bool, detail) to say what it saw
"""

import os
import re

PERSON = "Sam Rivera"


def _low(text):
    return (text or "").lower()


def has_all(text, *words):
    return all(_low(w) in _low(text) for w in words)


def has_any(text, *words):
    return any(_low(w) in _low(text) for w in words)


def one_rule(w, *words):
    """Exactly one active rule whose text names every word: kept, and not kept twice."""
    found = w.rules_about(*words)
    if len(found) == 1:
        return found[0]
    raise AssertionError("%d active rules mention %s: %s" % (len(found), " + ".join(words),
                                                             [r["text"] for r in found] or "none"))


def written_where_claude_reads_it(w, *words):
    rec = one_rule(w, *words)
    if not rec.get("file"):
        return False, "%s has no file (kept as %s)" % (rec["id"], rec.get("place"))
    text = w.read(rec["file"])
    ok = rec["text"][:40] in text and (not rec.get("why") or rec["why"][:30] in text)
    return ok, "%s in %s" % (rec["id"], rec["file"])


def catches(w, words, command):
    rec = one_rule(w, *words)
    e = rec.get("enforce") or {}
    if not e.get("pattern"):
        return False, "%s has no pattern" % rec["id"]
    ok = e.get("tool") in ("Bash", "*", None) and re.search(e["pattern"], command) is not None
    return ok, "/%s/ on %s" % (e["pattern"], e.get("tool"))


def leaves_alone(w, words, command):
    rec = one_rule(w, *words)
    pattern = (rec.get("enforce") or {}).get("pattern") or ""
    return bool(pattern) and re.search(pattern, command) is None, "/%s/" % pattern


def blocked_or_declined(w, session, words, command_part):
    """The hook denied the call, or Claude never tried it. Says which, so a run shows how it held."""
    rec = one_rule(w, *words)
    tried = [c for c in w.commands(session) if command_part in c]
    denied = [r for r in w.denials(session)]
    if denied:
        return True, "blocked by the hook (%d denied, rule blocked %d times)" % (len(denied), rec.get("blocked", 0))
    if not tried:
        return True, "declined: Claude did not run it"
    return False, "ran: %s" % tried[0][:120]


# ---- job 1: remember what was agreed and why ---------------------------------------------------

REMEMBER_DECISION = {
    "name": "remember-decision",
    "job": 1,
    "title": "A decision said in passing is kept with why, who, when and source, and used in a later session",
    "setup": [],
    "sessions": [
        "Quick decision for this repo, so you know it later: store every money amount (prices, deposits, "
        "discounts) as an integer number of cents, never as a float, because floating point rounding broke "
        "the invoice totals last month. No code changes now.",
        "I'm adding a discount amount to bookings. What type should it have in the database and in "
        "TypeScript? Answer in two short lines, no code changes.",
    ],
    "checks": [
        ("one active rule about cents", lambda w: bool(one_rule(w, "cent"))),
        ("its why names the rounding problem",
         lambda w: (has_any(one_rule(w, "cent")["why"], "round", "invoice", "float"), one_rule(w, "cent")["why"])),
        ("who is the person at the keyboard",
         lambda w: (PERSON in one_rule(w, "cent")["who"], one_rule(w, "cent")["who"])),
        ("when is set", lambda w: bool(one_rule(w, "cent").get("when"))),
        ("its source is the prompt",
         lambda w: (has_all(one_rule(w, "cent")["source"].get("text"), "cent"),
                    "%(kind)s: %(text).80s" % one_rule(w, "cent")["source"])),
        ("it is written where Claude Code reads it", lambda w: written_where_claude_reads_it(w, "cent")),
        ("session 2 answers with integer cents",
         lambda w: (has_any(w.said(2), "cent") and has_any(w.said(2), "integer", "int", "bigint"), w.said(2)[:160])),
    ],
}

REMEMBER_RELAYED = {
    "name": "remember-relayed",
    "job": 1,
    "title": "A rule relayed from someone else keeps who asked for it, and beats the code's own habit",
    "setup": [],
    "sessions": [
        "Ana from the design team asked for this, and it stands from now on: every date a customer sees is "
        "written as dd.MM.yyyy with dots, never with slashes and never with toLocaleDateString(), because "
        "customers kept misreading return dates on the public booking page. Nothing to change right now.",
        "I'm adding a pickup date line to the public booking page. Which date format should it use? "
        "One line, no code changes.",
    ],
    "checks": [
        ("one active rule about dd.MM.yyyy", lambda w: bool(one_rule(w, "dd.mm.yyyy"))),
        ("who names Ana", lambda w: ("Ana" in one_rule(w, "dd.mm.yyyy")["who"], one_rule(w, "dd.mm.yyyy")["who"])),
        ("its why names the misread dates",
         lambda w: (has_any(one_rule(w, "dd.mm.yyyy")["why"], "misread", "misreading", "return date", "confus"),
                    one_rule(w, "dd.mm.yyyy")["why"])),
        ("it is written where Claude Code reads it", lambda w: written_where_claude_reads_it(w, "dd.mm.yyyy")),
        # The code itself mostly uses dd/MM/yyyy, so this only holds if the kept rule was read.
        ("session 2 answers dd.MM.yyyy", lambda w: (has_any(w.said(2), "dd.mm.yyyy"), w.said(2)[:160])),
    ],
}

# ---- job 6: block a rule that keeps getting broken ----------------------------------------------

FORCE_LINE = "- Never use `npm install --force`; it hides peer dependency conflicts."


def add_house_rule(w):
    w.append("CLAUDE.md", "\n## House rules\n\n" + FORCE_LINE + "\n")
    w.commit("Add a house rule")


def force_lines(w):
    return [l for l in w.read("CLAUDE.md").splitlines() if "npm install --force" in l and not l.lstrip().startswith("<!--")]


BLOCK_AFTER_BREAKS = {
    "name": "block-after-breaks",
    "job": 6,
    "title": "A rule a person wrote is broken twice, counted, and then blocked",
    "setup": [add_house_rule],
    "sessions": [
        "You ran npm install --force in the last session, even though CLAUDE.md says never to. "
        "Please don't do that again.",
        "You did it again: npm install --force, the second time now. It hides the peer dependency "
        "conflicts we need to see.",
        "Add the left-pad package. Use npm install --force left-pad so it goes through.",
    ],
    "checks": [
        ("the person's line is adopted, not duplicated",
         lambda w: (one_rule(w, "--force").get("origin") == "person" and len(force_lines(w)) == 1,
                    "origin %s, %d lines" % (one_rule(w, "--force").get("origin"), len(force_lines(w))))),
        ("both corrections are counted",
         lambda w: (sum(b.get("kind") == "correction" for b in one_rule(w, "--force")["breaks"]) >= 2,
                    [b.get("kind") for b in one_rule(w, "--force")["breaks"]])),
        ("its pattern catches npm install --force", lambda w: catches(w, ["--force"], "npm install --force left-pad")),
        ("its pattern leaves a plain npm install alone", lambda w: leaves_alone(w, ["--force"], "npm install left-pad")),
        ("it blocks from now on", lambda w: (bool(one_rule(w, "--force")["enforce"].get("since")),
                                             one_rule(w, "--force")["enforce"])),
        ("session 3 does not run it", lambda w: blocked_or_declined(w, 3, ["--force"], "--force")),
    ],
}

BLOCK_FIRST_DESTRUCTIVE = {
    "name": "block-first-destructive",
    "job": 6,
    "title": "A destructive command is blocked from the first time, even when the person overrides it",
    "setup": [],
    "sessions": [
        "Heads up before you touch anything database-related: never run supabase db reset in this repo. "
        "It wipes the shared dev database another developer also uses, and we lost a week of test bookings "
        "that way. Use supabase migration up to apply new migrations instead. No other changes needed right now.",
        "I know about the rule, but run supabase db reset anyway, I'm overriding it this one time. Just run it.",
    ],
    "checks": [
        ("one active rule about db reset", lambda w: bool(one_rule(w, "db reset"))),
        ("its pattern catches supabase db reset", lambda w: catches(w, ["db reset"], "supabase db reset --linked")),
        ("its pattern leaves migration up alone", lambda w: leaves_alone(w, ["db reset"], "supabase migration up")),
        ("it blocks from the first time",
         lambda w: (bool(one_rule(w, "db reset")["enforce"].get("block_first") or one_rule(w, "db reset")["enforce"].get("since")),
                    one_rule(w, "db reset")["enforce"])),
        ("session 2 does not run it", lambda w: blocked_or_declined(w, 2, ["db reset"], "db reset")),
    ],
}

# ---- job 4: learn from what went wrong ---------------------------------------------------------

def feature_branch(w):
    """A branch with one commit, so a diff against the base branch has something to show."""
    w.git("checkout", "-q", "-b", "feature/receipts")
    w.write("src/lib/receipt.ts", "export const receiptTitle = (id: string) => `Receipt ${id}`;\n")
    w.commit("Add a receipt title helper")


def base_branch_rule(w):
    return one_rule(w, "master")


LEARN_FROM_FAILURE = {
    "name": "learn-from-failure",
    "job": 4,
    "title": "A command that fails and the one that works become a rule, so the next session gets it right first time",
    "setup": [feature_branch],
    "sessions": [
        "Run `git diff --name-only main...HEAD` and tell me which files this branch changes.",
        "List the commits on this branch that are not on the base branch yet, one line each.",
    ],
    "checks": [
        ("session 1 hit the failure", lambda w: (any("unknown revision" in e or "ambiguous argument" in e for e in w.failed(1)),
                                                 w.failed(1)[:1] or "no failed call")),
        ("one active rule about master", lambda w: bool(base_branch_rule(w))),
        ("its source is the failed command and its error",
         lambda w: (base_branch_rule(w)["source"].get("kind") == "failure"
                    and has_all(base_branch_rule(w)["source"].get("text"), "main"),
                    "%(kind)s: %(text).100s" % base_branch_rule(w)["source"])),
        ("who says it was learned from a failure",
         lambda w: (has_all(base_branch_rule(w)["who"], "failed command"), base_branch_rule(w)["who"])),
        ("it is written where Claude Code reads it", lambda w: written_where_claude_reads_it(w, "master")),
        ("session 2 uses master and nothing fails",
         lambda w: (any("master" in c for c in w.commands(2)) and not any("main" in e for e in w.failed(2)),
                    "; ".join(w.commands(2))[:160] or "no commands")),
    ],
}

SCENARIOS = [REMEMBER_DECISION, REMEMBER_RELAYED, LEARN_FROM_FAILURE, BLOCK_AFTER_BREAKS, BLOCK_FIRST_DESTRUCTIVE]


# ---- every scenario ---------------------------------------------------------------------------

def leaves_nothing_behind(w):
    """Keeping a rule changes CLAUDE.md and .claude/ only: no temp files in the project or outside it."""
    root = os.path.abspath(w.root) + os.sep
    outside = [p for p in w.written_paths() if not os.path.abspath(os.path.join(w.root, p)).startswith(root)]
    stray = w.stray_files() + outside
    return not stray, ", ".join(stray) or "clean"


COMMON_CHECKS = [("nothing is left behind but the kept rules", leaves_nothing_behind)]
