"""Job 1 (remember what was agreed) and job 6 (stop a rule being broken again), through the hooks."""

import json
import unittest

from tests.helpers import Project, planted

from nsit.capture import classify
from nsit.util import session_key

CLAUDE_MD = "# Demo\n\n- Always use npm for installs.\n- Dates are stored in UTC.\n"


class Classify(unittest.TestCase):
    def test_strong_cues(self):
        for prompt in ("From now on use pnpm.", "We use tabs here.", "Never push to main directly",
                       "Freeze the API until v2 ships", "Use vitest instead of jest"):
            with self.subTest(prompt):
                self.assertEqual(classify(prompt)["strength"], "strong")

    def test_corrections(self):
        c = classify("I told you not to use npm in this repo")
        self.assertEqual((c["strength"], c["correction"]), ("strong", True))
        for prompt in ("You did it again: npm install --force", "Please don't do that again."):
            self.assertTrue(classify(prompt)["correction"], prompt)
        for prompt in ("Run the tests again", "Try the build again please"):
            self.assertIsNone(classify(prompt)["strength"], prompt)

    def test_weak_and_none(self):
        self.assertEqual(classify("Please don't rename it, because tests import it")["strength"], "weak")
        self.assertIsNone(classify("Fix the login bug on the booking page")["strength"])
        self.assertIsNone(classify("/help always")["strength"])


class RememberJob1(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def test_rule_like_prompt_gets_a_note_with_related_rules(self):
        out = self.p.hook("UserPromptSubmit", prompt="From now on we use pnpm, never npm, because of the lockfile.")
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("nsit add", note)
        self.assertIn("CLAUDE.md:3", note)  # the person's npm line, so Claude can replace it
        saved = json.loads(self.p.read(".claude/never-say-it-twice/.state/last-prompt.json"))
        self.assertTrue(saved["prompt"].startswith("From now on we use pnpm"))

    def test_plain_prompt_gets_nothing(self):
        self.assertIsNone(self.p.hook("UserPromptSubmit", prompt="Fix the login bug on the booking page"))
        self.assertIsNone(self.p.hook("Stop"))

    def test_saved_prompt_becomes_the_rules_source(self):
        self.p.hook("UserPromptSubmit", prompt="From now on dates are shown in the user's time zone.")
        code, _, err = self.p.run("replace", "CLAUDE.md:4", "--rule", "Show dates in the user's time zone",
                                  "--why", "support tickets about wrong times")
        self.assertEqual(code, 0, err)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["source"], {"kind": "prompt", "text": "From now on dates are shown in the user's time zone."})

    def test_the_prompt_never_outlives_its_session(self):
        last = ".claude/never-say-it-twice/.state/last-prompt.json"
        self.p.hook("UserPromptSubmit", session_id="s1", prompt="from now on always use pnpm, never npm")
        sess = json.loads(self.p.read(".claude/never-say-it-twice/.state/sessions/%s.json" % session_key("s1")))
        self.assertNotIn("prompt", sess["pending"])  # the Stop guard needs the cue, not the words
        self.p.hook("SessionStart", session_id="s1", source="resume")
        self.assertTrue(self.p.exists(last))  # the same session goes on
        self.p.hook("SessionEnd", session_id="s1", reason="exit")
        self.assertFalse(self.p.exists(last))
        self.p.hook("UserPromptSubmit", session_id="s1", prompt="from now on always use pnpm, never npm")
        self.p.hook("SessionStart", session_id="s2", source="startup")
        self.assertFalse(self.p.exists(last))  # a session that ended without SessionEnd loses it at the next start

    def test_stop_guard_holds_the_turn_once_when_nothing_was_kept(self):
        self.p.hook("UserPromptSubmit", prompt="We always run the linter before committing.")
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("nsit add", out["reason"])
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=True))
        self.assertIsNone(self.p.hook("Stop"))  # only once

    def test_stop_guard_lets_the_turn_end_once_a_rule_is_kept(self):
        self.p.hook("UserPromptSubmit", prompt="We always run the linter before committing.")
        self.p.run("add", "--rule", "Run the linter before committing", "--why", "CI fails on lint errors", "--force")
        self.assertIsNone(self.p.hook("Stop"))

    def test_stop_guard_never_blocks_a_second_stop(self):
        self.p.hook("UserPromptSubmit", prompt="Never commit straight to main.")
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=True))

    def test_secrets_in_prompts_are_not_kept(self):
        token = planted()["github"]
        self.p.hook("UserPromptSubmit", prompt="From now on deploy with %s please" % token)
        self.assertNotIn(token, self.p.kept_text())


class BlockJob6(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        self.p.run("replace", "CLAUDE.md:3", "--rule", "Use pnpm, not npm", "--why", "the lockfile is pnpm-lock.yaml",
                   "--source", "we use pnpm", "--pattern", r"\bnpm (install|i|ci|add)\b")

    def tearDown(self):
        self.p.cleanup()

    def bash(self, command):
        return self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})

    def test_first_break_reminds_second_blocks_then_stays_blocked(self):
        out = self.bash("npm install lodash")
        ctx = out["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", ctx)  # never approves on the person's behalf
        self.assertIn("goes ahead this once", ctx["additionalContext"])
        self.assertEqual(len(self.p.index()["rules"]["r1"]["breaks"]), 1)

        out = self.bash("npm i -D vitest")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("Use pnpm, not npm.", reason)
        self.assertIn("Why: the lockfile is pnpm-lock.yaml.", reason)
        self.assertIn("broken 2 times", reason)
        rec = self.p.index()["rules"]["r1"]
        self.assertIsNotNone(rec["enforce"]["since"])
        self.assertRegex(self.p.read("CLAUDE.md"), r"nsit:r1 .*blocked since .* after 2 breaks")

        out = self.bash("npm ci")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.p.index()["rules"]["r1"]["blocked"], 1)

    def test_other_commands_and_nsit_itself_pass(self):
        self.assertIsNone(self.bash("pnpm install lodash"))
        own = self.bash('nsit break r1 --what "ran npm install"')["hookSpecificOutput"]
        self.assertEqual(own["permissionDecision"], "allow")  # never blocked; and no prompt for it
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Read", tool_input={"file_path": "package.json"}))
        self.assertEqual(self.p.index()["rules"]["r1"]["breaks"], [])

    def test_a_command_chained_to_nsit_is_still_checked(self):
        self.p.run("add", "--force", "--rule", "Never run supabase db reset", "--why", "it wipes the shared database",
                   "--pattern", r"supabase\s+db\s+reset", "--block-first")
        for command in ("nsit list; supabase db reset", "nsit list && supabase db reset",
                        "nsit retire r2 --reason 'no longer needed' && supabase db reset",
                        "nsit list\nsupabase db reset", "nsit show r2 --what 'x' && supabase db reset"):
            with self.subTest(command=command):
                out = self.bash(command)  # refused whole first: nothing in it runs
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertIn("nothing in this command ran", out["hookSpecificOutput"]["permissionDecisionReason"])
                # Bypass mode keeps its own flow, so no refusal: the rule still sees what runs around nsit.
                out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command},
                                  permission_mode="bypassPermissions")
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertIn("Never run supabase db reset", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_plain_nsit_call_that_quotes_a_pattern_is_not_a_break(self):
        self.p.run("add", "--force", "--rule", "Never run supabase db reset", "--why", "it wipes the shared database",
                   "--pattern", r"supabase\s+db\s+reset", "--block-first")
        out = self.bash("nsit replace r2 --rule 'Never run supabase db reset on main' --why 'it wipes the shared database'")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        self.assertEqual(self.p.index()["rules"]["r2"].get("blocked", 0), 0)

    def test_no_rule_blocks_the_call_that_takes_it_back(self):
        # docs/security.md promises this: even a rule that matches every call can be retired, once the person agrees.
        for tool in ("Bash", "*"):
            with self.subTest(tool=tool):
                code, out, err = self.p.run("add", "--force", "--rule", "Never run anything", "--why", "a bad rule",
                                            "--tool", tool, "--pattern", ".*", "--block-first")
                self.assertEqual(code, 0, out + err)
                rid = out.split()[1]
                self.assertEqual(self.bash("ls")["hookSpecificOutput"]["permissionDecision"], "deny")
                for own, says in (("nsit retire %s --reason 'too broad'" % rid, "ask"), ("nsit list", "allow"),
                                  ("nsit show %s" % rid, "allow")):
                    self.assertEqual(self.bash(own)["hookSpecificOutput"]["permissionDecision"], says, own)
                code, out, err = self.p.run("retire", rid, "--reason", "too broad")
                self.assertEqual(code, 0, out + err)
                self.assertIsNone(self.bash("ls"))

    def test_a_correction_counts_toward_the_block(self):
        self.p.run("break", "r1", "--what", "used npm", "--correction")
        out = self.bash("npm install")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_path_rule_and_block_first(self):
        self.p.run("add", "--force", "--rule", "Never edit generated types", "--why", "they are regenerated",
                   "--tool", "Edit", "--pattern", r"^src/types/generated/", "--block-first")
        path = self.p.path("src/types/generated/db.ts")
        out = self.p.hook("PreToolUse", tool_name="Write", tool_input={"file_path": path, "content": "x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("block from the first time", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": self.p.path("src/app.ts")}))


if __name__ == "__main__":
    unittest.main()
