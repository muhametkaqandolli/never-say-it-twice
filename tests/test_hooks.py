import io
import json
import os
import shutil
import subprocess
import unittest

from tests.helpers import ROOT, Project

from nsit import hooks

PLUGIN = os.path.join(ROOT, "solution")
EVENTS = ["SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop"]
# Tool events that run only for the tools their handler works with (each hook is a fresh Python).
MATCHERS = {"PostToolUse": "Bash|PowerShell|Write|NotebookEdit", "PostToolUseFailure": "Bash|PowerShell"}


class HooksConfig(unittest.TestCase):
    def test_hooks_json_shape(self):
        with open(os.path.join(PLUGIN, "hooks", "hooks.json"), encoding="utf-8") as f:
            config = json.load(f)
        self.assertIn("hooks", config)
        self.assertEqual(sorted(config["hooks"]), sorted(EVENTS))
        for event, groups in config["hooks"].items():
            for group in groups:
                self.assertEqual(group.get("matcher"), MATCHERS.get(event), event)
                for h in group["hooks"]:
                    self.assertEqual(h["type"], "command")
                    # A line for the shell, the path quoted. Not `sh` spawned directly with `args`: on Windows sh
                    # is not on PATH outside Git Bash, so that form ran no hook at all ("Executable not found").
                    self.assertEqual(h["command"], 'sh "${CLAUDE_PLUGIN_ROOT}/scripts/nsit-hook" %s' % event)
                    self.assertNotIn("args", h)
                    self.assertLessEqual(h["timeout"], 15)
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, "scripts", "nsit-hook")))

    def test_scripts_have_lf_endings(self):
        for rel in ("bin/nsit", "scripts/nsit-hook"):
            with open(os.path.join(PLUGIN, *rel.split("/")), "rb") as f:
                self.assertNotIn(b"\r\n", f.read(), rel)

    def test_each_matcher_covers_the_tools_its_handler_uses(self):
        import re
        for tool in ("Bash", "PowerShell", "Write", "NotebookEdit"):
            self.assertTrue(re.fullmatch(MATCHERS["PostToolUse"], tool))
        for tool in ("Bash", "PowerShell"):
            self.assertTrue(re.fullmatch(MATCHERS["PostToolUseFailure"], tool))
        for tool in ("Read", "Grep", "Glob", "Edit", "Task", "WebFetch"):
            self.assertIsNone(re.fullmatch(MATCHERS["PostToolUse"], tool))

    def test_only_the_cli_is_on_claudes_path(self):
        # Claude Code puts a plugin's bin/ on the Bash and PowerShell tools' PATH (seen live), so keep it to `nsit`:
        # the sh script for Bash, and nsit.ps1, which PowerShell picks for `nsit` on Windows.
        self.assertEqual(sorted(os.listdir(os.path.join(PLUGIN, "bin"))), ["nsit", "nsit.ps1"])


class HookEntry(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n")

    def tearDown(self):
        self.p.cleanup()

    def run_hook(self, event, payload, env_project=True):
        """Run a hook from inside the temp project, so a fallback to the current folder lands there, not in this repo."""
        out = io.StringIO()
        old_env, old_cwd = os.environ.pop("CLAUDE_PROJECT_DIR", None), os.getcwd()
        if env_project:
            os.environ["CLAUDE_PROJECT_DIR"] = self.p.root
        os.chdir(self.p.root)
        try:
            code = hooks.main([event], stdin=io.StringIO(payload), stdout=out)
        finally:
            os.chdir(old_cwd)
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
            if old_env is not None:
                os.environ["CLAUDE_PROJECT_DIR"] = old_env
        return code, out.getvalue()

    def test_an_empty_payload_writes_nothing(self):
        for event in EVENTS:
            for payload in ("", "not json", "{}"):
                self.assertEqual(self.run_hook(event, payload, env_project=False), (0, ""))
        self.assertFalse(self.p.exists(".claude"))

    def test_every_event_exits_zero_with_json_or_nothing(self):
        for event in EVENTS + ["SomethingNew"]:
            for payload in ("", "not json", json.dumps({"cwd": self.p.root, "hook_event_name": event})):
                with self.subTest(event=event, payload=payload[:10]):
                    code, out = self.run_hook(event, payload)
                    self.assertEqual(code, 0)
                    if out.strip():
                        json.loads(out)

    def test_a_crashing_handler_never_breaks_the_session(self):
        original = hooks.HANDLERS["Stop"]
        hooks.HANDLERS["Stop"] = lambda data, root: 1 / 0
        try:
            code, out = self.run_hook("Stop", json.dumps({"hook_event_name": "Stop", "cwd": self.p.root}))
        finally:
            hooks.HANDLERS["Stop"] = original
        self.assertEqual((code, out), (0, ""))


@unittest.skipUnless(shutil.which("sh"), "needs sh (Git Bash's on Windows)")
class Wrappers(unittest.TestCase):
    def test_cli_wrapper_runs_from_anywhere(self):
        p = Project(claude_md="# Demo\n")
        try:
            out = subprocess.run(["sh", os.path.join(PLUGIN, "bin", "nsit"), "--project", p.root, "list"],
                                 cwd="/", stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("No rules kept yet.", out.stdout)
        finally:
            p.cleanup()

    def test_hook_wrapper(self):
        out = subprocess.run(["sh", os.path.join(PLUGIN, "scripts", "nsit-hook"), "Stop"], input="{}",
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_hook_wrapper_without_python3_warns_once_and_never_blocks(self):
        import tempfile
        bindir = tempfile.mkdtemp(prefix="nsit-nopython-")
        for tool in ("dirname", "cat"):  # a PATH with the basics but no python3
            os.symlink(shutil.which(tool), os.path.join(bindir, tool))
        env = {"PATH": bindir}
        sh = shutil.which("sh")
        self.addCleanup(shutil.rmtree, bindir, True)
        for event, expect in (("SessionStart", "no Python 3.8 or newer was found"), ("PreToolUse", "")):
            out = subprocess.run([sh, os.path.join(PLUGIN, "scripts", "nsit-hook"), event], input="{}", env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            if expect:
                self.assertIn(expect, json.loads(out.stdout)["systemMessage"])
            else:
                self.assertEqual(out.stdout, "")


    def test_a_python3_that_only_prints_how_to_install_python_is_passed_over(self):
        # Windows' Microsoft Store stand-in for python3 prints this and exits: the next name that runs is used.
        import sys
        import tempfile
        bindir = tempfile.mkdtemp(prefix="nsit-storepython-")
        self.addCleanup(shutil.rmtree, bindir, True)
        tried = os.path.join(bindir, "tried")
        stubs = {
            "python3": '#!/bin/sh\necho x >> "%s"\necho "Python was not found; run without arguments to install '
                       'from the Microsoft Store" >&2\nexit 49\n' % tried.replace("\\", "/"),
            "python": '#!/bin/sh\nexec "%s" "$@"\n' % sys.executable,
        }
        for name, text in stubs.items():
            with open(os.path.join(bindir, name), "w", newline="\n") as f:
                f.write(text)
            os.chmod(os.path.join(bindir, name), 0o755)
        tools = os.path.dirname(shutil.which("dirname"))
        env = dict(os.environ, PATH=bindir + os.pathsep + tools, OS="Windows_NT")  # where the stand-in exists
        for script, args, expect in (("scripts/nsit-hook", ["SessionStart"], ""),
                                     ("bin/nsit", ["--help"], "usage: nsit")):
            out = subprocess.run([shutil.which("sh"), os.path.join(PLUGIN, *script.split("/"))] + args, input="{}",
                                 env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotIn("no Python", out.stdout + out.stderr)
            self.assertIn(expect, out.stdout)
        with open(tried) as f:
            self.assertEqual(len(f.read().split()), 2)  # tried each time, never used

    def hook_with_stubs(self, stubs, folder="bin"):
        """Run a PreToolUse hook as on Windows with these stand-ins for Python. Each logs its name when it starts.
        Returns (the names started, in order, the event the last one read)."""
        import tempfile
        top = tempfile.mkdtemp(prefix="nsit-stubs-")
        self.addCleanup(shutil.rmtree, top, True)
        bindir = os.path.join(top, folder)
        os.makedirs(bindir)
        log, event = (os.path.join(top, n).replace("\\", "/") for n in ("log", "event"))
        for name, body in stubs.items():
            with open(os.path.join(bindir, name), "w", newline="\n") as f:
                f.write('#!/bin/sh\necho %s >> "%s"\n%s\n' % (name, log, body.replace("EVENT", event)))
            os.chmod(os.path.join(bindir, name), 0o755)
        env = dict(os.environ, PATH=bindir + os.pathsep + os.path.dirname(shutil.which("dirname")), OS="Windows_NT")
        env.pop("LOCALAPPDATA", None)  # so the launcher looks along PATH for the Store's folder
        out = subprocess.run([shutil.which("sh"), os.path.join(PLUGIN, "scripts", "nsit-hook"), "PreToolUse"],
                             input='{"a": 1}', env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        with open(log) as f, open(event) as g:
            return f.read().split(), g.read()

    TAKES = 'case "$*" in *hook*PreToolUse) cat > "EVENT" ;; esac'  # a Python that works

    def test_a_working_python_is_started_once(self):
        # Every tool call waits for this, and each start costs about 100 ms on Windows.
        self.assertEqual(self.hook_with_stubs({"python3": self.TAKES, "python": self.TAKES}),
                         (["python3"], '{"a": 1}'))

    def test_a_python_too_old_leaves_the_event_for_the_next(self):
        self.assertEqual(self.hook_with_stubs({"python3": "exit 1", "python": self.TAKES}),
                         (["python3", "python"], '{"a": 1}'))

    def test_a_python_from_the_store_folder_gets_a_trial_run_first(self):
        self.assertEqual(self.hook_with_stubs({"python3": self.TAKES}, folder="WindowsApps"),
                         (["python3", "python3"], '{"a": 1}'))

    def test_a_plugin_that_fails_to_load_is_not_taken_for_a_missing_python(self):
        import tempfile
        top = tempfile.mkdtemp(prefix="nsit-broken-")
        self.addCleanup(shutil.rmtree, top, True)
        plugin = os.path.join(top, "plugin")
        shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(plugin, "nsit", "hooks.py"), "w") as f:
            f.write("raise ImportError('half an update')\n")
        for system in ("Windows_NT", ""):
            out = subprocess.run([shutil.which("sh"), os.path.join(plugin, "scripts", "nsit-hook"), "SessionStart"],
                                 input='{"a": 1}', env=dict(os.environ, OS=system), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual((out.returncode, out.stdout), (0, ""), out.stderr)
            self.assertEqual(out.stderr.count("half an update"), 1, out.stderr)  # said once: no other Python tried


class Loading(unittest.TestCase):
    def test_a_tool_call_in_a_project_with_no_rules_loads_no_heavy_module(self):
        # The secret filter alone takes longer to load than the rest of the hook on Windows.
        import sys
        p = Project(claude_md="# Demo\n")
        self.addCleanup(p.cleanup)
        code = ("import io, sys; sys.path.insert(0, sys.argv[1]); from nsit import hooks; "
                "hooks.main(['PreToolUse'], stdin=io.StringIO(sys.argv[2]), stdout=io.StringIO()); "
                "print(sorted({'nsit.redact', 'nsit.spoken', 'nsit.rules', 'nsit.guard', 'subprocess', 'secrets'}"
                " & set(sys.modules)))")
        for tool, given in (("Read", {"file_path": "a.md"}), ("Bash", {"command": "git status"})):
            payload = json.dumps({"session_id": "s", "cwd": p.root, "tool_name": tool, "tool_input": given})
            out = subprocess.run([sys.executable, "-I", "-c", code, PLUGIN, payload], cwd=p.root,
                                 env=dict(os.environ, CLAUDE_PROJECT_DIR=p.root), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(out.stdout.strip(), "[]", out.stderr)


if __name__ == "__main__":
    unittest.main()
