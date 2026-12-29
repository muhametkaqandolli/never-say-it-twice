"""Braces in --paths (`src/**/*.{ts,tsx}`) stay whole, and the hooks read them as Claude Code does."""

import unittest

from tests.helpers import Project

from nsit.cli import _list_arg
from nsit.triggers import _covers, _glob
from nsit.util import expand_braces


class BracePaths(unittest.TestCase):
    def project(self, *paths):
        p = Project(claude_md="# Shop\n")
        self.addCleanup(p.cleanup)
        args = [a for v in paths for a in ("--paths", v)]
        code, out, err = p.run("add", "--force", "--rule", "Use the shared date helper", "--why", "time zones", *args)
        self.assertEqual(code, 0, out + err)
        return p

    def paths(self, p):
        return p.index()["rules"]["r1"]["scope"]["paths"]

    def held(self, p, path):
        return "shared date helper" in str(p.hook("PreToolUse", tool_name="Write",
                                                  tool_input={"file_path": p.path(path), "content": "x\n"}))

    def test_the_rule_file_keeps_the_glob_whole(self):
        p = self.project("src/**/*.{ts,tsx}, lib/**")
        self.assertEqual(self.paths(p), ["src/**/*.{ts,tsx}", "lib/**"])
        self.assertIn('paths:\n  - "src/**/*.{ts,tsx}"\n  - "lib/**"\n', p.read(".claude/rules/never-say-it-twice/r1.md"))

    def test_the_hook_holds_a_write_to_each_ending_and_no_other(self):
        for path, held in (("src/x/a.ts", True), ("src/x/a.tsx", True), ("src/x/a.css", False), ("lib/x/a.ts", False)):
            with self.subTest(path=path):
                self.assertEqual(self.held(self.project("src/**/*.{ts,tsx}"), path), held)

    def test_only_a_comma_inside_closed_braces_stays(self):
        for value, parts in (("a/**,b/**", ["a/**", "b/**"]),
                             ("{a,{b,c}}/**,d", ["{a,{b,c}}/**", "d"]),
                             ("a{,.test}.ts,b", ["a{,.test}.ts", "b"]),
                             ("a{b,c", ["a{b", "c"]), ("a}b,c", ["a}b", "c"]), ("a{b,{c,d}", ["a{b", "{c,d}"])):
            with self.subTest(value=value):
                self.assertEqual(_list_arg([value]), parts)

    def test_what_a_glob_with_braces_matches(self):
        for path, glob, match in (("src/api/a.ts", "src/{api,web}/**", True), ("src/web/x/a.ts", "src/{api,web}/**", True),
                                  ("src/db/a.ts", "src/{api,web}/**", False), ("c/a.ts", "{a,{b,c}}/*.{js,ts}", True),
                                  ("d/a.ts", "{a,{b,c}}/*.{js,ts}", False), ("a.ts", "a{,.test}.ts", True),
                                  ("a.test.ts", "a{,.test}.ts", True), ("a{b", "a{b", True),
                                  ("{{app}}/a.py", "{{app}}/**", True)):  # a template's folder: no comma, so no choice
            with self.subTest(path=path, glob=glob):
                self.assertEqual(_glob(path, glob), match)

    def test_many_braces_do_not_hang_a_hook(self):
        self.assertEqual(len(expand_braces("{a,b}" * 40)), 1000)

    def test_looking_in_a_folder_the_braces_name_is_enough(self):
        self.assertTrue(_covers("src/api", "src/{api,web}/**/*.ts", strict=False))
        self.assertTrue(_covers("src", "src/{api,web}/**/*.ts", strict=False))
        self.assertFalse(_covers("src/db", "src/{api,web}/**/*.ts", strict=False))
        self.assertFalse(_covers("src/api", "src/{api,web}/**/*.ts", strict=True))


if __name__ == "__main__":
    unittest.main()
