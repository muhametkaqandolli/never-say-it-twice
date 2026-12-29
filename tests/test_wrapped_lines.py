"""A list item or sentence a person wrapped over several lines is changed whole: no command leaves half of it behind."""

import unittest

from tests.helpers import Project, git
from nsit import places as P
from nsit import rules as R

FIRST = "- Run the linter before every commit because the main branch"
SECOND = "  must always stay green for the release train."
WHOLE = FIRST + " " + SECOND.strip()
AFTER = "- Ask before adding a dependency"
MD = "# Shop\n\n%s\n%s\n%s\n" % (FIRST, SECOND, AFTER)
PROSE = ("# Shop\n\nThe shop sells books and every page is rendered on the server for speed. Never\n"
         "call the payment API from the browser. The admin pages are the one exception to\n"
         "this, because only the owner opens them.\n")


class WrappedLines(unittest.TestCase):
    def project(self, md=MD, **more):
        p = Project(claude_md=md, **more)
        self.addCleanup(p.cleanup)
        return p

    def ok(self, p, *argv):
        code, out, err = p.run(*argv)
        self.assertEqual(code, 0, out + err)
        return out

    def lines(self, p):
        return p.read("CLAUDE.md").splitlines()

    def test_retire_takes_out_the_whole_item_whichever_line_is_given(self):
        for n in (3, 4):
            with self.subTest(line=n):
                p = self.project()
                self.ok(p, "retire", "CLAUDE.md:%d" % n, "--reason", "CI does it")
                self.assertEqual(self.lines(p), ["# Shop", "", AFTER])
                self.assertIn(WHOLE[2:], p.read(P.ARCHIVE))

    def test_replace_puts_the_new_rule_in_place_of_the_whole_item(self):
        p = self.project()
        self.ok(p, "replace", "CLAUDE.md:4", "--rule", "Lint runs in CI only", "--why", "it is slow")
        got = self.lines(p)
        self.assertEqual(got[2], "- Lint runs in CI only. Why: it is slow.")
        self.assertEqual(got[4:], [AFTER])
        self.assertIn(WHOLE[2:], p.read(P.ARCHIVE))

    def test_a_reason_keeps_every_word_the_person_wrote(self):
        p = self.project()
        out = self.ok(p, "replace", "CLAUDE.md:3", "--why", "a red main stops the release")
        self.assertIn("in the person's words", out)
        self.assertIn(WHOLE, p.read("CLAUDE.md"))
        self.assertEqual(self.lines(p)[4:], [AFTER])

    def test_break_enforce_and_adopt_keep_the_item_whole_above_its_comment(self):
        for argv in (("break", "CLAUDE.md:3", "--what", "x"), ("adopt", "CLAUDE.md:4"),
                     ("enforce", "CLAUDE.md:3", "--pattern", "git commit")):
            with self.subTest(command=argv[0]):
                p = self.project()
                self.ok(p, *argv)
                got = self.lines(p)
                self.assertEqual(got[2], WHOLE)
                self.assertTrue(got[3].startswith("<!-- nsit:"), got)
                self.assertEqual(got[4:], [AFTER])
                index = R.Index(p.root, P.Files(p.root))
                self.assertEqual([r["text"] for r in index.active()], [WHOLE[2:]])
                self.assertNotIn("edited by hand", self.ok(p, "check"))
                self.ok(p, "retire", index.active()[0]["id"], "--reason", "done")
                self.assertEqual(self.lines(p), ["# Shop", "", AFTER])

    def test_move_takes_the_whole_item_along(self):
        p = self.project()
        self.ok(p, "move", "CLAUDE.md:3", "--paths", "src/**")
        self.assertEqual(self.lines(p), ["# Shop", "", AFTER])
        self.assertIn(WHOLE[2:], R.Index(p.root, P.Files(p.root)).active()[0]["text"])

    def test_a_wrapped_paragraph_of_several_sentences_is_refused_and_left_alone(self):
        for argv in (("retire", "--reason", "x"), ("replace", "--rule", "Never call the payment API"),
                     ("break", "--what", "x"), ("adopt",), ("move", "--paths", "src/**")):
            with self.subTest(command=argv[0]):
                p = self.project(PROSE)
                code, out, err = p.run(argv[0], "CLAUDE.md:4", *argv[1:])
                self.assertEqual(code, 2, out + err)
                self.assertIn("lines 3-5", err)
                self.assertEqual(p.read("CLAUDE.md"), PROSE)

    def test_long_lines_with_no_bullet_are_refused_as_they_may_be_two_rules(self):
        md = ("# Shop\n\nnever call the payment API from the browser code in src\n"
              "never log the email address of a customer in the app\n")
        for argv in (("retire", "CLAUDE.md:3", "--reason", "x"), ("adopt", "CLAUDE.md:4")):
            with self.subTest(command=argv[0]):
                p = self.project(md)
                code, out, err = p.run(*argv)
                self.assertEqual(code, 2, out + err)
                self.assertIn("lines 3-4", err)
                self.assertEqual(p.read("CLAUDE.md"), md)

    def test_an_item_with_two_stale_lines_offers_one_retire(self):
        p = self.project("# Shop\n\n- Read `docs/a.md` before you change how the invoices are made and\n"
                         "  `docs/b.md` before you change the taxes.\n- Never push on Friday\n",
                         files={"docs/a.md": "a\n" * 50, "docs/b.md": "b\n" * 50})
        git(p.root, "rm", "-q", "docs/a.md", "docs/b.md")
        git(p.root, "commit", "-q", "-m", "gone")
        out = self.ok(p, "check")
        self.assertIn("nsit update CLAUDE.md:3", out)
        self.assertIn("nsit update CLAUDE.md:4", out)
        self.assertEqual(out.count("nsit retire CLAUDE.md"), 1, out)

    def test_the_whole_item_is_shown_before_a_command_that_changes_all_of_it(self):
        p = self.project("# Shop\n\n- Use npm to install the packages of every app in this repo. Deploys always go through\n"
                         "  the release script, never by hand, until the new pipeline ships.\n")
        end = "never by hand, until the new pipeline ships."
        code, out, err = p.run("add", "--rule", "Use pnpm to install the packages of every app")
        self.assertEqual(code, 3, out + err)
        self.assertIn(end, out)
        for event, more in (("UserPromptSubmit", {"prompt": "From now on use pnpm to install the packages of every app."}),
                            ("SessionStart", {"source": "startup"})):
            with self.subTest(event=event):
                note = str(p.hook(event, **more))
                self.assertIn(end, note)
                self.assertEqual(note.count("CLAUDE.md:4"), 0, note)

    def test_what_stands_beside_an_item_is_not_part_of_it(self):
        md = "# Shop\n\n- Tests:\n  - Never mock the database in tests\n  - Use the factories\n\nBe brief here.\n"
        p = self.project(md)
        self.ok(p, "retire", "CLAUDE.md:4", "--reason", "x")
        self.assertEqual(p.read("CLAUDE.md"), md.replace("  - Never mock the database in tests\n", ""))

    def test_a_line_in_a_code_block_is_still_one_line(self):
        md = "# Shop\n\n```\nnpm run build:\n  npm run lint first\n  npm run test second\n```\n"
        p = self.project(md)
        self.ok(p, "retire", "CLAUDE.md:5", "--reason", "x")
        self.assertEqual(p.read("CLAUDE.md"), md.replace("  npm run lint first\n", ""))

    def test_an_item_cut_by_an_older_version_is_refused_with_the_id(self):
        p = self.project()
        self.ok(p, "adopt", "CLAUDE.md:5")
        p.write("CLAUDE.md", p.read("CLAUDE.md").replace(AFTER, "  and " + AFTER[2:]))
        before = p.read("CLAUDE.md")
        code, out, err = p.run("retire", "CLAUDE.md:3", "--reason", "x")
        self.assertEqual(code, 2, out + err)
        self.assertIn("lines 3-5", err)
        self.assertEqual(p.read("CLAUDE.md"), before)


if __name__ == "__main__":
    unittest.main()
