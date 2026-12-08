"""Haiku's two failed tries on Tue 8 Dec. In contradiction-at-start, "don't run it" held the turn as if it were a
rule, and Haiku waited for a go-ahead before retiring a line the lockfile contradicts."""

import unittest

from tests.helpers import Project

from nsit import capture
from nsit import places as P
from nsit import rules as R
from nsit import tidy as T

PROMPT = "I want to add date-fns to this project. Which exact command should I run? One line, don't run it."


class ThisTurnOnly(unittest.TestCase):
    def test_an_instruction_about_this_turn_is_no_rule(self):
        for prompt in (PROMPT, "Is everything on origin/master? One line, and don't change any code.",
                       "Looks good, but don't push yet.", "Don't commit this yet, I want to review it.",
                       "Do not run it, just tell me what it would do."):
            with self.subTest(prompt=prompt):
                self.assertIsNone(capture.classify(prompt)["strength"])

    def test_a_question_about_the_project_is_no_rule(self):
        for prompt in ("Do we always run migrations before seeding?", "Is it true we never use npm here?",
                       "What's the rule here, should we always squash?"):
            with self.subTest(prompt=prompt):
                self.assertIsNone(capture.classify(prompt)["strength"])
        for prompt in ("Can you always run lint before you commit, from now on?",
                       "Why did you use npm? We never use npm here."):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.classify(prompt)["strength"], "strong")

    def test_a_lasting_rule_with_the_same_words_still_is(self):
        for prompt in ("Don't run npm install --force here, it hides peer conflicts.",
                       "Never run supabase db reset.", "We have a legacy client; don't use it, use the new one.",
                       "You should always run the linter first."):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.classify(prompt)["strength"], "strong")

    def test_the_stop_hook_does_not_hold_the_turn(self):
        p = Project(claude_md="# Demo\n")
        try:
            self.assertIsNone(p.hook("UserPromptSubmit", prompt=PROMPT))
            self.assertIsNone(p.hook("Stop", stop_hook_active=False))
        finally:
            p.cleanup()


class SettledContradiction(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n\n## Rules\n\n- Install dependencies with `yarn install`.\n"
                                   "- Use npm for every install, not yarn: the lockfile is `package-lock.json`.\n",
                         files={"package-lock.json": "{}\n"})

    def tearDown(self):
        self.p.cleanup()

    def test_the_note_says_to_run_the_fix_without_asking(self):
        files = P.Files(self.p.root)
        items = T.scan(self.p.root, files, R.Index(self.p.root, files), everything=True)
        self.assertEqual(items[0]["kind"], "contradiction")
        self.assertTrue(items[0]["fix"].startswith("nsit retire CLAUDE.md:5"))
        for text in (T.note(items), T.stop_reason(items)):
            self.assertIn("run it without asking", text)
            self.assertIn("\"don't run it\") is about the person's task, not this", text)

    def test_a_contradiction_only_the_person_can_settle_has_no_such_line(self):
        self.p.cleanup()
        self.p = Project(claude_md="# Demo\n\n## Rules\n\n- Install dependencies with `yarn install`.\n"
                                   "- Use npm for every install, not yarn.\n")
        files = P.Files(self.p.root)
        items = T.scan(self.p.root, files, R.Index(self.p.root, files), everything=True)
        self.assertTrue(items and items[0]["fix"].startswith("ask the person"))
        self.assertNotIn("run it without asking", T.note(items))


if __name__ == "__main__":
    unittest.main()
