"""Every part of the plugin reads a path in the same way: one spelling can't hold in one check and slip past another."""

import os
import shutil
import tempfile
import unittest
import unittest.mock

from tests.helpers import Project
from tests.test_real_paths import link_folder

from nsit import enforce, frozen, moved, triggers, util

FILE = "src/billing/a.ts"


class OnePathCheck(unittest.TestCase):
    def setUp(self):
        self.p = Project("# Shop\n", files={FILE: "1\n", "src/app/b.ts": "1\n"})
        self.addCleanup(self.p.cleanup)
        self.root = self.p.root

    def readers(self, path, root=None):
        """What each check makes of a path: the block, the folder rule, the files left alone, the moved file."""
        root = root or self.root
        return {"block": enforce.subject("Edit", {"file_path": path}, root), "folder": triggers._rel(path, root),
                "left alone": frozen.breaks({"text": "Don't touch src/billing/", "scope": {"paths": ["src/billing/**"]}}, root, "Edit", path),
                "moved": (moved._uses(root, "Edit", {"file_path": path}, root)[0] or [None])[0]}

    def same(self, path, root=None):
        for name, got in self.readers(path, root).items():
            with self.subTest(name + ": " + path):
                self.assertEqual(got, FILE)

    def test_plain_spellings(self):
        for path in (FILE, "./" + FILE, os.path.join(self.root, *FILE.split("/")), self.root.replace(os.sep, "/") + "/" + FILE):
            self.same(path)

    def test_a_way_round_through_another_folder(self):
        self.same("src/app/../billing/a.ts")
        self.same(os.path.join(self.root, "src", "app", "..", "billing", "a.ts"))

    @unittest.skipUnless(os.name == "nt", "only Windows takes these for one folder")
    def test_the_project_in_other_letters(self):
        self.same(os.path.join(self.root.upper(), "src", "billing", "a.ts"))
        self.same(os.path.join(self.root, "src", "billing", "a.ts"), self.root.upper())
        self.assertEqual(util.project_path("Q:\\No\\Shop", "q:\\no\\shop\\src\\a.ts"), "src/a.ts")  # without the disk

    @unittest.skipUnless(os.name == "nt", "only Windows takes these for one folder")
    def test_a_block_holds_however_the_drive_is_spelled(self):
        code, out, err = self.p.run("add", "--rule", "Ask before a migration changes", "--why", "they run by themselves",
                                    "--tool", "Edit", "--pattern", "^src/billing/", "--block-first")
        self.assertEqual(code, 0, out + err)
        rest = os.path.join(self.root, "src", "billing", "a.ts")[1:]
        for drive in (self.root[0].upper(), self.root[0].lower()):
            out = self.p.hook("PreToolUse", tool_name="Edit", session_id="s" + drive,
                              tool_input={"file_path": drive + rest, "old_string": "1", "new_string": "2"})
            self.assertEqual(((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision"), "deny", drive)

    def test_the_project_behind_a_link(self):
        """As with /tmp on macOS, which is /private/tmp."""
        away = tempfile.mkdtemp(prefix="nsit-link-")
        self.addCleanup(shutil.rmtree, away, True)
        at = os.path.join(away, "shop")
        link_folder(at, self.root)
        self.addCleanup(os.rmdir if os.name == "nt" else os.unlink, at)  # before its folder is cleaned up
        self.same(os.path.join(at, "src", "billing", "a.ts"))
        self.same(os.path.join(os.path.realpath(self.root), "src", "billing", "a.ts"), at)

    def test_outside_is_outside(self):
        for path in (self.root + "-2/" + FILE, os.path.join(self.root, "..", "other", "a.ts"), "../" + FILE):
            got = self.readers(path)
            self.assertEqual((got["left alone"], got["moved"]), (None, None), path)
            self.assertNotEqual(got["block"], FILE)
            self.assertNotEqual(got["folder"], FILE)
            self.assertIsNone(util.project_path(self.root, path))
            self.assertIsNone(util.real_rel(self.root, path))

    def test_a_colon_and_two_slashes_make_no_address(self):
        top = self.root.replace(os.sep, "/")
        self.same(top + "/x://../" + FILE if os.name != "nt" else top.replace(":/", "://", 1) + "/" + FILE)

    @unittest.skipUnless(os.name == "nt", "only Windows has drive letters")
    def test_the_drive_as_git_bash_spells_it(self):
        drive, rest = os.path.splitdrive(self.root)
        top = "/" + drive[0].lower() + rest.replace(os.sep, "/")
        self.same(top + "/" + FILE)
        rec = {"text": "Don't touch src/billing/", "scope": {"paths": ["src/billing/**"]}}
        self.assertTrue(frozen.breaks(rec, self.root, "Bash", "rm %s/%s" % (top, FILE)))

    @unittest.skipUnless(os.name == "nt", "only Windows asks another machine for such a path")
    def test_another_machine_is_never_asked(self):
        asked, real = [], os.path.realpath

        def realpath(path, **how):
            if "host.invalid" in str(path):
                asked.append(path)
                return str(path)
            return real(path, **how)
        with unittest.mock.patch("os.path.realpath", realpath):
            util.project_path(self.root, "a.ts", "//host.invalid/share")
            for path in ("//host.invalid/share/a.ts", "\\\\host.invalid\\share\\a.ts"):
                self.assertIsNone(util.project_path(self.root, path))
                self.assertIsNone(util.real_rel(self.root, path))
                self.readers(path)
            triggers._paths_in("Bash", {"command": "curl https://host.invalid/share/a.ts"}, self.root)
        self.assertEqual(asked, [])

    def test_a_folder_named_with_a_slash_stays_a_folder(self):
        self.assertEqual(triggers._rel(os.path.join(self.root, "src") + "/", self.root), "src/")
        self.assertEqual(triggers._rel("./src/", self.root), "src/")

    def test_a_block_on_a_value_as_it_came_still_holds(self):
        """A rule for any tool may ask for the slash of a folder, or for an address that is no path here."""
        for pattern, path in (("^secrets/", "secrets/"), ("^secrets/", "./secrets/"), ("s3://private", "s3://private/x"),
                              ("^secrets/", os.path.join(self.root, "secrets") + "/")):
            with self.subTest(path):
                self.assertRegex(enforce.subject("Grep", {"path": path}, self.root), pattern)
        code, out, err = self.p.run("add", "--rule", "Ask before you look in secrets", "--why", "they are private", "--tool", "*",
                                    "--pattern", "^secrets/", "--block-first")
        self.assertEqual(code, 0, out + err)
        out = self.p.hook("PreToolUse", tool_name="Grep", session_id="s", tool_input={"pattern": "x", "path": "secrets/"})
        self.assertEqual(((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")

    def test_from_a_subfolder_beside_one_named_like_the_project(self):
        name = os.path.basename(self.root)
        got = triggers._paths_in("Bash", {"command": "cat ../%s/src/a.ts" % name}, self.root, "packages/api")
        self.assertIn("packages/%s/src/a.ts" % name, got)

    @unittest.skipUnless(os.name == "nt", "only Windows has drive letters")
    def test_cd_to_the_drive_as_git_bash_spells_it(self):
        drive, rest = os.path.splitdrive(self.root)
        top = "/" + drive[0].lower() + rest.replace(os.sep, "/")
        paths, scripts = moved._uses(self.root, "Bash", {"command": "cd %s && node %s && npm run old" % (top, FILE)}, self.root)
        self.assertIn(FILE, paths)
        self.assertEqual(scripts, [("script", "old", "")])

    def test_odd_values(self):
        for path in ("a\0b", "", "."):
            util.project_path(self.root, path)
            self.readers(path)
        self.assertEqual(util.project_path(self.root, self.root), ".")
        self.assertEqual(util.project_path(self.root, "b.ts", os.path.join(self.root, "src", "app")), "src/app/b.ts")
        self.assertEqual((util.below(self.root, self.root), util.below(self.root, os.path.dirname(self.root)),
                          util.below(self.root, os.path.join(self.root, "src", "app"))), ("", "", "src/app"))


if __name__ == "__main__":
    unittest.main()
