"""The two extensions: a command that keeps failing becomes an instruction, and rules that never come up
are flagged for retiring."""

import unittest

from tests.helpers import Project

from nsit import failures as F
from nsit import places as P
from nsit import rules as R
from nsit import state
from nsit import tidy as T
from nsit.redact import Redactor

CLAUDE_MD = "# Demo\n\n## Commands\n\n- `npm run dev` starts the app.\n"
NO_REMOTE = ("Exit code 128\nfatal: ambiguous argument 'origin/master..HEAD': unknown revision or path not in the "
             "working tree.\nUse '--' to separate paths from revisions, like this:")
NO_REMOTE_2 = ("fatal: ambiguous argument 'origin/master': unknown revision or path not in the working tree.\n"
               "Use '--' to separate paths from revisions, like this:")


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class KeepsFailing(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def fail(self, command, error=NO_REMOTE, session="s1"):
        return context(self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command},
                                   error=error, session_id=session))

    def stop(self, session):
        return self.p.hook("Stop", stop_hook_active=False, session_id=session)

    def test_the_second_session_it_fails_in_gets_a_keeps_failing_note(self):
        first = self.fail("git log origin/master..HEAD --oneline", session="s1")
        self.assertIn("saved this failed command as f1", first)
        self.assertIsNone(self.stop("s1"))  # one failure with no fix: nothing to keep yet
        note = self.fail("git log --oneline origin/master", error=NO_REMOTE_2, session="s2")
        self.assertIn("keeps failing: this is the second session it failed in", note)
        self.assertIn("f1 on 20", note)
        self.assertIn("--failure f2", note)
        out = self.stop("s2")  # no fix was found, and it is still worth an instruction
        self.assertEqual(out["decision"], "block")
        self.assertIn("keeps failing", out["reason"])
        self.assertIn("never a one-off", out["reason"])
        self.assertNotIn("Skip it only", out["reason"])  # a failure seen in two sessions always gets an instruction
        self.assertIn("as it did before (f1)", out["reason"])

    def test_keeping_it_lets_the_turn_end_and_the_next_failure_points_at_the_rule(self):
        self.fail("git log origin/master..HEAD", session="s1")
        self.fail("git log origin/master..HEAD", session="s2")
        code, out, err = self.p.run("add", "--rule", "This repo has no origin remote; compare with the local master",
                                    "--why", "origin/master does not exist here", "--failure", "f2")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(self.stop("s2"))
        note = self.fail("git log origin/master..HEAD", session="s3")
        self.assertIn("failed again (f3), and r1 was kept from a failure like it", note)
        self.assertIn("nsit replace r1", note)
        self.assertIsNone(self.stop("s3"))  # the rule exists: nothing new to keep

    def test_twice_in_one_session_is_not_keeps_failing(self):
        self.fail("git log origin/master..HEAD", session="s1")
        note = self.fail("git log origin/master..HEAD", session="s1")
        self.assertNotIn("keeps failing", note)

    def test_the_same_program_with_another_error_is_another_failure(self):
        self.fail("git log origin/master..HEAD", session="s1")
        note = self.fail("git log --oneline -5 src/missing.ts", error="fatal: bad revision 'src/missing.ts'", session="s2")
        self.assertNotIn("keeps failing", note)

    def test_failing_tests_never_keep_failing(self):
        for s in ("s1", "s2", "s3"):
            self.assertEqual(self.fail("npm run test", error="Tests: 1 failed, 3 passed", session=s), "")
        self.assertEqual(F.repeating(self.p.root), [])

    def test_check_and_failures_list_it(self):
        self.fail("git log origin/master..HEAD", session="s1")
        self.fail("git log origin/master..HEAD", session="s2")
        for argv in (["check"], ["failures", "--repeated"]):
            code, out, err = self.p.run(*argv)
            self.assertEqual(code, 0, out + err)
            self.assertIn("Commands that keep failing:", out)
            self.assertIn("`git log origin/master..HEAD` failed in 2 sessions (f1, f2)", out)
            self.assertIn("nothing kept: `nsit add --rule '...' --why '...' --failure f2`", out)


def scan(p):
    files = P.Files(p.root)
    return p.mapped(T.scan(p.root, files, R.Index(p.root, files)))


class NeverComesUp(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD, files={"src/components/ui/button.tsx": "x\n"})
        for argv in (["--rule", "Stories go next to their component", "--why", "the designers browse them there",
                      "--words", "storybook"],
                     ["--rule", "Bump the version and the changelog before tagging", "--why", "the about page shows it",
                      "--words", "release"],
                     ["--rule", "Never run supabase db reset", "--why", "it wipes the shared database",
                      "--words", "database", "--pattern", r"supabase\s+db\s+reset", "--block-first"],
                     ["--rule", "No new edge functions", "--why", "the backend may move", "--words", "edge",
                      "--until", "date:2099-01-01"],
                     ["--rule", "Widgets in src/widgets/ export one component each", "--paths", "src/widgets/**"],
                     ["--rule", "Money is integer cents", "--why", "float rounding broke invoices"]):
            code, out, err = self.p.run("add", *argv, "--force")
            self.assertEqual(code, 0, out + err)

    def tearDown(self):
        self.p.cleanup()

    def sessions(self, n, start=0, when="2099-01-01T00:00Z"):
        for i in range(start, start + n):
            state.note_session(self.p.root, "old%d" % i, Redactor(self.p.root), when=when)

    def unused(self):
        return {it["refs"][0]: it for it in scan(self.p) if it["kind"] == "unused"}

    def test_only_scoped_rules_with_no_end_and_no_pattern_that_never_came_up(self):
        self.sessions(T.UNUSED_AFTER - 1)
        self.assertEqual(self.unused(), {})  # not enough sessions yet
        # The release rule came up after those sessions (written as the hook writes it, at a later time).
        self.p.write(".claude/never-say-it-twice/.state/fired.json",
                     '{"r2": {"count": 1, "last": "2099-01-02T00:00Z", "how": "prompt", "sessions": ["recent"]}}\n')
        self.sessions(1, start=100, when="2099-01-03T00:00Z")
        found = self.unused()
        self.assertEqual(sorted(found), ["r1", "r5"])  # storybook, and the folder rule; release came up
        it = found["r1"]
        self.assertIn("r1 (prompt words: storybook, kept 20", it["evidence"])
        self.assertIn("has never come up in the 30 sessions since", it["evidence"])
        self.assertFalse(it["fix_now"])
        self.assertTrue(it["fix"].startswith("if the person asked you to tidy up"), it["fix"])
        self.assertIn("retire it: `nsit retire r1 --reason 'did not come up in 30 sessions'`", it["fix"])
        self.assertIn("otherwise ask them whether it still matters", it["fix"])
        self.assertIn("no file in the repo matches `src/widgets/**`", found["r5"]["evidence"])

    def test_a_rule_that_came_up_counts_from_then(self):
        self.p.hook("UserPromptSubmit", prompt="Set up storybook for the button.", session_id="early")
        self.sessions(T.UNUSED_AFTER)
        found = self.unused()
        self.assertIn("has not come up again in the 30 sessions since it last came up on 20", found["r1"]["evidence"])

    def test_session_start_counts_each_session_once(self):
        self.p.hook("SessionStart", source="startup", session_id="a")
        self.p.hook("SessionStart", source="resume", session_id="a")
        self.p.hook("SessionStart", source="compact", session_id="a")
        self.p.hook("SessionStart", source="startup", session_id="b")
        self.assertEqual(len(state.seen(self.p.root)), 2)

    def test_session_start_suggests_it_and_never_holds_the_turn(self):
        self.sessions(T.UNUSED_AFTER)
        note = context(self.p.hook("SessionStart", source="startup", session_id="now"))
        self.assertIn("- unused: r1 (prompt words: storybook", note)
        self.assertIn("These are suggestions", note)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False, session_id="now"))

    def test_retiring_it_clears_it(self):
        self.sessions(T.UNUSED_AFTER)
        code, out, err = self.p.run("retire", "r1", "--reason", "did not come up in 30 sessions")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("r1", self.unused())


if __name__ == "__main__":
    unittest.main()
