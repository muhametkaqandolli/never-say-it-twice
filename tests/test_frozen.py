"""A rule that leaves files alone ("leave src/billing alone until the redesign is merged") stops every change to
them, however the rule was kept, and stops none once it has ended."""

import os
import unittest

from tests.helpers import Project, git

from nsit import frozen as FZ
from nsit import shell

BILLING = ["src/billing/**"]
LEAVE = ["add", "--rule", "Leave src/billing alone", "--why", "the redesign rewrites it",
         "--until", "branch-merged:checkout-redesign"]


class Case(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Shop\n", files={
            "src/billing/invoice.js": "module.exports = {};\n", "src/api.js": "module.exports = {};\n",
            "src/pages/PublicBookingPage.tsx": "export {};\n"})
        git(self.p.root, "checkout", "-q", "-b", "checkout-redesign")
        self.p.write("redesign.txt", "x\n")
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", "redesign")
        git(self.p.root, "checkout", "-q", "-")

    def tearDown(self):
        self.p.cleanup()

    def add(self, *argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def call(self, tool, sid="s1", **tool_input):
        out = self.p.hook("PreToolUse", tool_name=tool, tool_input=tool_input, session_id=sid) or {}
        return out.get("hookSpecificOutput", {})

    def edit(self, path="src/billing/invoice.js", sid="s1"):
        return self.call("Edit", sid=sid, file_path=self.p.path(path), old_string="{}", new_string="{a: 1}")

    def bash(self, command, sid="s1"):
        return self.call("Bash", sid=sid, command=command)

    def assertBlocked(self, out):
        self.assertEqual(out.get("permissionDecision"), "deny", out)
        self.assertIn("blocked this call", out["permissionDecisionReason"])
        self.assertNotIn("it goes through from now on", out["permissionDecisionReason"])

    def assertFree(self, out):
        self.assertNotEqual(out.get("permissionDecision"), "deny", out)


class EveryChangeIsStopped(Case):
    def test_every_edit_in_every_session_however_the_rule_was_kept(self):
        ways = {
            "a folder": ["--paths", "src/billing/**"],
            "a folder with no glob": ["--paths", "src/billing"],
            "a folder and a path pattern": ["--paths", "src/billing/**", "--tool", "Edit", "--pattern", "src/billing/"],
            "a folder and a pattern for the wrong tool": ["--paths", "src/billing/**", "--pattern", "src/billing"],
            "only a path pattern": ["--tool", "Edit", "--pattern", "^src/billing/"],
            "a moment before an edit": ["--on", "Edit:src/billing/"],
            "no scope at all": [],
        }
        for name, scope in ways.items():
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                self.add(*(LEAVE + scope))
                for sid in ("s1", "s2"):
                    for _ in range(3):
                        out = self.edit(sid=sid)
                        self.assertBlocked(out)
                        self.assertIn("Leave src/billing alone", out["permissionDecisionReason"])
                        self.assertIn("the redesign rewrites it", out["permissionDecisionReason"])
                self.assertFree(self.edit("src/api.js"))

    def test_these_files_are_the_ones_in_the_paths(self):
        for text in ("Leave these files alone", "Don't touch these files", "Don't modify these"):
            with self.subTest(text):
                self.tearDown()
                self.setUp()
                self.add("add", "--rule", text, "--paths", "src/billing/**")
                for _ in range(3):
                    self.assertBlocked(self.edit())
                self.assertFree(self.edit("src/api.js"))

    def test_a_new_file_there_is_a_change_too(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        for _ in range(2):
            self.assertBlocked(self.call("Write", file_path=self.p.path("src/billing/new.js"), content="x"))

    def test_it_ends_with_its_branch(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        self.assertBlocked(self.edit())
        self.assertFree(self.bash("git merge checkout-redesign"))
        git(self.p.root, "merge", "-q", "--no-ff", "-m", "merge", "checkout-redesign")
        self.assertFree(self.edit())  # before any hook retired it
        self.p.hook("SessionStart", source="startup", session_id="s2")
        self.assertFree(self.edit(sid="s2"))

    def test_a_rule_kept_before_this_existed_is_held_to_as_well(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        import json
        rec = self.p.index()["rules"]["r1"]
        rec["enforce"] = None
        self.p.write(".claude/never-say-it-twice/records/r1.json", json.dumps(rec))
        for _ in range(3):
            self.assertBlocked(self.edit())

    def test_the_rule_says_where_it_is_blocked_and_add_says_how_to_narrow_it(self):
        out = self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        self.assertIn("every change", out)
        self.assertIn("nsit replace r1 --rule", out)
        self.assertIn("any change to files matching", self.p.read(self.p.index()["rules"]["r1"]["file"]))

    def test_a_folder_that_moved_takes_its_block_along(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        code, out, err = self.p.run("update", "r1", "--from", "src/billing", "--to", "src/payments")
        self.assertEqual(code, 0, out + err)
        self.assertBlocked(self.edit("src/payments/invoice.js"))
        self.assertFree(self.edit("src/billing/invoice.js"))

    def test_a_reworded_rule_that_allows_some_changes_is_a_reminder_again(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        code, out, err = self.p.run("replace", "r1", "--rule", "Add a test with every change in src/billing")
        self.assertEqual(code, 0, out + err)
        self.assertIn("held this call once", self.edit()["permissionDecisionReason"])
        self.assertFree(self.edit())


class ShellCommands(Case):
    def test_a_command_that_changes_a_file_there_is_stopped_and_one_that_reads_is_not(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        for command in (
                "sed -i 's/a/b/' src/billing/invoice.js", "echo x > src/billing/invoice.js", "echo x >>src/billing/new.js",
                "cat > src/billing/new.js <<'EOF'\nit's here\nEOF", "cat <<EOF > src/billing/new.js\nx\nEOF",
                "cd src/billing && rm invoice.js", "rm -rf src/billing", "rm -rf src", "git mv src/billing src/pay",
                "mv src/api.js src/billing/api.js", "cp src/api.js src/billing/", "echo x | tee src/billing/a.js",
                "git checkout -- src/billing/invoice.js", "npx prettier --write src/billing/invoice.js",
                "bash -c 'touch src/billing/a.js'", "find src/billing -name '*.js' -delete",
                "grep -rl foo src/billing | xargs sed -i 's/foo/bar/'", "rm '%s'" % self.p.path("src/billing/invoice.js").replace("\\", "/")):
            with self.subTest(command):
                self.assertBlocked(self.bash(command))
        for command in (
                "cat src/billing/invoice.js", "ls src/billing 2>&1 | head", "grep -rn total src/billing > /tmp/out.txt",
                "cp src/billing/invoice.js src/api2.js", "git diff src/billing", "git add src/billing", "git status",
                "echo 'rm src/billing/invoice.js'", "git commit -m 'rm src/billing'", "npm test -- src/billing",
                "touch src/api.js", "sed -n 1,5p src/billing/invoice.js", "git checkout checkout-redesign"):
            with self.subTest(command):
                self.assertFree(self.bash(command))

    def test_what_a_command_writes(self):
        paths = lambda c: [p for p, _ in shell.written(c)]
        self.assertEqual(paths("cd app && echo hi > out.txt"), ["app/out.txt"])
        self.assertEqual(paths("ls 2>/dev/null >&2"), [])
        self.assertEqual(paths("cp -r a b c/"), ["c"])
        self.assertEqual(paths("dd if=a of=b/c"), ["b/c"])
        self.assertEqual(paths("sudo rm -f 'a b/c'"), ["a b/c"])


class WhichRules(unittest.TestCase):
    """Only a rule that leaves the files themselves alone blocks every change. One that rules out some changes,
    or asks for something with them, is brought up as before."""

    def test_rules_that_leave_the_files_alone(self):
        for text in (
                "Leave src/billing alone.", "Leave the billing folder alone until the redesign is merged.",
                "Do not edit src/billing until checkout-redesign is merged.", "Don't touch billing.",
                "Never edit files in src/billing/ by hand; change the schema and run make billing.",
                "No changes to src/billing while the audit is running.", "Nobody edits src/billing on main.",
                "src/billing is off limits.", "The billing folder is frozen until v2 ships.", "Keep your hands off src/billing.",
                "Do not change anything in src/billing.", "src/billing must not be edited.", "Treat src/billing as read-only.",
                "Nothing under src/billing gets changed until Sara is back.", "Stay out of src/billing.",
                "Do not touch or refactor the billing code.", "src/billing: do not edit.", "Avoid touching src/billing for now.",
                "Keep src/billing as it is.", "Freeze src/billing until the redesign lands."):
            with self.subTest(text):
                self.assertTrue(FZ.leaves_alone(text, BILLING))
        self.assertTrue(FZ.leaves_alone("Leave the public booking page alone.", ["src/pages/PublicBookingPage.tsx"]))
        self.assertTrue(FZ.leaves_alone("Do not edit i18n.ts on master.", ["src/lib/i18n.ts"]))

    def test_these_names_the_files_or_starts_a_reason(self):
        for text in ("Leave these files alone", "Leave these alone.", "Don't touch these files", "Don't modify these",
                     "Hands off these files", "Do not edit any of these files", "Never change the code in these folders",
                     "These files are off limits", "These must not be edited", "Don't touch these files, they are generated",
                     "Don't touch these files because these are generated", "Leave these files alone until v2 ships",
                     # a reason, as before
                     "Don't edit src/billing these are generated", "Don't touch src/billing these generate the invoices"):
            with self.subTest(text):
                self.assertTrue(FZ.leaves_alone(text, BILLING))
        for text in ("Don't change these values in src/billing", "Don't touch these tests", "Don't edit, these are generated",
                     "Don't edit these files without a test", "Don't rename these functions", "Don't edit these are generated"):
            with self.subTest(text):
                self.assertFalse(FZ.leaves_alone(text, BILLING))

    def test_let_them_be_is_a_ban_and_let_them_be_something_is_not(self):
        for text in ("Let these files be", "Let src/billing be.", "Leave these be for now", "Leave these be, they are generated",
                     "Let src/billing be until v2 ships", "Leave src/billing be because Ana rewrites it"):
            with self.subTest(text):
                self.assertTrue(FZ.leaves_alone(text, BILLING))
        for text in ("Let these modules be independent of React", "Let src/billing be small", "Let these files be `strict`"):
            with self.subTest(text):
                self.assertFalse(FZ.leaves_alone(text, BILLING))

    def test_rules_that_rule_out_only_some_changes(self):
        for text in (
                "Never change src/billing without a matching test.", "Don't edit src/billing unless finance agreed.",
                "Don't change the tax rounding in src/billing.", "Keep the public API of src/billing unchanged.",
                "Never edit an applied migration; add a new one.", "Never edit src/billing. Add a new file instead.",
                "src/billing is append-only.", "Only bug fixes in src/billing.", "Do not add dependencies to src/billing.",
                "Never use console.log in src/billing.", "Don't touch src/billing except invoice.js.",
                "When you change src/billing, run the tests.", "Never delete src/billing/legacy.js.",
                "Every change to src/billing needs a test.", "Don't change src/billing before asking Sara.",
                "Files in src/billing use snake_case.", "Update the docs when src/billing changes."):
            with self.subTest(text):
                self.assertFalse(FZ.leaves_alone(text, BILLING))

    def test_a_glob_as_a_pattern(self):
        import re
        for glob, yes, no in (
                ("src/billing/**", ["src/billing/a.js", "src/billing/x/a.js"], ["src/billing2/a.js", "lib/src/billing/a.js"]),
                ("src/**/*.gen.ts", ["src/a.gen.ts", "src/x/y/a.gen.ts"], ["src/a.ts"]),
                ("./src/a.ts", ["src/a.ts"], ["src/a.tsx", "src/aXts"]),
                ("src/*.{ts,tsx}", ["src/a.ts", "src/a.tsx"], ["src/a.js", "src/x/a.ts"]),
                ("src/billing", ["src/billing/a.js", "src/billing"], ["src/billings/a.js"]),
                ("i18n.ts", ["i18n.ts", "src/lib/i18n.ts"], ["src/xi18n.ts"])):
            pattern = FZ.glob_pattern(glob)
            for path in yes:
                self.assertTrue(re.search(pattern, path), (glob, pattern, path))
            for path in no:
                self.assertFalse(re.search(pattern, path), (glob, pattern, path))


class CommitCheck(Case):
    def test_the_commit_check_holds_it_too(self):
        import subprocess
        import sys
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        self.p.write("src/billing/invoice.js", "changed\n")
        git(self.p.root, "add", "src/billing/invoice.js")
        done = subprocess.run([sys.executable, self.p.path(".claude/never-say-it-twice/guard.py")], cwd=self.p.root,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("Leave src/billing alone", done.stdout)


if __name__ == "__main__":
    unittest.main()
