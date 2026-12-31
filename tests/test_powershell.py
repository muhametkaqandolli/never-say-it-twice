"""Windows: the same blocks and lessons through Claude Code's PowerShell tool as through Bash (q11).

A block that PowerShell can walk around is worse than none, because people would trust it. So every rule kept
for a command is checked against what PowerShell would run, however the command is spelled: an alias, the full
cmdlet name, the call operator, backticks, Invoke-Expression, -EncodedCommand, cmd /c or wsl."""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests.helpers import ROOT, Project
from tests.test_frozen import LEAVE, Case as FrozenCase

from nsit import failures as F
from nsit import pwsh
from nsit import shell
from nsit import util

CLAUDE_MD = "# Demo\n\n## Commands\n\n- `npm run dev` starts the app.\n"
NO_RESET = ["add", "--rule", "Never run supabase db reset here", "--why", "it wipes the shared dev database",
            "--pattern", r"supabase\s+db\s+reset", "--block-first"]
NO_FORCE = ["add", "--rule", "Never force-push", "--why", "it rewrites the shared history",
            "--pattern", r"\bgit\s+push\b.*(--force|-f\b)", "--block-first"]


def encoded(command):
    return base64.b64encode(command.encode("utf-16-le")).decode()


class Reader(unittest.TestCase):
    """What PowerShell runs, as the same simple commands shell.py reads from Bash."""

    def runs(self, command):
        return pwsh.simple_commands(command)

    def test_a_backtick_joins_the_next_line_only_where_a_word_has_ended(self):
        """Behind a closed quote or bracket or a member it does. In the middle of a word it takes one character, so a
        Windows line end still ends the command there (checked with PowerShell's own parser, 7 and 5.1)."""
        for end in ("\r\n", "\n"):
            for word in ("'a'", '"a"', "$(a)", "(a)", "@(a)", "'a','b'", "a,'b'", "a,$(b)", "a,", "'a',", "-m:", "-m:'b'", "$x.y", "$x[0]", "$x.y()",
                         "(a).b", "'a'.b", "@'\nq\n'@"):
                with self.subTest(word=word, end=end):
                    self.assertTrue(shell.matches(r"^git push .*--force$", "git push %s`%s  --force" % (word, end), "PowerShell"))
        for word in ("a", "$x", "a,b", "a$(b)", "$(a)b", "a'b'", "'a'b", "--m='b'", "$x/y", "-Force"):
            with self.subTest(word=word):
                self.assertIn("git push", shell.commands_of("echo %s`\r\ngit push" % word, "PowerShell"))

    def test_each_disguise_is_read_through(self):
        for command in (
                "git push --force",
                "g`it pu`sh --force",                                  # backtick escapes
                "git push `\n  --force",                               # a line continuation
                "& 'C:\\Program Files\\Git\\cmd\\git.exe' push --force",  # the call operator and a full path
                "& git.exe push --force", "GIT push --force",
                "iex 'git push --force'", "Invoke-Expression -Command \"git push --force\"",
                "$c = 'git push --force'; iex $c", "$c='git push --force'; Invoke-Expression $c",
                "'git push --force' | iex", "\"git push --force\" | Invoke-Expression",
                "$g = 'C:\\Program Files\\Git\\cmd\\git.exe'; & $g push --force",
                "pwsh -NoProfile -c \"git push --force\"", "powershell.exe -Command git push --force",
                "powershell -enc " + encoded("git push --force"), "pwsh -e " + encoded("git push --force"),
                "powershell -NoP -NonI -ExecutionPolicy Bypass -EncodedCommand " + encoded("iex 'git push --force'"),
                "cmd /c \"git push --force\"", "cmd.exe /c git status & git push --force",
                "wsl -d Ubuntu -e git push --force", "wsl bash -c \"git push --force\"", "wsl \"git push --force\"",
                "bash -c 'git push --force'",
                "Start-Process git -ArgumentList 'push --force'", "Start-Process -FilePath git -ArgumentList push,--force -Wait",
                "saps git push,--force", "sudo git push --force",
                "if ($true) { git push --force }", "Get-ChildItem | ForEach-Object { git push --force }",
                "$r = git push --force", "$(git push --force)", "Write-Output \"pushed: $(git push --force)\"",
                "@\"\n$(git push --force)\n\"@ | Out-Null", "git status; git push --force", "git status && git push --force",
                "git status || git push --force", "git fetch | Out-Null; git push --force 2>&1 | Out-String"):
            with self.subTest(command):
                self.assertIn("git push --force", self.runs(command))

    def test_cmdlets_and_aliases_read_as_the_unix_command_they_are(self):
        cases = {
            "Remove-Item -Recurse -Force .\\src": "rm -rf ./src", "ri src -r -fo": "rm -rf src", "del x.txt": "rm x.txt",
            "rm -Recurse node_modules": "rm -r node_modules", "rmdir dist -Force -Recurse": "rm -rf dist",
            "Remove-Item -LiteralPath 'a b' -Recurse:$false": "rm a b", "Move-Item -Path a -Destination b": "mv a b",
            "Rename-Item old.txt new.txt": "mv old.txt new.txt", "Copy-Item a.txt -Destination out\\": "cp a.txt out/",
            "gc .env": "cat .env", "Get-ChildItem src": "ls src", "New-Item -ItemType Directory out": "mkdir out",
            "ni notes.txt": "touch notes.txt", "[IO.File]::Delete('C:\\p\\x.txt')": "rm C:/p/x.txt",
            "& .\\node_modules\\.bin\\supabase.cmd db reset": "supabase db reset",
        }
        for command, expect in cases.items():
            with self.subTest(command):
                self.assertEqual(self.runs(command), [expect])

    def test_a_cmdlet_is_also_listed_by_its_full_name_for_matching(self):
        self.assertEqual(pwsh.simple_commands("ri src -r -fo", both=True), ["rm -rf src", "Remove-Item src -Recurse -Force"])
        self.assertTrue(shell.matches(r"Remove-Item.*-Recurse", "rm -r -fo src", "PowerShell"))
        self.assertTrue(shell.matches(r"\brm\s+-rf\b", "Remove-Item -Force -Recurse src", "PowerShell"))
        self.assertTrue(shell.matches(r"Stop-Process", "Stop-Process -Name node -Force", "PowerShell"))

    def test_text_that_is_only_data_runs_nothing(self):
        for command in (
                "'git push --force'", "$x = 'git push --force'", "Write-Output 'git push --force'",
                "Write-Host \"git push --force\"", "echo 'git push --force'", "# git push --force",
                "<# git push\n --force #>", "@'\ngit push --force\n'@", "git commit -m 'git push --force later'",
                "Select-String -Pattern 'git push --force' -Path notes.md", "sls 'git push --force' notes.md",
                "Set-Content -Path notes.md -Value 'git push --force'", "'git push --force' | Set-Content notes.md",
                "$notes = @('git push --force')", "\"`$(git push --force)\""):
            with self.subTest(command):
                found = self.runs(command)
                self.assertIsNotNone(found)
                self.assertFalse([c for c in found if "push" in c], found)

    def test_a_command_it_cant_read_is_none_so_the_raw_command_is_matched(self):
        for command in ("git push 'unclosed", "git push (unclosed", "powershell -enc not-base64!", "git push }"):
            with self.subTest(command):
                self.assertIsNone(self.runs(command))
        self.assertTrue(shell.matches(r"git\s+push", "git push 'unclosed", "PowerShell"))

    def test_bash_reads_a_windows_shell_it_starts(self):
        for command in ("powershell.exe -Command \"git push --force\"", "pwsh -c 'git push --force'",
                        "cmd //c 'git push --force'", "/c/Program\\ Files/Git/cmd/git.exe push --force",
                        "wsl.exe -e git push --force", "powershell -enc " + encoded("git push --force")):
            with self.subTest(command):
                self.assertIn("git push --force", shell.simple_commands(command))


class Written(unittest.TestCase):
    def paths(self, command):
        return pwsh.written(command)

    def test_what_a_command_changes(self):
        cases = {
            "Remove-Item -Recurse -Force .\\src": [("src", True)], "del src\\a.js": [("src/a.js", True)],
            "cd app; Set-Content -Path x.txt -Value hi": [("app/x.txt", False)],
            "Move-Item -Path a -Destination b": [("a", True), ("b", False)],
            "Rename-Item src\\old.txt new.txt": [("src/old.txt", True), ("src/new.txt", False)],
            "Copy-Item a.txt -Destination out\\": [("out", False)], "'hi' > out.txt": [("out.txt", False)],
            "git status *> log.txt": [("log.txt", False)], "Get-Content a.txt | Out-File b.txt": [("b.txt", False)],
            "New-Item -Path lib -Name x.py": [("lib/x.py", False)], "Add-Content -Path log.txt -Value x": [("log.txt", False)],
            "[IO.Directory]::Delete('C:\\p\\src', $true)": [("C:/p/src", True)],
            "[System.IO.File]::WriteAllText('a.txt', 'x')": [("a.txt", False)],
            "pwsh -c \"Remove-Item src -Recurse\"": [("src", True)], "wsl rm -rf src": [("src", True)],
            "Push-Location src; Clear-Content log.txt": [("src/log.txt", False)],
            "git checkout -- src": [("src", False)], "Start-Process git -ArgumentList 'checkout -- src'": [("src", False)],
            "Get-Content a.txt; git status; Select-String x src": [], "git status 2>&1 | Out-Null": [],
            "Write-Output 'Remove-Item src'": [],
        }
        for command, expect in cases.items():
            with self.subTest(command):
                self.assertEqual(self.paths(command), expect)

    def test_bash_reads_what_powershell_changes(self):
        self.assertEqual(shell.written("powershell.exe -Command \"Remove-Item -Recurse src\""), [("src", True)])
        self.assertEqual(shell.writes("Remove-Item src", "PowerShell"), [("src", True)])


class Blocks(unittest.TestCase):
    """A rule kept for a Bash command blocks it through the PowerShell tool too, however it is spelled."""

    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        for argv in (NO_RESET, NO_FORCE):
            code, out, err = self.p.run(*argv)
            self.assertEqual(code, 0, out + err)

    def tearDown(self):
        self.p.cleanup()

    def decision(self, command, tool="PowerShell"):
        out = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": command})
        return ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision")

    def test_stopped_however_it_is_written(self):
        for command in (
                "supabase db reset", "npx supabase db reset", "& .\\node_modules\\.bin\\supabase.cmd db reset",
                "s`upabase db reset", "iex 'supabase db reset'", "$c = 'supabase db reset'; iex $c",
                "'supabase db reset' | Invoke-Expression", "pwsh -c 'supabase db reset'",
                "powershell -EncodedCommand " + encoded("supabase db reset"), "cmd /c supabase db reset",
                "wsl -e supabase db reset", "Start-Process supabase -ArgumentList 'db reset' -Wait",
                "Set-Location supabase; supabase db reset", "git push origin main --force",
                "& 'C:\\Program Files\\Git\\cmd\\git.exe' push -f", "g`it push --force-with-lease"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")

    def test_data_that_names_it_goes_through(self):
        for command in ("git commit -m 'docs: never run supabase db reset'", "Write-Output 'supabase db reset wipes it'",
                        "Select-String -Pattern 'supabase db reset' -Path docs\\*.md", "supabase migration up",
                        "'supabase db reset' | Set-Content notes.md", "git push origin main"):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(command))

    def test_a_rule_written_for_powershell_holds_in_bash_and_powershell(self):
        code, out, err = self.p.run("add", "--rule", "Never delete the uploads folder", "--why", "it has the only copies",
                                    "--tool", "PowerShell", "--pattern", r"Remove-Item\s+.*uploads", "--block-first")
        self.assertEqual(code, 0, out + err)
        for command in ("Remove-Item -Recurse uploads", "ri uploads -r", "del .\\uploads\\a.png"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")
        self.assertEqual(self.decision("powershell -c 'Remove-Item uploads'", tool="Bash"), "deny")

    def test_the_second_break_of_a_reminder_rule_is_blocked_in_either_shell(self):
        code, out, err = self.p.run("add", "--rule", "Use pnpm, not npm install", "--why", "the lockfile is pnpm's",
                                    "--pattern", r"\bnpm\s+(install|i)\b", "--force")
        self.assertEqual(code, 0, out + err)
        self.assertNotEqual(self.decision("npm install left-pad", tool="Bash"), "deny")
        self.assertEqual(self.decision("& npm.cmd i left-pad"), "deny")


class FrozenFolders(FrozenCase):
    def ps(self, command, sid="s1"):
        return self.call("PowerShell", sid=sid, command=command)

    def test_a_powershell_command_that_changes_a_file_there_is_stopped_and_one_that_reads_is_not(self):
        self.add(*(LEAVE + ["--paths", "src/billing/**"]))
        for command in (
                "Set-Content -Path src\\billing\\invoice.js -Value x", "'x' > src\\billing\\invoice.js",
                "Remove-Item -Recurse -Force src\\billing", "ri src -r", "del src\\billing\\invoice.js",
                "Move-Item src\\api.js src\\billing\\api.js", "Copy-Item src\\api.js -Destination src\\billing\\",
                "cd src\\billing; Clear-Content invoice.js", "New-Item -Path src\\billing -Name new.js",
                "Rename-Item src\\billing\\invoice.js bill.js", "git checkout -- src/billing/invoice.js",
                "pwsh -c 'Remove-Item src/billing/invoice.js'", "Get-Content src\\api.js | Out-File src\\billing\\a.js",
                "[IO.File]::WriteAllText('%s', 'x')" % self.p.path("src/billing/invoice.js")):
            with self.subTest(command):
                self.assertBlocked(self.ps(command))
        for command in (
                "Get-Content src\\billing\\invoice.js", "gci src\\billing", "Select-String total src\\billing\\*.js",
                "Copy-Item src\\billing\\invoice.js src\\api2.js", "git diff src/billing", "git status",
                "Write-Output 'Remove-Item src\\billing'", "Set-Content -Path src\\api.js -Value x"):
            with self.subTest(command):
                self.assertFree(self.ps(command))


class Lessons(unittest.TestCase):
    """A failure through PowerShell is kept and learned from as one through Bash is."""

    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def saved(self):
        if not self.p.exists(F.FAILURES):
            return []
        with open(self.p.path(F.FAILURES), encoding="utf-8") as f:
            return json.load(f)["items"]

    def test_a_failed_powershell_command_is_kept_and_its_fix_remembered(self):
        error = "npm error Missing script: \"build:web\""
        out = self.p.hook("PostToolUseFailure", tool_name="PowerShell", tool_input={"command": "npm run build:web"},
                          error=error)
        self.assertIn("f1", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.saved()[0]["tool"], "PowerShell")
        self.p.hook("PostToolUse", tool_name="PowerShell", tool_input={"command": "npm run build"}, tool_response={})
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("npm run build", out["reason"])

    def test_a_look_that_found_nothing_is_no_lesson(self):
        self.p.hook("PostToolUseFailure", tool_name="PowerShell", tool_input={"command": "Get-Content .env.local"},
                    error="Get-Content: Cannot find path because it does not exist.")
        self.p.hook("PostToolUseFailure", tool_name="PowerShell", tool_input={"command": "gci src\\missing"},
                    error="Get-ChildItem: Cannot find path because it does not exist.")
        self.assertTrue(all(F.no_lesson(item) for item in self.saved()), self.saved())

    def test_a_moment_rule_comes_up_before_a_push_through_powershell(self):
        code, out, err = self.p.run("add", "--rule", "Run npm run lint and npm run test before pushing",
                                    "--why", "a red CI build blocks the whole team", "--on", "Bash:\\bgit\\s+push\\b")
        self.assertEqual(code, 0, out + err)
        out = self.p.hook("PreToolUse", tool_name="PowerShell",
                          tool_input={"command": "& 'C:\\Program Files\\Git\\cmd\\git.exe' push origin main"})
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "deny")
        self.assertIn("npm run lint", spec["permissionDecisionReason"])


POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")


@unittest.skipUnless(os.name == "nt" and POWERSHELL, "needs PowerShell on Windows")
class Launcher(unittest.TestCase):
    """`nsit` in the PowerShell tool runs bin/nsit.ps1, which hands each argument to Python as it was given.
    Without it, PowerShell opened the sh script as a document: `nsit drop d1` printed nothing and did nothing."""

    def test_powershell_picks_the_script_and_every_character_arrives(self):
        p = Project(claude_md="# Demo\n")
        self.addCleanup(p.cleanup)
        bindir = os.path.join(ROOT, "solution", "bin")
        script = ("$env:PATH = '%s;' + $env:PATH; (Get-Command nsit).Source; "
                  "nsit --project '%s' add --rule 'Run lint & tests, 100%% sure: say \"yes\"' --why 'x&y %%PATH%% a<b>c^d' "
                  "--pattern '\\bnpm\\s+(install|i)\\b' --block-first; exit $LASTEXITCODE") % (bindir, p.root)
        out = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(out.stdout.splitlines()[0].endswith("nsit.ps1"), out.stdout)
        claude_md = p.read("CLAUDE.md")
        self.assertIn('Run lint & tests, 100% sure: say "yes"', claude_md)
        self.assertIn("x&y %PATH% a<b>c^d", claude_md)
        rules = p.index()["rules"]
        self.assertEqual([r["enforce"]["pattern"] for r in rules.values()], [r"\bnpm\s+(install|i)\b"])

    def test_each_value_arrives_whole_in_every_powershell(self):
        """Windows PowerShell 5.1 splits a value with a quote in it (`x" --project "y` became three arguments), and
        drops an empty one, unless the launcher writes it out for it."""
        folder = tempfile.mkdtemp(prefix="nsit-ps-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        os.makedirs(os.path.join(folder, "bin"))
        os.makedirs(os.path.join(folder, "nsit"))
        shutil.copy(os.path.join(ROOT, "solution", "bin", "nsit.ps1"), os.path.join(folder, "bin"))
        with open(os.path.join(folder, "nsit", "__main__.py"), "w") as f:
            f.write("import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
        values = ['x" --project "C:\\other', 'say "yes please" now', "ends in \\", "a b\\", 'a\\\\"b c', '"', "", "plain",
                  '" "', "%PATH% & | <x>", 'tab\there', '\\"']
        launcher = "& '%s' " % os.path.join(folder, "bin", "nsit.ps1")
        script = "; ".join(launcher + given for given in (
            " ".join("'%s'" % v.replace("'", "''") for v in values), "list", "", "add --why 1.10 007 1kb"))
        arrive = [values, ["list"], [], ["add", "--why", "1.10", "007", "1kb"]]
        for shell_ in [x for x in (shutil.which("pwsh"), shutil.which("powershell")) if x]:
            with self.subTest(shell_):
                out = subprocess.run([shell_, "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand",
                                      base64.b64encode(script.encode("utf-16-le")).decode()],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
                self.assertEqual([json.loads(x) for x in out.stdout.splitlines()], arrive, out.stderr)


class Lock(unittest.TestCase):
    """The state lock holds on Windows too: hooks of parallel tool calls run at the same time there."""

    def test_a_second_process_waits_for_the_lock(self):
        p = Project()
        self.addCleanup(p.cleanup)
        marker = p.path("taken")
        code = ("import sys; sys.path.insert(0, %r); from nsit import util\n"
                "with util.locked(%r):\n    open(%r, 'w').close()\n") % (os.path.join(ROOT, "solution"), p.root, marker)
        with util.locked(p.root):
            other = subprocess.Popen([sys.executable, "-c", code])
            time.sleep(1.5)
            self.assertFalse(os.path.exists(marker), "the other process took a lock this one holds")
        self.assertEqual(other.wait(timeout=30), 0)
        self.assertTrue(os.path.exists(marker))

if __name__ == "__main__":
    unittest.main()
