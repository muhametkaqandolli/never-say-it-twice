import unittest

import tests.helpers  # noqa: F401  (puts solution/ on the path)

from nsit.similar import compare, find, members


class Similar(unittest.TestCase):
    def test_near_duplicates(self):
        score, reason = compare("Never push directly to main.", "Don't push to the main branch; open a PR.")
        self.assertEqual(reason, "says nearly the same")
        self.assertGreaterEqual(score, 0.5)

    def test_a_command_with_and_without_backticks_is_the_same(self):
        # Haiku kept "Never run npm install --force" next to the person's line, as a second rule.
        person = "Never use `npm install --force`; it hides peer dependency conflicts."
        for text in ("Never run npm install --force in this project", "Never use npm install --force"):
            with self.subTest(text=text):
                self.assertEqual(compare(text, person)[1], "says nearly the same")
        self.assertIsNone(compare("Run the tests with npm test", person)[1])
        # Both in backticks and different commands stay apart, as before.
        self.assertIsNone(compare("`pnpm run lint` - check style", "`pnpm run check` - check types")[1])

    def test_same_subject_different_tool(self):
        _, reason = compare("Use pnpm, not npm.", "Always install packages with yarn.")
        self.assertIn("package manager", reason)
        _, reason = compare("Write tests with vitest.", "Tests run on jest.")
        self.assertIn("test runner", reason)

    def test_main_is_a_branch_only_where_it_names_one(self):
        for text in ("Never push directly to main.", "Diff feature branches against main", "Compare with `main`",
                     "Run `git diff main...HEAD`", "Rebase on origin/main before you push", "The main branch is protected",
                     "The base branch is main", "Use main, not master", "Branch off main for each task",
                     "Merge to main only after review", "Main is the base branch", "Our trunk is called main",
                     "Keep main green", "Always keep main deployable", "Tag releases on main using semver",
                     "main/master is protected", "Never push to master/main", "main-only deploys"):
            with self.subTest(text=text):
                self.assertIn("main", members(text).get("base branch", ()))
        for text in ("It screenshots the main pages", "The main entry point is `src/main.tsx`", "Start it with `python main.py`",
                     "Add a link to main pages", "Keep `main()` short", "The main thing is speed",
                     "Settings live in src/main/config.ts", "Use the main database", "Show it in main navigation",
                     "Sources are in src/main/master.py", "Style it with .main-only-print"):
            with self.subTest(text=text):
                self.assertNotIn("base branch", members(text))
        for text in ("Use Docker to develop and test", "We develop features behind flags", "Copy the master template"):
            with self.subTest(text=text):
                self.assertNotIn("base branch", members(text))
        self.assertIn("develop", members("Open pull requests against develop")["base branch"])

    def test_unrelated(self):
        self.assertIsNone(compare("Run the linter before committing.", "Run tests before committing.")[1])
        self.assertIsNone(compare("Use pnpm, not npm.", "Dates are stored in UTC.")[1])

    def test_find_ranks_and_limits(self):
        candidates = [
            ("r1", "Dates are stored in UTC.", "CLAUDE.md"),
            ("r2", "Install packages with yarn.", "CLAUDE.md"),
            ("CLAUDE.md:4", "Never push straight to main; open a PR.", "CLAUDE.md"),
        ]
        hits = find("Never push directly to main.", candidates)
        self.assertEqual([h[0] for h in hits], ["CLAUDE.md:4"])


if __name__ == "__main__":
    unittest.main()
