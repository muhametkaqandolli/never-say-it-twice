"""The fourth extension: `nsit report`, the rules as one markdown page for a pull request or the team."""

import os
import unittest

from tests.helpers import Project, fake

from nsit import own
from nsit.cli import REPORT_MARK

CLAUDE_MD = "# Demo\n\n## Commands\n\n- `npm run dev` starts the app.\n"


class Report(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def ok(self, *argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def keep(self):
        self.ok("add", "--force", "--rule", "Use pnpm, never npm", "--why", "the lockfile is pnpm-lock.yaml",
                "--correction", "--source", "no, use pnpm")
        self.ok("add", "--force", "--rule", "Never run supabase db reset", "--why", "it wipes the shared dev database",
                "--pattern", "supabase db reset", "--block-first")
        self.ok("add", "--force", "--rule", "Bump the version before a release", "--why", "the changelog reads it",
                "--words", "release")
        self.ok("add", "--force", "--rule", "Run the migrations before the e2e tests", "--why", "the schema drifts",
                "--words", "e2e")
        self.ok("retire", "r4", "--reason", "the e2e suite was dropped")

    def test_each_rule_shows_why_who_when_source_and_where(self):
        self.keep()
        page = self.ok("report")
        self.assertTrue(page.startswith(REPORT_MARK))
        self.assertIn("3 active rules on ", page)
        self.assertIn("and 1 ended rule (`nsit report --all` shows them)", page)
        for said in ("> Use pnpm, never npm.", "- **Why:** the lockfile is pnpm-lock.yaml.",
                     "- **Kept by:** Test Person on ", '- **Source:** correction "no, use pnpm"',
                     "- **Where:** the whole project, in every session; written in `CLAUDE.md`",
                     "- **Where:** prompt words: release; written in `.claude/never-say-it-twice/store/",
                     "- **Came up:** always loaded with CLAUDE.md",
                     "- **Enforced:** Bash matching /supabase db reset/: blocked since "):
            self.assertIn(said, page)
        self.assertNotIn("Run the migrations", page)  # ended: only with --all

    def test_all_adds_the_ended_rules_with_their_reason(self):
        self.keep()
        page = self.ok("report", "--all")
        self.assertIn("### r4 (retired)", page)
        self.assertIn(": the e2e suite was dropped", page)
        self.assertIn("| r4 (retired) |", page)

    def test_the_table_gives_the_overview(self):
        self.keep()
        page = self.ok("report")
        self.assertIn("| Rule | Says | Where | Came up | Breaks | Hooks |", page)
        self.assertIn("| r2 | Never run supabase db reset. | the whole project | always loaded |  | blocks |", page)
        self.assertIn("| r3 | Bump the version before a release. | prompt words: release | not yet |  |  |", page)
        self.assertIn("1 of them have a pattern the hooks check, 1 blocks; 0 breaks counted so far.", page)

    def test_a_rule_that_came_up_shows_how_often_and_when(self):
        self.keep()
        self.p.hook("UserPromptSubmit", prompt="Plan the release", session_id="s1")
        self.p.hook("UserPromptSubmit", prompt="Ship the release now", session_id="s2")
        page = self.ok("report")
        self.assertIn("| r3 | Bump the version before a release. | prompt words: release | 2 times |", page)
        self.assertIn("- **Came up:** 2 times in 2 sessions, the last on ", page)

    def test_breaks_and_a_reminding_pattern_show(self):
        self.keep()
        self.ok("break", "r1", "--what", "ran npm install", "--correction", "--pattern", "^npm install")
        page = self.ok("report")
        self.assertIn("- **Breaks:** 1, the last on ", page)
        self.assertIn(": ran npm install (the person corrected Claude)", page)
        self.assertIn("| 1 | reminds |", page)
        self.assertIn("1 break counted so far", page)

    def test_a_bar_in_a_rule_does_not_break_the_table(self):
        self.ok("add", "--force", "--rule", "Pipe logs through `jq | less`, never `cat`", "--why", "they are JSON")
        page = self.ok("report")
        self.assertIn("| r1 | Pipe logs through `jq \\| less`, never `cat`. |", page)

    def test_no_rules_yet(self):
        page = self.ok("report")
        self.assertIn("0 active rules", page)
        self.assertIn("No rules kept yet.", page)
        self.assertNotIn("| Rule |", page)

    def test_a_value_that_became_secret_later_is_filtered_out_of_the_page(self):
        value = fake("stg", 17, seed=7)
        self.ok("add", "--force", "--rule", "Deploy with the %s account" % value, "--why", "prod is locked")
        self.assertIn(value, self.ok("report"))
        self.p.write(".env", "STAGING_ACCOUNT=%s\n" % value)  # the page passes the filter again each time
        page = self.ok("report")
        self.assertNotIn(value, page)
        self.assertIn("> Deploy with the ", page)

    def test_a_report_is_not_announced_as_a_change(self):
        self.keep()
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "nsit list"})  # takes the adds' notes
        self.ok("report", "--out", "docs/rules.md")
        self.assertIsNone(self.p.hook("PostToolUse", tool_name="Bash",
                                      tool_input={"command": "nsit report --out docs/rules.md"}))


class ReportOut(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD, files={"AGENTS.md": "# Agents\n", "docs/notes.md": "# My notes\n"})
        self.p.run("add", "--force", "--rule", "Use pnpm, never npm", "--why", "the lockfile is pnpm-lock.yaml")

    def tearDown(self):
        self.p.cleanup()

    def test_out_writes_the_page_and_rewrites_its_own_file(self):
        code, out, err = self.p.run("report", "--out", "docs/rules.md")
        self.assertEqual((code, out), (0, "Wrote the report of 1 rule to docs/rules.md\n"), err)
        self.assertIn("> Use pnpm, never npm.", self.p.read("docs/rules.md"))
        self.p.run("add", "--force", "--rule", "Never commit .env files", "--why", "they hold keys")
        code, out, err = self.p.run("report", "--out", "docs/rules.md")
        self.assertEqual(code, 0, out + err)
        self.assertIn("> Never commit .env files.", self.p.read("docs/rules.md"))

    def test_out_never_overwrites_a_file_it_did_not_write(self):
        code, out, err = self.p.run("report", "--out", "docs/notes.md")
        self.assertEqual(code, 2)
        self.assertIn("was not written by `nsit report`", err)
        self.assertEqual(self.p.read("docs/notes.md"), "# My notes\n")

    def test_out_stays_in_the_project_and_off_instruction_files(self):
        outside = os.path.join(os.path.dirname(self.p.root), "nsit-report-outside.md")
        for bad in ("CLAUDE.md", "claude.local.md", "AGENTS.md", "packages/web/CLAUDE.md", ".claude/rules/x.md",
                    ".claude/never-say-it-twice/report.md", ".git/x.md", "../x.md", outside, "rules.txt", "docs"):
            with self.subTest(out=bad):
                code, out, err = self.p.run("report", "--out", bad)
                self.assertEqual(code, 2, out + err)
        self.assertFalse(os.path.exists(outside))
        self.assertEqual(self.p.read("AGENTS.md"), "# Agents\n")

    def test_dry_run_writes_nothing(self):
        code, out, err = self.p.run("--dry-run", "report", "--out", "docs/rules.md")
        self.assertEqual(code, 0, out + err)
        self.assertIn("dry run: nothing written", out)
        self.assertFalse(self.p.exists("docs/rules.md"))

    def test_an_own_call_writes_only_a_markdown_file_in_the_project(self):
        for command in ("nsit report", "nsit report --all", "nsit report --out docs/rules.md", "nsit report --out=RULES.md"):
            with self.subTest(command=command):
                self.assertTrue(own.own_call(command))
        for command in ("nsit report --out ../rules.md", "nsit report --out /tmp/rules.md", "nsit report --out rules.txt",
                        "nsit report --out 'C:/rules.md'", "nsit report > rules.md", "nsit report | gh pr create -F -"):
            with self.subTest(command=command):
                self.assertFalse(own.own_call(command))


if __name__ == "__main__":
    unittest.main()
