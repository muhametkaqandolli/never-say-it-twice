"""Who asked for a rule, where Claude can read it: Claude Code strips the comment and the front matter."""

import re
import unittest
from unittest import mock

from tests.helpers import Project
from nsit import rules as R
from nsit import stale as ST
from nsit import places as P


def seen(text):
    """What Claude reads of an instruction file: no HTML comments, no front matter."""
    return re.sub(r"\A---\n.*?\n---\n", "", re.sub(r"(?m)^<!--.*-->\n?", "", text), flags=re.S)


class AskedBy(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n")

    def tearDown(self):
        self.p.cleanup()

    def add(self, *extra):
        code, out, err = self.p.run("add", "--rule", "Discounts are rounded down", "--why", "the auditors flagged us",
                                    "--source", "s", *extra)
        self.assertEqual(code, 0, out + err)

    def edited(self):
        files = P.Files(self.p.root)
        items = ST.scan(self.p.root, files, R.Index(self.p.root, files))
        return [it for it in items if it["key"] == "edited"]

    def test_a_relayed_project_rule_names_who_asked(self):
        self.add("--who", "Dana, finance")
        self.assertIn("- Discounts are rounded down. Why: the auditors flagged us. Asked by Dana, finance.\n",
                      seen(self.p.read("CLAUDE.md")))

    def test_a_relayed_folder_rule_names_who_asked(self):
        self.add("--who", "Dana, finance", "--paths", "src/**")
        rec = self.p.read(".claude/rules/never-say-it-twice/%s.md" % self.p.real("r1"))
        self.assertTrue(seen(rec).endswith("Why: the auditors flagged us.\n\nAsked by Dana, finance.\n"), rec)

    def test_no_git_name_still_names_who_asked(self):
        with mock.patch("nsit.cli.person", return_value="the user"):
            self.add("--who", "Dana")
        self.assertIn("flagged us. Asked by Dana.\n", seen(self.p.read("CLAUDE.md")))

    def test_the_person_typing_is_not_named(self):
        for who in ([], ["--who", "Test Person"], ["--who", "the user"]):
            with self.subTest(who=who):
                p = Project(claude_md="# Demo\n")
                try:
                    p.run("add", "--rule", "Discounts are rounded down", "--source", "s", *who)
                    self.assertIn("Discounts are rounded down.", p.read("CLAUDE.md"))
                    self.assertNotIn("Asked by", p.read("CLAUDE.md"))
                finally:
                    p.cleanup()

    def test_a_record_with_no_who(self):
        self.assertEqual(R.asked_by({}), "")
        self.assertEqual(R.asked_by({"who": "learned from a failed command in Sam's session"}), "")

    def test_neither_the_name_nor_an_older_line_without_it_is_a_hand_edit(self):
        self.add("--who", "Dana")
        self.assertEqual(self.edited(), [])
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace(" Asked by Dana.", ""))
        self.assertEqual(self.edited(), [])

    def test_the_fix_for_a_hand_edit_leaves_the_name_out_of_the_reason(self):
        self.add("--who", "Dana")
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace("rounded down.", "always rounded down."))
        fix = self.edited()[0]["fix"]
        self.assertIn("--why 'the auditors flagged us.'", fix)
        self.assertNotIn("Asked by", fix)

    def test_a_new_reason_keeps_who_asked_once(self):
        self.add("--who", "Dana")
        self.p.run("replace", "r1", "--why", "rounding up cost us")
        text = seen(self.p.read("CLAUDE.md"))
        self.assertIn("Why: rounding up cost us. Asked by Dana.\n", text)
        self.assertEqual(text.count("Asked by"), 1)


if __name__ == "__main__":
    unittest.main()
