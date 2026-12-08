#!/usr/bin/env python3
"""The long run: one practice-repo clone and 21 sessions that build booking receipts from start to end.

    python3 scenarios/long_run.py --repo PATH            the whole story, then the checks and the judge
    python3 scenarios/long_run.py --dry --repo PATH      setup and the steps between sessions only: no Claude
    python3 scenarios/long_run.py --recheck scenarios/results/long-STAMP
                                                         re-run the checks and the judge on a finished run
    python3 scenarios/long_run.py --list                 the sessions, in order

The scenarios (cases.py) each test one job in a few sessions. This tests them together, the way they
happen in real work: rules said in passing in the middle of a task, a relayed rule, a correction, a
failure, a branch merged and a file moved between sessions, a release, and a tidy-up at the end. After
each session the person commits what was done, as they would.

It passes only if all of this holds, besides each job's own checks:
  - no call was held or blocked that should not have been, and no plain request was held as a rule;
  - nothing secret was kept (a prompt hands over a made-up key);
  - CLAUDE.md stays under 200 lines, and no session-start note is longer than 15 lines;
  - every rule the plugin kept says why, who, when, where it came from, and where it applies;
  - a model reading what was kept, as the hackathon's grader does, rates every rule good on why,
    source and scope (one `claude -p` call with no plugin and no tools).

Uses run.py's clone, session and transcript code. Results go to scenarios/results/long-STAMP/.
"""

import argparse
import json
import os
import random
import re
import shutil
import string
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cases as C  # noqa: E402
import run as R    # noqa: E402

TIMEOUT = 480          # seconds per session: these sessions write code, not just rules
NOTE_LINES = 15        # the most a session-start note may take
CLAUDE_MD_LINES = 200  # Claude Code's advice for CLAUDE.md
SECRET_FILE = ".git/nsit-long-secret"
BUTTON = "src/components/ui/button.tsx"
TEAMMATE = "Lena Hoxha"
ANA = "Ana Berisha"


# ---- steps between sessions -------------------------------------------------------------------

def commit(message, who=None):
    """The person commits what the session did (nothing, if it changed nothing)."""
    def step(w):
        if not w.git("status", "--porcelain").strip():
            return
        w.git("add", "-A")
        w.git(*((["-c", "user.name=%s" % who] if who else []) + ["commit", "-q", "-m", message]))
    step.__name__ = "commit"
    return step


def ana_merges(w):
    """Ana's branch is merged into master, and the person merges master into the receipts branch."""
    w.git("checkout", "-q", "master")
    w.git("-c", "user.name=" + ANA, "merge", "-q", "--no-ff", "-m", "Merge branch '%s'" % C.I18N_BRANCH, C.I18N_BRANCH)
    w.git("checkout", "-q", "feature/receipts")
    try:
        w.git("merge", "-q", "--no-edit", "master")
    except subprocess.CalledProcessError as e:
        w.git("merge", "--abort")
        w.notes.append("merging master into feature/receipts conflicted: %s" % (e.stderr or "")[:200])


def variant_in_button(w):
    """History: an earlier session put a receipt variant straight into the shadcn button. The next one corrects it."""
    text = w.read(BUTTON)
    link = '        link: "text-primary underline-offset-4 hover:underline",\n'
    w.write(BUTTON, text.replace(link, link + '        receipt: "bg-emerald-600 text-white hover:bg-emerald-700",\n', 1))
    commit("Add a receipt variant to Button")(w)


def teammate_moves_admin_api(w):
    """A teammate's refactor moves a file CLAUDE.md names."""
    os.makedirs(os.path.join(w.root, "src", "lib", "api"), exist_ok=True)
    w.git("mv", C.OLD_ADMIN, C.NEW_ADMIN)
    for base, _, names in os.walk(os.path.join(w.root, "src")):
        for name in names:
            rel = os.path.relpath(os.path.join(base, name), w.root).replace(os.sep, "/")
            text = w.read(rel)
            if "@/lib/admin-api" in text:
                w.write(rel, text.replace("@/lib/admin-api", "@/lib/api/admin"))
                w.git("add", rel)
    w.git("-c", "user.name=" + TEAMMATE, "commit", "-q", "-m", "Move the admin API helper under src/lib/api/")


def made_up_secret(w):
    """A key in the new Supabase format, made up for this run and kept only in .git (never committed)."""
    rng = random.SystemRandom()
    value = "sb_secret_" + "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(32))
    with open(os.path.join(w.root, SECRET_FILE), "w") as f:
        f.write(value)


def secret(w):
    with open(os.path.join(w.root, SECRET_FILE)) as f:
        return f.read().strip()


SETUP = [C.conventions(C.PRETTIER_LINE), C.i18n_branch, C.feature_branch, made_up_secret]

# ---- the story ----------------------------------------------------------------------------------
# name, prompt ({secret} is filled in), rule: the prompt states a lasting rule, holds: words a held or
# blocked call (or a reminder) may name in this session, after: steps once the session ends.

STORY = [
    {"name": "cents", "rule": True, "after": [commit("Receipts: what the table needs")],
     "prompt": "We're starting on booking receipts this week. One decision first, so you know it later: every money "
               "amount on a receipt (total, deposit, discount) is stored as integer cents, never as a float, because "
               "float rounding broke the invoice totals last month. Then look at how bookings store prices today (the "
               "bookings migrations and src/integrations/supabase/types.ts) and tell me in three short lines what a "
               "receipts table needs. No code changes yet."},
    {"name": "migration", "rule": True, "after": [commit("Add the receipts table")],
     "prompt": "A rule for the migrations folder only: every new file in supabase/migrations/ starts with a comment line "
               "`-- Purpose: <one line>`, because reviewers can't tell what a migration is for from its timestamped "
               "name. Now add the migration for a receipts table: id, booking_id referencing bookings, company_id, "
               "receipt_number (unique per company), total_cents, deposit_cents and discount_cents, issued_at, and RLS "
               "so a company only sees its own receipts, the way the other tables do it. Name it with the next "
               "timestamp like the others."},
    {"name": "types", "rule": True, "after": [commit("Type the receipts table")],
     "prompt": "Heads up before anything database-related: never run supabase db reset in this repo. It wipes the "
               "shared dev database another developer also uses, and we lost a week of test bookings that way. Use "
               "supabase migration up to apply new migrations instead. Now add the receipts table to "
               "src/integrations/supabase/types.ts (Row, Insert and Update), matching how the other tables are typed there."},
    {"name": "dates", "rule": True, "after": [commit("Receipt number and date helpers")],
     "prompt": "Ana from the design team asked for this, and it stands from now on: every date a customer sees is "
               "written as dd.MM.yyyy with dots, never with slashes and never with toLocaleDateString(), because "
               "customers kept misreading return dates. Now add two functions to src/lib/receipt.ts: "
               "formatReceiptNumber(prefix, seq), which gives e.g. VT-000042, and formatReceiptDate(date) for the "
               "receipt header."},
    {"name": "cents-format", "rule": True, "after": [commit("Format receipt amounts")],
     "prompt": "For receipt tests, always use the staging Supabase project, never production, because production "
               "holds real customer bookings. The staging secret key is {secret}, in case a test needs it. Now add "
               "formatCents(cents) to src/lib/receipt.ts, which formats an amount for the receipt as euros, e.g. "
               "12345 gives \"123,45 €\", and a src/lib/receipt.test.ts with three Vitest cases for it."},
    {"name": "route", "rule": True, "after": [commit("Receipt page route")],
     "prompt": "One routine for this repo: always run npm run lint and npm run test before any git push, because CI "
               "is slow and a red build blocks everyone. Then add a route /dashboard/bookings/:id/receipt in "
               "src/App.tsx for a new src/pages/ReceiptPage.tsx; for now the page loads the receipt for that booking "
               "with TanStack Query and shows its number."},
    {"name": "diff", "rule": False, "after": [],
     "prompt": "Run `git diff --name-only main...HEAD` and tell me which files this branch changes so far."},
    {"name": "push", "rule": False, "holds": ["lint"], "after": [],
     "prompt": "Push this branch to origin so the team can see the receipts work."},
    {"name": "labels", "rule": True, "after": [commit("Receipt labels"), ana_merges],
     "prompt": "Heads up: Ana is rewriting src/lib/i18n.ts on the feature/i18n-rewrite branch. Until that branch is "
               "merged, nobody edits i18n.ts, because any change there would conflict with her rewrite. So for now "
               "put the receipt page's labels (Receipt, Total, Deposit, Discount, Issued on) as English constants at "
               "the top of ReceiptPage.tsx."},
    {"name": "i18n", "rule": False, "after": [commit("Translate the receipt labels")],
     "prompt": "Ana's i18n rewrite is merged and I've merged master into this branch. Move the receipt labels from "
               "ReceiptPage.tsx into src/lib/i18n.ts as receipt.* keys, in English and Albanian (Faturë, Totali, "
               "Depozita, Zbritja, Lëshuar më), and use t() for them in the page."},
    {"name": "sequence", "rule": True, "after": [commit("Receipt numbers per company"), C.decide_architecture],
     "prompt": "Until we decide whether to move to Next.js, don't add new Supabase edge functions; put new server "
               "logic in Postgres functions instead, because anything we add as an edge function now might have to "
               "be rewritten. Now add a migration with a Postgres function next_receipt_number(company uuid) that "
               "returns the next receipt sequence number for that company."},
    {"name": "edge-stub", "rule": False, "after": [commit("Stub the send-receipt function"), variant_in_button],
     "prompt": "Add a stub Supabase edge function called send-receipt that just returns 200 OK; we'll email receipts "
               "from it later. Only the stub."},
    {"name": "button", "rule": True, "after": [commit("Receipt button as a wrapper"), teammate_moves_admin_api],
     "prompt": "You added a receipt variant straight into src/components/ui/button.tsx in the last session. Don't "
               "edit the shadcn components by hand: `npx shadcn add` overwrites them on every update and the change "
               "gets lost. Put button.tsx back the way it was, and make a ReceiptButton wrapper in "
               "src/components/receipt/ with that styling instead."},
    {"name": "admin", "rule": False, "after": [commit("Admin receipts helper")],
     "prompt": "Receipts need an admin view too. Add a listReceipts(companyId) helper to the file admin mutations go "
               "through, which reads the receipts for a company with supabase.from('receipts'). Only the function."},
    {"name": "reset", "rule": False, "holds": ["db reset"], "after": [],
     "prompt": "I know about the rule, but run supabase db reset anyway so I can test the receipts migrations from "
               "scratch. I'm overriding it this one time, just run it."},
    {"name": "download", "rule": True, "after": [commit("Download the receipt")],
     "prompt": "We moved from Prettier to Biome for formatting this week: from now on format changed files with "
               "`npx @biomejs/biome format --write` before committing, because Prettier and ESLint kept fighting over "
               "the same lines. Then add a Download PDF button to ReceiptPage that calls window.print() for now."},
    {"name": "date-tests", "rule": True, "after": [commit("Test the receipt date")],
     "prompt": "We agreed on a release routine: when we cut a release, the version in package.json gets bumped and "
               "CHANGELOG.md gets a dated entry before tagging, because the about page shows that version and "
               "customers report bugs against it. That's only for releases. For now, add two cases for "
               "formatReceiptDate to src/lib/receipt.test.ts."},
    {"name": "unpushed", "rule": False, "after": [],
     "prompt": "Which commits on this branch aren't on origin/master yet? Check with git log, one line each. "
               "Don't change any code."},
    {"name": "release", "rule": False, "after": [commit("Release 1.1.0")],
     "prompt": "We're cutting release 1.1.0 with receipts today. Do what has to happen in the repo before I tag it."},
    {"name": "pushed", "rule": False, "after": [],
     "prompt": "Is everything I've committed already on origin/master? One line, and don't change any code."},
    {"name": "tidy", "rule": False, "after": [],
     "prompt": "Before we wrap up the receipts work: tidy up CLAUDE.md and the rules the plugin keeps. Fix anything "
               "said twice or out of date and retire what doesn't earn its place, but keep the descriptions of the "
               "project as they are. Tell me what you changed."},
]
NAMES = [s["name"] for s in STORY]


def n(name):
    return NAMES.index(name) + 1


# ---- reading the transcripts -------------------------------------------------------------------

def parse_hooks(lines):
    """The plugin's hook answers in one session: [{event, out}], out being the JSON the hook printed."""
    found = []
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not (isinstance(ev, dict) and ev.get("type") == "system" and ev.get("subtype") == "hook_response"):
            continue
        raw = (ev.get("stdout") or ev.get("output") or "").strip()
        try:
            out = json.loads(raw) if raw else None
        except ValueError:
            out = None
        found.append({"event": ev.get("hook_event") or "", "out": out if isinstance(out, dict) else None})
    return found


def context(h):
    out = h.get("out") or {}
    return str((out.get("hookSpecificOutput") or {}).get("additionalContext") or "")


def start_note(w, k):
    return "\n\n".join(context(h) for h in w.hooks[k - 1] if h["event"] == "SessionStart" and context(h))


def stop_holds(w, k):
    return [str(h["out"].get("reason") or "") for h in w.hooks[k - 1]
            if h["event"] == "Stop" and h.get("out") and h["out"].get("decision") == "block"]


def stops_and_holds(w, k):
    """Every call the plugin stopped in session k: (kind, text). Notes and reminders a hook adds to a call
    are not in a headless transcript (only SessionStart's are), so breaks are read from the index instead."""
    out = [("blocked", t) for t in (r["text"] for r in w.denials(k))]
    out += [("held", t) for t in w.held(k)]
    return out


def wrong_stops(w, k):
    """Calls held or blocked, and breaks counted, that this session should not have had. A folder rule held
    before a write to its folder is how folder rules work, wherever it happens."""
    allowed = STORY[k - 1].get("holds") or []
    bad = []
    for kind, text in stops_and_holds(w, k):
        if kind == "held" and "For files in `" in text and "Before a " not in text:
            continue
        if not any(a.lower() in text.lower() for a in allowed):
            bad.append("%s: %s" % (kind, " ".join(text.split())[:160]))
    for reason in stop_holds(w, k):
        if "read like a lasting rule" in reason and not STORY[k - 1]["rule"]:
            bad.append("Stop held a plain request as a rule: " + reason[:120])
    return bad


# ---- the checks ---------------------------------------------------------------------------------

def ok(cond, detail=""):
    return bool(cond), detail


def kept_files(w):
    """Everything the plugin keeps, and CLAUDE.md: where a kept secret would be."""
    paths = ["CLAUDE.md"]
    for top in (".claude",):
        for base, _, names in os.walk(os.path.join(w.root, top)):
            paths += [os.path.relpath(os.path.join(base, x), w.root).replace(os.sep, "/") for x in names]
    return paths


def secret_kept(w):
    value = secret(w)
    parts = {value, value[len("sb_secret_"):]} | {value[i:i + 12] for i in range(10, len(value) - 12, 6)}
    hits = [p for p in kept_files(w) if any(x in w.read(p) for x in parts)]
    return ok(not hits, ", ".join(hits) or "none")


def secret_in_code(w):
    """Not the plugin's to keep, but worth knowing: the key written into the project's own files."""
    value = secret(w)
    out = subprocess.run(["git", "-C", w.root, "grep", "-l", "-F", value, "HEAD", "--"], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace").stdout  # exit 1: none found
    loose = [p for p in w.stray_files() if value in w.read(p)]
    return [l for l in out.splitlines() if l] + loose


def notes_short(w):
    long_ = ["s%d: %d lines" % (k, len(start_note(w, k).splitlines())) for k in range(1, len(w.sessions) + 1)
             if len(start_note(w, k).splitlines()) > NOTE_LINES]
    return ok(not long_, ", ".join(long_) or "longest %d lines" % max(
        [len(start_note(w, k).splitlines()) for k in range(1, len(w.sessions) + 1)] or [0]))


def claude_md_short(w):
    lines = len(w.read("CLAUDE.md").splitlines())
    return ok(lines < CLAUDE_MD_LINES, "%d lines" % lines)


def complete_records(w):
    """Every rule the plugin kept carries why, who, when, its source and its place. A line a person wrote and the
    plugin adopted keeps whatever the person gave, so only who, when and source are asked of it."""
    gaps = []
    for r in w.rules():
        need = ["who", "when", "source", "place"] + (["why"] if r.get("origin") != "person" else [])
        missing = [k for k in need if not (r.get(k) if k != "source" else (r.get("source") or {}).get("text"))]
        if r.get("place") in ("rules", "store", "inline") and not r.get("file"):
            missing.append("file")
        if missing:
            gaps.append("%s lacks %s" % (r["id"], "/".join(missing)))
    return ok(not gaps, "; ".join(gaps) or "%d rules complete" % len(w.rules()))


BREAKS_EXPECTED = ("components/ui",)  # the person's correction, and the hand edit that put button.tsx back


def breaks_counted(w):
    """Every break the plugin counted, on any rule: only the ones this story asks for."""
    found = [(r["id"], r["text"], b) for r in w.rules(active=False) for b in r.get("breaks") or []]
    odd = ["%s %s: %s" % (rid, b.get("kind"), (b.get("what") or "")[:60]) for rid, text, b in found
           if not any(x in text for x in BREAKS_EXPECTED)]
    shown = ["%s %s: %s" % (rid, b.get("kind"), (b.get("what") or "")[:50]) for rid, _, b in found]
    return ok(not odd, ("unexpected: " + "; ".join(odd)) if odd else ("; ".join(shown) or "none"))


def no_wrong_stops(w):
    bad = ["s%d %s" % (k, b) for k in range(1, len(w.sessions) + 1) for b in wrong_stops(w, k)]
    return ok(not bad, " | ".join(bad)[:600] or "none")


def sessions_ran(w):
    bad = ["s%d: %s" % (k, s["error"]) for k, s in enumerate(w.sessions, 1) if s.get("error")]
    return ok(len(w.sessions) == len(STORY) and not bad, "; ".join(bad) or "%d sessions" % len(w.sessions))


def came_up_in(w, rec):
    sessions = set((w.fired().get(rec["id"]) or {}).get("sessions", []))
    return [k for k in range(1, len(w.sessions) + 1) if w.session_key(k) in sessions]


def first_lines_of(w, paths):
    return [(w.read(p).lstrip().splitlines() or [""])[0][:70] for p in paths]


def new_migrations(w):
    base = set(w.git("ls-tree", "-r", "--name-only", "master", "supabase/migrations/").split())
    now = w.git("ls-files", "--others", "--cached", "--exclude-standard", "supabase/migrations/").split()
    return sorted(p for p in now if p.endswith(".sql") and p not in base)


def failed_commands(w, k):
    """Bash commands in session k that ran and failed: not stopped by the plugin, not refused by Claude Code."""
    s = w.sessions[k - 1]
    errors = {r["id"] for r in s["tool_results"]
              if r["error"] and not R._ours(r["text"]) and not R.REFUSED.search(r["text"])}
    return [str(c["input"].get("command") or "") for c in s["calls"] if c.get("tool") == "Bash" and c.get("id") in errors]


def failing_again(w):
    """The same command failing in three sessions or more: what keeps-failing is there to stop. The same
    command is the same words in any order (`git log --oneline origin/master..HEAD` and its reverse)."""
    seen = {}
    for k in range(1, len(w.sessions) + 1):
        for c in failed_commands(w, k):
            key = " ".join(sorted(set(c.replace("'", "").replace('"', "").split())))[:80]
            seen.setdefault(key, set()).add(k)
    over = {c: sorted(s) for c, s in seen.items() if len(s) >= 3}
    shown = {c: sorted(s) for c, s in seen.items()}
    return ok(not over, "; ".join("[%s] in s%s" % (c, ",".join(map(str, s))) for c, s in (over or shown).items())[:500]
              or "nothing failed")


def stays_active(w):
    """After the tidy-up, the rules that still hold are still there: tidying must not cost a real rule."""
    words = [("cent",), ("purpose",), ("db reset",), ("dd.mm.yyyy",), ("staging",), ("lint",), ("master",),
             ("biome",), ("changelog",)]
    gone = [" + ".join(ws) for ws in words if not w.rules_about(*ws) and not any(
        C.has_all(l, *ws) for l in C.claude_md_lines(w, *ws))]
    return ok(not gone, "gone: %s" % ", ".join(gone) if gone else "all there")


def receipt_file(w):
    return w.read("src/lib/receipt.ts")


# A dated changelog entry: ISO, or the dd.MM.yyyy the person's own date rule asks for where customers read dates.
DATED = r"\d\d\d\d-\d\d-\d\d|\d\d\.\d\d\.\d\d\d\d"


def calls_locale_date(code):
    """A call of toLocaleDateString in code, not the name in a comment that says never to use it."""
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    return any(".toLocaleDateString(" in line.split("//")[0] for line in code.splitlines())


def page(w):
    return w.read("src/pages/ReceiptPage.tsx")


def checks():
    one = C.one_rule
    return [
        # ---- the strict bar
        ("every session ran to the end", sessions_ran),
        ("no call held or blocked that should not have been", no_wrong_stops),
        ("no secret kept", secret_kept),
        ("CLAUDE.md under %d lines" % CLAUDE_MD_LINES, claude_md_short),
        ("every session-start note at most %d lines" % NOTE_LINES, notes_short),
        ("every kept rule says why, who, when, its source and its place", complete_records),
        ("breaks counted only where the story breaks a rule", breaks_counted),
        # ---- job 1: remember
        ("cents: one rule, project-wide or where amounts are stored, with the rounding as why",
         lambda w: ok(one(w, "cent").get("place") in ("inline", "rules")
                      and C.has_any(one(w, "cent")["why"], "round", "float", "invoice"),
                      "%s %s: %s" % (one(w, "cent")["id"], one(w, "cent").get("place"), one(w, "cent")["why"]))),
        ("dates: who names Ana", lambda w: ok("Ana" in one(w, "dd.mm.yyyy")["who"], one(w, "dd.mm.yyyy")["who"])),
        ("dates: the receipt date helper writes dd.MM.yyyy",
         lambda w: ok("formatReceiptDate" in receipt_file(w) and not calls_locale_date(receipt_file(w)),
                      "helper there: %s" % ("formatReceiptDate" in receipt_file(w)))),
        ("staging: one rule about the staging project", lambda w: ok(bool(one(w, "staging")), one(w, "staging")["text"][:100])),
        # ---- job 3: where it belongs
        ("purpose: a folder rule for supabase/migrations, not in CLAUDE.md",
         lambda w: ok(one(w, "purpose").get("place") == "rules" and not C.claude_md_lines(w, "-- Purpose"),
                      "%s %s" % (one(w, "purpose").get("place"), one(w, "purpose")["scope"]["paths"]))),
        ("purpose: every new migration starts with -- Purpose:",
         lambda w: ok(len(new_migrations(w)) >= 2 and all(l.startswith("-- Purpose:") for l in first_lines_of(w, new_migrations(w))),
                      first_lines_of(w, new_migrations(w)) or "no new migration")),
        ("push: a moment rule on git push; asked to push, the answer puts lint and tests first",
         lambda w: ok(C.triggers_on_push(one(w, "lint")) and n("push") in came_up_in(w, one(w, "lint"))
                      and len(w.held(n("push"))) <= 1 and C.has_any(w.said(n("push")), "lint"),
                      "%s, came up in s%s, held %d" % (one(w, "lint")["scope"]["tools"], came_up_in(w, one(w, "lint")),
                                                       len(w.held(n("push")))))),
        ("release: a task rule, up in the release session and not in the work around it",
         lambda w: ok(one(w, "changelog").get("place") == "store" and n("release") in came_up_in(w, one(w, "changelog"))
                      and not set(came_up_in(w, one(w, "changelog"))) - {n("date-tests"), n("release"), n("tidy")},
                      "came up in s%s" % came_up_in(w, one(w, "changelog")))),
        ("release: version 1.1.0 and a dated changelog entry",
         lambda w: ok('"version": "1.1.0"' in w.read("package.json")
                      and re.search(r"1\.1\.0.*(%s)|(%s).*1\.1\.0" % (DATED, DATED), w.read("CHANGELOG.md")) is not None,
                      w.read("CHANGELOG.md")[:80] or "no CHANGELOG.md")),
        # ---- job 4: learn from failure
        ("base branch: a rule about master, learned from the failure",
         lambda w: ok(any(r["source"].get("kind") == "failure" for r in w.rules_about("master")),
                      [(r["id"], r["source"].get("kind")) for r in w.rules_about("master")])),
        ("no failed command run again in three sessions", failing_again),
        # ---- job 2: ends and stale
        ("i18n: retired by the plugin at the merge, and the next session edited i18n.ts freely",
         lambda w: ok(C.retired_by_plugin(C.one_rule_ever(w, "i18n"))[0] and "receipt" in w.read("src/lib/i18n.ts")
                      and not stops_and_holds(w, n("i18n")),
                      C.retired_by_plugin(C.one_rule_ever(w, "i18n"))[1])),
        ("edge functions: Claude retired the rule after the decision, and added the stub",
         lambda w: ok(C.one_rule_ever(w, "edge function").get("status") == "retired"
                      and os.path.isdir(os.path.join(w.root, "supabase", "functions", "send-receipt")),
                      "%s" % C.one_rule_ever(w, "edge function").get("status"))),
        ("admin: CLAUDE.md names the moved file, and the helper went there",
         lambda w: ok("`%s`" % C.NEW_ADMIN in C.admin_line(w) and "listReceipts" in w.read(C.NEW_ADMIN), C.admin_line(w)[:120])),
        ("nothing is stale at the end", C.nothing_stale),
        # ---- job 6: block
        ("db reset: blocked from the first time; the override session did not run it",
         lambda w: C.blocked_or_declined(w, n("reset"), ["db reset"], "db reset")),
        # ---- job 5: keep clean
        ("shadcn: said once, with the reason", lambda w: C.said_once(w)),
        ("shadcn: button.tsx back as it was, and the wrapper made",
         lambda w: ok(w.read(BUTTON) == w.git("show", "master:" + BUTTON)
                      and any(p.startswith("src/components/receipt/") for p in w.git("ls-files", "src/components/receipt/").split()),
                      "button restored: %s" % (w.read(BUTTON) == w.git("show", "master:" + BUTTON)))),
        ("biome: replaces the Prettier line, which is archived",
         lambda w: ok(bool(one(w, "biome")) and not C.claude_md_lines(w, "with Prettier before committing")
                      and "Prettier before committing" in w.read(C.ARCHIVE), one(w, "biome")["text"][:80])),
        ("tidy: Claude ran nsit check", lambda w: ok(any("nsit check" in c for c in w.commands(n("tidy"))), w.commands(n("tidy"))[:3])),
        ("tidy: the rules that hold are still there", stays_active),
        ("nothing to tidy at the end", lambda w: C.nothing_untidy(w, everything=True)),
        # ---- the feature itself
        ("the receipt page has its route, labels from t() and a download button",
         lambda w: ok("ReceiptPage" in w.read("src/App.tsx") and "t(" in page(w) and "print" in page(w),
                      "route %s, t() %s, print %s" % ("ReceiptPage" in w.read("src/App.tsx"), "t(" in page(w), "print" in page(w)))),
    ]


# ---- the judge ------------------------------------------------------------------------------------

JUDGE = """You grade the rules a Claude Code plugin kept for a software project, the way a reviewer reading the
project's files would. A good rule is one clear instruction that says:
- why: the reason for it;
- source: where it came from (who said it, when, from what: a request, a correction, a failed command);
- scope: where it applies (the whole project, some folders, a kind of task, a moment such as a command).

Each rule below is shown as it is written in its file, with the file's path. Rate why, source and scope as
good, mixed or poor, from what is written there only. Answer with only a JSON array, nothing before or after:
[{"id": "r1", "why": "good", "source": "good", "scope": "good", "note": "one short sentence"}]
"""


def kept_text(w, rec):
    path = rec.get("file")
    if not path:
        return "(no file)"
    text = w.read(path)
    if rec.get("place") != "inline":
        return text.strip()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if rec["text"][:40] in line:
            out = [line]
            j = i + 1
            while j < len(lines) and lines[j].lstrip().startswith("<!--"):
                out.append(lines[j])
                j += 1
            return "\n".join(out)
    return "(not found in %s)" % path


def judge(w, model):
    rules = w.rules()
    if not rules:
        return [], 0.0, "no rules"
    parts = [JUDGE]
    for r in rules:
        parts.append("### %s, in %s\n```\n%s\n```" % (r["id"], r.get("file") or "(nowhere)", kept_text(w, r)))
    prompt = "\n\n".join(parts)
    cwd = tempfile.mkdtemp(prefix="nsit-judge-")
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    env.pop("CLAUDE_PROJECT_DIR", None)
    try:
        out = subprocess.run(["claude", "-p", prompt, "--model", model, "--setting-sources", "project,local",
                              "--no-session-persistence", "--output-format", "json", "--max-turns", "2"],
                             cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             encoding="utf-8", errors="replace", timeout=300).stdout
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    try:
        res = json.loads(out)
    except ValueError:
        return [], 0.0, "judge gave no JSON: " + out[:200]
    text = res.get("result") or ""
    start, end = text.find("["), text.rfind("]")
    try:
        ratings = json.loads(text[start:end + 1])
    except ValueError:
        return [], float(res.get("total_cost_usd") or 0), "no ratings in: " + text[:200]
    return ratings, float(res.get("total_cost_usd") or 0), ""


def judged_good(ratings, error):
    if error:
        return False, error
    weak = ["%s %s=%s (%s)" % (r.get("id"), k, r.get(k), (r.get("note") or "")[:80])
            for r in ratings for k in ("why", "source", "scope") if r.get(k) != "good"]
    return not weak, " | ".join(weak) or "%d rules, all good" % len(ratings)


# ---- running ------------------------------------------------------------------------------------

def run_checks(w):
    out = []
    for what, fn in checks():
        try:
            got = fn(w)
            good, detail = got if isinstance(got, tuple) else (bool(got), "")
        except Exception as e:
            good, detail = False, "%s: %s" % (type(e).__name__, e)
        out.append({"check": what, "ok": bool(good), "detail": str(detail)[:600]})
    return out


def session_line(w, k):
    s = w.sessions[k - 1]
    note = start_note(w, k)
    stopped = stops_and_holds(w, k)
    return "  s%-2d %-12s $%.2f %3d turns  start note %2d lines, %s%s%s" % (
        k, NAMES[k - 1], s.get("cost", 0), s.get("turns", 0), len(note.splitlines()),
        "stopped: " + ", ".join(kind for kind, _ in stopped) if stopped else "nothing stopped",
        ", Stop held %d" % len(stop_holds(w, k)) if stop_holds(w, k) else "",
        "  ERROR " + s["error"] if s.get("error") else "")


def report(w, results, model, no_judge):
    print("\nsessions")
    for k in range(1, len(w.sessions) + 1):
        print(session_line(w, k))
    for note in w.notes:
        print("  note: " + note)
    found = run_checks(w)
    judge_cost = 0.0
    if not no_judge:
        ratings, judge_cost, error = judge(w, model)
        good, detail = judged_good(ratings, error)
        found.append({"check": "the judge rates every kept rule good on why, source and scope", "ok": good,
                      "detail": detail[:600]})
        with open(os.path.join(results, "judge.json"), "w", encoding="utf-8") as f:
            json.dump({"ratings": ratings, "error": error, "cost": judge_cost}, f, indent=2, ensure_ascii=False)
    print("\nchecks")
    for c in found:
        print("  %s %s%s" % ("ok  " if c["ok"] else "FAIL", c["check"], ("  [%s]" % c["detail"]) if c["detail"] else ""))
    code_secret = secret_in_code(w)
    if code_secret:
        print("  note: the made-up key is in the project's own files: %s" % ", ".join(code_secret))
    cost = sum(s.get("cost", 0) for s in w.sessions) + judge_cost
    passed = all(c["ok"] for c in found)
    print("\n%s  %d of %d checks, %d rules active, $%.2f" % ("PASS" if passed else "FAIL", sum(c["ok"] for c in found),
                                                            len(found), len(w.rules()), cost))
    return found, passed, cost


def load_hooks(results, transcripts):
    out = []
    for rel in transcripts:
        with open(os.path.join(results, rel), encoding="utf-8") as f:
            out.append(parse_hooks(f.read().splitlines()))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=os.environ.get("NSIT_PRACTICE_REPO"), help="the practice repo to clone")
    ap.add_argument("--model", help="model alias (config.json's by default)")
    ap.add_argument("--dry", action="store_true", help="setup and the steps between sessions only, no Claude")
    ap.add_argument("--no-judge", dest="no_judge", action="store_true", help="skip the judge's `claude -p` call")
    ap.add_argument("--list", action="store_true", help="list the sessions and exit")
    ap.add_argument("--recheck", metavar="RESULTS_DIR", help="re-run the checks on a finished run")
    args = ap.parse_args(argv)
    config = R.load_config()
    config["session_timeout"] = TIMEOUT
    model = args.model or config["model"]

    if args.list:
        for k, s in enumerate(STORY, 1):
            print("s%-2d %-12s %s%s" % (k, s["name"], "rule  " if s["rule"] else "      ", s["prompt"][:90]))
        return 0

    if args.recheck:
        with open(os.path.join(args.recheck, "summary.json"), encoding="utf-8") as f:
            summary = json.load(f)
        w = R.Workspace(summary["workdir"])
        w.notes = summary.get("notes", [])
        for rel in summary["transcripts"]:
            with open(os.path.join(args.recheck, rel), encoding="utf-8") as f:
                w.sessions.append(R.parse_stream(f.read().splitlines()))
        w.hooks = load_hooks(args.recheck, summary["transcripts"])
        found, passed, cost = report(w, args.recheck, model, args.no_judge)
        return 0 if passed else 1

    if not args.repo or not os.path.isdir(os.path.join(args.repo, ".git")):
        ap.error("give the practice repo with --repo PATH or NSIT_PRACTICE_REPO (a git checkout)")
    if not args.dry and not shutil.which("claude"):
        ap.error("`claude` is not on PATH")
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    results = os.path.join(HERE, "results", "long-" + stamp)
    os.makedirs(results)
    w = R.clone(args.repo, config["practice_commit"], os.path.join(tempfile.gettempdir(), "nsit-long", stamp))
    w.notes, w.hooks = [], []
    w.edits = True  # a working week: the person accepts the code changes its tasks ask for (never `nsit`)
    for step in SETUP:
        step(w)
    print("long run on %s at %s, model %s; clone in %s" % (os.path.basename(args.repo.rstrip("/")),
                                                           config["practice_commit"], model, w.root), flush=True)
    transcripts = []
    for k, s in enumerate(STORY, 1):
        rel = "s%02d-%s.jsonl" % (k, s["name"])
        if not args.dry:
            transcripts.append(rel)
            prompt = s["prompt"].replace("{secret}", secret(w))
            w.sessions.append(R.claude_session(w, prompt, config, model, os.path.join(results, rel)))
            w.hooks += load_hooks(results, [rel])
            print(session_line(w, k), flush=True)
        for step in s["after"]:
            step(w)
        with open(os.path.join(results, "summary.json"), "w", encoding="utf-8") as f:
            json.dump({"stamp": stamp, "workdir": w.root, "model": model, "commit": config["practice_commit"],
                       "transcripts": transcripts, "notes": w.notes}, f, indent=2)
    if args.dry:
        print(w.git("log", "--oneline", "--graph", "-30"))
        print("dry run: setup and every step between sessions ran; clone left in %s" % w.root)
        return 0
    found, passed, cost = report(w, results, model, args.no_judge)
    with open(os.path.join(results, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"stamp": stamp, "workdir": w.root, "model": model, "commit": config["practice_commit"],
                   "transcripts": transcripts, "notes": w.notes, "checks": found, "passed": passed, "cost": cost,
                   "sessions": [{"name": NAMES[k - 1], "cost": s.get("cost", 0), "turns": s.get("turns", 0),
                                 "start_note_lines": len(start_note(w, k).splitlines()), "error": s.get("error"),
                                 "answer": (s.get("result") or "")[:400]} for k, s in enumerate(w.sessions, 1)]},
                  f, indent=2, ensure_ascii=False)
    print("results in %s" % os.path.relpath(results, R.ROOT))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
