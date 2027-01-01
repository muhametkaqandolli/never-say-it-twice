"""A hook or command lists each folder of the project once, however often it looks for instruction and .env files."""

import collections
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from tests.helpers import Project
from nsit import places, redact, util

RULE_PROMPT = "From now on never touch src/m1 because it breaks the build"


class OneWalk(unittest.TestCase):
    def setUp(self):
        files = {"src/m%d/p%d/a.ts" % (i % 3, i): "x\n" for i in range(12)}
        files["src/m1/CLAUDE.md"] = "# M1\n\n- Always run the m1 tests first.\n"
        self.p = Project(claude_md="# App\n\n- Always use pnpm here, never npm.\n- See `docs/gone.md` for the style.\n",
                         files=files)
        self.addCleanup(self.p.cleanup)

    def listed(self, run):
        """{folder under src: how many times it was listed} while run() ran."""
        seen, real = collections.Counter(), os.scandir

        def scandir(path="."):
            rel = os.path.relpath(os.fspath(path), self.p.root).replace(os.sep, "/")
            if rel.split("/")[0] == "src":
                seen[rel] += 1
            return real(path)
        with mock.patch("os.scandir", scandir):
            run()
        return seen

    def assertOnce(self, seen):
        self.assertEqual(len(seen), 16)  # src, 3 modules, 12 packages
        self.assertEqual(set(seen.values()), {1}, seen)

    def test_a_session_start_lists_each_folder_once(self):
        self.p.run("add", "--rule", "Never run npm install", "--why", "it breaks the lock file")
        self.assertOnce(self.listed(lambda: self.p.hook("SessionStart", source="startup")))

    def test_a_session_start_that_asks_about_a_draft_does_too(self):
        self.p.hook("UserPromptSubmit", session_id="one", prompt=RULE_PROMPT)
        out = []
        seen = self.listed(lambda: out.append(self.p.hook("SessionStart", session_id="two", source="startup")))
        self.assertIn("left a draft open", out[0]["hookSpecificOutput"]["additionalContext"])
        self.assertOnce(seen)

    def test_a_prompt_and_a_command_do_too(self):
        self.assertOnce(self.listed(lambda: self.p.hook("UserPromptSubmit", prompt=RULE_PROMPT)))
        self.assertOnce(self.listed(lambda: self.p.run("add", "--rule", "Never use tabs in m2", "--why", "the linter fails")))

    def test_the_next_run_looks_again(self):
        ask = ("similar", "Never use tabs in the m2 stylesheets")
        self.assertNotIn("src/m2/CLAUDE.md", self.p.run(*ask)[1])
        self.p.write("src/m2/CLAUDE.md", "- Never use tabs in the m2 stylesheets.\n")
        self.assertIn("src/m2/CLAUDE.md", self.p.run(*ask)[1])

    def test_a_file_written_during_the_run_is_seen(self):
        with util.one_walk():
            self.assertNotIn("new/deep/CLAUDE.md", places.instruction_files(self.p.root))
            files = places.Files(self.p.root)
            files.write("new/deep/CLAUDE.md", "- A rule.\n")
            files.commit()
            self.assertIn("new/deep/CLAUDE.md", places.instruction_files(self.p.root))
            files.delete("src/m1/CLAUDE.md")
            files.commit()
            self.assertNotIn("src/m1/CLAUDE.md", places.instruction_files(self.p.root))

    def test_one_pass_that_skips_a_folder_does_not_hide_it_from_the_next(self):
        self.p.write(".claude/.env", "DB_PASS" + "WORD=" + "hunter" + "2hunter\n")
        with util.one_walk():
            self.assertEqual(places.instruction_files(self.p.root), ["CLAUDE.md", "src/m1/CLAUDE.md"])
            self.assertEqual(redact.env_values(self.p.root), ["hunter" + "2hunter"])

    def test_the_kept_listings_end_with_the_run_also_after_an_error(self):
        with self.assertRaises(ValueError):
            with util.one_walk():
                places.instruction_files(self.p.root)
                raise ValueError
        self.p.write("src/m0/CLAUDE.md", "- A rule.\n")
        self.assertIn("src/m0/CLAUDE.md", places.instruction_files(self.p.root))


class Walk(unittest.TestCase):
    def test_it_lists_what_os_walk_lists(self):
        with tempfile.TemporaryDirectory() as root:
            for rel in ("a/b/c.txt", "a/d.txt", "e/f/g/h.txt", "i.txt"):
                path = os.path.join(root, *rel.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").close()
            try:
                os.symlink(os.path.join(root, "a"), os.path.join(root, "e", "link"), target_is_directory=True)
            except OSError:  # Windows allows it only with developer mode
                pass
            if os.name == "nt":  # a junction needs no rights, and os.walk goes into it
                subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(root, "e", "joined"), os.path.join(root, "a")],
                               check=True, stdout=subprocess.DEVNULL)
                self.assertIn(os.path.join(root, "e", "joined", "b"), [top for top, _, _ in util.walk(root)])

            def shape(walked):
                return [(top, sorted(dirs), sorted(names)) for top, dirs, names in walked]
            self.assertEqual(shape(util.walk(root)), shape(os.walk(root)))
            self.assertEqual(list(util.walk(os.path.join(root, "gone"))), [])


if __name__ == "__main__":
    unittest.main()
