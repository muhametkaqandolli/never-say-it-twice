"""A blocked command stays blocked inside an if or a loop, behind a wrapper's options, in a script a shell reads from
a heredoc, and split over lines with a backslash."""

import unittest

from tests.helpers import Project
from nsit import moved, shell

FORCE = "npm install --force"
HIDDEN = [
    "if true; then %s; fi", "if %s; then ls; fi", "if ls; then ls; elif %s; then ls; else ls; fi", "if ls; then ls; else %s; fi",
    "for i in 1 2; do %s; done", "while read f; do %s; done", "until %s; do sleep 1; done", "if true\nthen\n  %s\nfi",
    "! %s", "if ! %s; then exit 1; fi",
    "timeout 60 %s", "timeout -s KILL -k 5 60 %s", "timeout --signal=KILL 60 %s", "timeout --signal KILL 60s %s",
    "nice -n 5 %s", "nice -5 %s", "time -p %s", "command -p %s", "exec -a x %s", "ionice -c 2 -n 7 %s", "setsid -w %s",
    "stdbuf -oL %s", "stdbuf -o L %s", "env -u CI %s", "env -C app %s", "env -i A=1 %s", "sudo -Eu bob %s",
    "sudo --user bob %s", "sudo -n -- %s", "echo a | xargs -n 1 %s", "echo a | xargs -0n 1 %s", "sudo timeout 5 nice -n 5 %s",
    "bash -lc '%s'", "bash -l -c '%s'", "bash -euo pipefail -c '%s'", "bash -c -e '%s'", "sudo bash -lc 'cd app && %s'",
    "bash <<EOF\n%s\nEOF", "bash <<'EOF'\ncd app\n%s\nEOF\nls", "bash -s -- a <<EOF\n%s\nEOF", "sudo bash -e <<-EOF\n\t%s\n\tEOF",
    "cat <<'EOF' | sh\n%s\nEOF", "cat <<EOF | tee log | bash\necho it\\'s\n%s\nEOF", "cd app && bash <<EOF\n%s\nEOF",
    "if true; then\nbash <<EOF\n%s\nEOF\nfi", "cat > a.txt <<EOF && %s\ntext\nEOF",
]
WRAPPED = ["npm install \\\n  --force", "npm \\\n install \\\r\n --force", "bash -c 'npm install \\\n --force'",
           "bash <<'EOF'\nnpm install \\\n --force\nEOF", "# a note \\\nnpm install --force",
           "echo a # it's a note \\\nnpm install --force", "ls;# 'a' \\\nnpm install --force",
           "npm install 'a #b' \\\n x || npm \\\n install --force", "bash <<EOF\n# note \\\nnpm install --force\nEOF",
           "x=$(bash <<EOF\nnpm install --force\nEOF\n)", "bash <<A\nbash <<'B'\nnpm install --force\nB\nA"]
TEXT = [
    "cat <<EOF > notes.md\n%s\nEOF", "cat <<EOF | grep x\n%s\nEOF", "python - <<EOF\n%s\nEOF", "bash run.sh <<EOF\n%s\nEOF",
    "bash -c 'cat > notes.md' <<EOF\n%s\nEOF", "cat <<EOF > a.md; bash -c ls\n%s\nEOF",
    "git commit -m \"$(cat <<'EOF'\n%s\nEOF\n)\"", "git commit -m '%s'", "git -C app commit -m '%s'", "git -c a=b grep '%s'",
    "if true; then echo '%s'; fi", "timeout 5 echo %s", "for i in 1; do grep -r '%s' docs; done", "echo a \\\n %s",
    "git commit \\\n -m '%s'", "echo if true then %s", "echo 'a # b' \\\n %s",
    "bash <<EOF\ngit commit -m \"$(cat <<'X'\n%s\nX\n)\"\nEOF", "bash <<'EOF'\ncat <<X > notes.md\nit's %s\nX\nls\nEOF",
    "bash <<EOF\n# don't\necho 'never %s'\nEOF",
]


class Reading(unittest.TestCase):
    def test_each_form_is_read_as_the_command_it_runs(self):
        for line in [form % FORCE for form in HIDDEN] + WRAPPED:
            with self.subTest(line=line):
                found = shell.matches(r"^npm\s+install\s+--force$", line)
                self.assertEqual(" ".join((found or "").split()), FORCE)

    def test_text_stays_text(self):
        for form in TEXT:
            with self.subTest(form=form):
                self.assertIsNone(shell.matches(FORCE, form % FORCE))

    def test_an_escaped_backslash_does_not_join_lines(self):
        self.assertEqual(shell.simple_commands("ls a\\\\\nnpm test"), ["ls a\\", "npm test"])

    def test_gits_own_options_do_not_hide_its_command(self):
        for line in ("git -C app push --tags", "git -c a=b -C app push --tags", "git --no-pager push --tags",
                     "git --git-dir .git --work-tree=. push --tags"):
            for tool in ("Bash", "PowerShell"):
                with self.subTest(line=line, tool=tool):
                    self.assertTrue(shell.matches(r"^git\s+push\b.*--tags", line, tool))
        self.assertTrue(shell.matches(r"^git\s+push\b.*--tags", "if true; then git -C app \\\n push --tags; fi"))
        self.assertTrue(shell.matches(r"git -C app push", "git -C app push"))  # a pattern on the options still works
        self.assertEqual(shell.simple_commands("git -C app push"), ["git -C app push"])
        self.assertIsNone(shell.matches(r"git push", "git -C push status"))

    def test_what_is_only_asked_about_does_not_run(self):
        self.assertIsNone(shell.matches(r"^npm", "command -v npm"))

    def test_the_files_written_there_are_seen(self):
        for form in HIDDEN:
            line = form % "rm -rf gen"
            with self.subTest(line=line):
                self.assertTrue({("gen", True), ("app/gen", True)} & set(shell.written(line)), shell.written(line))
        self.assertIn(("app/gen", True), shell.written("cd app && bash <<EOF\nrm -rf gen\nEOF"))
        self.assertNotIn(("gen", True), shell.written("cat <<EOF > notes.md\nrm -rf gen\nEOF"))
        self.assertEqual(shell.written("bash <<EOF\ncat <<X > notes.md\nrm -rf gen\nX\nEOF"), [("notes.md", False)])

    def test_a_moved_path_is_looked_for_there_too(self):
        for form in ("if true; then %s; fi", "timeout 60 %s", "bash -lc '%s'", "bash <<EOF\n%s\nEOF"):
            with self.subTest(form=form):
                self.assertIn(["node", "scripts/seed.js"], moved._commands(form % "node scripts/seed.js", "Bash"))
        self.assertIn(["node", "scripts/seed.js"], moved._commands("node \\\n scripts/seed.js", "Bash"))


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Shop\n", files={"gen/a.ts": "export {}\n"})
        self.addCleanup(self.p.cleanup)

    def decision(self, command):
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}) or {}
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision")

    def test_a_command_rule_and_a_folder_rule_hold(self):
        for args in (("--rule", "Never run npm install --force", "--pattern", FORCE, "--block-first"),
                     ("--rule", "Leave `gen/` alone")):
            code, out, err = self.p.run("add", *args, "--why", "it broke the build")
            self.assertEqual(code, 0, out + err)
        for form in ("if true; then %s; fi", "timeout 60 %s", "bash -lc '%s'", "bash <<EOF\n%s\nEOF"):
            for command in (FORCE, "rm -rf gen"):
                with self.subTest(form=form, command=command):
                    self.assertEqual(self.decision(form % command), "deny")
        self.assertIsNone(self.decision("git commit -m '%s'" % FORCE))
        self.assertIsNone(self.decision("if true; then cat gen/a.ts; fi"))


if __name__ == "__main__":
    unittest.main()
