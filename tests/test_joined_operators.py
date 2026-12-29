"""The shell reads `);` as two operators, so a blocked command right after it is a command of its own."""

import unittest

from tests.helpers import Project
from nsit import moved, shell


class Reading(unittest.TestCase):
    def test_what_follows_a_joined_operator_is_its_own_command(self):
        for line in ("(echo a);npm install --force", "(cd app && ls)&&npm install --force", "(ls)||npm install --force",
                     "(ls)|npm install --force", "(ls)&npm install --force", "echo $((1+2));npm install --force",
                     "echo $((1 + (2*3)));npm install --force", "echo a;(npm install --force)",
                     "((n=1));npm install --force", "files=();npm install --force", "(ls)>log;npm install --force",
                     "((echo a);npm install --force)", "diff <(npm install --force) b", "echo $(ls $(pwd));npm install --force",
                     "N=$((1+1)) npm install --force", "case $x in a) ls;;b) npm install --force;;esac"):
            with self.subTest(line=line):
                self.assertIn("npm install --force", shell.simple_commands(line))
                self.assertEqual(shell.matches("^npm install --force", line), "npm install --force")

    def test_quoted_brackets_do_not_hide_what_stands_between_them(self):
        for line in ("echo '$((';npm install --force;echo '))'", 'echo "$((" ; npm install --force ; echo "))"',
                     "echo \\$\\(\\(;npm install --force;echo \\)\\)", "echo $((;npm install --force;echo ))"):
            with self.subTest(line=line):
                self.assertEqual(shell.matches("^npm install --force", line), "npm install --force")
        self.assertIn(("gen/a", False), shell.written("echo '$((';touch gen/a;echo '))'"))

    def test_text_stays_text(self):
        for line in ("echo ');' npm install --force", 'echo ");" npm install --force', "echo $((1+2)) npm install --force",
                     "echo \\);npm-check", "grep -r '();npm install --force' src", "git commit -m 'x (y);npm install --force'"):
            with self.subTest(line=line):
                self.assertIsNone(shell.matches("npm install --force", line))

    def test_redirects_are_read_as_before(self):
        self.assertEqual(shell.simple_commands("npm test >out.log 2>&1;ls"), ["npm test", "ls"])
        self.assertEqual(shell.simple_commands("npm test &>>out.log|&tee x"), ["npm test", "tee x"])
        self.assertEqual(shell.written("(ls)>a.txt;ls>|b.txt;cat<c.txt>>d.txt"),
                         [("a.txt", False), ("b.txt", False), ("d.txt", False)])

    def test_what_a_later_command_writes_is_seen(self):
        for line in ("(echo a);rm -rf gen", "echo $((1+2));rm -rf gen", "files=();rm -rf gen", "(ls)&&rm -rf gen"):
            with self.subTest(line=line):
                self.assertIn(("gen", True), shell.written(line))

    def test_a_moved_path_is_looked_for_there_too(self):
        self.assertIn(["node", "scripts/seed.js"], moved._commands("echo $((1+2));node scripts/seed.js", "Bash"))

    def test_a_command_inside_a_sum_is_still_seen(self):
        line = "echo $(( $(npm install --force $(pwd)) + 1 ))"
        self.assertIsNotNone(shell.matches("npm install", line))

    def test_quoted_operators_do_not_hide_the_files(self):
        self.assertIn(("src", False), shell.written("grep -rl '();' src | xargs sed -i s/a/b/"))


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Shop\n", files={"gen/a.ts": "export {}\n"})
        self.addCleanup(self.p.cleanup)

    def decision(self, command):
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}) or {}
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision")

    def test_a_blocked_command_is_blocked_there(self):
        code, out, err = self.p.run("add", "--rule", "Never run npm install --force", "--why", "it broke the lockfile",
                                    "--tool", "Bash", "--pattern", "npm install --force", "--block-first")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(self.decision("(echo a);ls"))
        for command in ("(echo a);npm install --force", "echo $((1+2));npm install --force"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")

    def test_a_folder_left_alone_is_not_removed_there(self):
        code, out, err = self.p.run("add", "--rule", "Leave `gen/` alone", "--why", "it is generated")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.decision("rm -rf gen"), self.decision("echo $((1+2));rm -rf gen"))
        self.assertIsNotNone(self.decision("echo $((1+2));rm -rf gen"))


if __name__ == "__main__":
    unittest.main()
