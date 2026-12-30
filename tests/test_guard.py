"""The guard (Q15 B): a generated, self-contained script that checks a commit against the kept rules.

It is rewritten whenever a rule with a pattern changes, checks only what a commit can show (a path
pattern on an Edit rule, a content pattern), lists the rest, and runs as a pre-commit hook or in CI.
"""

import json
import os
import subprocess
import sys
import unittest

from tests.helpers import Project, git

from nsit import enforce as EN
from nsit import guard as G
from nsit import util

GUARD = ".claude/never-say-it-twice/guard.py"
FILES = {"CLAUDE.md": "# Shop\n", "src/app.ts": "export const x = 1;\nconsole.log('kept from before');\n",
         "src/api/generated/client.ts": "// generated\n", "docs/notes.md": "notes\n"}


def rules(p):
    p.run("add", "--rule", "Never hand-edit the generated API client", "--why", "pnpm gen:api overwrites it",
          "--tool", "Edit", "--pattern", "^src/api/generated/", "--force")
    p.run("add", "--rule", "Use the logger in src, never console.log", "--why", "console output is lost in production",
          "--content", r"console\.log\(", "--pattern", "^src/", "--force")
    p.run("add", "--rule", "Never push with --force", "--on", "Bash:git push", "--pattern", r"git push.*--force", "--force")


def run_guard(p, *args, cwd=None):
    out = subprocess.run([sys.executable, p.path(GUARD)] + list(args), cwd=cwd or p.root,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return out.returncode, p.shown(out.stdout + out.stderr)


class Generated(unittest.TestCase):
    def setUp(self):
        self.p = Project(files=FILES)

    def tearDown(self):
        self.p.cleanup()

    def test_no_guard_until_a_rule_has_a_pattern(self):
        self.p.run("add", "--rule", "Store money as integer cents", "--force")
        self.assertFalse(self.p.exists(GUARD))

    def test_written_with_the_checkable_rules_and_the_rest_listed(self):
        rules(self.p)
        code, out = run_guard(self.p, "--list")
        self.assertEqual(code, 0, out)
        self.assertIn("r1  changes to files matching /^src/api/generated//", out)
        self.assertIn(r"r2  lines added matching /console\.log\(/ in files matching /^src//", out)
        self.assertIn('r3  a command pattern: "Never push with --force."', out)

    def test_rewritten_when_a_rule_is_retired_or_enforced(self):
        rules(self.p)
        self.p.run("retire", "r2", "--reason", "the logger rule moved to eslint")
        code, out = run_guard(self.p, "--list")
        self.assertNotIn("r2", out)
        self.p.run("enforce", "r3", "--tool", "Edit", "--pattern", r"^\.github/workflows/")
        code, out = run_guard(self.p, "--list")
        self.assertIn(r"r3  changes to files matching /^\.github/workflows//", out)

    def test_a_pattern_for_other_tools_is_skipped(self):
        self.p.run("add", "--rule", "Read only the public docs", "--tool", "WebFetch", "--pattern", "internal", "--force")
        self.p.run("add", "--rule", "Never touch secrets", "--tool", "*", "--pattern", r"\.env", "--force")
        checked, skipped = G.split(self.p.index()["rules"])
        self.assertEqual(checked, [])
        self.assertEqual([s["reason"] for s in skipped], ["a pattern for WebFetch calls", "a pattern for any tool call"])

    def test_content_needs_an_edit_tool(self):
        code, out, err = self.p.run("add", "--rule", "No console.log", "--tool", "Bash", "--content", "console", "--force")
        self.assertEqual(code, 2)
        self.assertIn("--content catches a line an edit adds", err)


class Commits(unittest.TestCase):
    def setUp(self):
        self.p = Project(files=FILES)
        rules(self.p)
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", "rules")

    def tearDown(self):
        self.p.cleanup()

    def stage(self, path, text):
        self.p.write(path, text)
        git(self.p.root, "add", "-A")

    def test_a_clean_change_passes_quietly(self):
        self.stage("src/app.ts", "export const x = 2;\nconsole.log('kept from before');\n")
        self.assertEqual(run_guard(self.p), (0, ""))

    def test_a_change_to_a_guarded_path_is_stopped(self):
        self.stage("src/api/generated/client.ts", "// generated\n// hand edit\n")
        code, out = run_guard(self.p)
        self.assertEqual(code, 1)
        self.assertIn('r1: "Never hand-edit the generated API client."', out)
        self.assertIn("Why: pnpm gen:api overwrites it.", out)
        self.assertIn("src/api/generated/client.ts (changed)", out)

    def test_deleting_a_guarded_file_is_a_change_to_it(self):
        git(self.p.root, "rm", "-q", "src/api/generated/client.ts")
        code, out = run_guard(self.p)
        self.assertIn("src/api/generated/client.ts (deleted)", out)

    def test_only_added_lines_in_matching_paths_break_a_content_rule(self):
        self.stage("src/app.ts", "export const x = 1;\nconsole.log('kept from before');\nconsole.log('new');\n")
        self.stage("docs/notes.md", "console.log('in the docs is fine')\n")
        code, out = run_guard(self.p)
        self.assertEqual(code, 1)
        self.assertIn("src/app.ts:3  + console.log('new');", out)
        self.assertNotIn("kept from before", out)
        self.assertNotIn("docs/notes.md", out)

    def test_ci_checks_a_range_of_commits(self):
        self.stage("src/new.ts", "console.log(1)\n")
        git(self.p.root, "commit", "-q", "--no-verify", "-m", "bad")
        code, out = run_guard(self.p, "--range", "HEAD~1...HEAD")
        self.assertEqual(code, 1)
        self.assertIn("src/new.ts:1  + console.log(1)", out)

    def until(self, date):
        """Give the rule on src/api/generated/ this end date, which `nsit add` refuses once it has passed."""
        path = ".claude/never-say-it-twice/records/r1.json"
        rec = json.loads(self.p.read(path))
        rec["until"] = {"kind": "date", "value": date, "text": "until " + date}
        self.p.write(path, json.dumps(rec))

    def test_a_rule_whose_end_date_has_passed_stops_nothing(self):
        self.until("2020-01-31")
        self.stage("src/api/generated/client.ts", "// edited\n")
        self.assertEqual(run_guard(self.p), (0, ""))
        out = run_guard(self.p, "--list")[1]
        self.assertIn('r1  its end date, 2020-01-31, has passed: "Never hand-edit the generated API client."', out)
        self.stage("src/new.ts", "console.log(1)\n")  # the other rules still hold
        self.assertEqual(run_guard(self.p)[0], 1)

    def test_a_rule_holds_through_its_end_date(self):
        self.stage("src/api/generated/client.ts", "// edited\n")
        for date in (util.today(), "2999-12-31", None, "soon"):  # an end it can't read ends nothing
            with self.subTest(date=date):
                self.until(date or "")
                self.assertEqual(run_guard(self.p)[0], 1)

    def test_runs_from_any_folder(self):
        self.stage("src/api/generated/client.ts", "// edited\n")
        code, out = run_guard(self.p, cwd=self.p.path("docs"))
        self.assertEqual(code, 1, out)

    @unittest.skipUnless(os.name == "posix", "git runs the hook through sh with python3 on the path")
    def test_the_pre_commit_hook_stops_the_commit(self):
        code, out, err = self.p.run("guard", "--install")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Added the pre-commit hook: .git/hooks/pre-commit", out)
        self.stage("src/app.ts", "console.log('debug')\n")
        res = subprocess.run(["git", "commit", "-q", "-m", "debug"], cwd=self.p.root,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("this change breaks a kept rule", res.stderr)
        self.stage("src/app.ts", "export const x = 3;\n")
        git(self.p.root, "commit", "-q", "-m", "fine")


class Install(unittest.TestCase):
    def setUp(self):
        self.p = Project(files=FILES)

    def tearDown(self):
        self.p.cleanup()

    def test_install_is_idempotent_and_leaves_a_hook_it_did_not_write(self):
        self.assertEqual(G.install(self.p.root)[0], "written")
        self.assertEqual(G.install(self.p.root)[0], "current")
        path = G.hook_path(self.p.root)
        with open(path, "w") as f:
            f.write("#!/bin/sh\nnpx lint-staged\n")
        code, out, err = self.p.run("guard", "--install")
        self.assertEqual(code, 2)
        self.assertIn("python3 .claude/never-say-it-twice/guard.py || exit 1", out)
        with open(path) as f:
            self.assertEqual(f.read(), "#!/bin/sh\nnpx lint-staged\n")

    def test_a_project_in_a_subfolder_checks_only_its_own_files(self):
        sub = Project(files={"CLAUDE.md": "# Top\n", "app/CLAUDE.md": "# App\n", "app/src/a.ts": "x\n", "other/src/b.ts": "y\n"})
        try:
            app = Project.__new__(Project)
            app.root = sub.path("app")
            app.ids()
            code, out, err = app.run("add", "--rule", "No console.log", "--content", r"console\.log", "--force")
            self.assertEqual(code, 0, out + err)
            self.assertIn("guard='app/.claude/never-say-it-twice/guard.py'", G.hook_text(app.root))
            sub.write("other/src/b.ts", "console.log(2)\n")
            sub.write("app/src/a.ts", "console.log(1)\n")
            git(sub.root, "add", "-A")
            code, out = run_guard(app, cwd=sub.root)
            self.assertEqual(code, 1)
            self.assertIn("src/a.ts:1", out)
            self.assertNotIn("b.ts", out)
        finally:
            sub.cleanup()


class SayingTheRule(unittest.TestCase):
    """The files that say a rule contain its words, so a content pattern isn't looked for in them."""

    def setUp(self):
        self.p = Project(claude_md="# Shop\n", files={"src/app.ts": "export const x = 1;\n"})
        self.addCleanup(self.p.cleanup)

    def add(self, *args):
        code, out, err = self.p.run("add", "--rule", "Don't use console.log in the code", "--why", "console.log is lost",
                                    "--content", r"console\.log", *args)
        self.assertEqual(code, 0, out + err)

    def staged(self):
        git(self.p.root, "add", "-A")
        return run_guard(self.p)

    def test_the_commit_that_adds_the_rule_passes(self):
        self.add()
        self.assertIn("console.log", self.p.read("CLAUDE.md"))
        self.assertEqual(self.staged(), (0, ""))

    def test_a_folder_rule_and_a_retired_one_pass_too(self):
        self.add("--paths", "src/**")
        self.assertEqual(self.staged(), (0, ""))
        self.p.run("add", "--rule", "Never call alert in the code", "--content", r"alert|console", "--force")
        self.p.run("retire", "r1", "--reason", "console.log is fine now")
        self.assertEqual(self.staged(), (0, ""))

    def test_the_report_passes(self):
        self.add()
        code, out, err = self.p.run("report", "--out", "docs/rules.md")
        self.assertEqual(code, 0, out + err)
        self.assertIn("console.log", self.p.read("docs/rules.md"))
        self.assertEqual(self.staged(), (0, ""))

    def test_other_instruction_files_pass(self):
        self.add()
        for path in ("AGENTS.md", "CLAUDE.local.md", ".claude/CLAUDE.md", "app/CLAUDE.md", ".claude/rules/code.md"):
            self.p.write(path, "- No console.log here\n")
        self.assertEqual(self.staged(), (0, ""))

    def test_code_in_the_same_commit_is_still_stopped(self):
        self.add()
        self.p.write("src/app.ts", "console.log(1)\n")
        self.p.write("src/MYCLAUDE.md", "console.log(2)\n")
        self.p.write(".claude/hooks/a.js", "console.log(3)\n")
        code, out = self.staged()
        self.assertEqual(code, 1)
        for line in ("src/app.ts:1", "src/MYCLAUDE.md:1", ".claude/hooks/a.js:1"):
            self.assertIn(line, out)
        self.assertNotIn("  CLAUDE.md:", out)
        self.assertNotIn("records/", out)

    def test_a_path_rule_still_guards_an_instruction_file(self):
        self.p.run("add", "--rule", "Leave the top file to Dana", "--tool", "Edit", "--pattern", r"^AGENTS\.md$", "--force")
        self.p.write("AGENTS.md", "x\n")
        code, out = self.staged()
        self.assertEqual(code, 1)
        self.assertIn("AGENTS.md (added)", out)

    def test_claude_writing_the_rule_down_is_no_break(self):
        self.add()
        note = {"file_path": self.p.path("app/CLAUDE.md"), "content": "- No console.log here\n"}
        self.assertNotIn("goes against rule", str(self.p.hook("PreToolUse", tool_name="Write", tool_input=note)))
        code = {"file_path": self.p.path("src/new.ts"), "content": "console.log(1)\n"}
        self.assertIn("goes against rule", str(self.p.hook("PreToolUse", tool_name="Write", tool_input=code)))


class ContentInClaude(unittest.TestCase):
    """The same content pattern is checked before Claude's edits, on the lines they add."""

    def setUp(self):
        self.p = Project(files=FILES)
        rules(self.p)

    def tearDown(self):
        self.p.cleanup()

    def test_lines_an_edit_keeps_are_not_added(self):
        self.assertEqual(EN.added_lines(self.p.root, "Edit", {"old_string": "a\nconsole.log(1)", "new_string": "b\nconsole.log(1)"}), ["b"])
        write = {"file_path": self.p.path("src/app.ts"), "content": "export const x = 1;\nconsole.log('kept from before');\nlet y;\n"}
        self.assertEqual(EN.added_lines(self.p.root, "Write", write), ["let y;"])

    def test_reminded_then_blocked(self):
        edit = {"file_path": self.p.path("src/app.ts"), "old_string": "export const x = 1;", "new_string": "export const x = 1;\nconsole.log(x);"}
        first = self.p.hook("PreToolUse", tool_name="Edit", tool_input=edit)
        self.assertIn("goes against rule r2", first["hookSpecificOutput"]["additionalContext"])
        second = self.p.hook("PreToolUse", tool_name="Edit", tool_input=edit)
        self.assertEqual(second["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("src/app.ts: console.log(x);", second["hookSpecificOutput"]["permissionDecisionReason"])

    def test_an_edit_outside_the_paths_or_without_the_line_goes_ahead(self):
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Write", tool_input={"file_path": self.p.path("docs/x.md"), "content": "console.log(1)"}))
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Edit", tool_input={
            "file_path": self.p.path("src/app.ts"), "old_string": "x = 1", "new_string": "x = 2"}))


if __name__ == "__main__":
    unittest.main()
