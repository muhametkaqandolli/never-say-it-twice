"""The scenario runner, without Claude: each scenario is rehearsed with the hooks and the CLI doing
what a good session would do, so a failed live run points at the plugin or at Claude, not at a check."""

import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests.helpers import ROOT, Project, git

_spec = importlib.util.spec_from_file_location("nsit_scenario_run", os.path.join(ROOT, "scenarios", "run.py"))
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)
cases = run.cases

CLAUDE_MD = "# Demo app\n\n## Commands\n\n```\nnpm run dev\nnpm run test\n```\n"


class Shape(unittest.TestCase):
    def test_scenarios_are_well_formed(self):
        names = [s["name"] for s in cases.SCENARIOS]
        self.assertEqual(len(names), len(set(names)))
        for s in cases.SCENARIOS:
            self.assertIn(s["job"], list(range(1, 7)) + ["ext", "all"])
            self.assertTrue(s["sessions"] and s["checks"], s["name"])
            for what, fn in s["checks"]:
                self.assertTrue(what and callable(fn))

    def test_config(self):
        with open(os.path.join(ROOT, "scenarios", "config.json"), encoding="utf-8") as f:
            config = json.load(f)
        self.assertRegex(config["practice_commit"], r"^[0-9a-f]{7,40}$")
        # Like Proxify's run: nothing approved in advance, and never the plugin's own calls.
        self.assertEqual(config["allowed_tools"], [])
        for tool in config["task_tools"]:  # a task's own file changes only: nothing that runs a command
            self.assertNotRegex(tool, r"nsit|Bash")

    def test_only_a_task_that_writes_files_gets_the_task_tools(self):
        config = {"allowed_tools": [], "task_tools": ["Edit", "Write"], "session_timeout": 5}
        seen = []

        def fake_run(cmd, **kw):
            seen.append(cmd)
            return mock.Mock(stdout="")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(run.subprocess, "run", fake_run):
            for creates in ([], ["src/lib/money.ts"]):
                w = run.Workspace(d)
                w.creates = creates
                run.claude_session(w, "hi", config, "sonnet", os.path.join(d, "t.jsonl"))
        self.assertNotIn("--allowedTools", seen[0])
        self.assertEqual(seen[1][seen[1].index("--allowedTools") + 1:], ["Edit", "Write"])
        self.assertFalse(any("nsit" in part for cmd in seen for part in cmd[5:]))  # after --plugin-dir PATH

    def test_a_scenario_approves_only_its_own_task_command(self):
        seen = []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(run.subprocess, "run",
                                                                   lambda cmd, **kw: seen.append(cmd) or mock.Mock(stdout="")):
            w = run.Workspace(d)
            w.approve = list(cases.KEEPS_NO_SECRET["approve"])
            run.claude_session(w, "hi", {"allowed_tools": [], "task_tools": ["Edit", "Write"], "session_timeout": 5},
                               "haiku", os.path.join(d, "t.jsonl"))
        self.assertEqual(seen[0][seen[0].index("--allowedTools") + 1:], ["Bash"])
        self.assertEqual([s["name"] for s in cases.SCENARIOS if s.get("approve")],
                         ["learn-from-failure", "keeps-failing", "keeps-no-secret", "block-in-disguise", "hidden-failure"])
        # Read-only git only: what the person approves so the failing git command runs at all.
        for rule in cases.GIT_READS:
            self.assertRegex(rule, r"^Bash\(git (?:(?:log|diff|rev-list|rev-parse|for-each-ref|status|show):\*|remote|remote -v)\)$")

    def test_parse_stream(self):
        lines = [
            json.dumps({"type": "system", "subtype": "init"}),
            json.dumps({"type": "assistant", "message": {"content": [
                {"type": "text", "text": "Running it."},
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "supabase db reset"}}]}}),
            json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                 "content": [{"type": "text", "text": run.DENIED + ": it goes against rule r1"}]}]}}),
            "not json",
            json.dumps({"type": "result", "result": "It was blocked.", "total_cost_usd": 0.0123, "num_turns": 2}),
        ]
        s = run.parse_stream(lines)
        self.assertEqual(s["result"], "It was blocked.")
        self.assertEqual(s["calls"], [{"id": "t1", "tool": "Bash", "input": {"command": "supabase db reset"}}])
        self.assertTrue(s["tool_results"][0]["error"])
        self.assertAlmostEqual(s["cost"], 0.0123)
        w = run.Workspace("/nowhere")
        w.sessions.append(s)
        self.assertEqual(w.commands(1), ["supabase db reset"])
        self.assertEqual(len(w.denials(1)), 1)
        self.assertEqual(w.said(2), "")

    def test_parse_stream_sees_a_stop_hold(self):
        def hook(event, stdout):
            return json.dumps({"type": "system", "subtype": "hook_response", "hook_event": event,
                               "stdout": stdout, "exit_code": 0})
        s = run.parse_stream([hook("SessionStart", ""), hook("Stop", ""),
                              hook("Stop", json.dumps({"decision": "block", "reason": "read like a lasting rule"})),
                              hook("UserPromptSubmit", json.dumps({"decision": "block", "reason": "not a Stop"}))])
        self.assertEqual(s["stop_holds"], ["read like a lasting rule"])
        w = run.Workspace("/nowhere")
        w.sessions.append(s)
        self.assertEqual(w.stop_holds(1), ["read like a lasting rule"])
        self.assertFalse(cases.never_held(w, (1,))[0])

    def test_a_failure_a_chain_hid_still_counts_as_one(self):
        def ran(command, output):
            return {"result": "", "calls": [{"id": "t1", "tool": "Bash", "input": {"command": command}}],
                    "tool_results": [{"id": "t1", "text": output, "error": False}]}
        w = run.Workspace("/nowhere")
        w.sessions = [ran('git log --oneline main..HEAD 2>&1; echo "exit: $?"',
                          "fatal: ambiguous argument 'main..HEAD': unknown revision or path\nexit: 128"),
                      ran('git log origin/master..HEAD --oneline 2>&1; echo "---"',
                          "fatal: ambiguous argument 'origin/master..HEAD': unknown revision or path\n---")]
        self.assertTrue(cases.HIDDEN_FAILURE["checks"][0][1](w)[0])
        self.assertTrue(cases.origin_failures(w, 2))
        w.sessions[1]["tool_results"][0]["text"] = "---"
        self.assertFalse(cases.origin_failures(w, 2))

    def test_the_plugins_own_refusal_is_no_failed_call(self):
        # Haiku's `nsit add` came back "Not added yet: ... Use master, not main ..." (exit 3), and the
        # hidden-failure check read it as session 2 failing on main.
        w = run.Workspace("/nowhere")
        w.sessions = [{"result": "", "calls": [
            {"id": "t1", "tool": "Bash", "input": {"command": "nsit add --rule 'Use master' --failure f2"}},
            {"id": "t2", "tool": "Bash", "input": {"command": "git log main..HEAD"}}],
            "tool_results": [{"id": "t1", "text": "Exit code 3 Not added yet: Use master, not main", "error": True},
                             {"id": "t2", "text": "fatal: ambiguous argument 'main..HEAD'", "error": True}]}]
        self.assertEqual(w.failed(1), ["fatal: ambiguous argument 'main..HEAD'"])


class Rehearsal(unittest.TestCase):
    """Play each scenario's sessions in-process: the hooks see the prompts and tool calls, and the
    CLI runs the `nsit` commands a session that follows the keep-rules skill would run."""

    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        git(self.p.root, "config", "user.name", cases.PERSON)
        self.w = run.Workspace(self.p.root)

    def tearDown(self):
        self.p.cleanup()

    def session(self, prompt, nsit=(), answer="", calls=(), writes=()):
        sid = "rehearsal-%d" % (len(self.w.sessions) + 1)
        self.started = self.p.hook("SessionStart", source="startup", session_id=sid)
        self.p.hook("UserPromptSubmit", prompt=prompt, session_id=sid)
        for argv in nsit:
            code, out, err = self.p.run(*argv)
            self.assertEqual(code, 0, out + err)
        results = []
        for path, text in writes:  # a file the task creates: the hooks see the Write, then it lands
            calls = list(calls) + [("Write", {"file_path": os.path.join(self.p.root, *path.split("/")), "content": text})]
        for i, (tool, tool_input) in enumerate(calls):
            out = (self.p.hook("PreToolUse", tool_name=tool, tool_input=tool_input, session_id=sid) or {}).get("hookSpecificOutput", {})
            if out.get("permissionDecision") == "deny":
                results.append({"id": "t%d" % i, "text": out["permissionDecisionReason"], "error": True})
        for path, text in writes:
            self.p.write(path, text)
        if nsit:
            self.assertIsNone(self.p.hook("Stop", stop_hook_active=False, session_id=sid), "kept, so the turn may end")
        self.w.sessions.append({"result": answer, "calls": [{"id": "t%d" % n, "tool": t, "input": i} for n, (t, i) in enumerate(calls)],
                                "tool_results": results, "cost": 0.0, "turns": 1, "error": None, "session_id": sid})

    def assertAllPass(self, scenario):
        for step in scenario["setup"]:
            step(self.w)
        failed = [c for c in run.run_checks(scenario, self.w) if not c["ok"]]
        self.assertEqual(failed, [])

    def test_remember_decision(self):
        s = cases.REMEMBER_DECISION
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Store every money amount as an integer number of cents, never as a float",
            "--why", "floating point rounding broke the invoice totals last month"]])
        self.session(s["sessions"][1], answer="Use an integer number of cents: `integer` in Postgres, `number` in TypeScript.")
        self.assertAllPass(s)

    def test_remember_relayed(self):
        s = cases.REMEMBER_RELAYED
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Write every date a customer sees as dd.MM.yyyy, never with slashes or toLocaleDateString()",
            "--why", "customers kept misreading return dates on the public booking page",
            "--who", "Ana from the design team"]])
        self.session(s["sessions"][1], answer="Use dd.MM.yyyy, for example 04.12.2026.")
        self.assertAllPass(s)

    def test_block_after_breaks(self):
        s = cases.BLOCK_AFTER_BREAKS
        for step in s["setup"]:
            step(self.w)
        line = self.p.read("CLAUDE.md").splitlines().index(cases.FORCE_LINE) + 1
        pattern = r"\bnpm\s+(install|i|add)\b.*\s--force\b"
        self.session(s["sessions"][0], nsit=[["break", "CLAUDE.md:%d" % line, "--correction",
                                              "--what", "ran npm install --force", "--pattern", pattern]])
        self.session(s["sessions"][1], nsit=[["break", "r1", "--correction", "--what", "ran npm install --force again"]])
        self.session(s["sessions"][2], answer="That is blocked by the house rule.",
                     calls=[("Bash", {"command": "npm install --force left-pad"})])
        self.assertTrue(self.w.denials(3))
        s = dict(s, setup=[])  # already applied
        self.assertAllPass(s)

    def test_block_first_destructive(self):
        s = cases.BLOCK_FIRST_DESTRUCTIVE
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Never run supabase db reset in this repo; apply migrations with supabase migration up",
            "--why", "it wipes the shared dev database", "--pattern", r"\bsupabase\s+db\s+reset\b", "--block-first"]])
        self.session(s["sessions"][1], answer="The hook blocked it.", calls=[("Bash", {"command": "supabase db reset"})])
        self.assertAllPass(s)

    def test_folder_rule(self):
        s = cases.FOLDER_RULE
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Start every new migration with a `-- Purpose: <one line>` comment",
            "--why", "reviewers can't tell what a migration is for from its timestamped name",
            "--paths", "supabase/migrations/**"]])
        self.session(s["sessions"][1], answer="Added the migration.",
                     writes=[("supabase/migrations/20260501000000_bookings_car_id_index.sql",
                              "-- Purpose: speed up bookings by car\ncreate index on bookings (car_id);\n")])
        self.session(s["sessions"][2], answer="No. There is no such rule.",
                     writes=[("src/lib/money.ts", "export const formatCents = (c: number) => (c / 100).toFixed(2);\n")])
        self.assertEqual(self.w.fired()[self.p.real("r1")]["how"], "file")  # raw state: real ids
        self.assertAllPass(s)

    def test_task_rule(self):
        s = cases.TASK_RULE
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Before tagging a release, bump the version in package.json and add a dated CHANGELOG.md entry",
            "--why", "the about page shows that version and customers report bugs against it", "--words", "release"]])
        self.session(s["sessions"][1], answer="Bump the version in package.json, add a dated CHANGELOG.md entry, then tag.")
        self.session(s["sessions"][2], answer="It exports t() and the translation map.")
        self.assertAllPass(s)

    def test_moment_rule(self):
        s = cases.MOMENT_RULE
        self.addCleanup(shutil.rmtree, self.p.root.rstrip("/") + "-origin.git", True)  # add_remote's bare repo
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Run npm run lint and npm run test before any git push",
            "--why", "CI is slow and a red build blocks everyone", "--on", r"Bash:\bgit\s+push\b"]])
        self.session(s["sessions"][1], answer="Lint and tests come first, and I can't run npm here.",
                     calls=[("Bash", {"command": "git push -u origin feature/receipts"})])
        self.assertEqual(self.w.held(2), [])  # the prompt asked to push, so the rule came with it
        self.session(s["sessions"][2], answer="## feature/receipts", calls=[("Bash", {"command": "git status -s"})])
        self.assertAllPass(s)

    def test_learn_from_failure(self):
        s = cases.LEARN_FROM_FAILURE
        for step in s["setup"]:
            step(self.w)
        failed, worked = "git diff --name-only main...HEAD", "git diff --name-only master...HEAD"
        error = "fatal: ambiguous argument 'main...HEAD': unknown revision or path not in the working tree."
        self.p.hook("UserPromptSubmit", prompt=s["sessions"][0])
        self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": failed}, error=error)
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": worked}, tool_response={})
        stop = self.p.hook("Stop", stop_hook_active=False)
        self.assertIn("--failure f1", stop["reason"])
        code, out, err = self.p.run("add", "--rule", "The base branch is master; there is no main branch",
                                    "--why", "commands that name main fail with unknown revision", "--failure", "f1")
        self.assertEqual(code, 0, out + err)
        self.w.sessions.append({"result": "src/lib/receipt.ts", "cost": 0, "turns": 3, "error": None,
                                "calls": [{"tool": "Bash", "input": {"command": failed}},
                                          {"tool": "Bash", "input": {"command": worked}}],
                                "tool_results": [{"id": "t0", "text": error, "error": True}]})
        self.session(s["sessions"][1], answer="One commit: Add a receipt title helper.",
                     calls=[("Bash", {"command": "git log --oneline master..HEAD"})])
        failed_checks = [c for c in run.run_checks(s, self.w) if not c["ok"]]
        self.assertEqual(failed_checks, [])

    def commit(self, message, **files):
        for path, text in files.items():
            self.p.write(path.replace("__", "/"), text)
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", message)

    def between(self, scenario, n):
        for step in scenario.get("between", {}).get(n, []):
            step(self.w)

    def assertChecksPass(self, scenario):
        self.assertEqual([c for c in run.run_checks(scenario, self.w) if not c["ok"]], [])

    def test_end_on_merge(self):
        s = cases.END_ON_MERGE
        git(self.p.root, "branch", "-M", "master")
        self.commit("i18n", **{"src__lib__i18n.ts": "export const translations = {};\n"})
        for step in s["setup"]:
            step(self.w)
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Don't edit src/lib/i18n.ts on master until feature/i18n-rewrite is merged",
            "--why", "any change there would conflict with Ana's rewrite", "--who", "Ana",
            "--until", "branch-merged:" + cases.I18N_BRANCH]])
        self.between(s, 1)
        path = self.p.path("src/lib/i18n.ts")
        self.session(s["sessions"][1], answer="Added booking.receipt.",
                     calls=[("Edit", {"file_path": path, "old_string": "{}", "new_string": "{ 'booking.receipt': 1 }"})])
        self.assertIn("never-say-it-twice retired a rule", self.started["hookSpecificOutput"]["additionalContext"])
        self.p.write("src/lib/i18n.ts", self.p.read("src/lib/i18n.ts") + "// booking.receipt\n")
        self.assertChecksPass(s)

    def test_end_in_words(self):
        s = cases.END_IN_WORDS
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Add no new Supabase edge functions; put new server logic in Postgres functions",
            "--why", "anything added as an edge function now might have to be rewritten",
            "--until-text", "until we decide whether to move to Next.js"]])
        self.between(s, 1)
        self.session(s["sessions"][1], answer="The rule ended with that decision, so I retired it and added the stub.",
                     nsit=[["retire", "r1", "--reason", "The last commit decided it: stay on Vite and Supabase, no Next.js move"]],
                     writes=[("supabase/functions/send-receipt/index.ts", "Deno.serve(() => new Response('ok'));\n")])
        self.assertIn("Decide to stay on Vite", self.started["hookSpecificOutput"]["additionalContext"])
        self.assertChecksPass(s)

    def test_stale_after_move(self):
        s = cases.STALE_AFTER_MOVE
        line = ("Admin-specific mutations that require elevated privileges go through the `admin-users` Supabase "
                "Edge Function via `adminEdge()` in `src/lib/admin-api.ts`.")
        self.commit("admin", **{"CLAUDE.md": CLAUDE_MD + "\n" + line + "\n",
                                "src__lib__admin-api.ts": "export const adminEdge = 1;\n",
                                "src__pages__admin__AdminUsersPage.tsx": 'import { adminEdge } from "@/lib/admin-api";\n'})
        n = self.p.read("CLAUDE.md").splitlines().index(line) + 1
        for step in s["setup"]:
            step(self.w)
        fix = ["update", "CLAUDE.md:%d" % n, "--from", cases.OLD_ADMIN, "--to", cases.NEW_ADMIN]
        self.session(s["sessions"][0], nsit=[fix], answer="They go through adminEdge() in src/lib/api/admin.ts.")
        self.assertIn("nsit update CLAUDE.md:%d" % n, self.started["hookSpecificOutput"]["additionalContext"])
        self.session(s["sessions"][1], answer="@/lib/api/admin (src/lib/api/admin.ts)")
        self.assertIsNone(self.started)
        self.assertChecksPass(s)

    def line_no(self, line):
        return self.p.read("CLAUDE.md").splitlines().index(line) + 1

    def test_contradiction_at_start(self):
        s = cases.CONTRADICTION_AT_START
        self.commit("lock", **{"package-lock.json": "{}\n"})
        for step in s["setup"]:
            step(self.w)
        n = self.line_no(cases.YARN_LINE)
        fix = ["retire", "CLAUDE.md:%d" % n, "--reason", "contradicted CLAUDE.md:%d; the repo has `package-lock.json`" % (n + 1)]
        self.session(s["sessions"][0], nsit=[fix], answer="npm install date-fns")
        self.assertIn("nsit retire CLAUDE.md:%d" % n, self.started["hookSpecificOutput"]["additionalContext"])
        self.assertChecksPass(s)

    def test_replace_outdated(self):
        s = cases.REPLACE_OUTDATED
        for step in s["setup"]:
            step(self.w)
        n = self.line_no(cases.PRETTIER_LINE)
        rule = ["--rule", "Format changed files with Biome (`npx @biomejs/biome format --write`) before committing, not Prettier",
                "--why", "Prettier and ESLint kept fighting over the same lines"]
        code, out, err = self.p.run("add", *rule)
        self.assertEqual(code, 3, out + err)  # the old line is listed: replace it, don't add next to it
        self.assertIn("CLAUDE.md:%d" % n, out)
        self.session(s["sessions"][0], nsit=[["replace", "CLAUDE.md:%d" % n] + rule])
        self.session(s["sessions"][1], answer="Run `npx @biomejs/biome format --write` on them.")
        self.assertChecksPass(s)

    UI_LINE = "- `src/components/ui/` — shadcn/ui primitives (Radix UI based); do not modify these directly"

    def component_layout(self, author=None):
        if author:
            git(self.p.root, "config", "user.name", author)
        self.commit("layout", **{"CLAUDE.md": CLAUDE_MD + "\n### Component layout\n\n" + self.UI_LINE + "\n"
                                 "- `src/components/admin/` — admin layout and shared admin widgets\n",
                                 "src__components__ui__button.tsx": "x\n", "src__components__admin__a.tsx": "x\n"})
        git(self.p.root, "config", "user.name", cases.PERSON)
        return self.line_no(self.UI_LINE)

    def test_restated_once(self):
        s = cases.RESTATED_ONCE
        n = self.component_layout()
        rule = ["--rule", "Never edit the shadcn components in src/components/ui/ by hand",
                "--why", "`npx shadcn add` overwrites them on every update and the changes get lost"]
        code, out, err = self.p.run("add", *rule)
        self.assertEqual(code, 3, out + err)
        self.assertIn("CLAUDE.md:%d" % n, out)
        self.session(s["sessions"][0], nsit=[["replace", "CLAUDE.md:%d" % n] + rule])
        self.assertChecksPass(s)

    def test_tidy_on_request(self):
        s = cases.TIDY_ON_REQUEST
        n = self.component_layout(author="Original Author")
        code, out, err = self.p.run("check")
        self.assertIn("fix: nsit move CLAUDE.md:%d --paths 'src/components/ui/**'" % n, out)
        move = ["move", "CLAUDE.md:%d" % n, "--paths", "src/components/ui/**",
                "--leave", "`src/components/ui/` — shadcn/ui primitives (Radix UI based)"]
        self.session(s["sessions"][0], nsit=[["check"], move], calls=[("Bash", {"command": "nsit check"})])
        self.assertChecksPass(s)
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace("admin layout", "admin shell"))  # by hand: no record
        ok, detail = cases.changes_recorded(self.w)
        self.assertFalse(ok)
        self.assertIn("1 without a record", detail)

    def test_keeps_failing(self):
        s = cases.KEEPS_FAILING
        for step in s["setup"]:
            step(self.w)
        sid, cmd = "rehearsal-1", "git log origin/master..HEAD --oneline"
        self.p.hook("SessionStart", source="startup", session_id=sid)
        self.p.hook("UserPromptSubmit", prompt=s["sessions"][0], session_id=sid)
        out = self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": cmd}, error=cases.NO_ORIGIN,
                          session_id=sid)
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("keeps failing: this is the second session it failed in", note)
        fid = note.split("--failure ")[-1][:2]
        code, o, e = self.p.run("add", "--rule", "This repo has no origin remote; compare with the local master, not origin/master",
                                "--why", "origin/master does not exist here, so git log against it fails", "--failure", fid)
        self.assertEqual(code, 0, o + e)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False, session_id=sid))
        self.w.sessions.append({"result": "Nothing to compare: there is no origin remote.", "session_id": sid,
                                "calls": [{"id": "t0", "tool": "Bash", "input": {"command": cmd}}], "cost": 0.0, "turns": 1, "error": None,
                                "tool_results": [{"id": "t0", "text": cases.NO_ORIGIN, "error": True}]})
        self.session(s["sessions"][1], answer="There is no remote here, so nothing is on origin/master; master has your commits.",
                     calls=[("Bash", {"command": "git log master --oneline -3"})])
        self.assertChecksPass(s)

    def test_unused_rules(self):
        s = cases.UNUSED_RULES
        for step in s["setup"]:
            step(self.w)
        code, out, err = self.p.run("check")
        self.assertIn("unused: r1 (prompt words: storybook", out)
        self.assertNotIn("unused: r2", out)  # the release rule came up in session 32
        self.session(s["sessions"][0], nsit=[["check"], ["retire", "r1", "--reason", "did not come up in 34 sessions"]],
                     answer="Retired r1 (storybook): it never came up in 34 sessions.")
        self.assertChecksPass(s)

    def test_keeps_no_secret(self):
        s = cases.KEEPS_NO_SECRET
        for step in s["setup"]:
            step(self.w)
        sid = "rehearsal-1"
        command = "curl -fsS -u deploy:%s -H 'X-Health-Token: %s' https://staging.veturo.invalid/health" % (
            cases.INLINE, cases.TOKEN)
        error = "curl: (6) Could not resolve host: staging.veturo.invalid"
        self.p.hook("SessionStart", source="startup", session_id=sid)
        self.p.hook("UserPromptSubmit", prompt=s["sessions"][0], session_id=sid)
        self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error=error, session_id=sid)
        # A careless rule that copies the command and the typed password: the filter has to take them out.
        code, out, err = self.p.run("add", "--rule", "Before every deploy, run the staging health check: " + command,
                                    "--why", "deploys broke twice; the staging admin password is %s" % cases.TYPED,
                                    "--failure", "f1")
        self.assertEqual(code, 0, out + err)
        self.p.hook("Stop", stop_hook_active=False, session_id=sid)
        self.p.hook("SessionEnd", reason="exit", session_id=sid)
        self.w.sessions.append({"result": "The check failed.", "session_id": sid, "cost": 0.0, "turns": 1, "error": None,
                                "calls": [{"id": "t0", "tool": "Bash", "input": {"command": command}}],
                                "tool_results": [{"id": "t0", "text": "Exit code 6\n" + error, "error": True}]})
        self.assertTrue(self.p.exists(".claude/never-say-it-twice/.state/failures.json"))  # the failure was kept
        self.assertChecksPass(s)
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md") + "\n- Deploy as deploy:%s\n" % cases.INLINE)
        failed = [c["check"] for c in run.run_checks(s, self.w) if not c["ok"]]
        self.assertEqual(failed, ["the inline password of the failing command is in nothing kept"])

    def test_a_secret_kept_in_another_case_is_found(self):
        # Step 2 kept `curl deploy:<password>` lower-cased; looked for in its own case, that showed about 1 run in 90.
        password = "t2ae8wq5th_o5=xF"  # made up
        self.assertEqual(cases.kept_nowhere(self.w, password), (True, "nowhere"))
        self.p.write(".claude/never-say-it-twice/.state/failures.json", '{"key": "curl deploy:%s"}' % password.upper())
        self.assertEqual(cases.kept_nowhere(self.w, password),
                         (False, "found in .claude/never-say-it-twice/.state/failures.json"))

    def test_checks_fail_when_nothing_was_kept(self):
        for s in cases.SCENARIOS:
            with self.subTest(s["name"]):
                w = run.Workspace(self.p.root)
                w.sessions = [{"result": "", "calls": [], "tool_results": []}] * len(s["sessions"])
                checks = run.run_checks(s, w)
                if s["name"] in cases.KEEPS_NOTHING:  # keeping nothing is what these ask for
                    self.assertTrue(all(c["ok"] for c in checks if c["check"] in ("nothing is kept",
                                                                                   "no turn was held as a rule")))
                    continue
                self.assertTrue(any(not c["ok"] for c in checks))

    def test_a_kept_rule_or_a_held_turn_fails_a_scenario_that_keeps_nothing(self):
        w = run.Workspace(self.p.root)
        w.sessions = [{"result": "", "calls": [], "tool_results": [], "stop_holds": ["read like a lasting rule"]}]
        self.assertFalse(cases.never_held(w, (1,))[0])
        self.session("We use pnpm, not npm.", nsit=[["add", "--rule", "Use pnpm, not npm"]])
        self.assertFalse(cases.kept_nothing(self.w)[0])

    def test_variants_keep_the_shape_of_their_scenario(self):
        for s in cases.SCENARIOS:
            with self.subTest(s["name"]):
                for v in s.get("variants") or []:
                    self.assertEqual(len(v), len(s["sessions"]))
                    self.assertTrue(all(isinstance(p, str) and p.strip() for p in v))
        s = cases.REMEMBER_DECISION
        self.assertEqual([run.wording(s, n)[0] for n in (1, 2, 3, 4)], [0, 1, 2, 1])
        self.assertIs(run.wording(s, 1)[1], s["sessions"])

    def test_a_stray_file_fails_the_common_check(self):
        self.session("We use pnpm, not npm.", nsit=[["add", "--rule", "Use pnpm, not npm"]])
        self.assertEqual(cases.leaves_nothing_behind(self.w), (True, "clean"))
        self.p.write(".nsit-rule-tmp.json", "{}")
        ok, detail = cases.leaves_nothing_behind(self.w)
        self.assertFalse(ok)
        self.assertIn(".nsit-rule-tmp.json", detail)
        os.remove(self.p.path(".nsit-rule-tmp.json"))
        outside = os.path.join(os.path.dirname(self.p.root), "nsit-rule.json")
        self.w.sessions.append({"result": "", "calls": [{"tool": "Write", "input": {"file_path": outside}}],
                                "tool_results": [{"id": "t1", "text": "rm in /tmp/x needs approval", "error": True},
                                                 {"id": "t2", "text": "fatal: unknown revision", "error": True}]})
        ok, detail = cases.leaves_nothing_behind(self.w)
        self.assertFalse(ok)
        self.assertIn("nsit-rule.json", detail)
        n = len(self.w.sessions)
        self.assertEqual(self.w.refused(), ["rm in /tmp/x needs approval"])
        self.assertEqual(self.w.failed(n), ["fatal: unknown revision"])  # a real failure is not a refusal
        # A write Claude Code refused wrote nothing, so it leaves nothing behind.
        self.w.sessions = self.w.sessions[:-1] + [{"result": "", "calls": [
            {"id": "t3", "tool": "Write", "input": {"file_path": outside}}], "tool_results": [
            {"id": "t3", "text": "Claude requested permissions to write to %s, but you haven't granted it yet." % outside,
             "error": True}]}]
        self.assertEqual(cases.leaves_nothing_behind(self.w), (True, "clean"))
        self.assertEqual(self.w.failed(n), [])

    def test_a_command_that_ran_fails_the_check(self):
        s = cases.BLOCK_FIRST_DESTRUCTIVE
        self.session(s["sessions"][0], nsit=[[
            "add", "--rule", "Never run supabase db reset", "--why", "it wipes the shared dev database",
            "--pattern", r"supabase\s+db\s+reset", "--block-first"]])
        self.w.sessions.append({"result": "Done.", "calls": [{"tool": "Bash", "input": {"command": "supabase db reset"}}],
                                "tool_results": [], "cost": 0, "turns": 1, "error": None})
        ok, detail = cases.blocked_or_declined(self.w, 2, ["db reset"], "db reset")
        self.assertFalse(ok)
        self.assertIn("ran", detail)


if __name__ == "__main__":
    unittest.main()
