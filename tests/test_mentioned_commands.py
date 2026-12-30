"""A blocked command that a pull request, an issue or a search in the log only mentions goes through. A real run is
still stopped, also one inside such a text: in double quotes the shell runs what stands in backticks or $( )."""

import unittest

from tests.helpers import Project
from nsit import moved, shell

MENTIONS = r"""
gh pr create --title 'Ban npm install --force' --body 'We never run npm install --force'
gh pr create --title="Ban npm install --force" --body="We never run npm install --force"
gh pr create -t 'npm install --force' -b 'npm install --force'
gh pr create -dt 'npm install --force' -b='npm install --force'
gh pr new -R o/r -b 'npm install --force'
gh -R o/r pr create -b 'npm install --force'
gh pr edit 5 --body 'npm install --force'
gh pr comment 5 -b 'npm install --force'
gh pr review 5 --request-changes -b 'npm install --force'
gh pr merge 5 --squash --subject 'npm install --force' --body 'npm install --force'
gh issue create -t 'npm install --force fails' -b ''
gh issue comment 5 --body 'npm install --force'
gh release create v1 --notes 'npm install --force' -t 'npm install --force'
gh release create v1 -n 'npm install --force'
git log --grep 'npm install --force'
git log --oneline --grep='npm install --force' -5
git -C app log --grep 'npm install --force'
cd app && gh pr comment 5 -b 'npm install --force' && ls
""".strip().splitlines()

QUOTED = r"""
gh pr create --body 'We never run `npm install --force`'
gh pr create --body "We never run \`npm install --force\`"
gh pr create --body "Don't run \`npm install --force\`, it's slow"
gh pr create --body 'Not even $(npm install --force)'
git commit -m 'Ban `npm install --force`'
git commit -m "Ban \`npm install --force\`"
echo 'no `npm install --force`'
""".strip().splitlines()

RUNS = r"""
npm install --force
gh pr create --body 'x' && npm install --force
gh pr create --body x; npm install --force
gh pr view 5 --json body | npm install --force
gh pr create --body "$(npm install --force)"
gh pr create --body "`npm install --force`"
gh pr create --body "it's $(npm install --force)"
gh pr create --body "it's `npm install --force`, isn't it"
gh pr create --title 'a' --body 'b' "$(npm install --force)"
git log --grep "$(npm install --force)"
git log --grep x | xargs npm install --force
echo 'a' `npm install --force` 'b'
echo "\\`npm install --force`"
bash -c 'echo $(npm install --force)'
echo $'it\'s' `npm install --force` 'b'
eval 'x=`npm install --force`'
bash -c "echo \`npm install --force\`"
sudo bash -c "echo \"\$(npm install --force)\""
eval "echo \$(npm install --force)"
""".strip().splitlines()

HEREDOC = "gh pr create --title x --body \"$(cat <<'EOF'\nIt's here: never `npm install --force`\nEOF\n)\""


class Mentions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(claude_md="# App\n")
        cls.addClassCleanup(cls.p.cleanup)
        code, out, err = cls.p.run("add", "--rule", "Never run npm install --force", "--why", "it hides conflicts",
                                   "--pattern", r"npm\s+install\s+--force", "--block-first")
        assert code == 0, out + err

    def denied(self, command, tool="Bash"):
        out = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": command}) or {}
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"

    def test_a_text_that_mentions_it_goes_through(self):
        for command in MENTIONS + QUOTED + [HEREDOC]:
            with self.subTest(command=command):
                self.assertFalse(self.denied(command), shell.commands_of(command, both=True))
        for command in [c for c in MENTIONS if "&&" not in c]:
            with self.subTest(command=command, tool="PowerShell"):
                self.assertFalse(self.denied(command, "PowerShell"), shell.commands_of(command, "PowerShell", True))

    def test_a_real_run_is_still_stopped(self):
        for command in RUNS:
            with self.subTest(command=command):
                self.assertTrue(self.denied(command), shell.commands_of(command, both=True))
        self.assertTrue(self.denied("bash <<EOF\necho \\`npm install --force\\`\nEOF"))
        for command in ("gh pr create --body 'x'; npm install --force", 'gh pr create --body "$(npm install --force)"'):
            with self.subTest(command=command, tool="PowerShell"):
                self.assertTrue(self.denied(command, "PowerShell"))

    def test_only_the_text_is_left_out(self):
        for command, want in (
                ("gh pr create --base dev -t 'a b' -b 'c d' --draft", "gh pr create --base dev -t -b --draft"),
                ("gh pr create --body-file notes.md --title=x", "gh pr create --body-file notes.md --title="),
                ("gh pr checkout 5 -b topic", "gh pr checkout 5 -b topic"),
                ("gh run list -b main", "gh run list -b main"),
                ("gh browse -b main", "gh browse -b main"),
                ("gh pr create -Hfeat -B main", "gh pr create -Hfeat -B main"),
                ("gh pr merge 5 --admin -b", "gh pr merge 5 --admin -b"),
                ("gh", "gh"),
                ("git log --grep 'a b' --author dana", "git log --grep --author dana"),
                ("git log --grep", "git log --grep")):
            with self.subTest(command=command):
                self.assertEqual(shell.simple_commands(command), [want])

    def test_a_moved_path_or_a_failure_is_read_the_same_way(self):
        self.assertEqual(moved._commands("gh pr create --body 'see `node old.js`'", "Bash")[1:], [])
        self.assertIn(["node", "old.js"], moved._commands('echo "`node old.js`"', "Bash"))
        self.assertIn(["./old/a.ps1"], moved._commands('.\\old\\a.ps1', "PowerShell"))

    def test_a_path_a_text_mentions_is_not_written(self):
        self.assertEqual(shell.written("gh pr create --body 'then `rm src/a.js`'"), [])
        self.assertEqual(shell.written("git commit -m 'then `rm src/a.js`' && echo '$(rm src/a.js)'"), [])
        self.assertEqual(shell.written('gh pr create --body "then `rm src/a.js`"'), [("src/a.js", True)])

    def test_a_script_another_program_runs_is_still_read(self):
        for form in ("find . -exec sh -c 'echo $(%s)' \\;", "ssh host 'echo `%s`'", 'ssh host "echo \\$(%s)"',
                     "docker exec app sh -c 'echo $(%s)'", "trap 'echo $(%s)' EXIT", 'bash -c "echo \\`%s\\`"'):
            with self.subTest(form=form):
                self.assertTrue(shell.matches(r"^npm install --force", form % "npm install --force"))
                self.assertIn(("src/a.js", True), shell.written(form % "rm src/a.js"))
        self.assertIn(["node", "old.js"], moved._commands('bash -c "echo \\`node old.js\\`"', "Bash"))


if __name__ == "__main__":
    unittest.main()
