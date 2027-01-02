"""A plain folder that holds repositories: a rule is kept in the repository it is about, and holds there.

Started in such a folder, `nsit add --paths 'api/legacy/**'` kept the rule in the outer folder, where a session started
in api never sees it, and took `--until branch-merged:feat` with no git there that could ever say so.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock

from tests.helpers import git
from tests.test_project_folder import started_in

from nsit import cli, hooks, nested, util
from nsit import places as P
from nsit import rules as R

NO_PUSH = ("add", "--rule", "Never force-push", "--why", "it lost work", "--pattern", r"push.*--force", "--block-first")


def repo(folder, files):
    os.makedirs(folder)
    git(folder, "init", "-q", "-b", "main")
    for key, value in (("user.name", "Test Person"), ("user.email", "test@localhost"), ("core.autocrlf", "false")):
        git(folder, "config", key, value)
    for path in files:
        full = os.path.join(folder, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write("1\n")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "init")


class Layout(unittest.TestCase):
    def setUp(self):
        self.outer = os.path.realpath(tempfile.mkdtemp(prefix="nsit-outer-"))
        self.addCleanup(shutil.rmtree, self.outer, True)
        self.api, self.web = os.path.join(self.outer, "api"), os.path.join(self.outer, "web")
        repo(self.api, ["legacy/old.js", "src/db.js"])
        repo(self.web, ["src/page.js"])
        os.makedirs(os.path.join(self.outer, "notes"))
        git(self.api, "branch", "feat")

    def nsit(self, *argv, at=None):
        out = io.StringIO()
        with started_in(at or self.outer), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def hook(self, event, start=None, cwd=None, sid="s1", **payload):
        start = start or self.outer
        out = io.StringIO()
        payload = dict({"session_id": sid, "cwd": cwd or start, "hook_event_name": event}, **payload)
        with started_in(cwd or start, project_dir=start):
            self.assertEqual(hooks.main([event], stdin=io.StringIO(json.dumps(payload)), stdout=out), 0)
        return json.loads(out.getvalue() or "{}")

    def before(self, tool, start=None, cwd=None, sid="s1", mode=None, **tool_input):
        out = self.hook("PreToolUse", start, cwd, sid, tool_name=tool, tool_input=tool_input, permission_mode=mode)
        return out.get("hookSpecificOutput") or {}

    def edit(self, path, **more):
        return self.before("Edit", file_path=os.path.join(self.outer, *path.split("/")), old_string="1", new_string="2", **more)

    def rules(self, root):
        return list(R.Index(root, P.Files(root)).active())

    def keep(self, *argv, at=None):
        code, out = self.nsit(*argv, at=at)
        self.assertEqual(code, 0, out)
        return out

    # ---------- an end nothing can check ----------

    def test_an_end_git_must_tell_is_warned_about_outside_git(self):
        for end, there in (("branch-merged:feat", True), ("branch-merged:nowhere", False), ("tag:v9", False)):
            with self.subTest(end):
                out = self.keep("add", "--rule", "Keep %s short" % end, "--why", "x", "--until", end, "--force")
                self.assertIn("no git repository", out)
                self.assertEqual("api" in out.split("Note:", 1)[1], there, out)
        self.assertEqual(len(self.rules(self.outer)), 3)  # a warning: the rule is kept

    def test_an_end_that_can_be_checked_is_not_warned_about(self):
        for at, end in ((self.outer, "path-exists:notes/done"), (self.outer, "date:2999-01-01"), (self.api, "branch-merged:feat")):
            with self.subTest(end):
                self.assertNotIn("no git repository", self.keep("add", "--rule", "Keep it short", "--why", "x", "--until", end, at=at))

    # ---------- kept in the repository it is about ----------

    def test_a_rule_on_one_repository_is_kept_there(self):
        out = self.keep("add", "--rule", "Old exports are read by v1", "--why", "x",
                        "--paths", "api/legacy/**,./api/src/*.js", "--until", "branch-merged:feat")
        rec, = self.rules(self.api)
        self.assertEqual(rec["scope"]["paths"], ["legacy/**", "src/*.js"])
        self.assertTrue(rec["until"]["base"])
        self.assertEqual(self.rules(self.outer), [])
        self.assertIn("api", out)
        self.assertNotIn("no git repository", out)

    def test_a_rule_whose_words_name_one_repository_is_kept_there_and_blocks(self):
        self.keep("add", "--rule", "Don't touch `api/legacy/`", "--why", "v2 replaces it")
        rec, = self.rules(self.api)
        self.assertEqual(rec["scope"]["paths"], ["legacy/"])
        for start in (self.outer, self.api):
            self.assertEqual(self.edit("api/legacy/old.js", start=start).get("permissionDecision"), "deny")
        self.assertNotEqual(self.edit("api/src/db.js").get("permissionDecision"), "deny")

    def test_a_rule_on_the_whole_repository(self):
        for paths in ("api", "api/", "api/**"):
            with self.subTest(paths):
                self.keep("add", "--rule", "Leave it alone", "--why", "x", "--paths", paths, "--force")
                self.assertEqual(self.rules(self.api)[-1]["scope"]["paths"], ["**"])
        self.assertEqual(self.edit("api/src/db.js").get("permissionDecision"), "deny")
        self.assertNotEqual(self.edit("web/src/page.js").get("permissionDecision"), "deny")

    def test_what_is_not_about_one_repository_stays_in_the_outer_folder(self):
        for paths in ("api/src/**,web/src/**", "{api,web}/src/**", "notes/**", "**/*.js", "api/src/**,notes/**", "*/src/**", "../x/**"):
            with self.subTest(paths):
                self.keep("add", "--rule", "Keep it short", "--why", "x", "--paths", paths, "--force")
        self.assertEqual(len(self.rules(self.outer)), 7)
        self.assertEqual(self.rules(self.api) + self.rules(self.web), [])

    def test_an_end_that_names_a_path_moves_with_the_rule(self):
        self.keep("add", "--rule", "Keep it short", "--why", "x", "--paths", "api/src/**", "--until", "path-gone:api/legacy")
        rec, = self.rules(self.api)
        self.assertEqual(rec["until"]["value"], "legacy")
        self.assertIn("legacy", rec["until"]["text"])
        self.keep("add", "--rule", "Say it well", "--why", "x", "--paths", "api/src/**", "--until", "path-exists:web/v2")
        self.assertEqual(len(self.rules(self.outer)), 1)  # only the outer folder sees that end

    def test_a_pattern_on_paths_keeps_the_rule_where_it_was_written(self):
        self.keep("add", "--rule", "No new files", "--why", "x", "--paths", "api/src/**", "--tool", "Edit", "--pattern", "^api/src/")
        self.keep("add", "--rule", "Ask Dana", "--why", "x", "--paths", "api/src/**", "--on", "Edit:^api/src/", "--force")
        self.assertEqual(len(self.rules(self.outer)), 2)
        self.keep("add", "--rule", "No console.log", "--why", "x", "--paths", "api/src/**", "--content", "console[.]log", "--force")
        self.keep("add", "--rule", "Never push api/src by hand", "--why", "x", "--paths", "api/src/**", "--pattern", "git push", "--force")
        self.assertEqual(len(self.rules(self.api)), 2)

    def test_a_named_project_or_file_is_taken_as_given(self):
        self.keep("--project", self.outer, "add", "--rule", "Keep it short", "--why", "x", "--paths", "api/src/**")
        self.keep("add", "--rule", "Say hello", "--why", "x", "--file", "CLAUDE.md")
        self.assertEqual(len(self.rules(self.outer)), 2)
        self.assertEqual(self.rules(self.api), [])

    def test_a_repository_inside_a_repository_changes_nothing(self):
        lib = os.path.join(self.api, "vendor", "lib")
        repo(lib, ["a.js"])
        self.keep("add", "--rule", "Don't touch vendor/lib/", "--why", "not ours", "--paths", "vendor/lib/**", at=self.api)
        self.assertEqual(self.rules(lib), [])  # the team of the outer one shares it
        self.assertEqual(self.edit("api/vendor/lib/a.js", start=self.api).get("permissionDecision"), "deny")

    def test_a_dry_run_writes_nothing(self):
        self.keep("--dry-run", "add", "--rule", "Keep it short", "--why", "x", "--paths", "api/src/**")
        self.assertFalse(os.path.exists(os.path.join(self.api, ".claude")))

    def test_a_link_out_of_the_folder_is_not_followed(self):
        away = os.path.realpath(tempfile.mkdtemp(prefix="nsit-away-"))
        self.addCleanup(shutil.rmtree, away, True)
        lib = os.path.join(away, "lib")
        repo(lib, ["src/a.js"])
        try:
            os.symlink(lib, os.path.join(self.outer, "lib"), target_is_directory=True)
        except OSError:
            self.skipTest("no right to make links here")
        self.keep("add", "--rule", "Keep it short", "--why", "x", "--paths", "lib/src/**")
        self.assertEqual(self.rules(lib), [])
        self.assertEqual(len(self.rules(self.outer)), 1)

    def test_a_draft_of_the_outer_session_is_kept_there_and_settled(self):
        self.hook("UserPromptSubmit", prompt="from now on every handler in api/src returns JSON, because the app parses it")
        code, out = self.nsit("keep", "d1", "--paths", "api/src/**")
        self.assertEqual(code, 0, out)
        rec, = self.rules(self.api)
        self.assertIn("the app parses it", json.dumps(rec))  # the prompt is its source
        self.assertIn("No open drafts", self.nsit("drafts")[1])
        out = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "nsit keep d1 --paths 'api/src/**'"})
        self.assertIn("Added", out["systemMessage"])
        self.assertEqual(self.hook("Stop", stop_hook_active=False), {})

    def test_stop_sees_a_rule_kept_in_the_repository(self):
        prompt = "from now on never use var in this code base"
        for argv, cwd in ((("--paths", "api/src/**"), None), ((), self.api)):
            with self.subTest(cwd):
                self.hook("UserPromptSubmit", prompt=prompt, sid=str(cwd))
                root = self.outer
                from nsit import state
                sess = state.session(root, hooks.session_key(str(cwd)))
                self.assertIn("pending", sess)
                sess["pending"]["drafts"] = []  # a cue with no draft: only what was kept can settle it
                state.save_session(root, hooks.session_key(str(cwd)), sess, hooks.Redactor(root))
                self.keep("add", "--rule", "Never use var", "--why", "x", "--force", *argv, at=cwd)
                self.hook("PostToolUse", cwd=cwd, sid=str(cwd), tool_name="Bash", tool_input={"command": "nsit add --rule x"})
                self.assertEqual(self.hook("Stop", sid=str(cwd), stop_hook_active=False), {})

    # ---------- a session in the outer folder ----------

    def test_a_block_kept_in_a_repository_holds_for_calls_there(self):
        self.keep(*NO_PUSH, at=self.api)
        for command, cwd in (("cd api && git push --force", None), ("git -C api push --force", None),
                             ("git push --force", self.api), ("git push --force", os.path.join(self.api, "src")),
                             ('cd "%s" && git push --force' % self.api.replace(os.sep, "/"), None)):
            with self.subTest(command):
                out = self.before("Bash", cwd=cwd, command=command)
                self.assertEqual(out.get("permissionDecision"), "deny")
                self.assertIn("--project", out["permissionDecisionReason"])  # how to reach the rule from here
        for command, cwd in (("git push --force", None), ("git push --force", self.web), ("cd web && git push --force", None)):
            with self.subTest(command):
                self.assertNotEqual(self.before("Bash", cwd=cwd, command=command).get("permissionDecision"), "deny")

    def test_a_shell_write_to_a_blocked_folder_is_seen(self):
        self.keep("add", "--rule", "Don't touch legacy/", "--why", "x", at=self.api)
        for tool, command in (("Bash", "rm -rf api/legacy"), ("Bash", "cd api && rm legacy/old.js"), ("Bash", "echo x > 'api/legacy/old.js'"),
                              ("PowerShell", "Remove-Item api\\legacy\\old.js")):
            with self.subTest(command):
                self.assertEqual(self.before(tool, command=command).get("permissionDecision"), "deny")

    def test_a_folder_rule_of_a_repository_comes_up_once(self):
        self.keep("add", "--rule", "Old exports are read by the v1 app", "--why", "x", "--paths", "legacy/**", at=self.api)
        for n, (tool, given) in enumerate((("Bash", {"command": "cat api/legacy/old.js"}), ("Bash", {"command": "cd api && cat legacy/old.js"}),
                                           ("Grep", {"pattern": "x", "path": os.path.join(self.api, "legacy")}))):
            with self.subTest(given):
                self.assertIn("v1 app", self.before(tool, sid="n%d" % n, **given).get("additionalContext", ""))
                self.assertEqual(self.before(tool, sid="n%d" % n, **given), {})
        self.assertEqual(self.before("Bash", sid="web", command="cat web/legacy/old.js"), {})
        self.assertEqual(self.edit("api/legacy/old.js", sid="w").get("permissionDecision"), "deny")  # held once
        self.assertEqual(self.edit("api/legacy/old.js", sid="w"), {})

    def test_rules_of_both_folders_are_said_together(self):
        self.keep("add", "--rule", "Outer words", "--why", "x", "--paths", "api/src/**,web/src/**")
        self.keep("add", "--rule", "Inner words", "--why", "x", "--paths", "src/**", at=self.api)
        note = self.before("Bash", command="cat api/src/db.js").get("additionalContext", "")
        self.assertIn("Outer words", note)
        self.assertIn("Inner words", note)
        reason = self.edit("api/src/db.js", sid="w").get("permissionDecisionReason", "")
        self.assertIn("Outer words", reason)
        self.assertIn("Inner words", reason)
        self.assertEqual(self.edit("api/src/db.js", sid="w"), {})

    def test_a_folder_that_is_no_repository_brings_no_rules(self):
        # A package someone else ships may hold such files: only a repository here counts.
        pkg = os.path.join(self.outer, "notes", "pkg")
        os.makedirs(pkg)
        self.keep("--project", pkg, *NO_PUSH)
        self.assertNotEqual(self.before("Bash", cwd=pkg, command="git push --force").get("permissionDecision"), "deny")

    def test_the_sessions_own_worktree_is_not_counted_twice(self):
        self.keep("add", "--rule", "Never force-push", "--why", "x", "--pattern", "push.*--force", at=self.api)
        git(self.api, "add", "-A")
        git(self.api, "commit", "-q", "-m", "rule")
        tree = os.path.join(self.api, "trees", "feat")
        git(self.api, "worktree", "add", "-q", "-b", "wt", tree)
        out = self.before("Bash", start=self.api, cwd=tree, command="git push --force")
        self.assertEqual(out["additionalContext"].count("goes against rule"), 1)
        self.assertFalse(self.rules(tree)[0].get("breaks"))

    def test_a_rule_ends_when_its_branch_is_merged_from_the_outer_folder(self):
        self.keep("add", "--rule", "Keep it short", "--why", "x", "--paths", "api/src/**", "--until", "branch-merged:feat")
        git(self.api, "checkout", "-q", "feat")
        with open(os.path.join(self.api, "src", "new.js"), "w") as f:
            f.write("1\n")
        git(self.api, "add", "src")
        git(self.api, "commit", "-q", "-m", "work")
        git(self.api, "checkout", "-q", "main")
        git(self.api, "merge", "-q", "--no-ff", "--no-edit", "feat")
        out = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "cd api && git merge feat"})
        self.assertIn("retired", out.get("systemMessage", ""))
        self.assertEqual(self.rules(self.api), [])

    def test_a_rule_that_names_the_repositorys_folder_still_blocks(self):
        for n, (rule, paths) in enumerate((("Don't touch the api folder", "api/**"), ("Leave the api legacy folder alone", "api/legacy/**"))):
            with self.subTest(rule):
                self.keep("add", "--rule", rule, "--why", "x", "--paths", paths, "--force")
                for sid in ("a%d" % n, "a%d" % n):  # blocked each time, not held once
                    self.assertEqual(self.edit("api/legacy/old.js", sid=sid).get("permissionDecision"), "deny")
                for rec in self.rules(self.outer) + self.rules(self.api):
                    self.nsit("--project", self.outer if rec in self.rules(self.outer) else self.api, "retire", rec["id"], "--reason", "x")

    def test_a_rule_in_plain_words_is_kept_in_its_repository(self):
        for rule in ("Don't touch the files in api/legacy/", "Don't edit anything in api/legacy/", "Don't touch api/legacy/ or api/vendor/"):
            with self.subTest(rule):
                before = len(self.rules(self.api))
                self.keep("add", "--rule", rule, "--why", "x", "--force")
                self.assertEqual(len(self.rules(self.api)), before + 1)
                self.assertTrue(self.rules(self.api)[-1]["enforce"]["frozen"])
        self.assertEqual(self.rules(self.outer), [])

    def test_every_spelling_of_a_path_is_read_as_one_in_the_repository(self):
        whole = self.outer.replace(os.sep, "/")
        spelled = ["~/api/%s", "././api/%s", "./api//%s", whole + "/api/%s"]
        if os.name == "nt":
            spelled.append("/" + whole[0].lower() + whole[2:] + "/api/%s")
        with unittest.mock.patch.object(util, "_home", lambda: self.outer):
            for n, form in enumerate(spelled):
                for path, kept in (("legacy/", "legacy/"), ("legacy/old.js", "legacy/old.js"), ("src/*.js", "src/*.js"), ("**", "**")):
                    with self.subTest(form % path):
                        self.assertEqual(nested.about(self.outer, [form % path], "path-gone:" + form % "legacy"),
                                         (self.api, [kept], "path-gone:legacy"))
            self.keep("add", "--rule", "Don't touch ~/api/legacy/", "--why", "x")
        self.assertEqual(self.edit("api/legacy/old.js").get("permissionDecision"), "deny")

    def test_a_repository_spelled_in_two_ways_is_one(self):
        self.keep("add", "--rule", "Never force-push", "--why", "x", "--pattern", "push.*--force", at=self.api)
        whole = self.api.replace(os.sep, "/")
        if os.name == "nt":
            whole = "/" + whole[0].lower() + whole[2:]
        out = self.before("Bash", cwd=self.api, command='cd "%s" && git push --force' % whole)
        self.assertNotEqual(out.get("permissionDecision"), "deny")  # the first break only reminds
        self.assertEqual(len(self.rules(self.api)[0]["breaks"]), 1)

    def test_a_script_inside_the_command_is_read_too(self):
        self.keep(*NO_PUSH, at=self.api)
        for tool, command in (("Bash", "bash -c 'cd api && git push --force'"), ("Bash", "eval 'cd api && git push --force'"),
                              ("Bash", 'echo "$(cd api && git push --force)"'), ("PowerShell", "cd api; git push --force"),
                              ("PowerShell", "Set-Location api\\src; git push --force"), ("PowerShell", "pwsh -Command 'cd api; git push --force'")):
            with self.subTest(command):
                self.assertEqual(self.before(tool, command=command).get("permissionDecision"), "deny")
        # A text that only speaks of it touches nothing there.
        out = self.before("Bash", command='git commit -m "fix the api login" && git push --force')
        self.assertNotEqual(out.get("permissionDecision"), "deny")

    def test_a_home_path_is_read(self):
        self.keep(*NO_PUSH, at=self.api)
        with unittest.mock.patch.object(util, "_home", lambda: self.outer):
            out = self.before("Bash", command="cd ~/api && git push --force")
        self.assertEqual(out.get("permissionDecision"), "deny")

    def test_a_call_one_repository_blocks_is_no_break_in_another(self):
        self.keep(*NO_PUSH, at=self.api)
        self.keep("add", "--rule", "Never force-push", "--why", "x", "--pattern", "push.*--force", at=self.web)
        out = self.before("Bash", command="cd api && git push --force; ls web")
        self.assertEqual(out.get("permissionDecision"), "deny")
        self.assertFalse(self.rules(self.web)[0].get("breaks"))

    def test_nothing_is_written_through_a_linked_state_folder(self):
        away = os.path.realpath(tempfile.mkdtemp(prefix="nsit-away-"))
        self.addCleanup(shutil.rmtree, away, True)
        link = os.path.join(self.outer, ".claude")
        try:
            os.symlink(away, link, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            subprocess.run(["cmd", "/c", "mklink", "/J", link, away], check=True, stdout=subprocess.DEVNULL)
            self.addCleanup(os.rmdir, link)
        code, out = self.nsit("add", "--rule", "Keep it short", "--why", "x", "--paths", "api/src/**")
        self.assertEqual(code, 2, out)
        self.assertEqual(os.listdir(away), [])
        self.assertEqual(self.rules(self.api), [])

    # ---------- an nsit call is judged where it works ----------

    def test_weakening_a_block_of_the_repository_asks_first(self):
        self.keep(*NO_PUSH, at=self.api)
        rid = self.rules(self.api)[0]["id"]
        command = "nsit retire %s --reason x" % rid
        self.assertEqual(self.before("Bash", cwd=self.api, command=command).get("permissionDecision"), "ask")
        named = 'nsit --project "%s" retire %s --reason x' % (self.api.replace(os.sep, "/"), rid)
        self.assertEqual(self.before("Bash", command=named).get("permissionDecision"), "ask")

    def test_another_form_of_the_call_asks_too(self):
        self.keep(*NO_PUSH, at=self.api)
        rid = self.rules(self.api)[0]["id"]
        for command in ("cd api && nsit retire %s --reason x" % rid, "bash -c 'cd api && nsit retire %s --reason x'" % rid):
            with self.subTest(command):
                self.assertEqual(self.before("Bash", mode="bypassPermissions", command=command).get("permissionDecision"), "ask")

    def test_another_form_asks_for_a_repository_further_down_too(self):
        deep = os.path.join(self.outer, "group", "core")
        repo(deep, ["a.js"])
        self.keep(*NO_PUSH, at=deep)
        rid = self.rules(deep)[0]["id"]
        for command in ("bash -c 'cd group/core && nsit retire %s --reason x'" % rid,
                        "nsit --project 'group/core' retire %s --reason x; true" % rid):
            with self.subTest(command):
                self.assertEqual(self.before("Bash", mode="bypassPermissions", command=command).get("permissionDecision"), "ask")

    def test_an_id_kept_in_a_repository_is_pointed_to(self):
        self.keep(*NO_PUSH, at=self.api)
        code, out = self.nsit("retire", self.rules(self.api)[0]["id"], "--reason", "x")
        self.assertEqual(code, 4)
        self.assertIn("nsit --project", out)
        self.assertEqual(len(self.rules(self.api)), 1)

    def test_a_plain_add_runs_without_a_prompt(self):
        self.keep(*NO_PUSH, at=self.api)
        out = self.before("Bash", command="nsit add --rule 'Keep it short' --why x --paths 'api/src/**'")
        self.assertEqual(out.get("permissionDecision"), "allow")

    def test_a_record_that_names_another_file_is_not_changed_without_a_prompt(self):
        self.keep("add", "--rule", "Say hello", "--why", "x", "--file", "CLAUDE.md", at=self.api)
        rid = self.rules(self.api)[0]["id"]
        path = os.path.join(self.api, *R.record_path(rid).split("/"))
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
        rec["file"] = "src/db.js"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rec, f)
        out = self.before("Bash", cwd=self.api, command="nsit retire %s --reason x" % rid)
        self.assertNotEqual(out.get("permissionDecision"), "allow")


if __name__ == "__main__":
    unittest.main()
