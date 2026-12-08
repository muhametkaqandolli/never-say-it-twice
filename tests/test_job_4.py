"""Job 4 (learn from what went wrong): failures saved through the filter, paired with their fix, kept as rules."""

import json
import unittest

from tests.helpers import Project, planted

from nsit import failures as F

CLAUDE_MD = "# Demo\n\n## Commands\n\n- `npm run dev` starts the app.\n"
NO_MAIN = "Exit code 128\nfatal: ambiguous argument 'main...HEAD': unknown revision or path not in the working tree."


class Matching(unittest.TestCase):
    def test_a_different_similar_command_is_a_fix(self):
        for failed, worked, error in (
                ("git diff --name-only main...HEAD", "git diff --name-only master...HEAD", NO_MAIN),
                ("npm run test", "npx vitest run", "sh: 1: vitest: not found"),
                ("python manage.py test", "python3 manage.py test", "python: command not found"),
                ("pytest -q", "python -m pytest -q", "pytest: command not found")):
            with self.subTest(failed):
                self.assertGreaterEqual(F.alike(failed, worked, error), F.RELATED)

    def test_the_same_command_or_an_unrelated_one_is_not(self):
        failed = "git diff --name-only main...HEAD"
        self.assertEqual(F.alike(failed, failed, NO_MAIN), 0)  # the code was fixed, nothing learned
        for worked in ("ls src", "git branch", "git status -s", "cat package.json"):
            with self.subTest(worked):
                self.assertLess(F.alike(failed, worked, NO_MAIN), F.RELATED)

    def test_code_failures_are_told_apart(self):
        for error in ("Tests: 1 failed, 3 passed", " FAIL  src/lib/price.test.ts", "src/a.ts(3,1): error TS2322: x",
                      "AssertionError: expected 3 to equal 4", "✖ 4 problems (2 errors, 2 warnings)"):
            self.assertTrue(F.looks_like_code(error), error)
        for error in (NO_MAIN, "bash: pnpm: command not found", "npm ERR! Missing script: \"test\"",
                      "ModuleNotFoundError: No module named 'django'", "Error: connect ECONNREFUSED 127.0.0.1:54322"):
            self.assertFalse(F.looks_like_code(error), error)

    def test_key_and_error_text(self):
        self.assertEqual(F.key("cd web && FOO=1 npm run test -- --watch"), "npm run test")
        self.assertEqual(F.key("sudo /usr/bin/git push origin main"), "git push origin")
        self.assertEqual(F.error_text(NO_MAIN), "fatal: ambiguous argument 'main...HEAD': unknown revision or path not in the working tree.")


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def fail(self, command, error=NO_MAIN, **extra):
        return self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error=error, **extra)

    def ok(self, command):
        return self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_response={})

    def saved(self):
        if not self.p.exists(F.FAILURES):
            return []
        with open(self.p.path(F.FAILURES), encoding="utf-8") as f:
            return json.load(f)["items"]

    def test_failure_then_fix_holds_the_turn_once(self):
        out = self.fail("git diff --name-only main...HEAD")
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("f1", note)
        self.assertIn("--failure f1", note)
        self.assertEqual(self.saved()[0]["error"][:28], "fatal: ambiguous argument 'm")
        self.ok("git branch")
        self.ok("git diff --name-only master...HEAD")
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        reason = out["reason"]
        for part in ("git diff --name-only main...HEAD", "git diff --name-only master...HEAD", "unknown revision", "--failure f1"):
            self.assertIn(part, reason)
        self.assertNotIn("`git branch` worked", reason)
        # Haiku read "a one-off" as "this request won't come again" and kept nothing: the note says it doesn't matter.
        self.assertIn("Keep it whether or not this request comes again", reason)
        self.assertNotIn("one-off", reason)
        self.assertIn("Skip it only when the two commands did different things", reason)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=True))
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))  # asked once, never again

    def test_keeping_the_lesson_records_the_failure_as_source(self):
        self.fail("git diff --name-only main...HEAD")
        self.ok("git diff --name-only master...HEAD")
        code, out, err = self.p.run("add", "--rule", "The base branch is master; there is no main",
                                    "--why", "git commands that name main fail with unknown revision", "--failure", "f1")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))  # kept, so the turn may end
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["source"]["kind"], "failure")
        self.assertEqual(rec["source"]["failure"], "f1")
        self.assertIn("`git diff --name-only main...HEAD` failed: fatal: ambiguous argument", rec["source"]["text"])
        self.assertEqual(rec["who"], "learned from a failed command in Test Person's session")
        md = self.p.read("CLAUDE.md")
        self.assertIn("The base branch is master; there is no main", md)
        self.assertIn("learned from a failed command: `git diff --name-only main...HEAD` failed", md)

    def test_source_kind_failure_without_an_id_uses_the_latest(self):
        self.fail("pnpm install", "bash: pnpm: command not found")
        code, out, err = self.p.run("add", "--rule", "Use npm; pnpm is not installed here", "--source-kind", "failure", "--force")
        self.assertEqual(code, 0, out + err)
        self.assertIn("`pnpm install` failed: bash: pnpm: command not found", self.p.index()["rules"]["r1"]["source"]["text"])

    def test_unknown_failure_id(self):
        code, out, err = self.p.run("add", "--rule", "Use npm", "--failure", "f99")
        self.assertEqual(code, 4)
        self.assertIn("nsit failures", err)

    def test_the_same_command_working_later_is_not_a_lesson(self):
        self.fail("git diff --name-only main...HEAD")
        self.ok("git diff --name-only main...HEAD")
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))

    def test_failing_tests_are_saved_but_never_paired(self):
        out = self.fail("npm run test -- src/lib", "Tests: 1 failed, 12 passed")
        self.assertIsNone(out)
        self.assertTrue(self.saved()[0]["code"])
        self.ok("npm run test -- src/lib/price.test.ts")
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))
        code, out, _ = self.p.run("failures")
        self.assertIn("No failed commands saved.", out)
        code, out, _ = self.p.run("failures", "--all")
        self.assertIn("(code failure)", out)

    def test_a_look_that_named_a_missing_file_is_saved_but_never_paired(self):
        """Seen in the 17x3 run: a look around read a CHANGELOG.md the project doesn't have, the next look
        worked, and the Stop hold's "nothing to keep" became the session's last message instead of the answer."""
        look = "cat package.json; head -30 CHANGELOG.md; git tag --sort=-creatordate | head -5; ls .github/workflows 2>/dev/null"
        out = self.fail(look, 'Exit code 2\n{\n  "name": "app"\n}\nhead: cannot open \'CHANGELOG.md\' for reading: '
                              "No such file or directory\nv0.1.0")
        self.assertIsNone(out)
        self.assertTrue(self.saved()[0]["missing"])
        self.ok("git tag; git ls-files | grep -i changelog; ls supabase/migrations | tail -5")
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))
        code, out, _ = self.p.run("failures", "--all")
        self.assertIn("(a missing file)", out)

    def test_a_missing_file_beside_another_error_is_still_a_lesson(self):
        for error in ("python3: can't open file '/app/scripts/seed.py': [Errno 2] No such file or directory",
                      "cat: .nvmrc: No such file or directory\nfatal: ambiguous argument 'main': unknown revision",
                      "ls: cannot access 'dist': No such file or directory\nbash: pnpm: command not found"):
            with self.subTest(error):
                self.assertFalse(F.looks_like_missing_file("Exit code 1\n" + error))

    def test_a_fix_with_no_failure_writes_nothing(self):
        self.ok("git status -s")
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/.state/sessions"))

    def test_interrupts_and_nsit_calls_are_not_saved(self):
        self.assertIsNone(self.fail("npm run build", "Interrupted", is_interrupt=True))
        self.assertIsNone(self.fail("nsit add --rule x", "nsit: the rule text is required"))
        self.assertEqual(self.saved(), [])

    def test_rule_prompt_and_failure_share_one_hold(self):
        self.p.hook("UserPromptSubmit", prompt="From now on we never use the main branch name in scripts.")
        self.fail("git diff --name-only main...HEAD")
        self.ok("git diff --name-only master...HEAD")
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertIn("read like a lasting rule", out["reason"])
        self.assertIn("--failure f1", out["reason"])

    def test_secrets_in_a_failed_command_never_reach_disk(self):
        token = planted()["github"]
        self.fail("curl -H 'Authorization: token %s' https://api.github.com/user" % token,
                  "curl: (22) 401 for token %s" % token)
        self.ok("gh api user")
        self.p.run("add", "--rule", "Call the GitHub API through gh, not curl", "--failure", "f1")
        self.assertTrue(self.saved())
        self.assertNotIn(token, self.p.kept_text())


if __name__ == "__main__":
    unittest.main()
