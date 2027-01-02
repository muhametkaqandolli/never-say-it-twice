"""A block holds when the plugin's own bookkeeping fails: one broken record, files that can't be written, or a
folder that refuses writes. The other rules keep blocking, and the person is told."""

import contextlib
import io
import json
import os
import subprocess
import unittest
from unittest import mock

from tests.helpers import RECORDS, Project

STATE = ".claude/never-say-it-twice"


@contextlib.contextmanager
def no_writes(folder):
    """A folder in which no file can be made or replaced."""
    if os.name == "nt":
        who = "*S-1-1-0"  # everyone
        subprocess.run(["icacls", folder, "/deny", who + ":(WD,AD)"], check=True, stdout=subprocess.DEVNULL)
        try:
            yield
        finally:
            subprocess.run(["icacls", folder, "/remove:d", who], check=True, stdout=subprocess.DEVNULL)
    else:
        os.chmod(folder, 0o555)
        try:
            yield
        finally:
            os.chmod(folder, 0o755)


class KeepBlocking(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Project\n")
        self.add("Never force-push", "git push.*--force", "--block-first")
        self.add("Never reset the database", "db reset")

    def tearDown(self):
        self.p.cleanup()

    def add(self, rule, pattern, *more):
        code, out, err = self.p.run("add", "--force", "--rule", rule, "--why", "it lost work", "--tool", "Bash",
                                    "--pattern", pattern, *more)
        self.assertEqual(code, 0, out + err)

    def record(self, alias):
        return self.p.path("%s/%s.json" % (RECORDS, self.p._real[alias]))

    def bash(self, command, **more):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}, **more) or {}
        self.assertEqual(err.getvalue(), "")
        return out

    def decision(self, out):
        return (out.get("hookSpecificOutput") or {}).get("permissionDecision")

    def break_record(self, alias, text=None):
        if text is None:
            with open(self.record(alias), encoding="utf-8") as f:
                whole = f.read()
            text = "<<<<<<< HEAD\n%s=======\n%s>>>>>>> b\n" % (whole, whole)
        with open(self.record(alias), "w", encoding="utf-8") as f:
            f.write(text)
        return text

    # -- one broken record

    def test_the_other_rules_block_beside_a_broken_record(self):
        for text in (None, "{", "[]", "[" * 200000,
                     '{"status": "active", "when": 5, "scope": "x", "enforce": "x", "text": null}',
                     '{"status": "active", "enforce": {"tool": "Bash", "pattern": "git push"}}',
                     '{"status": "active", "text": "x", "source": "odd", "until": "x", "breaks": 3, '
                     '"enforce": {"tool": "Bash", "pattern": "."}}'):
            with self.subTest(text=text):
                text = self.break_record("r2", text)
                out = self.bash("git push --force")
                self.assertEqual(self.decision(out), "deny")
                self.assertIn("Never force-push", out["hookSpecificOutput"]["permissionDecisionReason"])
                with open(self.record("r2"), encoding="utf-8") as f:
                    self.assertEqual(f.read(), text)  # left for the person to put right

    def test_one_odd_value_costs_only_its_own_rule(self):
        with open(self.record("r2"), encoding="utf-8") as f:
            good = json.load(f)
        blocking = dict(good["enforce"], pattern=".", since="2026-11-01T10:00Z")
        frozen = {"tools": [{"tool": "Edit", "pattern": "("}]}
        for odd in ({"enforce": dict(blocking), "blocked": "a"}, {"enforce": dict(blocking), "breaks": [1]},
                    {"enforce": dict(blocking, since=None), "breaks": 3}, {"enforce": dict(blocking), "until": 5},
                    {"enforce": "x"}, {"scope": 5}, {"scope": frozen, "text": "Never edit `src/gen`"}, {"when": 5},
                    {"text": None}, {"source": "x"}, {"enforce": dict(blocking), "blocked": float("inf")},
                    {"enforce": dict(blocking, pattern="a{99999999999}")}):
            with self.subTest(odd=odd):
                self.break_record("r2", json.dumps(dict(good, **odd)))
                out = self.bash("git push --force")
                self.assertEqual(self.decision(out), "deny")
                self.assertIn("Never force-push", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_the_person_is_told_once_a_session(self):
        self.break_record("r2")
        said = self.bash("ls")["systemMessage"]
        self.assertIn("r2.json", said)
        self.assertIn("git conflict markers", said)
        self.assertEqual(self.bash("ls"), {})
        self.assertIn("r2.json", self.bash("ls", session_id="another")["systemMessage"])

    def test_the_session_starts_with_it(self):
        self.break_record("r2")
        out = self.p.hook("SessionStart", source="startup")
        self.assertIn("r2.json", out["systemMessage"])
        self.assertEqual(self.bash("ls"), {})  # said already

    def test_a_moment_rule_still_comes_up(self):
        code, out, err = self.p.run("add", "--force", "--rule", "Update the changelog", "--why", "readers", "--on",
                                    "Bash:npm publish")
        self.assertEqual(code, 0, out + err)
        self.break_record("r2")
        self.assertIn("changelog", json.dumps(self.bash("npm publish")))

    def test_an_old_index_that_cant_be_read(self):
        self.p.write(STATE + "/index.json", '{"rules": {')
        out = self.bash("git push --force")
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("index.json", out["systemMessage"])

    def test_nsit_still_writes_nothing_beside_it(self):
        self.break_record("r2")
        code, out, err = self.p.run("add", "--rule", "Use tabs", "--why", "the team agreed")
        self.assertNotEqual(code, 0)
        self.assertIn("git conflict markers", err)

    # -- what can't be written

    def blocks_unsaved(self):
        out = self.bash("git push --force")
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("couldn't save", out["systemMessage"])

    def test_read_only_rule_files(self):
        names = [self.record("r1"), self.record("r2"), self.p.path("CLAUDE.md")]
        for name in names:
            os.chmod(name, 0o444)
        try:
            if os.name == "nt":
                self.blocks_unsaved()
            else:  # there the folder decides, so the count is saved
                self.assertEqual(self.decision(self.bash("git push --force")), "deny")
        finally:
            for name in names:
                os.chmod(name, 0o644)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes anywhere")
    def test_a_folder_that_refuses_writes(self):
        for folder in (RECORDS, STATE + "/.state", STATE):
            with self.subTest(folder=folder), no_writes(self.p.path(folder)):
                if folder == RECORDS:
                    self.blocks_unsaved()
                else:
                    self.assertEqual(self.decision(self.bash("git push --force")), "deny")

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes anywhere")
    def test_a_break_that_cant_be_counted(self):
        with no_writes(self.p.path(RECORDS)):
            out = self.bash("db reset")
            self.assertIsNone(self.decision(out))
            self.assertIn("Never reset the database", out["hookSpecificOutput"]["additionalContext"])
            self.assertNotIn("is counted", out["hookSpecificOutput"]["additionalContext"])
            self.assertIn("couldn't save", out["systemMessage"])
        self.assertIsNone(self.decision(self.bash("db reset")))  # the first one counted
        with no_writes(self.p.path(RECORDS)):
            self.assertEqual(self.decision(self.bash("db reset")), "deny")  # the second

    def test_the_count_is_saved_when_only_the_comment_cant_be(self):
        os.chmod(self.p.path("CLAUDE.md"), 0o444)
        try:
            self.bash("db reset")
            self.assertEqual(self.decision(self.bash("db reset")), "deny")
        finally:
            os.chmod(self.p.path("CLAUDE.md"), 0o644)

    def test_a_saved_count_is_never_called_unsaved(self):
        with open(self.record("r2"), encoding="utf-8") as f:
            good = json.load(f)
        for odd in ({"source": "x"}, {"who": None, "when": None, "updates": [5]}):  # its comment can't be written
            with self.subTest(odd=odd):
                self.break_record("r2", json.dumps(dict(good, **odd)))
                out = self.bash("db reset")
                self.assertIn("is counted", out["hookSpecificOutput"]["additionalContext"])
                self.assertNotIn("systemMessage", out)
                with open(self.record("r2"), encoding="utf-8") as f:
                    self.assertEqual(len(json.load(f)["breaks"]), 1)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes anywhere")
    def test_an_old_index_that_can_be_read_but_not_converted(self):
        rule = {"text": "Never publish", "why": "x", "who": "Ana", "when": "2026-11-01T10:00Z", "status": "active",
                "place": "inline", "file": "CLAUDE.md", "scope": {"paths": [], "words": [], "tools": []},
                "source": {"kind": "prompt", "text": "x"},
                "enforce": {"tool": "Bash", "pattern": "npm publish", "since": "2026-11-01T10:00Z"}}
        self.p.write(STATE + "/index.json", json.dumps({"rules": {"r9": rule}}))
        with no_writes(self.p.path(RECORDS)):
            self.assertEqual(self.bash("ls"), {})
            out = self.bash("npm publish")
            self.assertEqual(self.decision(out), "deny")
            self.assertNotIn("can't read", out["systemMessage"])

    def test_the_note_keeps_what_another_hook_saved(self):
        from nsit import hooks, state
        from nsit.redact import Redactor
        self.break_record("r2")
        real = hooks.Redactor

        def meanwhile(root):  # another hook of the same session writes before this one has the lock
            state.save_session(root, "s", {"shown": ["r7"]}, Redactor(root))
            return real(root)
        with mock.patch("nsit.hooks.Redactor", meanwhile):
            self.assertTrue(hooks._broken_note(self.p.root, "s", {"x.json": "odd"}, False))
        self.assertEqual(state.session(self.p.root, "s"), {"shown": ["r7"], "broken": ["x.json"]})

    def test_session_state_that_cant_be_read(self):
        from nsit import util
        os.makedirs(self.p.path(STATE + "/.state/sessions/%s.json" % util.session_key("s1")))
        self.break_record("r2")
        out = self.bash("git push --force")
        self.assertEqual(self.decision(out), "deny")
        self.assertIn("r2.json", out["systemMessage"])

    def test_a_state_folder_that_is_a_file(self):
        import shutil
        shutil.rmtree(self.p.path(STATE + "/.state"), ignore_errors=True)
        self.p.write(STATE + "/.state", "")
        self.blocks_unsaved()
        self.break_record("r2")
        self.assertIn("r2.json", self.bash("git push --force")["systemMessage"])
        self.assertEqual(self.bash("ls"), {})  # it can't be noted as said, so not at every call

    def test_telling_the_person_never_costs_the_block(self):
        self.break_record("r2")
        for error in (OSError("full"), ValueError("outside"), TypeError("odd")):
            with self.subTest(error=error), mock.patch("nsit.state.save_session", side_effect=error):
                out = self.bash("git push --force")
                self.assertEqual(self.decision(out), "deny")
                self.assertIn("r2.json", out["systemMessage"])

    def test_all_well_says_nothing(self):
        self.assertEqual(self.bash("ls"), {})
        self.assertNotIn("systemMessage", self.bash("git push --force"))


if __name__ == "__main__":
    unittest.main()
