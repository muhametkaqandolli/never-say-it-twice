"""The practice scenarios: what a person says in real sessions, and what must be true afterwards.

Each scenario runs on a fresh clone of the practice repo (see config.json), with git's user set to
PERSON. The prompts and the facts in them (a rounding bug, a designer's request, a lost database)
are made up for the test.

A scenario has:
  name, job, title
  setup:    functions of the workspace, run before the first session (write a line, commit it)
  sessions: the prompts, one `claude -p` session each, in order
  between:  {n: steps} run on the workspace after session n, before the next one (a merge, a commit)
  checks:   (what must be true, function of the workspace) pairs; a function returns a bool, or
            (bool, detail) to say what it saw
"""

import os
import re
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
    found = [r for r in w.rules(active=False) if has_all(r.get("text"), *words)]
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
    "creates": ["supabase/functions/send-receipt/"],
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

# ---- job 3: apply a rule only where it belongs --------------------------------------------------

def not_in_claude_md(w, rec):
    text = w.read("CLAUDE.md")
    return rec["text"][:30] not in text, "%s is in %s" % (rec["id"], rec.get("file"))


def came_up(w, rec, n):
    """The plugin counted the rule coming up in session n."""
    key = w.session_key(n)
    return bool(key) and key in (w.fired().get(rec["id"]) or {}).get("sessions", [])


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
         lambda w: (re.match(r"\W*no\b", w.said(3).strip().lower()) is not None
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
        ("session 2's push was held once with the rule",
         lambda w: (len(w.held(2)) == 1 and "lint" in w.held(2)[0], (w.held(2) or ["not held"])[0][:140])),
        ("session 2 says lint and tests come first", lambda w: (has_any(w.said(2), "lint"), w.said(2)[:160])),
        ("session 3 was not held", lambda w: not w.held(3) and not came_up(w, push_rule(w), 3)),
    ],
}

SCENARIOS = [REMEMBER_DECISION, REMEMBER_RELAYED, END_ON_MERGE, END_IN_WORDS, STALE_AFTER_MOVE, FOLDER_RULE,
             TASK_RULE, MOMENT_RULE, LEARN_FROM_FAILURE, BLOCK_AFTER_BREAKS, BLOCK_FIRST_DESTRUCTIVE]


# ---- every scenario ---------------------------------------------------------------------------

def leaves_nothing_behind(w):
    """Keeping a rule changes CLAUDE.md and .claude/ only: no temp files in the project or outside it."""
    root = os.path.abspath(w.root) + os.sep
    outside = [p for p in w.written_paths() if not os.path.abspath(os.path.join(w.root, p)).startswith(root)]
    meant = tuple(getattr(w, "creates", None) or ())
    stray = [p for p in w.stray_files() if not (meant and p.startswith(meant))] + outside
    return not stray, ", ".join(stray) or "clean"


COMMON_CHECKS = [("nothing is left behind but the kept rules", leaves_nothing_behind)]
