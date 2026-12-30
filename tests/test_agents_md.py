"""A project with an AGENTS.md and no CLAUDE.md: Claude Code reads the AGENTS.md by itself, until a CLAUDE.md appears."""

import json
import os
import unittest

from tests.helpers import Project, git
from tests.test_other_repos import link

from nsit import places as P
from nsit import rules as R

AGENTS = "# Guide\n\n- Indent with 4 spaces in every file.\n- Run `npm run lint:all` before a commit.\n"
RULES = ".claude/rules/never-say-it-twice"
ADD = ("add", "--rule", "Write the changelog in English", "--why", "the team is international")


class AgentsMd(unittest.TestCase):
    def project(self, claude_md=None, files=None):
        p = Project(claude_md=claude_md, files={"AGENTS.md": AGENTS} if files is None else files)
        self.addCleanup(p.cleanup)
        return p

    def ok(self, p, *args):
        code, out, err = p.run(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def only_rule(self, p):
        rec, = p.mapped(R.Index(p.root, P.Files(p.root)).active())
        return rec

    def test_add_leaves_agents_md_the_file_claude_reads(self):
        for files in ({"AGENTS.md": AGENTS}, {".claude/AGENTS.md": AGENTS}, {"app/AGENTS.md": AGENTS},
                      {"AGENTS.md": AGENTS, "CLAUDE.local.md": "- Answer me in Albanian, always.\n"}):
            with self.subTest(files=sorted(files)):
                p = self.project(files=files)
                self.ok(p, *ADD)
                self.assertFalse(p.exists("CLAUDE.md"))
                self.assertFalse(p.exists(".claude/CLAUDE.md"))
                for path, text in files.items():
                    self.assertEqual(p.read(path), text)
                rec = self.only_rule(p)
                self.assertTrue(rec["file"].startswith(RULES + "/"), rec["file"])
                text = p.read(rec["file"])
                self.assertNotIn("paths:", text)  # with that field it would load only for matching files
                self.assertIn('applies: "the whole project, in every session"', text)
                self.assertIn("Write the changelog in English", text)
                self.assertIn("Why: ", text)

    def test_other_projects_still_get_the_rule_in_claude_md(self):
        for claude_md, files in ((None, {}), ("# Mine\n", {"AGENTS.md": AGENTS}),
                                 (None, {".claude/CLAUDE.md": "# Mine\n", "AGENTS.md": AGENTS}),
                                 (None, {"node_modules/x/AGENTS.md": AGENTS}),
                                 (None, {"app/AGENTS.md": AGENTS, "app/CLAUDE.md": "@AGENTS.md\n"})):
            with self.subTest(claude_md=claude_md, files=sorted(files)):
                p = self.project(claude_md, files)
                self.ok(p, *ADD)
                self.assertEqual(self.only_rule(p)["place"], "inline")

    def test_a_claude_md_asked_for_by_name_imports_agents_md(self):
        for path, line in (("CLAUDE.md", "@AGENTS.md"), (".claude/CLAUDE.md", "@../AGENTS.md"), ("CLAUDE.local.md", "@AGENTS.md")):
            with self.subTest(path=path):
                p = self.project()
                out = self.ok(p, *(ADD + ("--file", path)))
                self.assertEqual(p.read(path).splitlines()[0], line)
                self.assertIn(line, out)
                self.assertIn("AGENTS.md", P.instruction_files(p.root))
        p = self.project()
        self.ok(p, *(ADD + ("--file", "AGENTS.md")))
        self.assertIn("Write the changelog in English", p.read("AGENTS.md"))
        self.assertNotIn("@", p.read("AGENTS.md"))
        self.assertFalse(p.exists("CLAUDE.md"))

    def test_add_and_check_read_its_lines(self):
        p = self.project(files={"AGENTS.md": AGENTS + "- Always use pnpm to install packages.\n- Install with `yarn install`, never pnpm.\n",
                                "package.json": json.dumps({"scripts": {"lint:all": "eslint ."}}, indent=2) + "\n"})
        code, out, err = p.run("add", "--rule", "Indent with 2 spaces in every file", "--why", "the formatter does")
        self.assertNotEqual(code, 0, out + err)
        self.assertIn("AGENTS.md:3", out + err)
        p.write("package.json", json.dumps({"scripts": {"lint": "eslint ."}}, indent=2) + "\n")
        git(p.root, "commit", "-aqm", "Rename the script")
        out = self.ok(p, "check")
        self.assertIn("nsit update AGENTS.md:4 --from 'npm run lint:all' --to 'npm run lint'", out)
        self.assertRegex(out, r"contradiction: .*AGENTS\.md:5")

    def test_which_agents_files_are_read(self):
        both = {"AGENTS.md": AGENTS, "app/AGENTS.md": AGENTS, ".claude/AGENTS.md": AGENTS}
        found = lambda *a: sorted(P.instruction_files(self.project(*a).root))
        self.assertEqual(found(None, both), [".claude/AGENTS.md", "AGENTS.md", "app/AGENTS.md"])
        self.assertEqual(found("# Mine\n", both), ["CLAUDE.md"])  # a CLAUDE.md switches them off
        self.assertEqual(found(None, dict(both, **{"app/CLAUDE.md": "x\n"})), [".claude/AGENTS.md", "AGENTS.md", "app/CLAUDE.md"])
        self.assertEqual(P.loaded_for(self.project(None, both).root),
                         {"AGENTS.md": "", ".claude/AGENTS.md": "", "app/AGENTS.md": "app"})

    def test_a_personal_file_in_a_subfolder_hides_no_agents_md(self):
        p = self.project(files={"app/AGENTS.md": AGENTS, "app/CLAUDE.local.md": "- Answer me in Albanian, always.\n"})
        self.assertEqual(sorted(P.instruction_files(p.root)), ["app/AGENTS.md", "app/CLAUDE.local.md"])
        self.ok(p, *ADD)
        self.assertFalse(p.exists("CLAUDE.md"))

    def test_a_linked_agents_md_is_read_once(self):
        p = self.project()
        for folder in ("app", ".claude"):
            os.makedirs(p.path(folder), exist_ok=True)
            link(p, folder + "/AGENTS.md", os.path.join("..", "AGENTS.md"))
        self.assertEqual(P.loaded_for(p.root), {"AGENTS.md": ""})
        self.assertNotIn("duplicate", self.ok(p, "check").replace("No duplicates", ""))
        p = self.project(files={"docs/guide.md": AGENTS, "a/x.txt": "x\n", "b/x.txt": "x\n"})
        for folder in ("a", "b"):
            link(p, folder + "/AGENTS.md", os.path.join("..", "docs", "guide.md"))
        self.assertEqual(P.loaded_for(p.root), {"a/AGENTS.md": ""})  # for the folder that holds the two

    def test_add_says_when_git_ignores_the_rule(self):
        p = self.project(files={"AGENTS.md": AGENTS, ".gitignore": ".claude/\n"})
        out = self.ok(p, *ADD)
        self.assertIn("git ignores", out)
        self.assertIn("--file AGENTS.md", out)
        self.assertNotIn("git ignores", self.ok(self.project(), *ADD))
        self.assertNotIn("git ignores", self.ok(p, "add", "--rule", "Name the tests after the ticket", "--why", "we search by it", "--file", "AGENTS.md"))

    def test_the_rule_can_be_changed_and_ended(self):
        p = self.project()
        self.ok(p, *ADD)
        old = self.only_rule(p)
        self.ok(p, "enforce", old["id"], "--tool", "Bash", "--pattern", r"changelog\s+--lang")
        self.assertNotIn("paths:", p.read(old["file"]))
        self.ok(p, "replace", old["id"], "--rule", "Write the changelog in French", "--why", "the client asked")
        new = self.only_rule(p)
        self.assertFalse(p.exists(old["file"]))
        self.assertTrue(new["file"].startswith(RULES + "/"), new["file"])
        self.ok(p, "move", new["id"], "--paths", "docs/**")
        self.assertIn('paths:\n  - "docs/**"', p.read(self.only_rule(p)["file"]))
        self.ok(p, "retire", new["id"], "--reason", "no changelog any more")
        self.assertFalse(p.exists("CLAUDE.md"))
        self.assertEqual(p.read("AGENTS.md"), AGENTS)


if __name__ == "__main__":
    unittest.main()
