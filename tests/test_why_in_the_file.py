"""A reason given later goes where Claude reads it: on the rule's own line in CLAUDE.md, not only in the record."""

import unittest

from tests.helpers import Project
from nsit import places as P

MD = "# Shop\n\n- Ask before adding a dependency\n"
WHY = "the lockfile broke twice"


class ReasonOnTheLine(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=MD)
        self.addCleanup(self.p.cleanup)

    def ok(self, *argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def add(self, *more):
        self.ok("add", "--rule", "Use pnpm, never npm", *more)

    def line(self, words="Use pnpm"):
        return next(l for l in self.p.read("CLAUDE.md").splitlines() if words in l and l.startswith("- "))

    def quiet(self):
        self.assertNotIn("edited by hand", self.ok("check"))

    def test_why_break_and_enforce_put_the_reason_on_the_line(self):
        for argv in (("why", "r1", WHY), ("break", "r1", "--correction", "--what", "used npm", "--why", WHY),
                     ("enforce", "r1", "--pattern", "npm install", "--why", WHY)):
            with self.subTest(command=argv[0]):
                p = self.p = Project(claude_md=MD)
                self.addCleanup(p.cleanup)
                self.add()
                self.assertEqual(self.line(), "- Use pnpm, never npm.")
                out = self.ok(*argv)
                self.assertEqual(self.line(), "- Use pnpm, never npm. Why: the lockfile broke twice.")
                self.assertIn("+ - Use pnpm, never npm. Why:", out)
                self.quiet()

    def test_a_new_reason_takes_the_place_of_the_old_one(self):
        self.add("--why", "it is faster")
        self.ok("why", "r1", WHY)
        self.assertEqual(self.line(), "- Use pnpm, never npm. Why: the lockfile broke twice.")
        self.assertIn("it is faster", self.p.read(P.ARCHIVE))
        self.quiet()

    def test_a_break_keeps_the_reason_the_rule_has(self):
        self.add("--why", WHY)
        out = self.ok("break", "r1", "--correction", "--what", "used npm", "--why", "I told you before")
        self.assertEqual(self.line(), "- Use pnpm, never npm. Why: the lockfile broke twice.")
        self.assertIn("keeps the reason it had: the lockfile broke twice.", out)
        self.assertIn("nsit why r1 ", out)
        self.assertEqual(self.p.index()["rules"]["r1"]["why"], "the lockfile broke twice.")

    def test_a_reason_a_person_wrote_on_their_line_goes_to_the_archive(self):
        self.p.write("CLAUDE.md", "# Shop\n\n- Ask first about packages. Why: Ana was paged twice\n")
        self.ok("replace", "CLAUDE.md:3", "--tool", "Bash", "--pattern", "npm install")
        self.ok("why", "r1", WHY)
        self.assertIn("Ana was paged twice", self.p.read(P.ARCHIVE))

    def test_who_asked_stays_last(self):
        self.add("--who", "Dana, finance, relayed by Sam")
        asked = "Asked by Dana, finance."
        self.assertTrue(self.line().endswith(asked), self.line())
        self.ok("why", "r1", WHY)
        self.assertEqual(self.line(), "- Use pnpm, never npm. Why: the lockfile broke twice. " + asked)
        self.quiet()

    def test_a_line_a_person_wrote_keeps_its_words(self):
        self.ok("why", "CLAUDE.md:3", WHY)
        self.assertEqual(self.line("Ask before"), "- Ask before adding a dependency")
        self.assertIn("why: " + WHY, self.p.read("CLAUDE.md"))
        self.quiet()

    def test_a_persons_line_that_already_shows_a_reason_gets_the_new_one(self):
        self.ok("replace", "CLAUDE.md:3", "--why", "it is slow")
        self.assertIn(" Why: it is slow.", self.line("Ask before"))
        self.ok("why", "r1", WHY)
        self.assertIn("Ask before adding a dependency", self.line("Ask before"))
        self.assertIn(" Why: " + WHY, self.line("Ask before"))
        self.assertNotIn("slow", self.line("Ask before"))
        self.quiet()

    def test_an_edit_by_hand_is_not_overwritten(self):
        self.add("--why", "it is faster")
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace(
            "Use pnpm, never npm. Why: it is faster.", "Use pnpm 9. Why: Ana asked for it."))
        self.ok("why", "r1", WHY)
        self.assertEqual(self.line(), "- Use pnpm 9. Why: Ana asked for it.")
        self.assertIn("edited by hand", self.ok("check"))

    def test_a_line_left_without_its_reason_by_an_older_version_is_mended(self):
        self.add("--why", WHY)
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace(" Why: the lockfile broke twice.", ""))
        self.ok("why", "r1", WHY)
        self.assertEqual(self.line(), "- Use pnpm, never npm. Why: the lockfile broke twice.")
        self.quiet()


if __name__ == "__main__":
    unittest.main()
