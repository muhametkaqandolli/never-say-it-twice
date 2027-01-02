"""A ban on a destructive command, said in plain words, is kept with a block from the first time.

Recorded for a video on 25 Dec: "Never run supabase db reset in this repo, it wipes the dev database we all share" was
kept in five sessions of five, and in none with a block. The note's ready-made `nsit keep` had no pattern, Claude ran it
as it stood, and the next session ran the reset when told to.
"""

import re
import shlex
import unittest

from tests.helpers import Project

from nsit import draft, shell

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

    def test_the_reason_or_a_last_word_is_not_part_of_the_command(self):
        for prompt in (
                "Never run supabase db reset \u2014 it wipes the dev database.",
                "Never run supabase db reset\u2014it wipes the dev database.",
                "Never run supabase db reset - it wipes the dev database.",
                "Never run supabase db reset (it wipes the dev database).",
                "Never run supabase db reset yourself.",
                "Never run supabase db reset manually, it wipes the dev database."):
            with self.subTest(prompt):
                self.assertBlocks(prompt, "supabase db reset")

    def test_flags_count_wherever_they_stand_and_however_they_are_written(self):
        for prompt, breaks, fine in (
                ("Never run rm -rf node_modules here.", ("rm -rf node_modules", "rm -r -f node_modules"), ("rm -rf dist",)),
                ("Never run sudo rm -rf /data.", ("sudo rm -rf /data", "rm -fr /data"), ("ls /data",)),
                ("Never run rm -rf in this repo.", ("rm -rf build", "rm -fr build", "rm -r -f build", "rm -Rf build",
                                                    "rm --recursive --force build"), ("rm build/a.txt", "rm -f a.txt")),
                ("Never run git push --force.", ("git push --force", "git push -f origin main", "git push origin main -uf"),
                 ("git push origin main", "git push --force-with-lease", "git push && npm install --force",
                  "git push origin my-fix")),
                ("Never git push -f.", ("git push --force origin main",), ("git push --force-with-lease",)),
                ("Never run git reset --hard.", ("git reset --hard HEAD~1", "git reset HEAD~1 --hard"), ("git reset HEAD a.txt",)),
                ("Never run terraform destroy.", ("terraform -chdir=infra destroy",), ("terraform plan", "terraform destroy-old")),
                ("Never run terraform destroy -auto-approve.", ("terraform destroy -auto-approve",), ("terraform destroy",))):
            with self.subTest(prompt):
                self.assertBlocks(prompt, *breaks)
                for command in fine:
                    self.assertIsNone(shell.matches(self.pattern(prompt), command), command)

    def test_a_condition_anywhere_leaves_it_to_claude(self):
        for prompt in (
                "Never run terraform destroy, ask me first.",
                "Never run supabase db reset, until the migration is done.",
                "Never run git push --force, at least on main.",
                "Never run git push --force, on main anyway.",
                "On main, never run git push --force.",
                "In production, never run terraform destroy.",
                "When the seed fails, never run supabase db reset.",
                "Never run terraform destroy. Ask me first if you think you need it.",
                "Never run supabase db reset. Unless I say so.",
                "Never run supabase db reset as long as the demo is up."):
            with self.subTest(prompt):
                self.assertEqual(self.pattern(prompt), "")

    def test_words_around_the_ban_that_set_no_condition_change_nothing(self):
        for prompt in (
                "In this repo, never run supabase db reset.",
                "It wipes the dev database we all share, so never run supabase db reset.",
                "Never run supabase db reset here. Use supabase migration up instead."):
            with self.subTest(prompt):
                self.assertBlocks(prompt, "supabase db reset")

    def test_lost_time_does_not_make_a_command_destructive(self):
        for prompt in (
                "Never run npm test in this repo. We lost two hours to it last week.",
                "We lost a day to a broken lockfile. Never run npm install in this repo.",
                "Never run npm install here because we lost a day to a broken lockfile."):
            with self.subTest(prompt):
                self.assertEqual(self.pattern(prompt), "")
        self.assertBlocks("Never run make fresh here because we lost the uploads.", "make fresh")

    def assertBlocks(self, prompt, *commands):
        pattern = self.pattern(prompt)
        self.assertTrue(pattern, "no pattern for: " + prompt)
        for command in commands:
            self.assertIsNotNone(shell.matches(pattern, command), "%s lets through: %s" % (pattern, command))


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

    def test_the_command_at_the_next_start_blocks_too(self):
        self.p.hook("UserPromptSubmit", session_id="s1", prompt=SAID)
        note = context(self.p.hook("SessionStart", session_id="s2", source="startup"))
        self.assertFalse(self.denied("supabase db reset", "s2"))  # asked about, not kept by the hook
        command = next(l for l in note.splitlines() if "nsit keep d1" in l).strip(" `")
        self.p.run(*shlex.split(command.replace("<one plain sentence>", "Never run supabase db reset"))[1:])
        self.assertTrue(self.denied("supabase db reset", "s2"))

    def test_the_note_names_the_flag_when_no_command_was_found(self):
        note = context(self.p.hook("UserPromptSubmit", session_id="s1", prompt="Never run terraform destroy without asking me."))
        self.assertIn("--block-first", note)


if __name__ == "__main__":
    unittest.main()
