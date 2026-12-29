"""`**/` in a folder rule stands for any number of folders, none included: `src/**/*.ts` covers src/a.ts."""

import unittest

from tests.helpers import Project

from nsit.triggers import _covers, _glob


class DirectFiles(unittest.TestCase):
    def held(self, glob, path):
        p = Project(claude_md="# Shop\n")
        self.addCleanup(p.cleanup)
        code, out, err = p.run("add", "--force", "--rule", "Use the shared date helper", "--why", "time zones", "--paths", glob)
        self.assertEqual(code, 0, out + err)
        return "shared date helper" in str(p.hook("PreToolUse", tool_name="Write",
                                                  tool_input={"file_path": p.path(path), "content": "x\n"}))

    def test_a_new_file_is_held_in_the_folder_and_below_it(self):
        for glob, path, held in (("src/**/*.ts", "src/a.ts", True), ("src/**/*.ts", "src/x/y/a.ts", True),
                                 ("src/**/*.{ts,tsx}", "src/a.tsx", True), ("**/*.ts", "a.ts", True),
                                 ("**/*.ts", "x/a.ts", True), ("src/**/*.ts", "src/a.css", False),
                                 ("src/**/*.ts", "lib/a.ts", False)):
            with self.subTest(glob=glob, path=path):
                self.assertEqual(self.held(glob, path), held)

    def test_what_stands_before_and_after_still_counts(self):
        for path, glob, match in (("src/test/a.ts", "src/**/test/**/*.ts", True), ("src/x/test/y/a.ts", "src/**/test/**/*.ts", True),
                                  ("src/a.ts", "src/**/test/**/*.ts", False), ("src/xa.ts", "src/**/a.ts", False),
                                  ("srca.ts", "src/**/a.ts", False), ("lib/a.ts", "{src/**/*.js,**/*.ts}", True),
                                  ("a.ts", "{src/**/*.js,**/*.ts}", True), ("a.js", "{src/**/*.js,**/*.ts}", False),
                                  ("src/a.ts", "./src/**/*.ts", True), ("ab.ts", "a**/b.ts", False),
                                  ("src/a.ts", "src/**", True), ("src/a.ts", "src/**/", True)):
            with self.subTest(path=path, glob=glob):
                self.assertEqual(_glob(path, glob), match)

    def test_looking_in_a_folder_named_after_the_stars(self):
        self.assertTrue(_covers("migrations", "**/migrations/*.sql", strict=False))
        self.assertFalse(_covers("docs", "**/migrations/*.sql", strict=False))

    def test_many_stars_do_not_hang_a_hook(self):
        self.assertFalse(_glob("zz", "**/" * 40 + "a.ts"))


if __name__ == "__main__":
    unittest.main()
