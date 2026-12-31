"""The plugin's own plain `nsit` calls run without a permission prompt; anything more gets the prompt."""

import unittest
from unittest import mock

from tests.helpers import Project

from nsit import hooks, own

ALLOWED = [
    "nsit list",
    "nsit list 2>&1",  # merges the outputs, writes nothing
    "nsit break r1 --correction --what 'ran it' 2>&1",
    "nsit list --all",
    "  nsit check",
    "nsit --dry-run add --rule 'Use pnpm' --why 'the lockfile is pnpm'",
    "nsit add --rule 'Use `pnpm`, never `npm`' --why 'the lockfile is pnpm-lock.yaml' --paths 'src/**'",
    'nsit add --rule "Use pnpm" --why "it costs \\$0 and the lockfile is pnpm"',
    "nsit add --rule 'Run the migrations\nbefore the tests' --why 'the schema drifts'",
    "nsit add --rule 'Use pnpm' \\\n  --why 'the lockfile is pnpm' \\\n  --on 'Bash:npm install'",
    "nsit add --rule 'Use pnpm' --why 'lockfile' --file packages/web/CLAUDE.md",
    "nsit add --rule 'Use pnpm' --why 'lockfile' --file=CLAUDE.local.md",
    "nsit replace CLAUDE.md:12 --rule 'Use pnpm' --why 'lockfile'",
    "nsit break r3 --correction --what 'ran npm install' --pattern '^npm install'",
    "nsit retire r3 --reason 'branch feat/x merged'",
    "nsit add --json - --force",
    "nsit guard",
    "nsit failures --repeated",
    # Help and flags that don't parse only print the usage: a model that guessed wrong learns the flags.
    "nsit",
    "nsit --help",
    "nsit add --help",
    "nsit add --bogus",
    "nsit add 'Never force-install' --reason 'peer conflicts' --where 'CLAUDE.md'",
]

REFUSED = [
    "ls",
    "nsit list 2>&1 | head",
    "nsit list 2> err.txt",
    "nsit list 2>&1 > rules.txt",
    "npx nsit list",
    "./nsit list",
    "/usr/local/bin/nsit list",
    "NSIT=1 nsit list",
    "nsit list; rm -rf build",
    "nsit list && git push",
    "nsit list || true",
    "nsit list | head",
    "nsit list > rules.txt",
    "nsit add --json - < rule.json",
    "nsit list &",
    "nsit list\nrm -rf build",
    "nsit add --rule \"$(cat notes.txt)\" --why x",
    "nsit add --rule \"use `npm`\" --why x",
    "nsit add --rule $HOME --why x",
    "nsit add --rule 'x' --why 'unclosed",
    "nsit list # a comment",
    "nsit list {a,b}",
    "nsit --project /other/repo list",
    "nsit --proj /other/repo list",
    "nsit guard --install",
    "nsit guard --inst",
    "nsit add --rule x --why y --file ../other/CLAUDE.md",
    "nsit add --rule x --why y --file /etc/CLAUDE.md",
    "nsit add --rule x --why y --file 'C:/Users/CLAUDE.md'",
    "nsit add --rule x --why y --file '~/CLAUDE.md'",
    "nsit add --rule x --why y --file src/app.ts",
    "nsit add --rule x --why y --fi src/app.ts",
    "nsit replace ../CLAUDE.md:3 --rule x --why y",
    "nsit update src/app.ts:3 --from a --to b",
    "nsit add --json /tmp/rule.json",
    "",
]


class OwnCall(unittest.TestCase):
    def test_one_plain_call_inside_the_project_is_allowed(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertTrue(own.own_call(command))

    def test_anything_more_gets_the_prompt(self):
        for command in REFUSED:
            with self.subTest(command=command):
                self.assertFalse(own.own_call(command))

    def test_only_nsit_means_nothing_else_runs(self):
        for command in ALLOWED + ["nsit --project /other/repo list", "nsit guard --install", "nsit --help"]:
            with self.subTest(command=command):
                self.assertTrue(own.only_nsit(command))
        for command in ("nsit list; rm -rf build", "nsit list && git push", "nsit list | head", "nsit list\nls",
                        "nsit add --rule \"$(supabase db reset)\" --why x", "./nsit list", "nsitx list", "ls"):
            with self.subTest(command=command):
                self.assertFalse(own.only_nsit(command))

    def test_a_line_continuation_is_joined_but_a_newline_splits(self):
        self.assertEqual(own.plain("nsit list \\\n  --all"), "nsit list   --all")
        self.assertIsNone(own.plain("nsit list\nls"))
        self.assertEqual(own.plain("nsit add --rule 'a\nb'"), "nsit add --rule 'a\nb'")


# What PowerShell reads as one plain call, and what it reads as more (checked with its own parser, 7 and 5.1).
PS_ALLOWED = [
    "nsit list",
    "nsit list --all 2>&1",
    "nsit list `\n  --all",
    "nsit add --rule 'Use `pnpm`; it''s $faster' --why 'a, b & c'",
    'nsit add --rule "Say `"yes`" for `$5, or ""no""" --why x',
    "nsit add --rule='Use tabs' --why x",
    "nsit retire CLAUDE.md:3 --reason 'C:\\old\\'",
]
PS_REFUSED = [
    'nsit list "\\" ; git push --force ; echo \\""',                    # a backslash escapes nothing
    "nsit list \\; git push --force",
    "nsit list `; git push",
    "nsit list 'a\u2019 ; git push --force ; echo \u2018b'",                # a curly quote ends a string too
    'nsit list "a\u201d ; git push --force ; echo \u201cb"',
    'nsit list "$(git push --force)"',
    "nsit list $(git push)", "nsit list {git push}", "nsit list; ls", "nsit list\rls", "nsit list & ls",
    'nsit add --why x --rule "x"--project=C:/other',                     # two arguments, not one
    "nsit add --why x --rule x,--project,C:/other",                      # a list: an argument each
    "nsit add --why x --rule 'x','--project','C:/other'",
    "nsit --% list ' | git push '",                                      # quotes mean something else after it
    'nsit add --rule x --why y --file "`u{2e}`u{2e}/CLAUDE.md"',         # ../CLAUDE.md
    "nsit list @x",
    "nsit add --rule x --why y -- --project=C:/other",                   # PowerShell takes the -- away
    "nsit list -f.md", "nsit list -f:x", "nsit list ]--project=C:/other",                                # split, or a parameter of its own
    "nsit list a\u00a0--project=C:/other", "nsit list a\x0b--project=C:/other", "nsit list a\x0c--project=C:/other",
    "nsit list 'open",
]


class PowerShellCall(unittest.TestCase):
    """The PowerShell tool's command is judged by PowerShell's quoting, not Bash's."""

    def test_one_plain_call_is_allowed(self):
        for command in PS_ALLOWED:
            with self.subTest(command=ascii(command)):
                self.assertTrue(own.only_nsit(command, "PowerShell"))
                self.assertTrue(own.own_call(command, tool="PowerShell"))

    def test_anything_more_is_not(self):
        for command in PS_REFUSED:
            with self.subTest(command=ascii(command)):
                self.assertFalse(own.only_nsit(command, "PowerShell"))
                self.assertFalse(own.own_call(command, tool="PowerShell"))
                self.assertTrue(own.chained_nsit(command, "PowerShell"))

    def test_the_words_are_the_arguments_nsit_gets(self):
        self.assertEqual(own._words("nsit add --rule 'it''s' --why \"a `\"b`\" \"\"c\"\"\" --file=x.md", "PowerShell"),
                         ["nsit", "add", "--rule", "it's", "--why", 'a "b" "c"', "--file=x.md"])

    def test_what_stays_in_the_project_is_still_asked(self):
        for command in REFUSED:
            if command.startswith("nsit "):
                with self.subTest(command=command):
                    self.assertFalse(own.own_call(command, tool="PowerShell"))


class OwnCallHook(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Project\n")

    def tearDown(self):
        self.p.cleanup()

    def test_the_words_a_call_quotes_are_no_break(self):
        self.p.run("add", "--rule", "Never force push.", "--why", "It loses work", "--tool", "Bash",
                   "--pattern", r"\bgit\s+push\b.*--force", "--block-first")
        add = "nsit add --why x --rule 'Use `x`, never $(git push --force)'"
        for tool in ("Bash", "PowerShell"):
            for command in (add + "; ls", "ls; " + add + " 2>&1", "ls && " + add + " --on 'Bash:git push --force'"):
                with self.subTest(tool=tool, command=command):
                    out = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": command},
                                      permission_mode="bypassPermissions")
                    self.assertNotEqual((out or {}).get("hookSpecificOutput", {}).get("permissionDecision"), "deny")

    def test_nothing_hides_from_a_block_behind_an_nsit_call(self):
        self.p.run("add", "--rule", "Never force push.", "--why", "It loses work", "--tool", "Bash",
                  "--pattern", r"\bgit\s+push\b.*--force", "--block-first")
        hidden = [("PowerShell", 'nsit list "\\" ; git push --force ; echo \\""'),
                  ("PowerShell", "nsit list 'a\u2019 ; git push --force ; echo \u2018b'"),
                  ("PowerShell", 'nsit list "$(git push --force)"'),
                  ("PowerShell", "nsit list 'don''t' ; git push --force ; echo 'x'"),
                  ("PowerShell", "echo 'a\u2019 ; git push --force ; echo \u2018b'"),
                  ("PowerShell", "nsit list # don't\ngit push --force # '"),
                  ("PowerShell", "nsit list @'\ndon't\n'@\ngit push --force; echo 'x'"),
                  ("Bash", "nsit list; bash -c 'git push --force'"),
                  ("Bash", "nsit list && git 'push' '--force'"),
                  ("Bash", "nsit list 2>&1; eval 'git push --force'"),
                  ("PowerShell", "nsit list; iex 'git push --force'"),
                  ("PowerShell", "nsit list; & 'git' push --force"),
                  ("PowerShell", "nsit list; pwsh -c 'git push --force'"),
                  ("PowerShell", 'git push "origin"`\r\n  --force'),
                  ("PowerShell", 'git push "origin"`\n  --force'),
                  ("PowerShell", "echo a'b'`\r\ngit push --force"),
                  ("Bash", "nsit list `git 'push' --force`"),
                  ("Bash", "nsit list `bash -c 'git push --force'`"),
                  ("PowerShell", "nsit --% list ' | git push --force '"),
                  ("PowerShell", "nsit list a`\r\ngit 'push' --force"),
                  ("PowerShell", "echo a`\n#b; git push --force"),
                  ("PowerShell", "echo a`\r\ngit push --force"),
                  ("PowerShell", "echo a `\r\n  b; git push --force"),
                  ("PowerShell", "echo a@'\n' ; git push --force ; echo 'b'"),
                  ("PowerShell", "echo @' \ndon't\n'@ ; git push --force ; echo 'x'"),
                  ("Bash", "nsit list # don't\ngit push --force # '"),
                  ("Bash", "nsit list $'a\\'' ; git push --force ; echo 'b'"),
                  ("Bash", "nsit list <<EOF\ndon't\nEOF\ngit push --force; echo 'x'"),
                  ("Bash", """nsit list "don't"; git push --force; echo "can't\""""),
                  ("Bash", 'nsit list "$(git push --force)"'),
                  ("Bash", 'nsit list "`git push --force`"')]
        for tool, command in hidden:
            for mode in ("default", "bypassPermissions"):  # there a chained call isn't refused, but the block holds
                with self.subTest(tool=tool, command=ascii(command), mode=mode):
                    out = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": command}, permission_mode=mode)
                    self.assertEqual((out or {}).get("hookSpecificOutput", {}).get("permissionDecision"), "deny")

    def bash(self, command):
        return self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})

    def test_the_hook_allows_its_own_call(self):
        spec = self.bash("nsit add --rule 'Use pnpm' --why 'lockfile'")["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "allow")
        self.assertIn("never-say-it-twice", spec["permissionDecisionReason"])

    def test_other_commands_are_left_to_claude_code(self):
        for command in ("nsit --project /tmp list", "nsit guard --install", "npm test", "./nsit list",
                        'git commit -m "docs: nsit list; nsit add"', "grep -n 'nsit add' README.md",
                        "echo 'run nsit list && ls'"):
            with self.subTest(command=command):
                self.assertIsNone(self.bash(command))  # no output at all: the normal permission flow

    def test_a_chained_call_is_refused_at_once_with_how_to_rerun_it(self):
        for command in ("nsit list; ls", "nsit list && git status", "cd src && nsit list", "nsit list | head",
                        "nsit list > rules.txt", "nsit list\nnsit show r1",
                        "nsit retire r1 --reason 'merged' && mkdir -p supabase/functions",
                        "nsit add --json - <<'EOF'\n{\"rule\": \"Use pnpm\"}\nEOF",
                        "nsit add --rule \"Use `pnpm`\" --why x", "nsit add --rule \"$(cat notes.txt)\" --why x",
                        "for r in r1 r2; do nsit show $r; done", "git status; nsit list"):
            with self.subTest(command=command):
                spec = self.bash(command)["hookSpecificOutput"]
                self.assertEqual(spec["permissionDecision"], "deny")
                self.assertIn("Run the nsit command on its own", spec["permissionDecisionReason"])

    def test_the_refusal_comes_before_the_rules(self):
        # Nothing in a refused call runs, so no rule may count it as a break or spend its one hold on it.
        with mock.patch.object(hooks, "rules_before") as rules:
            spec = self.bash("nsit list && supabase db reset")["hookSpecificOutput"]
        rules.assert_not_called()
        self.assertEqual(spec["permissionDecision"], "deny")
        self.assertIn("Run the nsit command on its own", spec["permissionDecisionReason"])

    def test_plan_and_bypass_modes_keep_their_own_flow_for_a_chained_call(self):
        for mode in ("plan", "bypassPermissions"):
            with self.subTest(mode=mode):
                self.assertIsNone(self.p.hook("PreToolUse", tool_name="Bash", permission_mode=mode,
                                              tool_input={"command": "nsit list && git status"}))
        out = self.p.hook("PreToolUse", tool_name="Bash", permission_mode="acceptEdits",
                          tool_input={"command": "nsit list && git status"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_help_and_a_wrong_flag_run_without_a_prompt(self):
        for command in ("nsit --help", "nsit add --help", "nsit", "nsit add 'x' --reason y"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command)["hookSpecificOutput"]["permissionDecision"], "allow")
        code, out, err = self.p.run("add", "Never force-install", "--reason", "peer conflicts")
        self.assertEqual(code, 2)
        self.assertIn("--rule", err)  # the usage names the right flags
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/records"))  # and nothing was written

    def test_other_tools_are_untouched(self):
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Read", tool_input={"file_path": "nsit list"}))

    def test_a_note_for_the_call_is_kept_beside_the_allow(self):
        note = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "a folder rule"}}
        with mock.patch.object(hooks, "rules_before", return_value=note):
            spec = self.bash("nsit list")["hookSpecificOutput"]
        self.assertEqual((spec["permissionDecision"], spec["additionalContext"]), ("allow", "a folder rule"))

    def test_a_call_a_rule_blocks_stays_blocked(self):
        deny = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": "a rule holds it"}}
        with mock.patch.object(hooks, "rules_before", return_value=deny):
            self.assertEqual(self.bash("nsit list"), deny)

    def test_plan_mode_gets_the_normal_flow(self):
        out = self.p.hook("PreToolUse", tool_name="Bash", permission_mode="plan",
                          tool_input={"command": "nsit add --rule 'Use pnpm' --why 'lockfile'"})
        self.assertIsNone(out)  # nothing is written in plan mode without the person's say
        out = self.p.hook("PreToolUse", tool_name="Bash", permission_mode="default",
                          tool_input={"command": "nsit list"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_the_person_sees_each_rule_an_own_call_keeps(self):
        command = "nsit add --rule 'Use pnpm, never npm' --why 'the lockfile is pnpm-lock.yaml'"
        self.p.run("add", "--rule", "Use pnpm, never npm", "--why", "the lockfile is pnpm-lock.yaml")
        out = self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": command})
        self.assertIn('Added r1', out["systemMessage"])
        self.assertIn('"Use pnpm, never npm."', out["systemMessage"])
        self.assertIn("nsit retire", out["systemMessage"])
        self.assertIsNone(self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": command}))  # shown once

    def test_a_look_up_shows_nothing(self):
        self.p.run("list")
        self.p.run("--dry-run", "add", "--rule", "Use pnpm", "--why", "lockfile")
        self.assertIsNone(self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "nsit list"}))

    def test_a_kept_rule_still_blocks_a_command_that_is_not_nsit(self):
        self.p.run("add", "--force", "--rule", "Never run npm install", "--why", "the lockfile is pnpm",
                   "--pattern", "^npm install", "--block-first")
        spec = self.bash("npm install left-pad")["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
