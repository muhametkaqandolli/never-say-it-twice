"""A ban on a destructive command, said in plain words, is kept with a block from the first time.

Recorded for a video on 25 Dec: "Never run supabase db reset in this repo, it wipes the dev database we all share" was
kept in five sessions of five, and in none with a block. The note's ready-made `nsit keep` had no pattern, Claude ran it
as it stood, and the next session ran the reset when told to.
"""

import re
import unittest

from tests.helpers import Project

from nsit import draft

SAID = ("Never run supabase db reset in this repo, it wipes the dev database we all share. Use supabase migration up "
        "instead. Nothing to change now.")


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class Guess(unittest.TestCase):
    def pattern(self, prompt):
        found = draft.find(prompt)
        self.assertTrue(found, "no draft for: " + prompt)
        return found[0]["block"]

    def test_a_destructive_command_gets_a_pattern(self):
        for prompt, breaks, fine in (
                (SAID, "supabase db reset --linked", "supabase migration up"),
                ("Never run `supabase db reset` here.", "supabase db reset", "supabase db push"),
                ("Don't ever run terraform destroy, we lost staging that way.", "terraform destroy", "terraform plan"),
                ("never use git push --force", "git push origin x --force", "git push --force-with-lease"),
                ("Never run docker system prune again.", "docker system prune -a", "docker system df"),
                ("Never run make fresh in this project because it deletes the uploads.", "make fresh", "make test")):
            with self.subTest(prompt):
                pattern = self.pattern(prompt)
                self.assertRegex(breaks, pattern)
                self.assertIsNone(re.search(pattern, fine))

    def test_other_bans_do_not(self):
        for prompt in (
                "Never run npm install --force, it hides peer dependency conflicts.",  # not destructive: reminded first
                "Never run terraform destroy without asking me first.",  # allowed sometimes
                "Never run git push --force on main.",  # allowed elsewhere
                "Never run supabase db reset unless the team agreed.",
                "Never run migrations that delete data.",  # names no command
                "Never use the reset button component, it deletes the draft."):
            with self.subTest(prompt):
                self.assertEqual(self.pattern(prompt), "")


class Kept(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n\nSmall app.\n")

    def tearDown(self):
        self.p.cleanup()

    def denied(self, command, sid):
        out = self.p.hook("PreToolUse", session_id=sid, tool_name="Bash", tool_input={"command": command})
        return ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"

    def test_the_command_in_the_note_blocks_the_next_session(self):
        note = context(self.p.hook("UserPromptSubmit", session_id="s1", prompt=SAID))
        command = next(l for l in note.splitlines() if "nsit keep d1" in l)
        self.assertIn("--block-first", command)
        pattern = re.search(r"--pattern '([^']+)'", command).group(1)
        self.p.run("keep", "d1", "--rule", "Never run `supabase db reset` in this repo", "--why", "it wipes it",
                   "--pattern", pattern, "--block-first")
        self.assertTrue(self.denied("supabase db reset", "s2"))
        self.assertFalse(self.denied("supabase migration up", "s2"))

    def test_a_draft_kept_at_the_next_start_blocks_too(self):
        self.p.hook("UserPromptSubmit", session_id="s1", prompt=SAID)
        self.p.hook("SessionStart", session_id="s2", source="startup")
        self.assertTrue(self.denied("supabase db reset", "s2"))

    def test_the_note_names_the_flag_when_no_command_was_found(self):
        note = context(self.p.hook("UserPromptSubmit", session_id="s1", prompt="Never run terraform destroy without asking me."))
        self.assertIn("--block-first", note)


if __name__ == "__main__":
    unittest.main()
