"""A CLAUDE.md that imports the rules (`@AGENTS.md`): the plugin reads the imported files too."""

import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests.helpers import Project, git
from tests.test_other_repos import link

from nsit import places as P
from nsit import rules as R
from nsit import tidy, util

AGENTS = "# Guide\n\n- Indent with 4 spaces in every file.\n- Run `npm run lint:all` before a commit.\n"


class ImportedFiles(unittest.TestCase):
    def project(self, claude_md="@AGENTS.md\n", files=None):
        p = Project(claude_md=claude_md, files=dict({"AGENTS.md": AGENTS}, **(files or {})))
        self.addCleanup(p.cleanup)
        return p

    def found(self, claude_md, files=None):
        return P.instruction_files(self.project(claude_md, files).root)

    def test_add_stops_on_the_rule_in_the_imported_file(self):
        p = self.project()
        code, out, err = p.run("add", "--rule", "Indent with 2 spaces in every file", "--why", "the formatter does")
        self.assertNotEqual(code, 0, out + err)
        self.assertIn("AGENTS.md:3", out + err)
        self.assertEqual(p.read("CLAUDE.md"), "@AGENTS.md\n")
        code, out, err = p.run("replace", "AGENTS.md:3", "--rule", "Indent with 2 spaces in every file", "--why", "the formatter does")
        self.assertEqual(code, 0, out + err)
        self.assertIn("- Indent with 2 spaces in every file.", p.read("AGENTS.md"))
        self.assertNotIn("4 spaces", p.read("AGENTS.md"))
        self.assertEqual(p.read("CLAUDE.md"), "@AGENTS.md\n")

    def test_check_finds_a_script_and_a_file_that_are_gone(self):
        p = self.project(files={"package.json": json.dumps({"scripts": {"lint:all": "eslint ."}}, indent=2) + "\n",
                                "docs/style.md": "- Colours live in `docs/colours.md`; add new ones there.\n",
                                "docs/colours.md": "red\n"}, claude_md="@AGENTS.md\n@docs/style.md\n")
        p.write("package.json", json.dumps({"scripts": {"lint": "eslint ."}}, indent=2) + "\n")
        git(p.root, "mv", "docs/colours.md", "docs/palette.md")
        git(p.root, "commit", "-aqm", "Rename the script and the file")
        code, out, err = p.run("check")
        self.assertEqual(code, 0, err)
        self.assertIn("nsit update AGENTS.md:4 --from 'npm run lint:all' --to 'npm run lint'", out)
        self.assertIn("nsit update docs/style.md:1 --from 'docs/colours.md' --to 'docs/palette.md'", out)

    def test_check_finds_a_contradiction_between_the_two_files(self):
        p = self.project("@AGENTS.md\n\n- Install with `yarn install`, never npm.\n",
                         {"AGENTS.md": "- Always use pnpm to install packages.\n"})
        self.assertRegex(p.run("check")[1], r"contradiction: .*(AGENTS\.md:1 .*CLAUDE\.md:3|CLAUDE\.md:3 .*AGENTS\.md:1)")

    def test_which_imports_are_read(self):
        docs = {"docs/a.md": "- See @b.md and @../lib/c.md\n", "docs/b.md": "x\n", "lib/c.md": "x\n", "my docs/d.md": "x\n",
                "README.md": "- Install with npm.\n", "package.json": "{}\n", "node_modules/x/AGENTS.md": "x\n"}
        for text, want in (("Read @AGENTS.md, then @docs/b.md.", ["AGENTS.md", "docs/b.md"]),
                           ("- style @./docs/a.md", ["docs/a.md", "docs/b.md", "lib/c.md"]),
                           ("@my\\ docs/d.md", ["my docs/d.md"]), ("@docs/b.md#colours", ["docs/b.md"]),
                           ("`@AGENTS.md` and ``@docs/b.md``", []), ("```\n@AGENTS.md\n```\n@docs/b.md", ["docs/b.md"]),
                           ("<!--\n@AGENTS.md\n-->", []), ("ask ana@AGENTS.md", []), ("@gone.md @docs @~/x.md", []),
                           ("@README.md @package.json @node_modules/x/AGENTS.md", []),
                           ("@CLAUDE.md @AGENTS.md @AGENTS.md", ["AGENTS.md"])):
            with self.subTest(text=text):
                self.assertEqual(self.found(text + "\n", docs), ["CLAUDE.md"] + want)

    def test_four_files_deep_and_no_further(self):
        chain = {"docs/%d.md" % n: "@%d.md\n" % (n + 1) for n in range(1, 7)}
        self.assertEqual(self.found("@docs/1.md\n", chain), ["CLAUDE.md"] + ["docs/%d.md" % n for n in range(1, 5)])
        self.assertEqual(self.found("@docs/1.md\n", {"docs/1.md": "@2.md\n", "docs/2.md": "@1.md\n"}),
                         ["CLAUDE.md", "docs/1.md", "docs/2.md"])

    def test_a_file_outside_the_project_is_not_read(self):
        other = self.project()
        path = other.path("AGENTS.md").replace("\\", "/")
        self.assertEqual(self.found("@%s\n@../x.md\n" % path), ["CLAUDE.md"])

    def test_a_network_path_is_never_looked_up(self):
        p = self.project("@//files.invalid/share/x.md\n@AGENTS.md\n")
        real, asked = os.path.realpath, []

        def realpath(path, **how):
            if "files.invalid" in str(path):
                asked.append(path)
                return str(path)
            return real(path, **how)
        with mock.patch("os.path.realpath", realpath):
            self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md", "AGENTS.md"])
        self.assertEqual(asked, [])

    def test_a_file_outside_is_dropped_by_its_name(self):
        """A drive or a mount that is away would hold up each session start."""
        outside = os.path.join(os.path.dirname(self.project().root), "away", "x.md").replace("\\", "/")
        p = self.project("@%s\n@../away/x.md\n@AGENTS.md\n" % outside)
        real, asked = os.path.realpath, []
        with mock.patch("os.path.realpath", lambda path, **how: asked.append(str(path)) or real(path, **how)):
            self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md", "AGENTS.md"])
        self.assertEqual([a for a in asked if "away" in a], [])

    def test_a_rule_kept_in_an_imported_file_does_not_break_itself(self):
        p = self.project("@docs/style.md\n", {"docs/style.md": "- Never use console.log in the app.\n- Use tabs.\n"})
        code, out, err = p.run("replace", "docs/style.md:1", "--rule", "Never use console.log in the app", "--why", "it leaks",
                               "--tool", "Edit", "--content", r"console\.log")
        self.assertEqual(code, 0, out + err)
        p.run("guard")

        def guard():
            git(p.root, "add", "-A")
            return subprocess.run([sys.executable, p.path(".claude/never-say-it-twice/guard.py")], cwd=p.root,
                                  capture_output=True, text=True)

        def edit(path):
            return p.hook("PreToolUse", tool_name="Edit", session_id="s", tool_input={
                "file_path": p.path(path), "old_string": "- Use tabs.", "new_string": "- Use tabs, and no console.log."})
        self.assertEqual(guard().returncode, 0, guard().stderr)
        self.assertFalse(edit("docs/style.md"))
        p.write("docs/other.md", "- Use tabs, and no console.log.\n")  # any other file is still checked
        self.assertEqual(guard().returncode, 1)
        self.assertIn("console.log", str(edit("docs/other.md")))

    def test_an_import_written_during_the_run_is_seen(self):
        p = self.project("# Top\n")
        with util.one_walk():
            self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md"])
            files = P.Files(p.root)
            files.write("CLAUDE.md", "@AGENTS.md\n")
            files.commit()
            self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md", "AGENTS.md"])

    def test_a_long_text_takes_no_time(self):
        started = time.time()
        for text in ("<!-- " * 40000 + "@a.md", "@a.md " + "` `` " * 20000, "@a\\ " * 40000):
            P._imports(text)
        self.assertLess(time.time() - started, 5)

    def test_a_file_in_another_encoding_breaks_nothing(self):
        p = self.project()
        with open(p.path("CLAUDE.md"), "wb") as f:
            f.write("@AGENTS.md\n".encode("utf-16"))
        self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md"])

    def test_a_file_that_is_already_read_is_not_read_twice(self):
        self.assertEqual(self.found("@.claude/rules/x.md\n", {".claude/rules/x.md": "x\n"}), ["CLAUDE.md", ".claude/rules/x.md"])
        p = self.project(None, {"app/CLAUDE.md": "@../AGENTS.md\n"})
        link(p, "CLAUDE.md", "AGENTS.md")
        self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md", "app/CLAUDE.md"])

    def test_the_plugins_own_files_are_not_a_persons_rules(self):
        p = self.project("@docs/rules.md\n@.claude/never-say-it-twice/archive.md\n")
        p.run("add", "--force", "--rule", "Use pnpm, never npm", "--why", "the lockfile is pnpm-lock.yaml")
        self.assertEqual(p.run("report", "--out", "docs/rules.md")[0], 0)
        self.assertEqual(P.instruction_files(p.root), ["CLAUDE.md"])

    def test_two_packages_that_import_their_own_guide_stay_apart(self):
        files = {"a/CLAUDE.md": "@AGENTS.md\n", "a/AGENTS.md": "- Always run the tests with vitest.\n",
                 "b/CLAUDE.md": "@AGENTS.md\n", "b/AGENTS.md": "- Always run the tests with jest.\n"}

        def kinds(p):
            return [it["kind"] for it in tidy.scan(p.root, P.Files(p.root), R.Index(p.root, P.Files(p.root)))]
        self.assertEqual(kinds(self.project("# Top\n", files)), [])
        self.assertEqual(kinds(self.project("@a/AGENTS.md\n", files)), ["contradiction"])  # now a's loads with b's

    def test_a_rule_kept_in_an_imported_file_says_when_it_applies(self):
        p = self.project("@docs/style.md\n", {"docs/style.md": "- Indent with 4 spaces in every file.\n"})
        code, out, err = p.run("replace", "docs/style.md:1", "--rule", "Indent with 2 spaces in every file", "--why", "it reads better")
        self.assertEqual(code, 0, out + err)
        self.assertIn("applies: every session that loads docs/style.md", p.read("docs/style.md"))


if __name__ == "__main__":
    unittest.main()
