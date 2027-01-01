"""Every path nsit writes is judged by where it really is, after links are followed."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import RECORDS, Project

from nsit import own
from nsit.util import real_rel

LINES = "# Shared\n\n- Use tabs for indentation.\n- Dates are stored in UTC.\n"


def link_folder(path, target):
    """A link to a folder: on Windows a junction, which needs no rights."""
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", path, target], check=True, stdout=subprocess.DEVNULL)
    else:
        os.symlink(target, path, target_is_directory=True)


def link_file(path, target):
    try:
        os.symlink(target, path)
    except (OSError, NotImplementedError):
        raise unittest.SkipTest("this system cannot make symlinks")


class Base(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Project\n\n- Use tabs for indentation.\n@docs/style.md\n", files={
            "README.md": LINES, "docs/style.md": "- Name files in kebab case.\n", "docs/notes.md": LINES})
        self.addCleanup(self.p.cleanup)
        self.out = tempfile.mkdtemp(prefix="nsit-outside-")
        self.addCleanup(shutil.rmtree, self.out, True)
        for name in ("CLAUDE.md", "x.md"):
            with open(os.path.join(self.out, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(LINES)

    def unlink_first(self, rel):
        """A junction goes before the folder is cleaned up, so nothing is deleted through it."""
        path = self.p.path(rel)
        self.addCleanup(lambda: os.path.lexists(path) and (os.rmdir if os.name == "nt" else os.unlink)(path))

    def linked(self, rel="linked"):
        link_folder(self.p.path(rel), self.out)
        self.unlink_first(rel)

    def refused(self, *argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 2, out + err)
        self.assertIn("outside this project", err)
        self.untouched()

    def untouched(self):
        self.assertEqual(sorted(os.listdir(self.out)), ["CLAUDE.md", "x.md"])
        for name in ("CLAUDE.md", "x.md"):
            with open(os.path.join(self.out, name), encoding="utf-8") as f:
                self.assertEqual(f.read(), LINES)

    def allowed(self, command):
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
        return ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") == "allow"


ADD = ("add", "--force", "--rule", "Use pnpm", "--why", "the lockfile is pnpm-lock.yaml")

OLD_INDEX = {"rules": {"r1": {  # from before each rule had its own record
    "id": "r1", "text": "Use pnpm.", "why": "", "who": "x", "when": "2026-12-01T10:00Z", "status": "active",
    "place": "inline", "file": "CLAUDE.md", "source": {"kind": "prompt", "text": "x"},
    "scope": {"paths": [], "words": [], "tools": []}, "breaks": [],
    "enforce": {"tool": "Bash", "pattern": "^npm install", "since": "2026-12-01T10:00Z"}}}}


class TheCli(Base):
    def test_a_file_behind_a_linked_folder_is_refused(self):
        self.linked()
        self.refused(*ADD, "--file", "linked/CLAUDE.md")
        self.refused(*ADD, "--file", "linked/new/CLAUDE.md")
        self.refused("--dry-run", *ADD, "--file", "linked/CLAUDE.md")
        for command in (["retire", "--reason", "x"], ["replace", "--rule", "Use two spaces", "--why", "x"], ["adopt"],
                        ["update", "--from", "tabs", "--to", "spaces"], ["move", "--paths", "src/**"],
                        ["enforce", "--tool", "Bash", "--pattern", "x"], ["break", "--what", "x"]):
            with self.subTest(command=command[0]):
                self.refused(command[0], "linked/CLAUDE.md:3", *command[1:])
        self.assertFalse(self.p.exists(RECORDS))

    def test_a_path_that_climbs_out_is_refused(self):
        up = "../" + os.path.basename(self.out)
        if os.path.dirname(self.out) != os.path.dirname(self.p.root):
            self.skipTest("the two folders are not side by side")
        for path in (up + "/CLAUDE.md", "docs/../" + up + "/CLAUDE.md", os.path.join(self.out, "CLAUDE.md")):
            with self.subTest(path=path):
                self.refused(*ADD, "--file", path)
                self.refused("retire", path + ":3", "--reason", "x")
                self.refused("update", path + ":3", "--from", "tabs", "--to", "spaces")

    def test_a_linked_file_is_refused_and_stays_a_link(self):
        link_file(self.p.path("AGENTS.md"), os.path.join(self.out, "x.md"))
        self.refused(*ADD, "--file", "AGENTS.md")
        self.refused("retire", "AGENTS.md:3", "--reason", "x")
        self.assertTrue(os.path.islink(self.p.path("AGENTS.md")))

    def test_a_claude_md_linked_from_outside_is_left_alone_and_the_rule_still_kept(self):
        os.unlink(self.p.path("CLAUDE.md"))
        link_file(self.p.path("CLAUDE.md"), os.path.join(self.out, "CLAUDE.md"))
        code, out, err = self.p.run(*ADD)
        self.assertEqual(code, 0, out + err)
        self.assertIn("to .claude/rules/never-say-it-twice/", out)
        self.assertTrue(os.path.islink(self.p.path("CLAUDE.md")))
        self.untouched()

    def test_a_claude_md_linked_to_a_missing_file_outside_is_left_alone_too(self):
        os.unlink(self.p.path("CLAUDE.md"))
        os.makedirs(self.p.path(".claude"), exist_ok=True)
        for rel in ("CLAUDE.md", ".claude/CLAUDE.md"):  # shared by a team, and not on this machine yet
            with self.subTest(rel):
                link_file(self.p.path(rel), os.path.join(self.out, "missing.md"))
                code, out, err = self.p.run(*ADD)
                self.assertEqual(code, 0, out + err)
                self.assertIn("to .claude/rules/never-say-it-twice/", out)
                self.assertTrue(os.path.islink(self.p.path(rel)))
                self.untouched()
                self.refused(*ADD, "--file", rel)
                os.unlink(self.p.path(rel))

    def test_a_claude_md_linked_to_a_missing_file_in_the_project_gets_the_rule(self):
        os.unlink(self.p.path("CLAUDE.md"))
        link_file(self.p.path("CLAUDE.md"), self.p.path("docs/missing.md"))
        code, out, err = self.p.run(*ADD)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Use pnpm", self.p.read("CLAUDE.md"))

    def test_a_missing_target_is_judged_by_where_its_folder_really_is(self):
        # Windows leaves the path of a missing target as it is spelled: behind another link, or a short name (RUNNER~1).
        alias = os.path.join(tempfile.mkdtemp(prefix="nsit-alias-"), "project")
        self.addCleanup(shutil.rmtree, os.path.dirname(alias), True)
        link_folder(alias, self.p.root)
        self.addCleanup((os.rmdir if os.name == "nt" else os.unlink), alias)
        self.linked()
        os.unlink(self.p.path("CLAUDE.md"))
        link_file(self.p.path("CLAUDE.md"), os.path.join(alias, "docs", "missing.md"))
        self.assertEqual(real_rel(self.p.root, "CLAUDE.md"), "docs/missing.md")
        os.unlink(self.p.path("CLAUDE.md"))
        link_file(self.p.path("CLAUDE.md"), self.p.path("linked/missing.md"))
        self.assertIsNone(real_rel(self.p.root, "CLAUDE.md"))
        code, out, err = self.p.run(*ADD)
        self.assertEqual(code, 0, out + err)
        self.assertIn("to .claude/rules/never-say-it-twice/", out)
        self.untouched()

    def test_a_record_that_names_a_file_outside_changes_nothing_there(self):
        self.linked()
        self.assertEqual(self.p.run(*ADD, "--paths", "src/**")[0], 0)
        for place in ("inline", "rules", "store"):
            for path in ("linked/x.md", "../" + os.path.basename(self.out) + "/x.md"):
                with self.subTest(place=place, path=path):
                    self.record(place=place, file=path, status="active")
                    if place == "inline":
                        self.refused("retire", "r1", "--reason", "x")
                    else:  # nsit knows where such a rule lives, whatever the record says
                        self.assertEqual(self.p.run("retire", "r1", "--reason", "x")[0], 0)
                    self.untouched()
                    # ended, the hook would retire it at the next session start, with nobody asked
                    self.record(place=place, file=path, status="active", until={
                        "kind": "path-exists", "value": "README.md", "text": "until README.md exists"})
                    self.p.hook("SessionStart", source="startup")
                    self.untouched()

    def record(self, **fields):
        name = RECORDS + "/" + self.p.real("r1") + ".json"
        self.p.write(name, json.dumps(dict(json.loads(self.p.read(name)), **fields)))

    def test_a_folder_rule_lives_only_in_the_plugins_own_folders(self):
        self.p.write("src/app.py", "print('hi')\n")
        for place in ("rules", "store", "other"):
            for path in ("src/app.py", "README.md", ".claude/rules/never-say-it-twice/../../../src/app.py"):
                with self.subTest(place=place, path=path):
                    shutil.rmtree(self.p.path(".claude"), ignore_errors=True)
                    self.p.ids()
                    self.assertEqual(self.p.run(*ADD, "--paths", "src/**")[0], 0)
                    self.record(place=place, file=path)
                    self.p.run("break", "r1", "--what", "x")
                    self.p.run("update", "r1", "--from", "pnpm", "--to", "npm")
                    self.p.run("retire", "r1", "--reason", "x")
                    self.p.run("restore", "r1")
                    self.record(place=place, file=path, status="active", until={
                        "kind": "path-exists", "value": "README.md", "text": "until README.md exists"})
                    self.p.hook("SessionStart", source="startup")
                    self.assertEqual(self.p.read("src/app.py"), "print('hi')\n")
                    self.assertEqual(self.p.read("README.md"), LINES)

    def test_the_plugins_own_file_is_never_a_link(self):
        os.makedirs(self.p.path(".claude/never-say-it-twice"))
        link_file(self.p.path(".claude/never-say-it-twice/archive.md"), self.p.path("README.md"))
        self.assertEqual(self.p.run(*ADD)[0], 0)
        code, out, err = self.p.run("retire", "r1", "--reason", "x")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(self.p.read("README.md"), LINES)

    def test_the_plugins_own_folder_is_never_a_link_to_another_in_the_project(self):
        for place, folder in (("store", ".claude/never-say-it-twice/store"), ("rules", ".claude/rules/never-say-it-twice")):
            with self.subTest(folder=folder):
                shutil.rmtree(self.p.path(".claude"), ignore_errors=True)
                self.p.ids()
                self.assertEqual(self.p.run(*ADD)[0], 0)
                rec = json.loads(self.p.read(RECORDS + "/" + self.p.real("r1") + ".json"))
                os.makedirs(os.path.dirname(self.p.path(folder)), exist_ok=True)
                link_folder(self.p.path(folder), self.p.path("docs"))
                self.unlink_first(folder)
                rec.update(id="notes", place=place, file=folder + "/notes.md")
                self.p.write(RECORDS + "/notes.json", json.dumps(rec))
                self.assertEqual(self.p.run("retire", "notes", "--reason", "x")[0], 2)
                self.p.run("break", "notes", "--what", "x")
                rec["until"] = {"kind": "path-exists", "value": "README.md", "text": "until README.md exists"}
                self.p.write(RECORDS + "/notes.json", json.dumps(rec))
                self.p.hook("SessionStart", source="startup")
                self.assertEqual(self.p.read("docs/notes.md"), LINES)
                (os.rmdir if os.name == "nt" else os.unlink)(self.p.path(folder))

    def test_a_linked_rules_folder_in_the_project_still_works(self):
        os.makedirs(self.p.path("agents/rules"))
        os.makedirs(self.p.path(".claude"))
        link_folder(self.p.path(".claude/rules"), self.p.path("agents/rules"))
        self.unlink_first(".claude/rules")
        self.assertEqual(self.p.run(*ADD, "--paths", "src/**")[0], 0)
        self.assertEqual(len(os.listdir(self.p.path("agents/rules/never-say-it-twice"))), 1)
        self.assertEqual(self.p.run("retire", "r1", "--reason", "x")[0], 0)

    def test_a_rule_that_ended_waits_when_the_archive_cannot_be_written(self):
        self.assertEqual(self.p.run(*ADD)[0], 0)
        self.record(until={"kind": "path-exists", "value": "README.md", "text": "until README.md exists"})
        shutil.rmtree(self.out)
        shutil.move(self.p.path(".claude"), self.out)
        self.linked(".claude")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.p.hook("SessionStart", source="startup")
        self.assertEqual(err.getvalue(), "")
        self.assertIn("Use pnpm.", self.p.read("CLAUDE.md"))

    def test_a_record_with_a_broken_place_does_not_stop_the_others(self):
        self.assertEqual(self.p.run(*ADD, "--tool", "Bash", "--pattern", "^npm install", "--block-first")[0], 0)
        rec = json.loads(self.p.read(RECORDS + "/" + self.p.real("r1") + ".json"))
        self.p.write(RECORDS + "/other.json", json.dumps(dict(rec, place=["rules"], enforce=None)))
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm install x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_record_with_an_odd_old_id_does_not_switch_off_the_blocks(self):
        self.p.run("add", "--force", "--rule", "Don't touch docs/", "--why", "x")
        self.p.run(*ADD)
        folder = self.p.path(RECORDS)
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                rec = json.load(f)
            if "pnpm" in rec["text"]:
                break
        for was in (7, ["r1"], {"r1": 1}, True, "", None):
            with self.subTest(was=was):
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    json.dump(dict(rec, was=was, place="store"), f)
                out = self.p.hook("PreToolUse", tool_name="Edit", session_id=str(was), tool_input={
                    "file_path": self.p.path("docs/notes.md"), "old_string": "a", "new_string": "b"})
                self.assertEqual(((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")

    def test_an_old_index_is_not_converted_through_a_link(self):
        state = ".claude/never-say-it-twice"
        old = json.dumps(OLD_INDEX)
        self.p.write(state + "/index.json", old)
        self.linked(state + "/records")
        self.p.run("list")
        self.p.run(*ADD)
        self.p.hook("SessionStart", source="startup")
        self.untouched()
        self.assertEqual(self.p.read(state + "/index.json"), old)

    def test_an_old_index_in_a_linked_folder_stays_as_it_is(self):
        home = os.path.join(self.out, "never-say-it-twice")
        os.makedirs(home)
        with open(os.path.join(home, "index.json"), "w", encoding="utf-8") as f:
            json.dump(OLD_INDEX, f)
        self.linked(".claude")
        self.p.run("list")
        self.p.run("--dry-run", *ADD)
        self.p.hook("SessionStart", source="startup")
        self.assertTrue(os.path.exists(os.path.join(home, "index.json")))
        self.assertFalse(os.path.exists(os.path.join(home, "records")))
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm install x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_plugins_own_folder_behind_a_link_is_refused(self):
        self.linked(".claude")
        self.refused(*ADD)
        self.refused("--dry-run", *ADD)

    def test_a_block_holds_when_its_record_cannot_be_written(self):
        self.assertEqual(self.p.run(*ADD, "--tool", "Bash", "--pattern", "^npm install", "--block-first")[0], 0)
        os.rmdir(self.out) if not os.listdir(self.out) else shutil.rmtree(self.out)
        shutil.move(self.p.path(".claude"), self.out)
        self.linked(".claude")
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm install x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_inside_the_project_links_and_full_paths_still_work(self):
        os.makedirs(self.p.path("packages/web"))
        link_folder(self.p.path("web"), self.p.path("packages/web"))
        self.unlink_first("web")
        self.assertEqual(self.p.run(*ADD, "--file", "web/CLAUDE.md")[0], 0)
        self.assertIn("Use pnpm.", self.p.read("packages/web/CLAUDE.md"))
        code, out, err = self.p.run("add", "--force", "--rule", "Deploy on Mondays", "--why", "x",
                                    "--file", self.p.path("CLAUDE.md"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("Deploy on Mondays.", self.p.read("CLAUDE.md"))


class WithoutAPrompt(Base):
    def test_only_instruction_files(self):
        for path in ("CLAUDE.md", "./CLAUDE.md", "packages/web/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md",
                     ".claude/CLAUDE.md", ".claude/rules/api.md", "docs/style.md"):  # the last one is imported
            with self.subTest(path=path):
                self.assertTrue(self.allowed("nsit retire %s:3 --reason x" % path))
                self.assertTrue(self.allowed("nsit add --rule x --why y --file %s" % path))
        for path in ("README.md", "docs/notes.md", "docs/new.md", "src/MYCLAUDE.md", "node_modules/a/CLAUDE.md",
                     ".claude/rules/../../README.md"):
            with self.subTest(path=path):
                self.assertFalse(self.allowed("nsit retire %s:3 --reason x" % path))
                self.assertFalse(self.allowed("nsit add --rule x --why y --file %s" % path))
                self.assertFalse(own.own_call("nsit retire %s:3 --reason x" % path))  # nor with no project known
        self.assertTrue(self.allowed("nsit retire '%s:3' --reason x" % self.p.path("CLAUDE.md")))
        self.assertFalse(self.allowed("nsit retire '%s:3' --reason x" % self.p.path("README.md")))

    def test_space_around_a_ref_changes_nothing(self):
        for tool in ("Bash", "PowerShell"):
            for ref in ("README.md:3 ", " README.md:3", "README.md:3\t", "README.md:3\n"):
                with self.subTest(tool=tool, ref=ref):
                    for command in ("retire '%s' --reason x", "update '%s' --from tabs --to spaces"):
                        self.assertFalse(own.own_call("nsit " + command % ref, self.p.root, tool))
            self.assertTrue(own.own_call("nsit retire ' CLAUDE.md:3 ' --reason x", self.p.root, tool))

    def test_a_rule_is_judged_by_the_file_its_record_names(self):
        self.assertEqual(self.p.run(*ADD)[0], 0)
        rid = self.p.real("r1")
        line = self.p.read("CLAUDE.md").splitlines().index("- Use pnpm. Why: the lockfile is pnpm-lock.yaml.") + 1
        calls = ["nsit retire %s --reason x" % rid, "nsit replace ' %s ' --rule y" % rid, "nsit break %s --what x" % rid[-3:],
                 "nsit replace '%s:%d' --rule y" % (self.p.path("CLAUDE.md"), line),
                 "nsit replace CLAUDE.md:%d --rule y" % line, "nsit replace CLAUDE.md:%d --rule y" % (line + 1)]
        for command in calls:
            with self.subTest(command=command):
                self.assertTrue(self.allowed(command))
        name = RECORDS + "/" + rid + ".json"
        self.p.write(name, json.dumps(dict(json.loads(self.p.read(name)), file="README.md")))
        for command in calls:
            with self.subTest(command=command, file="README.md"):
                self.assertFalse(self.allowed(command))

    def test_not_a_file_behind_a_link(self):
        self.linked()
        link_folder(self.p.path("rules-here"), self.p.path("docs"))
        self.unlink_first("rules-here")
        for path in ("linked/CLAUDE.md", "linked/new/CLAUDE.md", "rules-here/notes.md"):
            with self.subTest(path=path):
                self.assertFalse(self.allowed("nsit add --rule x --why y --file %s" % path))
                self.assertFalse(self.allowed("nsit retire %s:3 --reason x" % path))
        self.assertTrue(self.allowed("nsit retire rules-here/style.md:1 --reason x"))  # the imported file itself

    def test_not_a_report_or_a_json_file_behind_a_link(self):
        self.linked()
        self.assertTrue(self.allowed("nsit report --out docs/rules.md"))
        self.assertFalse(self.allowed("nsit report --out linked/rules.md"))
        self.assertTrue(self.allowed("nsit add --json rule.json"))
        self.assertFalse(self.allowed("nsit add --json linked/rule.json"))

    def test_a_json_file_is_looked_for_where_the_command_runs(self):
        os.makedirs(self.p.path("sub"))
        link_folder(self.p.path("sub/linked"), self.out)
        self.unlink_first("sub/linked")
        out = self.p.hook("PreToolUse", tool_name="Bash", cwd=self.p.path("sub"),
                          tool_input={"command": "nsit add --json linked/rule.json"})
        self.assertIsNone(out)

    def test_a_linked_name_counts_as_the_file_it_is(self):
        link_file(self.p.path("AGENTS.md"), "README.md")  # the project has a CLAUDE.md, so nothing loads this one
        self.assertFalse(self.allowed("nsit retire AGENTS.md:3 --reason x"))
        os.unlink(self.p.path("CLAUDE.md"))
        link_file(self.p.path("CLAUDE.md"), os.path.join("docs", "notes.md"))
        self.assertTrue(self.allowed("nsit retire CLAUDE.md:3 --reason x"))


if __name__ == "__main__":
    unittest.main()
