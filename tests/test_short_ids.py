"""The CLAUDE.md comment names a rule by the last letters of its id, so a word search finds the rule once."""

import json
import re
import unittest
from unittest import mock

from tests.helpers import RECORDS, Project
from nsit import places as P
from nsit import rules as R


class ShortIds(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n", stand_ins=False)

    def tearDown(self):
        self.p.cleanup()

    def ok(self, *argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def add(self, rule="Indent with tabs", *extra):
        before = set(self.index().rules)
        self.ok("add", "--rule", rule, "--why", "w", "--source", "s", "--force", *extra)
        return (set(self.index().rules) - before).pop()

    def index(self):
        return R.Index(self.p.root, P.Files(self.p.root))

    def md(self):
        return self.p.read("CLAUDE.md")

    def test_a_word_search_finds_the_rule_once(self):
        rid = self.add()
        self.assertIn("<!-- nsit:%s |" % rid[-3:], self.md())
        self.assertEqual(len(re.findall("(?i)indent", self.md())), 1)
        self.ok("replace", rid, "--rule", "Use tabs in every file")
        self.assertEqual(len(re.findall("(?i)indent", self.md())), 0)  # nor in "replaces: ..."
        self.assertEqual(len(re.findall(r"(?i)\btabs\b", self.md())), 1)

    def test_every_command_finds_the_rule_by_its_short_id_or_line(self):
        rid = self.add()
        line = self.md().splitlines().index("- Indent with tabs. Why: w.") + 1
        for ref in (rid, rid[-3:], "CLAUDE.md:%d" % line, "CLAUDE.md:%d" % (line + 1)):
            with self.subTest(ref=ref):
                self.assertIn('"id": "%s"' % rid, self.ok("show", ref) if ":" not in ref else
                              self.ok("break", ref, "--what", "x") and self.ok("show", rid))
        self.ok("retire", rid[-3:], "--reason", "done")
        self.assertNotIn("tabs", self.md())
        self.assertNotIn("nsit:", self.md())
        self.assertNotEqual(self.p.run("show", "zzz")[0], 0)

    def test_a_comment_with_the_whole_id_still_works_and_gets_the_short_one(self):
        rid = self.add()
        self.p.write("CLAUDE.md", self.md().replace("nsit:" + rid[-3:], "nsit:" + rid))
        self.ok("break", rid, "--what", "used spaces")
        self.assertIn("<!-- nsit:%s |" % rid[-3:], self.md())
        self.assertEqual(self.md().count("nsit:"), 1)

    def test_the_same_letters_from_two_branches_are_told_apart(self):
        one = self.add("Indent with tabs")
        two = self.add("Store money in cents")
        clash, when = two[:-3] + one[-3:], "2026-11-01T10:00Z"
        rec = self.index().get(two)
        self.p.write("CLAUDE.md", self.md().replace("nsit:" + two[-3:], "nsit:" + one[-3:]).replace(
            "Store money in cents. Why: w.\n<!-- nsit:%s | who: Test Person | when: %s" % (one[-3:], rec["when"]),
            "Store money in cents. Why: w.\n<!-- nsit:%s | who: Test Person | when: %s" % (one[-3:], when)))
        self.assertIn(when, self.md())
        files = P.Files(self.p.root)
        files.delete("%s/%s.json" % (RECORDS, two))
        files.write("%s/%s.json" % (RECORDS, clash), json.dumps(dict(rec, id=clash, when=when)))
        files.commit()
        code, out, err = self.p.run("show", one[-3:])
        self.assertNotEqual(code, 0)
        self.assertIn(clash, err)
        self.ok("retire", clash, "--reason", "done")
        self.assertIn("Indent with tabs", self.md())
        self.assertNotIn("Store money", self.md())

    def test_a_time_edited_by_hand_does_not_hide_the_rule(self):
        rid = self.add()
        self.p.write("CLAUDE.md", re.sub(r"when: \S+", "when: last week", self.md()))
        line = self.md().splitlines().index("- Indent with tabs. Why: w.") + 1
        self.ok("break", "CLAUDE.md:%d" % line, "--what", "x")
        self.assertEqual((self.md().count("nsit:"), len(self.index().rules)), (1, 1))  # not adopted a second time
        self.p.write("CLAUDE.md", re.sub(r"when: \S+", "when: last week", self.md()))
        self.ok("retire", rid, "--reason", "done")
        self.assertNotIn("Indent with tabs", self.md())

    def test_a_new_id_never_takes_letters_in_use(self):
        rid = self.add()
        letters = iter(rid[-3:] + "k4f")
        with mock.patch("nsit.rules._letter", side_effect=lambda: next(letters)):
            self.assertTrue(self.index().new_id("Something else").endswith("-k4f"))

    def test_an_old_id_stays_whole(self):
        self.assertEqual([R.short_id(r) for r in ("r7", "no-db-reset-k4f", "")], ["r7", "k4f", ""])


if __name__ == "__main__":
    unittest.main()
