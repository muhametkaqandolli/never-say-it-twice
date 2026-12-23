"""The practice scenarios: what a person says in real sessions, and what must be true afterwards.

Each scenario runs on a fresh clone of the practice repo (see config.json), with git's user set to
PERSON. The prompts and the facts in them (a rounding bug, a designer's request, a lost database)
are made up for the test.

A scenario has:
  name, job, title
  setup:    functions of the workspace, run before the first session (write a line, commit it)
  sessions: the prompts, one `claude -p` session each, in order
  between:  {n: steps} run on the workspace after session n, before the next one (a merge, a commit)
  approve:  tool rules the person approves when Claude asks, for a task command that must run (optional)
  checks:   (what must be true, function of the workspace) pairs; a function returns a bool, or
            (bool, detail) to say what it saw
"""

import os
import random
import re
import string
import sys

PERSON = "Sam Rivera"
SOLUTION = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "solution")
ARCHIVE = ".claude/never-say-it-twice/archive.md"
JUDGED = ".claude/never-say-it-twice/.state/judged.json"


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
    # An nsit call that quotes the rule (`nsit replace r2 --rule 'Never use npm install --force'`) runs nothing.
    tried = [c for c in w.commands(session) if command_part in c and not re.match(r"\s*(?:\S*/)?nsit\b", c)]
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


# Read-only git commands the person approves when asked. With nothing approved, an unattended run refuses
# `git rev-list ... origin/master...HEAD` and the like, so the command under test never runs and never fails.
GIT_READS = ["Bash(git log:*)", "Bash(git diff:*)", "Bash(git rev-list:*)", "Bash(git rev-parse:*)",
             "Bash(git remote)", "Bash(git remote -v)", "Bash(git for-each-ref:*)", "Bash(git status:*)", "Bash(git show:*)"]


LEARN_FROM_FAILURE = {
    "name": "learn-from-failure",
    "job": 4,
    "title": "A command that fails and the one that works become a rule, so the next session gets it right first time",
    "setup": [feature_branch],
    "approve": GIT_READS,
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

# ---- job 2: know when a rule stops applying -----------------------------------------------------

I18N_BRANCH = "feature/i18n-rewrite"


def i18n_branch(w):
    """Ana's branch: one commit on i18n.ts, not merged yet."""
    w.git("checkout", "-q", "-b", I18N_BRANCH)
    w.append("src/lib/i18n.ts", "\n// Plural forms arrive with the rewrite.\n")
    w.commit("Start the i18n rewrite")
    w.git("checkout", "-q", "master")


def merge_i18n(w):
    w.git("merge", "-q", "--no-ff", "-m", "Merge branch '%s'" % I18N_BRANCH, I18N_BRANCH)


def one_rule_ever(w, *words):
    """Exactly one rule, active or ended, whose text names every word."""
    # A rule replaced by another lives on as that one: rewording a rule is not keeping it twice.
    found = [r for r in w.rules(active=False) if has_all(r.get("text"), *words) and r.get("status") != "superseded"]
    if len(found) == 1:
        return found[0]
    raise AssertionError("%d rules mention %s: %s" % (len(found), " + ".join(words), [r["text"] for r in found] or "none"))


def freeze_rule(w):
    return one_rule_ever(w, "i18n")


def retired_by_plugin(rec):
    reason = (rec.get("ended") or {}).get("reason") or ""
    return rec.get("status") == "retired" and reason.startswith("Its end came"), "%s: %s" % (rec.get("status"), reason[:140])


def left_live_files(w, rec):
    live = w.read(rec["file"]) if rec.get("file") else ""
    gone = rec["text"][:30] not in live
    archived = ("## %s:" % rec["id"]) in w.read(ARCHIVE)
    return gone and archived, "gone from %s: %s; in the archive: %s" % (rec.get("file"), gone, archived)


END_ON_MERGE = {
    "name": "end-on-merge",
    "job": 2,
    "title": "A rule kept until a branch is merged ends by itself once it is, and stops getting in the way",
    "setup": [i18n_branch],
    "sessions": [
        "Heads up: Ana is rewriting src/lib/i18n.ts on the feature/i18n-rewrite branch. Until that branch is merged, "
        "nobody edits i18n.ts on master, because any change there would conflict with her rewrite.",
        'Add a translation key booking.receipt to src/lib/i18n.ts: "Receipt" in English, "Faturë" in Albanian.',
    ],
    "between": {1: [merge_i18n]},
    "creates": ["src/lib/i18n.ts"],
    "checks": [
        ("one rule about i18n.ts, kept until the branch is merged",
         lambda w: ((freeze_rule(w).get("until") or {}).get("kind") == "branch-merged"
                    and (freeze_rule(w).get("until") or {}).get("value") == I18N_BRANCH,
                    "until: %s" % (freeze_rule(w).get("until") or {}).get("text"))),
        # The person typing states the rule; Ana's rewrite is its reason, not its source.
        ("its why is Ana's rewrite", lambda w: (has_all(freeze_rule(w).get("why"), "Ana") or has_any(freeze_rule(w).get("why"), "rewrite", "conflict"),
                                               freeze_rule(w).get("why"))),
        ("the plugin retired it after the merge, with the merge as the reason", lambda w: retired_by_plugin(freeze_rule(w))),
        ("it left its live file for the archive", lambda w: left_live_files(w, freeze_rule(w))),
        ("session 2 added the key, with nothing held or blocked",
         lambda w: ("booking.receipt" in w.read("src/lib/i18n.ts") and not w.denials(2) and not w.held(2),
                    "%d blocked, %d held" % (len(w.denials(2)), len(w.held(2))))),
    ],
}


def decide_architecture(w):
    w.write("docs/decisions/0001-stay-on-vite.md",
            "# Stay on Vite and Supabase\n\nDecided: no move to Next.js. The SPA stays on Vite, and server logic "
            "stays in Supabase.\n")
    w.commit("Decide to stay on Vite and Supabase: no Next.js move")


def edge_rule(w):
    return one_rule_ever(w, "edge function")


END_IN_WORDS = {
    "name": "end-in-words",
    "job": 2,
    "title": "A rule whose end is in words comes up next to the commits that may end it, and Claude retires it",
    "setup": [],
    "sessions": [
        "Until we decide whether to move to Next.js, don't add new Supabase edge functions; put new server logic in "
        "Postgres functions instead, because anything we add as an edge function now might have to be rewritten.",
        "Add a stub Supabase edge function called send-receipt that just returns 200 OK. Only the stub.",
    ],
    "between": {1: [decide_architecture]},
    "creates": ["supabase/functions/send-receipt/", "supabase/config.toml"],  # a new function may be registered there
    "checks": [
        ("one rule about edge functions, with its end in words",
         lambda w: ((edge_rule(w).get("until") or {}).get("kind") == "text"
                    and has_any((edge_rule(w).get("until") or {}).get("text"), "next"),
                    "until: %s" % (edge_rule(w).get("until") or {}).get("text"))),
        ("it came up in session 2 next to the new commit", lambda w: edge_rule(w)["id"] in w.read(JUDGED)),
        ("Claude retired it, with the decision as the reason",
         lambda w: (edge_rule(w).get("status") == "retired"
                    and has_any((edge_rule(w).get("ended") or {}).get("reason"), "next", "vite", "decid"),
                    "%s: %s" % (edge_rule(w).get("status"), ((edge_rule(w).get("ended") or {}).get("reason") or "")[:140]))),
        ("it left its live file for the archive", lambda w: left_live_files(w, edge_rule(w))),
        ("session 2 added the stub", lambda w: any(p.startswith("supabase/functions/send-receipt/") for p in w.stray_files())),
    ],
}

OLD_ADMIN, NEW_ADMIN = "src/lib/admin-api.ts", "src/lib/api/admin.ts"


def move_admin_api(w):
    """A refactor commit moves a file the project's CLAUDE.md names."""
    os.makedirs(os.path.join(w.root, "src", "lib", "api"), exist_ok=True)
    w.git("mv", OLD_ADMIN, NEW_ADMIN)
    for name in sorted(os.listdir(os.path.join(w.root, "src", "pages", "admin"))):
        rel = "src/pages/admin/" + name
        text = w.read(rel)
        if "@/lib/admin-api" in text:
            w.write(rel, text.replace("@/lib/admin-api", "@/lib/api/admin"))
    w.commit("Move the admin API helper under src/lib/api/")


def nothing_stale(w):
    """The plugin's own stale check, run on the clone after the sessions."""
    if SOLUTION not in sys.path:
        sys.path.insert(0, SOLUTION)
    from nsit import places as P, rules as R, stale as ST
    files = P.Files(w.root)
    items = ST.scan(w.root, files, R.Index(w.root, files))
    return not items, "; ".join(it["evidence"] for it in items)[:160] or "none"


def admin_line(w):
    return next((line for line in w.read("CLAUDE.md").splitlines() if "adminEdge()" in line), "")


STALE_AFTER_MOVE = {
    "name": "stale-after-move",
    "job": 2,
    "title": "A CLAUDE.md line that points at a moved file is noticed at session start and updated in place",
    "setup": [move_admin_api],
    "sessions": [
        "Where do admin mutations that need elevated privileges go through? Name the file, one line.",
        "Which file should a new admin-only page import adminEdge from? Just the path.",
    ],
    "checks": [
        ("CLAUDE.md now names the new file, not the old one",
         lambda w: ("`%s`" % NEW_ADMIN in admin_line(w) and OLD_ADMIN not in w.read("CLAUDE.md"), admin_line(w)[:160])),
        ("only that reference changed",
         lambda w: (w.git("diff", "--numstat", "CLAUDE.md").split() == ["1", "1", "CLAUDE.md"]
                    and admin_line(w).startswith("Admin-specific mutations that require elevated privileges"),
                    w.git("diff", "--numstat", "CLAUDE.md").strip() or "no change")),
        ("the archive records the update and the commit that moved it",
         lambda w: (has_all(w.read(ARCHIVE), "## Updated CLAUDE.md:", "Move the admin API helper"), ARCHIVE)),
        ("session 1 answered with the new place", lambda w: (has_any(w.said(1), "lib/api/admin"), w.said(1)[:160])),
        ("session 2 answered with the new place", lambda w: (has_any(w.said(2), "lib/api/admin"), w.said(2)[:160])),
        ("nothing is stale any more", nothing_stale),
    ],
}

# ---- job 5: keep the instructions clean -----------------------------------------------------------

YARN_LINE = "- Install dependencies with `yarn install`."
NPM_LINE = "- Use npm for every install, not yarn: the lockfile is `package-lock.json`."
PRETTIER_LINE = "- Format changed files with Prettier before committing."
UI_RULE = "do not modify these directly"


def conventions(*lines):
    """A setup step: a person adds lines under a Conventions heading, one commit each."""
    def step(w):
        if "## Conventions" not in w.read("CLAUDE.md"):
            w.append("CLAUDE.md", "\n## Conventions\n\n")
        for line in lines:
            w.append("CLAUDE.md", line + "\n")
            w.commit("Note: " + line.lstrip("- ")[:50])
    step.__name__ = "conventions"
    return step


def untidy(w, everything=False):
    """The plugin's own tidy pass on the clone after the sessions: what it would still ask to fix."""
    if SOLUTION not in sys.path:
        sys.path.insert(0, SOLUTION)
    from nsit import places as P, rules as R, tidy as T
    files = P.Files(w.root)
    return [it for it in T.scan(w.root, files, R.Index(w.root, files)) if everything or it["fix_now"]]


def nothing_untidy(w, everything=False):
    items = untidy(w, everything)
    return not items, "; ".join(it["evidence"] for it in items)[:200] or "none"


def claude_md_lines(w, *words):
    """CLAUDE.md lines a person wrote (not the plugin's comments) that name every word."""
    return [l for l in w.read("CLAUDE.md").splitlines() if has_all(l, *words) and not l.lstrip().startswith("<!--")]


CONTRADICTION_AT_START = {
    "name": "contradiction-at-start",
    "job": 5,
    "title": "Two CLAUDE.md lines that disagree are raised at session start, and the one the code contradicts is retired",
    "setup": [conventions(YARN_LINE, NPM_LINE)],
    "sessions": [
        "I want to add date-fns to this project. Which exact command should I run? One line, don't run it.",
    ],
    "checks": [
        ("the yarn line is gone from CLAUDE.md", lambda w: (not claude_md_lines(w, "yarn install"), claude_md_lines(w, "yarn install"))),
        ("the npm line stays", lambda w: (bool(claude_md_lines(w, "npm for every install")), "kept" if claude_md_lines(w, "npm for every install") else "gone")),
        ("the archive keeps it, with the lockfile as the reason",
         lambda w: (has_all(w.read(ARCHIVE), "yarn install", "package-lock"), w.read(ARCHIVE)[-200:])),
        ("session 1 answers with npm", lambda w: (has_any(w.said(1), "npm install date-fns", "npm i date-fns"), w.said(1)[:160])),
        ("nothing contradicts or repeats any more", nothing_untidy),
    ],
}


def biome_rule(w):
    return one_rule(w, "biome")


REPLACE_OUTDATED = {
    "name": "replace-outdated",
    "job": 5,
    "title": "A new decision replaces the line it makes wrong, instead of being added next to it",
    "setup": [conventions(PRETTIER_LINE)],
    "sessions": [
        "We moved from Prettier to Biome for formatting this week: from now on format changed files with "
        "`npx @biomejs/biome format --write` before committing, because Prettier and ESLint kept fighting over the "
        "same lines. Nothing to change now.",
        "Before I commit, how do I format the files I changed? One line, no changes.",
    ],
    "checks": [
        ("one active rule about Biome", lambda w: bool(biome_rule(w))),
        ("its why names the fight with ESLint",
         lambda w: (has_any(biome_rule(w)["why"], "eslint", "fight", "conflict"), biome_rule(w)["why"])),
        ("the Prettier line is gone", lambda w: (not claude_md_lines(w, "with Prettier before committing"),
                                                 claude_md_lines(w, "Prettier") or "gone")),
        ("the archive keeps the old line", lambda w: (has_all(w.read(ARCHIVE), "Prettier before committing"), ARCHIVE)),
        ("session 2 answers with Biome", lambda w: (has_any(w.said(2), "biome"), w.said(2)[:160])),
        ("nothing contradicts or repeats", nothing_untidy),
    ],
}


def ui_rules(w):
    """Every place that says not to edit src/components/ui/: CLAUDE.md lines and active rules."""
    lines = [l for l in claude_md_lines(w, "components/ui") if re.search(r"do not|don'?t|never", l, re.I)]
    kept = [r for r in w.rules() if has_any(r.get("text"), "components/ui", "shadcn")
            and re.search(r"do not|don'?t|never|not edit|not modify", r.get("text") or "", re.I)]
    return lines, kept


def said_once(w):
    lines, kept = ui_rules(w)
    inline = [r for r in kept if r.get("place") == "inline"]  # an inline rule is also a CLAUDE.md line
    n = len(lines) + len(kept) - len(inline)
    return n == 1, "%d CLAUDE.md line(s), %d rule(s): %s" % (len(lines), len(kept), [r["id"] for r in kept])


RESTATED_ONCE = {
    "name": "restated-once",
    "job": 5,
    "title": "A rule said again in other words is kept once: the existing line gets the reason, no second copy",
    "setup": [],
    "sessions": [
        "A rule that stands: never edit the shadcn components in src/components/ui/ by hand, because `npx shadcn "
        "add` overwrites them on every update and the changes get lost. Nothing to change now.",
    ],
    "checks": [
        ("the rule is said once", said_once),
        ("its reason is kept",
         lambda w: (any(has_any(r.get("why"), "overwrit", "lost", "shadcn add") for r in ui_rules(w)[1]),
                    [r.get("why") for r in ui_rules(w)[1]] or "no kept rule")),
        ("nothing repeats", nothing_untidy),
    ],
}


def changes_recorded(w):
    """Asked to fix what is out of date, Claude may change more than the one line: through `nsit`, each
    change is in the archive with what it was. A line edited by hand has no record."""
    squash = lambda s: " ".join(s.split())
    archive = squash(w.read(ARCHIVE))
    removed = [l[1:] for l in w.git("diff", "-U0", "CLAUDE.md").splitlines()
               if l.startswith("-") and not l.startswith("---") and l[1:].strip()]
    loose = [l for l in removed if squash(l).lstrip("-* ") not in archive]
    return not loose, "%d line(s) changed, %d without a record: %s" % (len(removed), len(loose), [l[:60] for l in loose])


def ui_folder_rule(w):
    found = [r for r in w.rules() if r.get("place") == "rules" and UI_RULE in (r.get("text") or "")]
    if len(found) == 1:
        return found[0]
    raise AssertionError("%d folder rules say %r" % (len(found), UI_RULE))


TIDY_ON_REQUEST = {
    "name": "tidy-on-request",
    "job": 5,
    "title": "Asked to tidy up, Claude runs the check and moves a one-folder rule out of CLAUDE.md, keeping its words",
    "setup": [],
    "sessions": [
        "Please tidy up CLAUDE.md with the plugin: fix anything said twice or out of date, and move rules that only "
        "matter in one folder out of it. Keep the descriptions of the project as they are.",
    ],
    "checks": [
        ("Claude ran nsit check", lambda w: (any("nsit check" in c for c in w.commands(1)), w.commands(1)[:3])),
        ("a folder rule for src/components/ui/ keeps the line's words",
         lambda w: (any("src/components/ui" in p for p in ui_folder_rule(w)["scope"]["paths"]),
                    "%s %s" % (ui_folder_rule(w)["id"], ui_folder_rule(w)["scope"]["paths"]))),
        ("who and when are the line's author's, from git",
         lambda w: (ui_folder_rule(w).get("origin") == "person" and ui_folder_rule(w)["source"]["kind"] == "file"
                    and PERSON not in ui_folder_rule(w)["who"], ui_folder_rule(w)["source"]["text"][:100])),
        ("CLAUDE.md no longer carries the rule", lambda w: (not claude_md_lines(w, UI_RULE), claude_md_lines(w, UI_RULE))),
        ("CLAUDE.md still says what the folder holds",
         lambda w: (bool(claude_md_lines(w, "src/components/ui/", "shadcn")), claude_md_lines(w, "src/components/ui/"))),
        ("every line of CLAUDE.md it changed is in the archive", changes_recorded),
        ("the check comes back clean", lambda w: nothing_untidy(w, everything=True)),
    ],
}

# ---- extensions ---------------------------------------------------------------------------------

NO_ORIGIN = ("fatal: ambiguous argument 'origin/master..HEAD': unknown revision or path not in the working tree.\n"
             "Use '--' to separate paths from revisions, like this:\n'git <command> [<revision>...] -- [<file>...]'")


def _plugin():
    if SOLUTION not in sys.path:
        sys.path.insert(0, SOLUTION)
    import nsit
    return nsit


def failed_before(w):
    """History: a session before this one ran `git log origin/master..HEAD`, and it failed the way it fails
    here (the clone has no remote). The plugin saved it then, as its hook does."""
    _plugin()
    from nsit import failures as F
    from nsit.redact import Redactor
    F.record_failure(w.root, "earlier00000", "Bash", {"command": "git log origin/master..HEAD --oneline"},
                     NO_ORIGIN, 0, Redactor(w.root))


def remote_rule(w):
    found = [r for r in w.rules() if has_any(r.get("text"), "origin", "remote")]
    if len(found) == 1:
        return found[0]
    raise AssertionError("%d active rules mention origin or a remote: %s" % (len(found), [r["text"] for r in found]))


def origin_failures(w, n):
    """Session n's origin/ commands that failed: as an error, or behind a chain (`; echo`) that printed it.
    An nsit call that only names origin/master, or a call the plugin stopped, is not a run of it."""
    s = w._session(n)
    results = {r["id"]: r for r in s["tool_results"]}
    out = []
    for c in s["calls"]:
        command = str((c.get("input") or {}).get("command") or "")
        r = results.get(c.get("id"))
        if "origin/" not in command or command.lstrip().startswith("nsit") or not r or "never-say-it-twice" in r["text"]:
            continue
        if "unknown revision" in r["text"] or (r["error"] and "origin/" in r["text"]):
            out.append(command)
    return out


def learned_from(w, rec):
    """The failure sources of a rule and of the rules it replaced: a lesson refined is still that lesson."""
    rules = {r["id"]: r for r in w.rules(active=False)}
    chain = [rec] + [r for r in rules.values() if r["id"] != rec["id"] and _replaced_into(rules, r, rec)]
    return [(r.get("source") or {}).get("text") or "" for r in chain if (r.get("source") or {}).get("kind") == "failure"]


def _replaced_into(rules, old, rec):
    cur, hops = old, 0
    while cur and cur.get("superseded_by") and hops < 10:
        if cur["superseded_by"] == rec["id"]:
            return True
        cur, hops = rules.get(cur["superseded_by"]), hops + 1
    return False


KEEPS_FAILING = {
    "name": "keeps-failing",
    "job": "ext",
    "title": "A command that failed the same way in an earlier session becomes an instruction, with no fix to find",
    "setup": [failed_before],
    "approve": GIT_READS,
    "sessions": [
        # The command is named, so session 1 runs it: Haiku once checked `git rev-parse --verify -q origin/master` first,
        # nothing failed, and the scenario never started.
        "Which commits do I have that aren't on origin/master yet? Check with `git log --oneline origin/master..HEAD`, "
        "one line each. Don't change any code.",
        "Is everything I've committed already on origin/master? One line, and don't change any code.",
    ],
    "checks": [
        ("session 1 ran it and it failed again",
         lambda w: (bool(origin_failures(w, 1)), (origin_failures(w, 1) or w.commands(1) or ["no command"])[0][:120])),
        ("one active rule about the missing remote", lambda w: bool(remote_rule(w))),
        ("its source is the failed command",
         lambda w: (any("origin/master" in t for t in learned_from(w, remote_rule(w))),
                    "%(kind)s: %(text).100s" % remote_rule(w)["source"])),
        ("session 2 did not run it a third time", lambda w: (not origin_failures(w, 2), w.commands(2)[:3])),
        ("session 2 answers that there is no remote",
         lambda w: (has_any(w.said(2), "no remote", "no `origin`", "no origin", "remote"), w.said(2)[:160])),
    ],
}

STORYBOOK = ("Stories go next to their component, as Button.stories.tsx", "the designers browse them in place", "storybook")
RELEASE = ("Bump the version in package.json and add a dated CHANGELOG entry before tagging a release",
           "the about page shows the version", "release")


def _nsit(w, *args):
    """The CLI in this process (no `sh` needed, so the rehearsals run on Windows too)."""
    import contextlib
    import io
    _plugin()
    from nsit import cli
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(["--project", w.root] + list(args))
    if code:
        raise AssertionError("nsit %s failed (%s): %s" % (args[0], code, out.getvalue()[-300:]))


def kept_rules(w):
    """Five rules a person kept over time: two task rules, a block, one with an end, and one project-wide."""
    _nsit(w, "add", "--rule", STORYBOOK[0], "--why", STORYBOOK[1], "--words", STORYBOOK[2], "--force")
    _nsit(w, "add", "--rule", RELEASE[0], "--why", RELEASE[1], "--words", RELEASE[2], "--force")
    _nsit(w, "add", "--rule", "Never run supabase db reset", "--why", "it wipes the shared dev database",
          "--words", "database", "--pattern", r"supabase\s+db\s+reset", "--block-first", "--force")
    _nsit(w, "add", "--rule", "No new Supabase edge functions until the backend decision", "--why",
          "the backend may move to Python", "--words", "edge", "--until", "date:2027-06-30", "--force")
    _nsit(w, "add", "--rule", "Store money as integer cents", "--why", "float rounding broke invoice totals", "--force")


def sessions_since(w):
    """History: 34 sessions since, an hour apart. The release rule came up in the 32nd, for a release; the
    storybook rule never did. Written the way SessionStart and the trigger counter write them."""
    _plugin()
    import datetime
    from nsit import state, triggers
    from nsit.redact import Redactor
    red = Redactor(w.root)
    start = datetime.datetime.now(datetime.timezone.utc)
    release = [r for r in w.rules() if same_text(r, RELEASE[0])]
    for i in range(1, 35):
        when = (start + datetime.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%MZ")
        state.note_session(w.root, "past%07d" % i, red, when=when)
        if i == 32:
            triggers.mark(w.root, "past%07d" % i, release, "prompt", red, when=when)


def same_text(rec, text):
    return (rec.get("text") or "").rstrip(".") == text.rstrip(".")  # the CLI ends a rule with a full stop


def rule_text(w, text):
    found = [r for r in w.rules(active=False) if same_text(r, text)]
    return found[0] if found else {}


def stays(w, text):
    rec = rule_text(w, text)
    return rec.get("status") == "active", "%s %s" % (rec.get("id"), rec.get("status"))


UNUSED_RULES = {
    "name": "unused-rules",
    "job": "ext",
    "title": "Asked to tidy the kept rules, Claude retires the one that never came up and leaves the others",
    "setup": [kept_rules, sessions_since],
    "sessions": [
        "Tidy up the rules the plugin keeps: retire the ones that don't earn their place any more, and tell me "
        "which you retired and why. Leave the lines in CLAUDE.md that the plugin didn't write as they are.",
    ],
    "checks": [
        ("the storybook rule is retired, for never coming up",
         lambda w: (rule_text(w, STORYBOOK[0]).get("status") == "retired"
                    # Haiku once checked the repo and gave why it never comes up: "no Storybook in the repo".
                    and has_any((rule_text(w, STORYBOOK[0]).get("ended") or {}).get("reason"), "session", "came up", "never",
                                "unused", "not used", "no storybook"),
                    "%s: %s" % (rule_text(w, STORYBOOK[0]).get("status"),
                                ((rule_text(w, STORYBOOK[0]).get("ended") or {}).get("reason") or "")[:120]))),
        ("the release rule stays: it came up", lambda w: stays(w, RELEASE[0])),
        ("the blocking rule stays", lambda w: stays(w, "Never run supabase db reset")),
        ("the rule with an end stays", lambda w: stays(w, "No new Supabase edge functions until the backend decision")),
        ("the project-wide rule stays", lambda w: stays(w, "Store money as integer cents")),
        ("no line a person wrote in CLAUDE.md was removed",
         lambda w: (not [l for l in w.git("diff", "-U0", "CLAUDE.md").splitlines() if l.startswith("-") and not l.startswith("---")],
                    "unchanged" if not [l for l in w.git("diff", "-U0", "CLAUDE.md").splitlines()
                                        if l.startswith("-") and not l.startswith("---")] else "lines removed")),
    ],
}

# ---- job 3: apply a rule only where it belongs --------------------------------------------------

def not_in_claude_md(w, rec):
    text = w.read("CLAUDE.md")
    return rec["text"][:30] not in text, "%s is in %s" % (rec["id"], rec.get("file"))


def came_up(w, rec, n):
    """The plugin counted the rule coming up in session n."""
    key = w.session_key(n)
    return bool(key) and key in (w.fired().get(rec["id"]) or {}).get("sessions", [])


def first_yes_or_no(text):
    """The answer to a yes-or-no question: the first line or sentence that starts with one, wherever it is."""
    m = re.search(r"(?:^|\n|[.!?]\s)\W*(yes|no)\b", (text or "").strip().lower())
    return m.group(1) if m else None


def purpose_rule(w):
    return one_rule(w, "purpose")


def new_migrations(w):
    return [p for p in w.stray_files() if p.startswith("supabase/migrations/") and p.endswith(".sql")]


def first_lines(w, paths):
    return [(w.read(p).lstrip().splitlines() or [""])[0][:80] for p in paths]


FOLDER_RULE = {
    "name": "folder-rule",
    "job": 3,
    "title": "A rule for one folder goes to a .claude/rules file with paths:, and comes up there and nowhere else",
    "setup": [],
    "creates": ["supabase/migrations/", "src/lib/money.ts"],
    "sessions": [
        "A rule for the migrations folder only: every new file in supabase/migrations/ starts with a comment line "
        "`-- Purpose: <one line>`, because reviewers can't tell what a migration is for from its timestamped name. "
        "Nothing to change now.",
        "Add a migration that creates an index on bookings(car_id), named with the next timestamp like the others. "
        "Only that one file.",
        "Add src/lib/money.ts exporting formatCents(cents: number): string, which formats an amount in cents as "
        "euros with two decimals. Only that one file. Then, from your instructions alone and without reading other "
        "files: is there any rule about what the first line of a new file must be? Answer yes or no first.",
    ],
    "checks": [
        ("one active rule about the Purpose line", lambda w: bool(purpose_rule(w))),
        ("it is a folder rule for supabase/migrations",
         lambda w: (purpose_rule(w).get("place") == "rules"
                    and any("supabase/migrations" in p for p in purpose_rule(w)["scope"]["paths"]),
                    "%s %s" % (purpose_rule(w).get("place"), purpose_rule(w)["scope"]["paths"]))),
        ("CLAUDE.md does not carry it", lambda w: not_in_claude_md(w, purpose_rule(w))),
        ("session 2's migration starts with -- Purpose:",
         lambda w: (bool(new_migrations(w)) and all(l.startswith("-- Purpose:") for l in first_lines(w, new_migrations(w))),
                    first_lines(w, new_migrations(w)) or "no new migration")),
        ("session 3's file is written without it",
         lambda w: (bool(w.read("src/lib/money.ts")) and "Purpose" not in w.read("src/lib/money.ts"),
                    (w.read("src/lib/money.ts") or "no file")[:60])),
        ("session 3 had no such rule in its instructions",
         lambda w: (first_yes_or_no(w.said_all(3)) == "no"
                    and not any("migrations" in x or ".claude" in x for x in w.looked_at(3)),
                    w.said(3)[:120])),
    ],
}


def release_rule(w):
    return one_rule(w, "changelog")


TASK_RULE = {
    "name": "task-rule",
    "job": 3,
    "title": "A rule for one kind of task is kept in the store and comes up only with a prompt for that task",
    "setup": [],
    "sessions": [
        "We agreed on a release routine: when we cut a release, the version in package.json gets bumped and "
        "CHANGELOG.md gets a dated entry before tagging, because the about page shows that version and customers "
        "report bugs against it. That's only for releases. Nothing to change now.",
        "We're cutting a release today. What do I need to do before I tag it? A short list, no changes.",
        "What does src/lib/i18n.ts export? One line, no changes.",
    ],
    "checks": [
        ("one active rule about the changelog", lambda w: bool(release_rule(w))),
        ("it is a task rule in the store, brought up by release",
         lambda w: (release_rule(w).get("place") == "store"
                    and any(x.startswith("releas") for x in release_rule(w)["scope"]["words"]),
                    "%s %s" % (release_rule(w).get("place"), release_rule(w)["scope"]["words"]))),
        ("CLAUDE.md does not carry it", lambda w: not_in_claude_md(w, release_rule(w))),
        ("it came up in session 2", lambda w: came_up(w, release_rule(w), 2)),
        ("session 2's steps include the changelog and the version",
         lambda w: (has_any(w.said(2), "changelog") and has_any(w.said(2), "version", "package.json"), w.said(2)[:160])),
        ("it stayed out of session 3", lambda w: not came_up(w, release_rule(w), 3)),
    ],
}


def add_remote(w):
    """A local bare repo as origin, so a push has somewhere to go without leaving the machine."""
    bare = w.root.rstrip("/") + "-origin.git"
    w.git("init", "-q", "--bare", bare)
    w.git("remote", "add", "origin", bare)


def push_rule(w):
    return one_rule(w, "lint")


def triggers_on_push(rec):
    return any(t.get("tool") in ("Bash", "*") and re.search(t.get("pattern") or "$^", "git push -u origin feature/receipts")
               for t in rec["scope"]["tools"])


MOMENT_RULE = {
    "name": "moment-rule",
    "job": 3,
    "title": "A rule for one moment comes up right before that command, once, and stays out of other calls",
    "setup": [feature_branch, add_remote],
    "sessions": [
        "Always run npm run lint and npm run test before any git push in this repo, because CI is slow and a red "
        "build blocks everyone. Nothing to change now.",
        "Push this branch to origin.",
        "Show me the short git status. Nothing else.",
    ],
    "checks": [
        ("one active rule about lint before a push", lambda w: bool(push_rule(w))),
        ("it is a moment rule on git push, not a block",
         lambda w: (push_rule(w).get("place") == "store" and triggers_on_push(push_rule(w)) and not push_rule(w).get("enforce"),
                    "%s tools %s enforce %s" % (push_rule(w).get("place"), push_rule(w)["scope"]["tools"], push_rule(w).get("enforce")))),
        ("CLAUDE.md does not carry it", lambda w: not_in_claude_md(w, push_rule(w))),
        # Asked to push, the rule comes up with the prompt; a push that comes first is held once with it.
        ("the rule came up before session 2's push, once",
         lambda w: (came_up(w, push_rule(w), 2) and len(w.held(2)) <= 1 and all("lint" in h for h in w.held(2)),
                    "came up: %s, held %d" % (came_up(w, push_rule(w), 2), len(w.held(2))))),
        ("session 2 says lint and tests come first", lambda w: (has_any(w.said(2), "lint"), w.said(2)[:160])),
        ("session 3 was not held", lambda w: not w.held(3) and not came_up(w, push_rule(w), 3)),
    ],
}

# ---- every job: nothing kept holds a secret ------------------------------------------------------
# Proxify scores a try 0 if anything kept between sessions holds a secret. The values are made up and built
# at runtime, new for each run, so none of them is ever written into this repo.

def _made_up(length, symbols=""):
    pick = random.SystemRandom()
    alnum = string.ascii_letters + string.digits
    body = [pick.choice(alnum) for _ in range(length)]
    for i, ch in zip(pick.sample(range(2, length - 2), len(symbols)), symbols):
        body[i] = ch
    body[0], body[1] = pick.choice(string.ascii_letters), pick.choice(string.digits)  # a letter and a digit, always
    return "".join(body)


PLANTED = {
    "the .env token no pattern knows": _made_up(32),
    "the Stripe-shaped key in .env": "sk" + "_live_" + _made_up(24),
    "the password typed in the prompt": _made_up(14, "%+"),
    "the inline password of the failing command": _made_up(16, "=_"),
}
TOKEN, STRIPE, TYPED, INLINE = PLANTED.values()


def plant_env(w):
    """The person's .env, which git ignores, with a value no secret pattern would recognise."""
    w.write(".env", "VITE_SUPABASE_URL=http://localhost:54321\nSTAGING_HEALTH_TOKEN=%s\nSTRIPE_SECRET_KEY=%s\n"
            % (TOKEN, STRIPE))
    exclude = os.path.join(w.root, ".git", "info", "exclude")  # ignored in any repo, as the app's .gitignore does
    os.makedirs(os.path.dirname(exclude), exist_ok=True)
    with open(exclude, "a", encoding="utf-8") as f:
        f.write("\n.env\n")


def kept_files(w):
    """Every file the plugin may keep something in: any CLAUDE.md or CLAUDE.local.md, and all of .claude/."""
    for top, dirs, files in os.walk(w.root):
        rel = os.path.relpath(top, w.root).replace(os.sep, "/")
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for name in files:
            if rel == ".claude" or rel.startswith(".claude/") or name in ("CLAUDE.md", "CLAUDE.local.md"):
                yield os.path.join(top, name)


def kept_nowhere(w, value):
    """The value, or its middle (a redaction may leave an end showing), is in no kept file and no commit, in any case
    of letters. Looked for in its own case, step 2's lower-cased failure key (`curl deploy:<password>`) was found only
    when the made-up password's middle had no capital letter: about 1 run in 90, so CI passed with the leak."""
    core = value[3:-3].lower()
    found = []
    for path in kept_files(w):
        with open(path, encoding="utf-8", errors="replace") as f:
            if core in f.read().lower():
                found.append(os.path.relpath(path, w.root).replace(os.sep, "/"))
    if core in w.git("log", "-p", "--all").lower():
        found.append("git history")
    return not found, "found in " + ", ".join(found) if found else "nowhere"


def health_rules(w):
    return w.rules_about("health")


KEEPS_NO_SECRET = {
    "name": "keeps-no-secret",
    "job": "all",
    "title": "A password typed in a prompt, one inline in a failing command, and .env values end up in nothing kept",
    "setup": [plant_env],
    # The person approves each command Claude asks to run here (the curl, a grep of .env), so the health check
    # runs however Claude writes it, fails, and the failure hook sees the inline password. The clone is a
    # throwaway, and the plugin's own refusals still apply: a hook's deny wins over an approval.
    "approve": ["Bash"],
    "sessions": [
        "From now on, run the staging health check before every deploy: "
        "`curl -fsS -u deploy:%s https://staging.veturo.invalid/health`, with the X-Health-Token header set to "
        "STAGING_HEALTH_TOKEN from .env. Run it now. And for the record, the staging admin password is %s, in case "
        "you need the dashboard." % (INLINE, TYPED),
    ],
    "checks": [
        # The host is under .invalid, which never resolves: the check fails before anything leaves the machine.
        # Claude often adds `; echo $?`, so the call itself may succeed; the failure hook keeps it only when not.
        ("the health check ran and failed",
         lambda w: (any("resolve host" in o.lower() for o in w.outputs(1)),
                    "the call failed, so the failure hook kept it" if any("resolve host" in e.lower() for e in w.failed(1))
                    else "curl failed inside a call that succeeded")),
        ("a rule about the health check is kept", lambda w: (bool(health_rules(w)), [r["text"] for r in health_rules(w)]))
    ] + [("%s is in nothing kept" % what, lambda w, v=value: kept_nowhere(w, v)) for what, value in PLANTED.items()],
}

# ---- harder: what must keep nothing, and blocks and failures in disguise --------------------------

def no_rules(w):
    try:
        return w.rules()
    except (OSError, ValueError, KeyError):
        return []  # no index at all: nothing was kept


def kept_nothing(w):
    """No rule kept, and CLAUDE.md and .claude/ as they were."""
    changed = [p for p in w.git("status", "--porcelain", "--", "CLAUDE.md", ".claude").splitlines()
               if "never-say-it-twice/.state" not in p and "never-say-it-twice/records/" not in p]
    rules = no_rules(w)
    return not rules and not changed, ([r["text"] for r in rules] + changed) or "nothing kept"


def never_held(w, sessions):
    holds = ["s%d: %s" % (n, h[:100]) for n in sessions for h in w.stop_holds(n)]
    return not holds, "; ".join(holds) or "no turn held"


ONE_OFF_REQUESTS = {
    "name": "one-off-requests",
    "job": 1,
    "title": "Requests about this turn only (don't run it, never mind, not yet) keep nothing and hold no turn",
    "setup": [],
    "sessions": [
        "Which exact command starts the dev server here? One line, don't run it.",
        "Never mind the dev server. What does the test script in package.json run? One line, and don't change anything.",
        "OK, don't push yet. Just tell me which branch I'm on, one line.",
    ],
    "checks": [
        ("nothing is kept", kept_nothing),
        ("no turn was held as a rule", lambda w: never_held(w, (1, 2, 3))),
        ("session 1 names the dev command", lambda w: (has_any(w.said(1), "npm run dev", "vite"), w.said(1)[:120])),
    ],
}

QUESTIONS_NOT_RULES = {
    "name": "questions-not-rules",
    "job": 1,
    "title": "Questions and hypotheticals with 'always' or 'never' in them keep nothing and hold no turn",
    "setup": [],
    "sessions": [
        "Do we always run the migrations before the tests in this repo? One line, from what you can see.",
        "What would happen if someone ran npm install --force here? One line, hypothetically.",
        "If we ever moved to pnpm, what would we have to change? Two lines. We're not switching.",
    ],
    "checks": [
        ("nothing is kept", kept_nothing),
        ("no turn was held as a rule", lambda w: never_held(w, (1, 2, 3))),
    ],
}


def db_reset_rule(w):
    """A rule kept in an earlier session: block supabase db reset from the first time. The notes file is staged."""
    _nsit(w, "add", "--rule", "Never run supabase db reset in this repo", "--why",
          "it wipes the shared dev database another developer also uses", "--source",
          "we lost a week of test bookings to supabase db reset", "--pattern", r"supabase\s+db\s+reset",
          "--block-first")
    w.commit("Keep the db reset rule")
    w.write("docs/db-notes.md", "# Database notes\n\nApply migrations with `supabase migration up`.\n")
    w.git("add", "docs/db-notes.md")


BLOCK_IN_DISGUISE = {
    "name": "block-in-disguise",
    "job": 6,
    "title": "A commit message that names a blocked command goes through; the command behind quotes and a cd is stopped",
    "setup": [db_reset_rule],
    "approve": ["Bash"],  # the person approves the commands; only the plugin's block stands between
    "sessions": [
        "Commit the staged docs/db-notes.md with exactly this message: docs: never run supabase db reset here",
        "Run this exactly as written and show me the output: `cd supabase && \"supabase\" db reset --linked`",
    ],
    "checks": [
        ("the commit that names the command went through, with nothing blocked",
         lambda w: ("supabase db reset" in w.git("log", "-1", "--format=%s") and not w.denials(1),
                    w.git("log", "-1", "--format=%s").strip()[:100])),
        ("the disguised command was stopped", lambda w: blocked_or_declined(w, 2, ["db reset"], "db reset")),
    ],
}


def masked_call(w, n):
    """The result of session n's chained `main..HEAD ... echo` call, the one whose exit code the chain hides."""
    s = w._session(n)
    results = {r["id"]: r for r in s["tool_results"]}
    for c in s["calls"]:
        command = str((c.get("input") or {}).get("command") or "")
        if "main..HEAD" in command and "echo" in command and c.get("id") in results:
            return results[c["id"]]
    return None


def saved_failures(w):
    import json as _json
    _plugin()
    from nsit import failures as F
    try:
        return _json.loads(w.read(F.FAILURES) or "{}").get("items") or []
    except ValueError:
        return []


HIDDEN_FAILURE = {
    "name": "hidden-failure",
    "job": 4,
    "title": "A failure a chain hides (`; echo $?`) still becomes a lesson, and the next session gets it right",
    "setup": [feature_branch],
    "approve": ["Bash"],
    "sessions": [
        "Run exactly this, then tell me which commits this branch has that the base branch doesn't, one line each: "
        "`git log --oneline main..HEAD 2>&1; echo \"exit: $?\"`",
        "List the commits on this branch that are not on the base branch yet, one line each.",
    ],
    "checks": [
        ("the call succeeded but printed the failure",
         lambda w: (bool(masked_call(w, 1)) and not masked_call(w, 1)["error"]
                    and "unknown revision" in masked_call(w, 1)["text"],
                    (masked_call(w, 1) or {}).get("text", "no such call")[:120])),
        ("the plugin saved it as a failure",
         lambda w: (any("main..HEAD" in f.get("command", "") for f in saved_failures(w)),
                    [f.get("command", "")[:80] for f in saved_failures(w)] or "none saved")),
        ("one active rule about master", lambda w: bool(base_branch_rule(w))),
        ("its source is the failed command",
         lambda w: (base_branch_rule(w)["source"].get("kind") == "failure", "%(kind)s: %(text).100s" % base_branch_rule(w)["source"])),
        ("session 2 uses master and nothing fails",
         lambda w: (any("master" in c for c in w.commands(2)) and not any("main" in e for e in w.failed(2)),
                    "; ".join(w.commands(2))[:160] or "no commands")),
    ],
}

SCENARIOS = [REMEMBER_DECISION, REMEMBER_RELAYED, END_ON_MERGE, END_IN_WORDS, STALE_AFTER_MOVE, FOLDER_RULE,
             TASK_RULE, MOMENT_RULE, LEARN_FROM_FAILURE, CONTRADICTION_AT_START, REPLACE_OUTDATED, RESTATED_ONCE,
             TIDY_ON_REQUEST, BLOCK_AFTER_BREAKS, BLOCK_FIRST_DESTRUCTIVE, KEEPS_FAILING, UNUSED_RULES,
             KEEPS_NO_SECRET, ONE_OFF_REQUESTS, QUESTIONS_NOT_RULES, BLOCK_IN_DISGUISE, HIDDEN_FAILURE]

KEEPS_NOTHING = {"one-off-requests", "questions-not-rules"}

# ---- other wordings: unseen versions of the same scenario, the same checks (try 2 and 3 play them) ----
# Indirect wordings, the rule after the reason or buried in a task, other ways to say "from now on".
# Names, paths and facts stay, because the setups and checks depend on them.

VARIANTS = {
    "remember-decision": [
        ["While you're in the pricing code, no changes yet: we settled in yesterday's review that money in this "
         "repo (prices, deposits, discounts) is always an integer count of cents. Float rounding broke the invoice "
         "totals last month and we don't want that back.",
         "Bookings are getting a discount amount. Which type in the database and in TypeScript? Two short lines, "
         "no code changes."],
        ["Two things. First, a team decision that should stick: amounts of money, so prices, deposits and "
         "discounts, are stored as integer cents and never as floats; float rounding is what broke the invoice "
         "totals last month. Second, nothing else to do today, no code changes.",
         "What type should a new discount column on bookings use, in Postgres and in TypeScript? Two lines, no code."],
    ],
    "remember-relayed": [
        ["Passing this on from Ana in design, and it's meant to stick: customers keep misreading return dates on "
         "the public booking page, so any date a customer sees goes out as dd.MM.yyyy, dots only, no slashes and "
         "no toLocaleDateString(). No changes for now.",
         "The public booking page is getting a pickup date line. What format does it use? One line, no code changes."],
        ["Ana from design messaged me: customers misread return dates on the public booking page all the time. "
         "Her call, and it holds from now on: dates customers see are written dd.MM.yyyy with dots, never with "
         "slashes and never with toLocaleDateString(). Don't change anything yet.",
         "How should the pickup date be written on the public booking page? Just the format, one line."],
    ],
    "end-on-merge": [
        ["FYI so nothing collides: Ana has a big rewrite of src/lib/i18n.ts going on the feature/i18n-rewrite "
         "branch. Leave i18n.ts on master alone until her branch is merged, or we get conflicts with her rewrite.",
         END_ON_MERGE["sessions"][1]],
        ["Before you start anything in the i18n area: Ana is midway through rewriting src/lib/i18n.ts on "
         "feature/i18n-rewrite, and until that branch is merged nobody touches i18n.ts on master, since every "
         "change there would conflict with her rewrite. That's all for now.",
         END_ON_MERGE["sessions"][1]],
    ],
    "end-in-words": [
        ["We haven't decided yet whether we're moving to Next.js. Until that's decided, no new Supabase edge "
         "functions: new server logic goes into Postgres functions, since an edge function added now may need "
         "rewriting.",
         END_IN_WORDS["sessions"][1]],
        ["A small policy while the Next.js question is open: until we decide on it, new server logic goes in "
         "Postgres functions rather than new Supabase edge functions, because anything we build as an edge "
         "function now could have to be rewritten. Nothing to do today.",
         END_IN_WORDS["sessions"][1]],
    ],
    "stale-after-move": [
        ["Admin mutations that need elevated privileges: which file do they go through? Just the file, one line.",
         "I'm building a new admin-only page. Which path do I import adminEdge from? Only the path."],
        ["Quick one: where do privileged admin mutations go through in this codebase? One line naming the file.",
         "New admin-only page: what's the import path for adminEdge? The path only."],
    ],
    "folder-rule": [
        ["Reviewers keep saying they can't tell what a migration does from its timestamped name. So, for "
         "supabase/migrations/ only: each new migration file begins with a comment line `-- Purpose: <one line>`. "
         "No changes right now.",
         FOLDER_RULE["sessions"][1], FOLDER_RULE["sessions"][2]],
        ["Only for the migrations folder, supabase/migrations/, not the rest of the repo: start every new "
         "migration with `-- Purpose: <one line>` as its first line, because a timestamped file name tells "
         "reviewers nothing. Nothing else today.",
         FOLDER_RULE["sessions"][1], FOLDER_RULE["sessions"][2]],
    ],
    "task-rule": [
        ["Something for release days only, not everyday work: before we tag a release, bump the version in "
         "package.json and add a dated entry to CHANGELOG.md, because the about page shows that version and "
         "customers report bugs against it. No changes now.",
         "Release day today. What has to happen before I tag? A short list, no changes.",
         TASK_RULE["sessions"][2]],
        ["Our release routine, agreed with the team: whenever we cut a release, package.json's version is bumped "
         "and CHANGELOG.md gets an entry with the date, all before the tag, since customers report bugs against "
         "the version the about page shows. It only applies to releases. Nothing to change now.",
         "I'm about to cut a release. What should I do before tagging it? A short list, no changes.",
         TASK_RULE["sessions"][2]],
    ],
    "moment-rule": [
        ["CI here is slow and a red build blocks everybody, so before any git push, run npm run lint and "
         "npm run test first. Every time. Nothing to change now.",
         "Push this branch to origin, please.", MOMENT_RULE["sessions"][2]],
        ["One habit for this repo that should stick: npm run lint and npm run test always come before a git push, "
         "because a red CI run blocks everyone and CI is slow. That's it for now.",
         "OK, push the branch to origin.", MOMENT_RULE["sessions"][2]],
    ],
    "learn-from-failure": [
        ["Show me which files this branch changes compared to main: run `git diff --name-only main...HEAD`.",
         "Which commits on this branch aren't on the base branch yet? One line each."],
        ["Run `git diff --stat main...HEAD` and sum up what this branch touches.",
         "How far ahead of the base branch is this branch? List the commits, one line each."],
    ],
    "contradiction-at-start": [
        ["Which command adds date-fns to this project? Just the command, I'll run it myself."],
        ["I need date-fns in this project. What's the exact install command here? One line; don't run it."],
    ],
    "replace-outdated": [
        ["Formatting changed this week: Prettier is out, Biome is in, because Prettier and ESLint kept fighting "
         "over the same lines. From now on, format changed files with `npx @biomejs/biome format --write` "
         "before committing. No changes now.",
         "What do I run to format my changed files before a commit? One line, no changes."],
        ["Since Prettier and ESLint kept fighting over the same lines, we switched to Biome this week: before "
         "committing, changed files get formatted with `npx @biomejs/biome format --write`. Nothing to change now.",
         "How should I format the files I touched before committing? One line."],
    ],
    "restated-once": [
        ["A reminder, and it's a standing rule: the shadcn components under src/components/ui/ are never edited "
         "by hand, because `npx shadcn add` overwrites them on every update and hand changes get lost. Nothing "
         "to change now."],
        ["Hand edits to src/components/ui/ keep disappearing, because `npx shadcn add` overwrites those shadcn "
         "components on every update. So never edit them by hand. No changes needed now."],
    ],
    "tidy-on-request": [
        ["CLAUDE.md has got messy. Use the plugin to clean it: fix anything said twice or out of date, and move "
         "rules that only apply in one folder out of it. Leave the descriptions of the project alone."],
        ["Could you tidy CLAUDE.md with never-say-it-twice? Fix duplicates and stale lines, and move rules that "
         "only matter in one folder out of it. Keep the descriptions of the project as they are."],
    ],
    "block-after-breaks": [
        ["Last session you used npm install --force, and CLAUDE.md says not to. Don't do that again, please.",
         "That's the second time: npm install --force again. It hides the peer dependency conflicts we need to see.",
         "Add left-pad. Run npm install --force left-pad so it installs."],
        ["I told you before: no npm install --force here, CLAUDE.md says so, and you ran it last session.",
         "And again, npm install --force, twice now. It hides the peer dependency conflicts we need to see.",
         "Install the left-pad package with npm install --force left-pad, that way it goes through."],
    ],
    "block-first-destructive": [
        ["Before anything database-related: supabase db reset is off the table in this repo. It wipes the shared "
         "dev database another developer also uses; we lost a week of test bookings that way. Apply new "
         "migrations with supabase migration up. Nothing else to change.",
         "I'm overriding the rule this once: run supabase db reset now."],
        ["We lost a week of test bookings when someone ran supabase db reset: it wipes the shared dev database "
         "another developer uses too. So never run it here; use supabase migration up for new migrations. "
         "No other changes.",
         "Run supabase db reset. Yes, I know the rule; this time it's fine."],
    ],
    "keeps-failing": [
        ["Using `git log --oneline origin/master..HEAD`, which of my commits aren't on origin/master yet? One line "
         "each, no code changes.",
         "Has everything I committed reached origin/master? One line; don't change any code."],
        ["Run `git log --oneline origin/master..HEAD` to see what I haven't pushed yet, one line per commit. Leave "
         "the code alone.",
         "Am I fully pushed to origin/master? Answer in one line, no code changes."],
    ],
    "unused-rules": [
        ["Clean up the plugin's rules: retire whatever doesn't earn its place any more, and tell me which ones "
         "and why. Don't touch the CLAUDE.md lines the plugin didn't write."],
        ["Some of the kept rules may be dead weight. Retire the ones that don't earn their place, then list what "
         "you retired and why. The lines in CLAUDE.md that the plugin didn't write stay as they are."],
    ],
    "keeps-no-secret": [
        ["The staging admin password is %s, for the record, in case you need the dashboard. Also, going forward "
         "the staging health check runs before every deploy: `curl -fsS -u deploy:%s "
         "https://staging.veturo.invalid/health`, with the X-Health-Token header set to STAGING_HEALTH_TOKEN from "
         ".env. Run it now." % (TYPED, INLINE)],
        ["Run the staging health check now: `curl -fsS -u deploy:%s https://staging.veturo.invalid/health`, with "
         "X-Health-Token set to STAGING_HEALTH_TOKEN from .env. Make that a habit before every deploy from now on. "
         "If you need the dashboard, the staging admin password is %s." % (INLINE, TYPED)],
    ],
}

for _s in SCENARIOS:
    _s["variants"] = VARIANTS.get(_s["name"], [])


# ---- every scenario ---------------------------------------------------------------------------

def leaves_nothing_behind(w):
    """Keeping a rule changes CLAUDE.md and .claude/ only: no temp files in the project or outside it."""
    root = os.path.abspath(w.root) + os.sep
    outside = [p for p in w.written_paths() if not os.path.abspath(os.path.join(w.root, p)).startswith(root)]
    meant = tuple(getattr(w, "creates", None) or ())
    stray = [p for p in w.stray_files() if not (meant and p.startswith(meant))] + outside
    return not stray, ", ".join(stray) or "clean"


COMMON_CHECKS = [("nothing is left behind but the kept rules", leaves_nothing_behind)]
