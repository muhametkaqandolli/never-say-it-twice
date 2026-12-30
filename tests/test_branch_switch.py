"""A path that comes or goes with a checkout ends no rule: path-exists and path-gone are judged on the main branch."""

import os
import unittest
from unittest import mock

from tests.helpers import Project, git
from nsit import ending
from nsit.redact import Redactor


class BranchSwitch(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n\n## Notes\n\n- Keep the README short.\n",
                         files={"src/a.ts": "x\n", "legacy/old.ts": "x\n", ".gitignore": "out/\n"})
        git(self.p.root, "branch", "-M", "main")
        self.addCleanup(self.p.cleanup)

    def commit(self, message, *paths):
        for path in paths:
            self.p.write(path, "x\n")
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", message)

    def branch(self, name, *paths, start="main"):
        """A branch with these files, and back to where we were."""
        git(self.p.root, "checkout", "-q", "-b", name, start)
        self.commit("Work on " + name, *paths)
        git(self.p.root, "checkout", "-q", "main")

    def keep(self, until, rule="Call the old API from pages"):
        code, out, err = self.p.run("add", "--rule", rule, "--until", until, "--force")
        self.assertEqual(code, 0, out + err)

    def switch(self, name):
        git(self.p.root, "checkout", "-q", name)
        return self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git checkout " + name})

    def status(self):
        return self.p.index()["rules"]["r1"]["status"]

    def test_a_path_on_a_feature_branch_ends_no_rule(self):
        self.branch("feature/v2", "src/v2/index.ts")
        for until in ("path-exists:src/v2", "path-exists:src/v2/", "path-exists:src/**/index.ts", "path-exists:src/v*"):
            with self.subTest(until=until):
                self.keep(until, "Call the old API for " + until[12:].replace("*", "x"))
        for name in ("feature/v2", "main"):
            self.switch(name)
            self.p.hook("SessionStart", source="startup", session_id=name)
            self.assertEqual({r["status"] for r in self.p.index()["rules"].values()}, {"active"}, name)
        git(self.p.root, "merge", "-q", "--no-ff", "-m", "Merge v2", "feature/v2")
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git merge feature/v2"})
        self.assertEqual({r["status"] for r in self.p.index()["rules"].values()}, {"retired"})

    def test_a_path_deleted_on_a_feature_branch_ends_no_rule(self):
        git(self.p.root, "checkout", "-q", "-b", "feature/drop")
        git(self.p.root, "rm", "-q", "-r", "legacy")
        self.commit("Drop legacy")
        git(self.p.root, "checkout", "-q", "main")
        self.keep("path-gone:legacy/")
        for name in ("feature/drop", "main"):
            self.switch(name)
            self.assertEqual(self.status(), "active", name)
        git(self.p.root, "merge", "-q", "feature/drop")
        self.p.hook("SessionStart", source="startup", session_id="s2")
        self.assertEqual(self.status(), "retired")
        self.assertIn("Drop legacy", self.p.index()["rules"]["r1"]["ended"]["reason"])

    def test_a_path_that_main_never_had_is_not_gone_there(self):
        self.branch("feature/shim", "src/shim/a.ts")
        git(self.p.root, "checkout", "-q", "feature/shim")
        self.keep("path-gone:src/shim")
        self.switch("main")
        self.assertEqual(self.status(), "active")
        self.switch("feature/shim")
        git(self.p.root, "rm", "-q", "-r", "src/shim")
        self.commit("Drop the shim", "src/b.ts")
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git rm -r src/shim"})
        self.assertEqual(self.status(), "retired")  # neither branch has it now

    def test_a_waiting_rule_is_not_called_stale(self):
        git(self.p.root, "checkout", "-q", "-b", "feature/drop")
        git(self.p.root, "rm", "-q", "-r", "legacy")
        self.commit("Drop legacy")
        git(self.p.root, "checkout", "-q", "main")
        self.keep("path-gone:legacy/", "Mirror every change in `legacy/old.ts` into src/")
        self.assertIsNone(self.switch("feature/drop"))  # a hint to retire it would undo the wait
        self.assertIsNone(self.p.hook("SessionStart", source="startup", session_id="s2"))
        self.assertIn("No stale instructions found", self.p.run("check")[1])

    def test_a_waiting_rule_reads_only_the_history_since_it_was_kept(self):
        self.branch("feature/shim", "src/shim/a.ts")
        git(self.p.root, "checkout", "-q", "feature/shim")
        self.keep("path-gone:src/shim")
        git(self.p.root, "checkout", "-q", "main")
        real, logs = ending.git, []
        with mock.patch.object(ending, "git", lambda args, root: logs.append(args) or real(args, root)):
            self.assertEqual(ending.retire_ended_now(self.p.root, Redactor(self.p.root)), [])
        logs = [a for a in logs if a[0] == "log"]
        self.assertTrue(logs)
        self.assertTrue(all(any(x.endswith("..HEAD") for x in a) for a in logs), logs)

    def test_a_deletion_from_before_the_rule_does_not_count(self):
        git(self.p.root, "rm", "-q", "-r", "legacy")
        self.commit("Drop legacy")
        self.branch("feature/restore", "legacy/old.ts")
        git(self.p.root, "checkout", "-q", "feature/restore")
        self.keep("path-gone:legacy/")
        self.switch("main")
        self.assertEqual(self.status(), "active")

    def test_a_rule_kept_before_this_check_has_no_commit_to_start_from(self):
        self.branch("feature/shim", "src/shim/a.ts")
        rec = {"until": {"kind": "path-gone", "value": "src/shim"}}
        self.assertIn("only on another one", ending.waits(self.p.root, rec))
        rec["until"]["value"] = "never/there"
        self.assertIsNone(ending.waits(self.p.root, rec))

    def test_no_answer_from_git_ends_no_rule(self):
        self.commit("Add the adapter", "src/adapter.ts")
        self.keep("path-gone:src/adapter.ts")
        git(self.p.root, "checkout", "-q", "-b", "old", "HEAD~1")
        real = ending.git
        with mock.patch.object(ending, "git", lambda args, root: None if args[0] == "ls-tree" else real(args, root)):
            self.assertEqual(ending.retire_ended_now(self.p.root, Redactor(self.p.root)), [])

    def test_a_detached_checkout_ends_no_rule(self):
        self.commit("Add the adapter", "src/adapter.ts")
        self.keep("path-gone:src/adapter.ts")
        git(self.p.root, "checkout", "-q", "--detach", "HEAD~1")
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git checkout HEAD~1"})
        self.assertEqual(self.status(), "active")

    def test_main_that_moved_on_the_remote_counts(self):
        self.branch("feature/v2", "src/v2/index.ts")
        self.keep("path-exists:src/v2")
        git(self.p.root, "update-ref", "refs/remotes/origin/main", "feature/v2")  # merged there, main not pulled yet
        self.switch("feature/v2")
        self.assertEqual(self.status(), "retired")

    def test_a_file_git_ignores_is_the_same_on_every_branch(self):
        git(self.p.root, "checkout", "-q", "-b", "feature/x")
        self.keep("path-exists:out/report.txt")
        self.p.write("out/report.txt", "x\n")
        self.p.hook("PostToolUse", tool_name="Write", tool_input={"file_path": self.p.path("out/report.txt")})
        self.assertEqual(self.status(), "retired")

    def test_an_untracked_path_that_goes_away_still_ends_a_rule(self):
        self.p.write("out/lock", "x\n")
        self.keep("path-gone:out/lock")
        os.remove(self.p.path("out/lock"))
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "rm out/lock"})
        self.assertEqual(self.status(), "retired")

    def test_check_says_why_the_rule_stays(self):
        self.branch("feature/v2", "src/v2/index.ts")
        self.keep("path-exists:src/v2")
        git(self.p.root, "checkout", "-q", "feature/v2")
        code, out, err = self.p.run("check")
        self.assertIn("r1 stays: `src/v2` exists here, but not on `main` yet", out)
        self.assertNotIn("UTF-8", out)
        self.assertEqual(self.status(), "active")


if __name__ == "__main__":
    unittest.main()
