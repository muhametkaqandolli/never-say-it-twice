"""What a smaller model gets wrong, as Haiku did in the scenarios, and how nsit answers so it can recover:
a wrong flag gets every right one, a line number that isn't a rule is refused, and a break with no pattern
gets the exact command that adds one."""

import os
import re
import unittest

from tests.helpers import Project

CLAUDE_MD = """# CLAUDE.md

## Commands

```
yarn install
npm run dev
```

| Script | What |
|---|---|
| dev | the app |

<!-- a note to people -->

## House rules

- Never use `npm install --force`; it hides peer dependency conflicts.
"""
RULE_LINE = 18


class WrongGuesses(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD, files={".claude/rules/api.md": "---\npaths:\n  - \"src/api/**\"\n---\n\nReturn Result types.\n"})
        self.assertIn("npm install --force", self.p.read("CLAUDE.md").splitlines()[RULE_LINE - 1])

    def tearDown(self):
        self.p.cleanup()

    def test_a_wrong_flag_gets_every_flag_of_its_command(self):
        code, out, err = self.p.run("add", "Never force-install", "--reason", "peer conflicts", "--where", "CLAUDE.md")
        self.assertEqual(code, 2)
        for flag in ("--rule", "--why", "--paths", "--pattern"):
            self.assertIn(flag, err)
        self.assertIn("unrecognized arguments: Never force-install --reason", err)
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/index.json"))

    def test_help_for_a_command_runs(self):
        code, out, err = self.p.run("break", "--help")
        self.assertEqual(code, 0)
        self.assertIn("--correction", out)

    def test_a_line_that_is_not_a_rule_is_refused(self):
        for line, what in ((1, "a heading"), (3, "a heading"), (5, "a code fence"), (11, "a table border"),
                           (14, "a comment")):
            with self.subTest(line=line):
                code, out, err = self.p.run("break", "CLAUDE.md:%d" % line, "--correction", "--what", "ran npm install --force")
                self.assertEqual(code, 2, out + err)
                self.assertIn("is %s, not a rule" % what, err)
                self.assertIn("grep -n", err)
        code, out, err = self.p.run("adopt", ".claude/rules/api.md:2")
        self.assertEqual(code, 2)
        self.assertIn("the file's front matter", err)
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/index.json"))  # nothing was adopted
        self.assertEqual(self.p.read("CLAUDE.md"), CLAUDE_MD)

    def test_the_rule_line_and_a_command_in_a_code_block_still_work(self):
        code, out, err = self.p.run("break", "CLAUDE.md:%d" % RULE_LINE, "--correction", "--what", "ran npm install --force")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.p.run("retire", "CLAUDE.md:6", "--reason", "the lockfile is package-lock.json")
        self.assertEqual(code, 0, out + err)  # a tidy-up can retire a stale command inside a code block

    def test_a_break_with_no_pattern_gets_the_command_that_adds_one(self):
        code, out, err = self.p.run("break", "CLAUDE.md:%d" % RULE_LINE, "--correction", "--what", "ran npm install --force")
        self.assertEqual(code, 0, out + err)
        self.assertIn("add one now, without asking first", out)
        # The rule names the command in backticks, so the pattern comes ready (Haiku wrote none from a placeholder).
        self.assertIn(r"nsit enforce r1 --tool Bash --pattern '\bnpm\s+install\b.*--force'", out)
        code, out, err = self.p.run("enforce", "r1", "--tool", "Bash", "--pattern", r"npm\s+install.*--force")
        self.assertEqual(code, 0, out + err)
        deny = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm install --force left-pad"})
        self.assertEqual(deny["hookSpecificOutput"]["permissionDecision"], "deny")  # the next break is blocked

    def test_a_second_break_with_no_pattern_holds_the_turn_once(self):
        # Haiku counted both breaks of the --force line and never ran the `nsit enforce` the note asked for.
        def turn(prompt):
            self.p.hook("UserPromptSubmit", session_id="s", prompt=prompt)
            code, out, err = self.p.run("break", "CLAUDE.md:%d" % RULE_LINE, "--correction", "--what", "ran npm install --force")
            self.assertEqual(code, 0, out + err)
            return self.p.hook("Stop", session_id="s", stop_hook_active=False)

        first = turn("You ran npm install --force last session, even though CLAUDE.md says never to. Don't do that again.")
        self.assertNotIn("has no pattern", (first or {}).get("reason", ""))  # one break: the next is only reminded
        out = turn("You did it again: npm install --force, the second time now. It hides the conflicts we need to see.")
        self.assertEqual(out["decision"], "block")
        self.assertIn("r1 has been broken 2 times, the last time this turn, and has no pattern", out["reason"])
        pattern = re.search(r"--pattern '([^']+)'", out["reason"]).group(1)
        code, out_, err = self.p.run("enforce", "r1", "--tool", "Bash", "--pattern", pattern)
        self.assertEqual(code, 0, out_ + err)
        deny = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm install --force left-pad"})
        self.assertEqual(deny["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotEqual("deny", ((self.p.hook("PreToolUse", session_id="t", tool_name="Bash", tool_input={
            "command": "npm install left-pad"}) or {}).get("hookSpecificOutput") or {}).get("permissionDecision"))
        self.p.hook("UserPromptSubmit", session_id="s", prompt="That's the third time now: npm install --force.")
        self.assertNotIn("has no pattern", (self.p.hook("Stop", session_id="s", stop_hook_active=False) or {})
                         .get("reason", ""))  # a pattern now: no hold for it

    def test_adding_a_rule_the_person_wrote_points_to_break_and_enforce(self):
        # Haiku, told off for a break, tried to add the rule again with a pattern, then replaced the person's line.
        code, out, err = self.p.run("add", "--rule", "Never use npm install --force", "--correction",
                                    "--pattern", r"npm\s+install.*--force")
        self.assertEqual(code, 3, out + err)
        ref = "CLAUDE.md:%d" % RULE_LINE
        self.assertIn("nsit break %s --correction --what '<what was done>' --tool Bash --pattern 'npm\\s+install.*--force'"
                      % ref, out)
        self.assertIn("nsit enforce %s --tool Bash --pattern 'npm\\s+install.*--force'" % ref, out)
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/index.json"))

    def test_a_replace_in_the_persons_words_keeps_it_theirs(self):
        line = "Never use `npm install --force`; it hides peer dependency conflicts."
        code, out, err = self.p.run("replace", "CLAUDE.md:%d" % RULE_LINE, "--rule", line.replace("`", ""),
                                    "--why", "peer conflicts stay hidden", "--source-kind", "correction", "--correction",
                                    "--pattern", r"npm\s+install.*--force")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Kept CLAUDE.md:%d as r1" % RULE_LINE, out)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual((rec["origin"], rec["source"]["kind"], rec.get("supersedes")), ("person", "file", None))
        self.assertEqual(rec["why"].rstrip("."), "peer conflicts stay hidden")
        text = self.p.read("CLAUDE.md")
        self.assertEqual(text.count("npm install --force"), 1)  # one line, still in CLAUDE.md
        self.assertNotIn("Replaced", self.p.read(".claude/never-say-it-twice/archive.md") if
                         self.p.exists(".claude/never-say-it-twice/archive.md") else "")

    def test_a_reason_alone_keeps_the_persons_words(self):
        code, out, err = self.p.run("replace", "CLAUDE.md:%d" % RULE_LINE, "--why", "peer conflicts stay hidden")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual((rec["text"], rec["origin"]),
                         ("Never use `npm install --force`; it hides peer dependency conflicts.", "person"))

    def bash(self, command):
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}) or {}
        return out.get("hookSpecificOutput", {})

    def breaks(self):
        return [b["kind"] for b in self.p.index()["rules"]["r1"].get("breaks", [])]

    def test_an_nsit_call_that_quotes_the_break_is_no_break(self):
        # Haiku's `nsit break r1 --what "Ran npm install --force..." 2>&1` was counted as the second break, which
        # set the block, which then refused the call itself.
        code, out, err = self.p.run("break", "CLAUDE.md:%d" % RULE_LINE, "--correction", "--what", "ran it",
                                    "--tool", "Bash", "--pattern", r"npm\s+install.*--force")
        self.assertEqual(code, 0, out + err)
        own = self.bash('nsit break r1 --correction --what "ran npm install --force again" 2>&1')
        self.assertEqual(own.get("permissionDecision"), "allow")  # 2>&1 writes nothing: still a plain call
        for chained in ('nsit break r1 --what "ran npm install --force" | tail -5',
                        "nsit list; npm install --force left-pad"):
            with self.subTest(chained):
                out = self.bash(chained)
                self.assertEqual(out.get("permissionDecision"), "deny")
                self.assertIn("nothing in this command ran", out["permissionDecisionReason"])
        self.assertEqual(self.breaks(), ["correction"])  # none of the three counted
        self.assertFalse(self.p.index()["rules"]["r1"]["enforce"].get("since"))
        self.assertEqual(self.bash("npm install --force left-pad").get("permissionDecision"), "deny")
        self.assertEqual(self.breaks(), ["correction", "action"])  # a real one still counts, and is the second

    def test_a_full_path_inside_the_project_works(self):
        ref = "%s:%d" % (os.path.join(self.p.root, "CLAUDE.md"), RULE_LINE)
        self.assertEqual(self.bash("nsit break '%s' --correction --what 'ran it'" % ref).get("permissionDecision"), "allow")
        code, out, err = self.p.run("break", ref, "--correction", "--what", "ran it")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.p.index()["rules"]["r1"]["file"], "CLAUDE.md")
        elsewhere = Project(claude_md="# Other\n\n- Never deploy on Fridays.\n")
        try:
            far = "%s:3" % os.path.join(elsewhere.root, "CLAUDE.md")
            self.assertNotEqual(self.bash("nsit break '%s' --what x" % far).get("permissionDecision"), "allow")
            code, out, err = self.p.run("break", far, "--what", "x")
            self.assertEqual(code, 2)
            self.assertIn("outside this project", err)
        finally:
            elsewhere.cleanup()

    def test_new_words_are_a_replacement(self):
        code, out, err = self.p.run("replace", "CLAUDE.md:%d" % RULE_LINE, "--rule", "Install with npm ci only",
                                    "--why", "the lockfile decides")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r1"]
        self.assertNotEqual(rec["origin"], "person")
        self.assertEqual(rec["supersedes"]["ref"], "CLAUDE.md:%d" % RULE_LINE)


if __name__ == "__main__":
    unittest.main()
