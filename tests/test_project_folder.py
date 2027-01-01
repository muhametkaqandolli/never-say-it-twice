"""`nsit` and the hooks work in the same project folder, wherever in the repository the session started.

Claude Code tells the hooks which folder the session started in ($CLAUDE_PROJECT_DIR), but not the Bash tool, where
`nsit` runs. Started in a subfolder, `nsit add` kept the rule at the top of the repository, said "Added", and the hooks
looked in the subfolder and blocked nothing.
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests.helpers import Project, git

from nsit import cli, hooks, util

FILES = {"packages/api/src/db.js": "1\n", "packages/api/legacy/old.js": "1\n", "packages/api/package.json": "{}\n",
         "packages/web/src/page.js": "1\n", "docs/guide.md": "1\n", "src/top.js": "1\n"}


@contextlib.contextmanager
def started_in(folder, project_dir=None):
    """The current folder, and what Claude Code sets for a hook (None: nothing, as in the Bash tool)."""
    old = os.getcwd()
    with mock.patch.dict(os.environ):
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        if project_dir:
            os.environ["CLAUDE_PROJECT_DIR"] = project_dir
        os.chdir(folder)
        try:
            yield
        finally:
            os.chdir(old)


class Folder(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Monorepo\n", files=FILES)
        self.addCleanup(self.p.cleanup)
        self.api = self.p.path("packages/api")

    def nsit(self, *argv, at=None):
        """`nsit` as the Bash tool runs it: from a folder, with no project named."""
        out = io.StringIO()
        with started_in(at or self.api), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def hook(self, event, start=None, cwd=None, **payload):
        """A hook of a session that started in a folder, and may have moved to another."""
        start = start or self.api
        out = io.StringIO()
        payload = dict({"session_id": "s1", "cwd": cwd or start, "hook_event_name": event}, **payload)
        with started_in(cwd or start, project_dir=start):
            self.assertEqual(hooks.main([event], stdin=io.StringIO(json.dumps(payload)), stdout=out), 0)
        return json.loads(out.getvalue() or "{}")

    def before(self, tool, sid="s1", start=None, cwd=None, **tool_input):
        out = self.hook("PreToolUse", session_id=sid, start=start, cwd=cwd, tool_name=tool, tool_input=tool_input)
        return out.get("hookSpecificOutput") or {}

    def paths(self):
        return [r["scope"]["paths"] for r in self.p.index()["rules"].values()]

    # ---------- one folder ----------

    def test_a_rule_kept_in_a_subfolder_session_blocks_there(self):
        code, out = self.nsit("add", "--rule", "Never run terraform destroy", "--why", "it wiped staging",
                              "--pattern", "terraform destroy", "--block-first")
        self.assertEqual(code, 0, out)
        for start in (self.api, self.p.root, self.p.path("packages/web")):  # any session of this repository
            self.assertEqual(self.before("Bash", start=start, command="terraform destroy").get("permissionDecision"), "deny")
        self.assertFalse(os.path.exists(os.path.join(self.api, ".claude")))  # one store, at the top

    def test_a_draft_saved_by_the_hook_is_found_by_nsit(self):
        self.hook("UserPromptSubmit", prompt="from now on every release gets a git tag")
        code, out = self.nsit("keep", "d1", "--why", "we lost track of versions")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.hook("Stop", stop_hook_active=False), {})

    def test_a_session_that_moved_to_another_folder_keeps_its_rules(self):
        self.nsit("add", "--rule", "Never run terraform destroy", "--why", "x", "--pattern", "terraform destroy", "--block-first")
        self.assertEqual(self.before("Bash", cwd=self.p.path("docs"), command="terraform destroy").get("permissionDecision"), "deny")

    def test_outside_git_the_folder_the_session_started_in_counts(self):
        plain = tempfile.mkdtemp(prefix="nsit-plain-")
        self.addCleanup(shutil.rmtree, plain, True)
        os.makedirs(os.path.join(plain, "sub"))
        with started_in(plain, project_dir=os.path.join(plain, "sub")):
            self.assertEqual(util.project_root(), os.path.join(plain, "sub"))
        code, out = self.nsit("add", "--rule", "Use tabs", "--why", "x", at=plain)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isfile(os.path.join(plain, "CLAUDE.md")))

    def test_a_worktree_is_a_project_of_its_own(self):
        tree = self.p.path("trees/feat")
        git(self.p.root, "worktree", "add", "-q", "-b", "feat", tree)
        with started_in(os.path.join(tree, "packages", "api")):
            self.assertEqual(os.path.realpath(util.project_root()), os.path.realpath(tree))

    def test_a_repository_in_the_home_folder_is_not_the_project_of_all_below_it(self):
        # Some people keep their settings files in git with the whole home folder as the repository.
        with mock.patch.object(util, "_home", lambda: self.p.root):
            with started_in(self.api):
                self.assertEqual(os.path.realpath(util.project_root()), os.path.realpath(self.api))
            with started_in(self.p.root):
                self.assertEqual(os.path.realpath(util.project_root()), os.path.realpath(self.p.root))

    def test_a_folder_named_with_project_is_taken_as_given(self):
        with started_in(self.p.root):
            self.assertEqual(util.project_root(self.api), os.path.abspath(self.api))

    def test_a_project_folder_that_is_gone_falls_back_to_the_current_one(self):
        with started_in(self.api, project_dir=self.p.path("gone")):
            self.assertEqual(os.path.realpath(util.project_root()), os.path.realpath(self.p.root))

    # ---------- paths named from that folder ----------

    def test_paths_given_from_the_subfolder_cover_its_files(self):
        code, out = self.nsit("add", "--rule", "Leave the old exports alone", "--why", "v2 replaces them",
                              "--paths", "legacy/**,./src/**")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.paths(), [["packages/api/legacy/**", "packages/api/src/**"]])
        self.assertIn("packages/api/legacy/**", out)
        edit = {"file_path": os.path.join(self.api, "legacy", "old.js"), "old_string": "1", "new_string": "2"}
        self.assertEqual(self.before("Edit", **edit).get("permissionDecision"), "deny")

    def test_every_way_to_name_a_path_from_the_subfolder(self):
        for typed, kept in (
                ("legacy/new.js", ["packages/api/legacy/new.js"]),  # its folder is there, the file not yet
                ("legacy/new/**", ["packages/api/legacy/new/**"]),
                ("{legacy,packages}/**", ["packages/api/legacy/**", "packages/**"]),
                ("legacy/*.{js,ts}", ["packages/api/legacy/*.js", "packages/api/legacy/*.ts"]),
                ("**/*.{js,ts}", ["**/*.{js,ts}"]),
                ("./**", ["packages/api/**"]), (".", ["packages/api"]), ("./src/**", ["packages/api/src/**"]),
                ("../web/src/**", ["packages/web/src/**"]), ("../../src/**", ["src/**"]),
                ("src/db.js", ["packages/api/src/db.js"]), ("src/top.js", ["src/top.js"])):  # only one of the two src/ has it
            with self.subTest(typed):
                p = Project(claude_md="# Monorepo\n", files=FILES)
                self.addCleanup(p.cleanup)
                self.p, self.api = p, p.path("packages/api")
                code, out = self.nsit("add", "--rule", "Keep it short", "--why", "x", "--paths", typed)
                self.assertEqual(code, 0, out)
                self.assertEqual(self.paths(), [kept])

    def test_a_folder_that_is_here_and_at_the_top_is_asked_about(self):
        # The plugin's own ready-made commands name project paths, and a person in a subfolder means the files there.
        for typed in ("src/new.js", "src/new/**", "{legacy,src}/**", "src/**"):  # also for what is not there yet
            code, out = self.nsit("add", "--rule", "Keep it short", "--why", "x", "--paths", typed)
            self.assertEqual(code, 2, typed + ": " + out)
        self.assertEqual(self.paths(), [])
        self.assertIn("'./src/**' for packages/api/src/**", out)
        self.assertIn("'../../src/**' for src/**", out)

    def test_a_rule_whose_words_name_a_folder_here_blocks_there(self):
        edit = {"file_path": os.path.join(self.api, "legacy", "old.js"), "old_string": "1", "new_string": "2"}
        code, out = self.nsit("add", "--rule", "Don't touch `legacy/`", "--why", "v2 replaces it")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.paths(), [["packages/api/legacy/"]])
        self.assertEqual(self.before("Edit", **edit).get("permissionDecision"), "deny")
        code, out = self.nsit("add", "--rule", "Leave src/ alone", "--why", "x", "--force")
        self.assertEqual(code, 2, out)
        self.assertIn("in --rule, './src/'", out)  # not --paths: that would be all the rule covers
        code, out = self.nsit("add", "--rule", "Leave docs/ alone", "--why", "x", "--force")  # only at the top: as before
        self.assertEqual(code, 0, out)
        self.assertIn([], self.paths())
        edit["file_path"] = self.p.path("docs/guide.md")
        self.assertEqual(self.before("Edit", **edit).get("permissionDecision"), "deny")

    def test_a_rule_that_names_files_here_and_elsewhere_blocks_them_all(self):
        for said, blocked in (
                ("legacy/ or docs/", ("packages/api/legacy/old.js", "docs/guide.md")),
                ("legacy/ or package.json", ("packages/api/legacy/old.js", "packages/api/package.json", "packages/web/package.json")),
                ("`legacy/**`", ("packages/api/legacy/old.js",)),
                ("legacy/new.js", ("packages/api/legacy/new.js",)),
                ("./docs/", ("docs/guide.md",)),  # only at the top, so that is the one
                ("legacy/ or ./docs/", ("packages/api/legacy/old.js", "docs/guide.md")),
                ("./packages/api/legacy/", ("packages/api/legacy/old.js",)),
                ("./tsconfig*.json", ("packages/api/tsconfig.json",)),  # not the one in packages/web
                ("legacy/ or ./tsconfig*.json", ("packages/api/legacy/old.js", "packages/api/tsconfig.json")),
                ("./generated/", ("packages/api/generated/a.js",)),  # nowhere yet
                ("./legacy/new.js", ("packages/api/legacy/new.js",)),
                ("legacy/ or ./src/", ("packages/api/legacy/old.js", "packages/api/src/db.js")),
                ("./src/ or ../../src/", ("packages/api/src/db.js", "src/top.js"))):
            with self.subTest(said):
                self.p = Project(claude_md="# Monorepo\n", files=dict(FILES, **{"packages/web/package.json": "{}\n", "packages/web/tsconfig.json": "{}\n",
                                                                                "packages/api/tsconfig.json": "{}\n"}))
                self.addCleanup(self.p.cleanup)
                self.api = self.p.path("packages/api")
                code, out = self.nsit("add", "--rule", "Don't touch " + said, "--why", "x", "--force")
                self.assertEqual(code, 0, out)
                for path in blocked:
                    edit = {"file_path": self.p.path(path), "old_string": "1", "new_string": "2"}
                    self.assertEqual(self.before("Edit", sid=path, **edit).get("permissionDecision"), "deny", path)
                for path in ("packages/web/src/page.js", "packages/web/tsconfig.json"):
                    edit["file_path"] = self.p.path(path)
                    self.assertNotEqual(self.before("Edit", sid=path, **edit).get("permissionDecision"), "deny", path)

    def test_the_chosen_file_is_not_dropped_in_silence(self):
        code, out = self.nsit("add", "--rule", "Don't touch legacy/", "--why", "x", "--file", "CLAUDE.md")
        self.assertEqual(code, 2, out)
        self.assertIn("packages/api/legacy/", out)
        self.assertEqual(self.paths(), [])
        code, out = self.nsit("add", "--rule", "Don't touch packages/api/legacy/", "--why", "x", "--file", "CLAUDE.md")
        self.assertEqual(code, 0, out)  # what the refusal says to do
        self.assertIn("to CLAUDE.md", out)
        edit = {"file_path": os.path.join(self.api, "legacy", "old.js"), "old_string": "1", "new_string": "2"}
        self.assertEqual(self.before("Edit", **edit).get("permissionDecision"), "deny")

    def test_a_folder_the_person_names_is_the_one_where_the_session_started(self):
        for start, paths in ((self.api, "'packages/api/src/**'"), (self.p.root, "'src/**'")):
            out = self.hook("UserPromptSubmit", session_id=paths, start=start, cwd=self.api,
                            prompt="hands off src/ until the v2 branch is merged")
            self.assertIn("--paths " + paths, out["hookSpecificOutput"]["additionalContext"])
        code, out = self.nsit("keep", "d1", "--rule", "Leave src/ alone", "--paths", "packages/api/src/**")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.paths(), [["packages/api/src/**"]])

    def test_paths_given_from_the_top_stay(self):
        for paths in ("packages/api/legacy/**", "docs/guide.md", "**/*.ts", "new/**"):
            with self.subTest(paths):
                code, out = self.nsit("add", "--rule", "Keep %s short" % paths, "--why", "x", "--paths", paths, "--force")
                self.assertEqual(code, 0, out)
                self.assertIn([paths], self.paths())

    def test_from_the_top_nothing_changes(self):
        code, out = self.nsit("add", "--rule", "Keep it short", "--why", "x", "--paths", "src/**", at=self.p.root)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.paths(), [["src/**"]])

    def test_a_folder_rule_comes_up_for_a_command_run_in_the_subfolder(self):
        self.nsit("add", "--rule", "Old exports are read by the v1 app", "--why", "x", "--paths", "packages/api/legacy/**")
        for n, command in enumerate(("cat legacy/old.js", "grep -rn x legacy", "cat ../api/legacy/old.js",
                                     "cat ./legacy/old.js")):
            with self.subTest(command):
                note = self.before("Bash", sid="n%d" % n, command=command).get("additionalContext", "")
                self.assertIn("v1 app", note)
        self.assertEqual(self.before("Bash", sid="other", cwd=self.p.path("packages/web"), command="cat legacy/old.js"), {})
        folder = os.path.join(self.api, "legacy")
        for n, start in enumerate((self.api, self.p.root)):  # a whole path, also after Claude moved to the subfolder
            for tool in ("Grep", "Glob"):
                note = self.before(tool, sid="%s%d" % (tool, n), start=start, cwd=self.api, pattern="x", path=folder)
                self.assertIn("v1 app", note.get("additionalContext", ""))
        self.assertIn("v1 app", self.before("Grep", sid="grep", pattern="x", path="legacy").get("additionalContext", ""))

    def test_a_command_that_names_project_paths_still_brings_a_rule_up(self):
        self.nsit("add", "--rule", "The guide is for new people", "--why", "x", "--paths", "docs/**", at=self.p.root)
        for n, command in enumerate(("cd ../.. && cat docs/guide.md", "cd ../.. && grep -rn x docs",
                                     "git show HEAD:docs/guide.md")):
            with self.subTest(command):
                note = self.before("Bash", sid="n%d" % n, start=self.p.root, cwd=self.api, command=command)
                self.assertIn("new people", note.get("additionalContext", ""))


if __name__ == "__main__":
    unittest.main()
