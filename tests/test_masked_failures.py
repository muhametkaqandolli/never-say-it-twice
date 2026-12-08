"""Job 4 when a chain hides the failure: Haiku often adds `; echo "exit: $?"` or pipes into `head`, so the shell
exits 0, Claude Code reports success, and no failure hook runs. The output still shows the error."""

import json
import unittest

from tests.helpers import Project

from nsit import failures as F

NO_MAIN = ("fatal: ambiguous argument 'main...HEAD': unknown revision or path not in the working tree.\n"
           "Use '--' to separate paths from revisions, like this:")


class MaskedError(unittest.TestCase):
    def test_a_chain_that_hid_a_failure(self):
        for command, out in (
                ("git diff --name-only main...HEAD 2>&1; echo \"exit: $?\"", NO_MAIN + "\nexit: 128"),
                ("git diff --name-only main...HEAD 2>&1 | head -20", NO_MAIN),
                ("supabase db push || true", "supabase: command not found"),
                ("npm run seed; echo done", "npm ERR! Missing script: \"seed\""),
                ("python3 scripts/x.py; echo \"rc=$?\"", "Traceback (most recent call last):\n  File ...\nrc=1")):
            with self.subTest(command=command):
                self.assertTrue(F.masked_error(command, {"stdout": out, "stderr": ""}))

    def test_what_is_not_one(self):
        for command, out in (
                ("git diff --name-only main...HEAD", NO_MAIN),  # no chain: the failure hook sees it
                ("npm run build 2>&1 | tail -5", "built in 2s"),  # nothing failed
                ("npx vitest run; echo \"exit code: $?\"", "Tests 3 passed\nexit code: 0"),
                ("grep -rn 'error:' src | head", "error: from a file"),  # reading text that names an error
                ("cat build.log; echo", "Error: from a log"),
                ("git commit -m \"fix error: handling; done\"", "[x 1] fix")):  # the ; is inside quotes
            with self.subTest(command=command):
                self.assertIsNone(F.masked_error(command, {"stdout": out, "stderr": ""}))


class Hook(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n")

    def tearDown(self):
        self.p.cleanup()

    def run_ok(self, command, stdout=""):
        return self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": command},
                           tool_response={"stdout": stdout, "stderr": "", "interrupted": False})

    def saved(self):
        with open(self.p.path(F.FAILURES), encoding="utf-8") as f:
            return json.load(f)["items"]

    def test_it_becomes_a_lesson_like_any_failure(self):
        out = self.run_ok("git diff --name-only main...HEAD 2>&1; echo \"exit: $?\"", NO_MAIN + "\nexit: 128")
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("--failure f1", note)
        self.assertIn("the chain hid its exit code", note)
        self.assertTrue(self.saved()[0]["error"].startswith("fatal: ambiguous argument"))
        self.run_ok("git diff --name-only master...HEAD", "src/a.ts\n")
        stop = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(stop["decision"], "block")
        self.assertIn("--failure f1", stop["reason"])

    def test_a_masked_failure_is_never_its_own_fix(self):
        self.run_ok("git diff main...HEAD 2>&1 | head", NO_MAIN)
        self.run_ok("git diff master...HEAD 2>&1 | head", NO_MAIN.replace("main", "origin/main"))  # fails too
        self.assertEqual(len(self.saved()), 2)
        # Neither is the other's fix. (Stop may still ask for the lesson: this repo's only base branch is master.)
        self.assertNotIn("worked", (self.p.hook("Stop", stop_hook_active=False) or {}).get("reason", ""))

    def test_a_chain_that_worked_says_nothing(self):
        self.assertIsNone(self.run_ok("npm run build 2>&1 | tail -3", "built in 2s"))
        self.assertFalse(self.p.exists(F.FAILURES))


if __name__ == "__main__":
    unittest.main()
