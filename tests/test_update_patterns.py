"""When a folder moves, `nsit update` moves the rule's block and trigger patterns too, or says that it could not.
It swaps the whole path or command only: `src/general` stays when `src/gen` moves."""

import re
import unittest

from tests.helpers import Project

from nsit import enforce
from nsit.enforce import move_pattern, still_names


class UpdatePatterns(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Shop\n")
        self.addCleanup(self.p.cleanup)

    def ok(self, *args):
        code, out, err = self.p.run(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def add(self, rule, *args):
        return self.ok("add", "--force", "--rule", rule, "--why", "it is generated", *args)

    def move(self, old="src/gen", new="src/made"):
        return self.ok("update", "r1", "--from", old, "--to", new)

    def edit(self, path, session="s1"):
        return self.p.hook("PreToolUse", session_id=session, tool_name="Edit",
                           tool_input={"file_path": self.p.path(path), "old_string": "a", "new_string": "b"})

    def blocked(self, path):
        out = self.edit(path)
        return bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"

    def test_a_block_follows_the_folder(self):
        self.add("Run make gen instead of editing src/gen by hand", "--tool", "Edit", "--pattern", "^src/gen/", "--block-first")
        self.assertTrue(self.blocked("src/gen/a.ts"))
        since = self.p.index()["rules"]["r1"]["enforce"]["since"]
        out = self.move()
        self.assertIn("^src/gen/ -> ^src/made/", out)
        self.assertTrue(self.blocked("src/made/a.ts"))
        self.assertFalse(self.blocked("src/gen/a.ts"))
        e = self.p.index()["rules"]["r1"]["enforce"]
        self.assertEqual((e["tool"], e["block_first"], e["since"]), ("Edit", True, since))

    def test_a_moment_rule_comes_up_at_the_new_place(self):
        self.add("Run make gen after a change in src/gen", "--on", "Edit:^src/gen/")
        self.move()
        self.assertEqual(self.p.index()["rules"]["r1"]["scope"]["tools"], [{"tool": "Edit", "pattern": "^src/made/"}])
        self.assertIn("Edit: ^src/made/", self.p.read(self.p.index()["rules"]["r1"]["file"]))
        self.assertIn("Run make gen", str(self.edit("src/made/a.ts")))
        self.assertNotIn("Run make gen", str(self.edit("src/gen/a.ts", session="s2")))

    def test_a_rule_that_names_the_place_only_in_its_pattern_can_be_updated(self):
        self.add("Never edit generated code by hand", "--tool", "Edit", "--pattern", "^src/gen/", "--block-first")
        self.move()
        self.assertTrue(self.blocked("src/made/a.ts"))
        code, out, err = self.p.run("update", "r1", "--from", "lib/none", "--to", "lib/some")
        self.assertEqual(code, 4, out + err)

    def test_the_commit_check_follows_too(self):
        self.add("Run make gen instead of editing src/gen by hand", "--tool", "Edit", "--pattern", "^src/gen/", "--block-first")
        self.move()
        self.assertIn("changes to files matching /^src/made//", self.ok("guard"))

    def test_a_pattern_it_cannot_swap_is_named_with_the_command_to_change_it(self):
        self.add("Run make gen instead of editing src/gen by hand", "--tool", "Edit", "--pattern", "^src/(gen|old)/", "--block-first")
        out = self.move()
        self.assertEqual(self.p.index()["rules"]["r1"]["enforce"]["pattern"], "^src/(gen|old)/")
        self.assertIn("`^src/(gen|old)/` may still name the old place", out)
        self.assertIn("nsit enforce r1 --tool Edit --pattern '...' --block-first", out)

    def test_a_trigger_it_cannot_swap_is_named_too(self):
        self.add("Run make gen after a change in src/gen", "--on", "Edit:^src/(gen|old)/")
        out = self.move()
        self.assertIn("`^src/(gen|old)/` may still name the old place", out)
        self.assertIn("nsit move r1 --on 'Edit:...'", out)

    def test_the_command_it_gives_keeps_the_rest_of_the_rule(self):
        self.add("No console in src/gen", "--content", "console", "--pattern", "^src/(gen|old)/")
        self.assertIn("nsit enforce r1 --tool Edit --pattern '...' --content 'console'`", self.move())
        self.ok("enforce", "r1", "--tool", "Edit", "--pattern", "^src/(made|old)/", "--content", "from 'x")
        out = self.ok("--dry-run", "update", "r1", "--from", "src/made", "--to", "src/new")
        self.assertIn("--pattern '...' --content 'from '\\''x'`", out)
        self.ok("replace", "r1", "--rule", "Run make gen after src/made", "--words", "release", "--on", "Edit:^lib/", "--on", "Edit:^src/(made|old)/")
        out = self.ok("update", "r2", "--from", "src/made", "--to", "src/new")
        self.assertIn("nsit move r2 --words 'release' --on 'Edit:^lib/' --on 'Edit:...'`", out)

    def test_a_pattern_on_something_else_stays_without_a_word(self):
        self.add("Use make for src/gen, never npm install --force", "--pattern", r"npm\s+install.*--force")
        out = self.move()
        self.assertEqual(self.p.index()["rules"]["r1"]["enforce"]["pattern"], r"npm\s+install.*--force")
        self.assertNotIn("pattern", out)

    def test_a_longer_path_in_a_line_a_person_wrote_stays(self):
        self.p.write("CLAUDE.md", "# Shop\n- Use src/general/b.ts, not `src/gen/a.ts` or lib/src/gen.\n- See src/general.\n")
        self.ok("update", "CLAUDE.md:2", "--from", "src/gen", "--to", "src/made")
        self.assertIn("- Use src/general/b.ts, not `src/made/a.ts` or lib/src/gen.\n", self.p.read("CLAUDE.md"))
        before = self.p.read("CLAUDE.md")
        code, out, err = self.p.run("update", "CLAUDE.md:3", "--from", "src/gen", "--to", "src/new")
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.p.read("CLAUDE.md"), before)

    def test_the_line_that_names_the_path_is_the_one_updated(self):
        self.p.write("CLAUDE.md", "# Shop\n- See src/general.\n- See src/gen.\n")
        self.assertIn("moved to CLAUDE.md:3", self.ok("update", "CLAUDE.md:2", "--from", "src/gen", "--to", "src/made"))
        self.assertTrue(self.p.read("CLAUDE.md").endswith("- See src/general.\n- See src/made.\n"))

    def test_a_longer_path_in_a_kept_rule_stays(self):
        for args in ((), ("--paths", "src/gen/**,src/general/**")):
            with self.subTest(args=args):
                self.setUp()
                self.ok("add", "--force", "--rule", "Copy src/gen/a.ts to src/general/b.ts", "--why", "src/general reads src/gen", *args)
                self.move()
                rec = self.p.index()["rules"]["r1"]
                self.assertEqual(rec["text"].rstrip("."), "Copy src/made/a.ts to src/general/b.ts")
                self.assertEqual(rec["why"].rstrip("."), "src/general reads src/made")
                if args:
                    self.assertEqual(rec["scope"]["paths"], ["src/made/**", "src/general/**"])
                text = self.p.read(rec["file"])
                self.assertIn("Copy src/made/a.ts to src/general/b.ts", text)
                self.assertNotIn("madeeral", text + str(rec))

    def test_a_rule_that_names_only_a_longer_path_is_not_updated(self):
        self.add("Keep src/general small")
        code, out, err = self.p.run("update", "r1", "--from", "src/gen", "--to", "src/made")
        self.assertEqual(code, 4, out + err)

    def test_what_counts_as_the_whole_path_or_command(self):
        for text, old, new, want in (
                ("src/gen, src/gen/a.ts, `src/gen`, **src/gen**, src/gen.", "src/gen", "lib", "lib, lib/a.ts, `lib`, **lib**, lib."),
                ("./src/gen, @src/gen/a.md, /src/gen, **/src/gen/**", "src/gen", "lib", "./lib, @lib/a.md, /lib, **/lib/**"),
                ("**./src/gen** <./src/gen> {./src/gen,b} !/src/gen !**/src/gen |/src/gen| \u201c./src/gen\u201d", "src/gen", "lib",
                 "**./lib** <./lib> {./lib,b} !/lib !**/lib |/lib| \u201c./lib\u201d"),
                ("$X/src/gen ${X}/src/gen <root>/src/gen src/*/src/gen ./../src/gen", "src/gen", "lib", None),
                ("src/general src/gen.md src/gen-old src/gen_old", "src/gen", "lib", None),
                ("lib/src/gen ../src/gen my-src/gen ~/src/gen a/**/src/gen", "src/gen", "lib", None),
                ("src/a.ts:12 src/a.ts#top src/a.tsx src/a.ts.bak", "src/a.ts", "b.ts", "b.ts:12 b.ts#top src/a.tsx src/a.ts.bak"),
                ("HEAD:src/gen src/gen:ro src/gen->x", "src/gen", "lib", "HEAD:lib lib:ro lib->x"),
                ("src/gen/ src/general/", "src/gen/", "lib/", "lib/ src/general/"),
                ("npm run test, npm run test:unit, pnpm run test", "npm run test", "npm t", "npm t, npm run test:unit, pnpm run test"),
                ("npm run test:unit", "unit", "all", None),
                ("npm i --force --force-all", "--force", "-f", "npm i -f --force-all"),
                ("run ./gen.sh, not ../gen.sh", "./gen.sh", "make", "run make, not ../gen.sh"),
                ("src/gen", "src/gen", r"C:\1\g<0>", r"C:\1\g<0>")):
            with self.subTest(text=text, old=old):
                self.assertEqual(enforce.move_text(text, old, new), text if want is None else want)
                self.assertEqual(enforce.names(text, old), want is not None)

    def test_how_a_pattern_is_swapped(self):
        for pattern, old, new, want in (
                (r"^src/lib/admin-api\.ts$", "src/lib/admin-api.ts", "src/api/admin.v2.ts", r"^src/api/admin\.v2\.ts$"),
                (r"^src\/gen\/", "src/gen", "src/made", r"^src/made\/"),
                (r"\bsrc/gen\b", "src/gen/", "src/made/", r"\bsrc/made\b"),
                (r"(^|/)src/gen/.*\.ts$", "src/gen", "lib", r"(^|/)lib/.*\.ts$"),
                (r"\bnpm\s+run\s+test:unit\b", "npm run test:unit", "npm run unit", r"\bnpm\s+run\s+unit\b"),
                (r"npm run test:unit", "npm run test:unit", "npm test", "npm test"),
                (r"^\.github/old/", ".github/old", ".github/new", r"^\.github/new/"),
                (r"src/gen/|src/gen\.md", "src/gen", "src/made", r"src/made/|src/gen\.md"),
                (r"^src/general/", "src/gen", "src/made", r"^src/general/"),
                (r"^packages/a/src/gen/", "src/gen", "src/made", r"^packages/a/src/gen/"),
                (r"^src/gens?/", "src/gen", "src/made", r"^src/gens?/"),
                (r"^src/gen?/", "src/gen", "src/made", r"^src/gen?/"),
                (r"npm run test:unit", "npm run test", "npm run unit", r"npm run test:unit"),
                (r"npm run test:unit", "unit", "all", r"npm run test:unit"),
                (r"^(?:src/gen|lib)/", "src/gen", "src/made", r"^(?:src/made|lib)/"),
                (r"^src/gen/", "src/gen/", "src/made", r"^src/made/"), (r"^src/gen/", "src/gen", "src/made/", r"^src/made/"),
                (r"(?<=src/gen|src/old)/x", "src/gen", "src/made", r"(?<=src/gen|src/old)/x"),  # would not compile
                (r"\bnpm\s+run\s+gen\b", "npm run gen", "./gen.sh", r"\bnpm\s+run\s+gen\b"),  # \b\./ matches nothing
                (r"^npm run gen\b", "npm run gen", "./gen.sh", r"^\./gen\.sh\b"),
                (r"\bnpm run gen\b", "npm run gen", "make all/", r"\bmake all\b")):
            with self.subTest(pattern=pattern):
                got = move_pattern(pattern, old, new)
                self.assertEqual(got, want)
                re.compile(got)

    def test_when_a_pattern_may_still_name_the_old_place(self):
        for pattern, old, new, names in (
                (r"^src/(gen|old)/", "src/gen", "src/made", True), (r"\bgen\b", "src/gen", "src/made", True),
                (r"src/lib/(admin-api|x)\.ts", "src/lib/admin-api.ts", "src/api/admin.ts", True),
                (r"^src/general/", "src/gen", "src/made", False), (r"\bgen/", "src/gen", "lib/gen", False),
                (r"\bnpm\s+run\s+gen\b", "npm run gen", "./gen.sh", True),
                (r"npm run test:unit", "npm run test", "npm run unit", False),
                (r"^src/made/", "src/gen", "src/made", False), ("", "src/gen", "src/made", False)):
            with self.subTest(pattern=pattern):
                self.assertEqual(still_names(pattern, old, new), names)


if __name__ == "__main__":
    unittest.main()
