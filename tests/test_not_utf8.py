"""A CLAUDE.md saved in another encoding is left alone: nsit says so and changes nothing, instead of damaging it."""

import os
import unittest

from tests.helpers import RECORDS, Project

TEXT = "# Caf\u00e9\n\n- Pr\u00fcfe zuerst die Tests.\n- Use tabs in all files.\n"
ENCODINGS = {"latin-1": TEXT.encode("latin-1"), "utf-16": TEXT.encode("utf-16"),
             "utf-16 without a mark": "# Shop\n\n\n- Use tabs in all files.\n".encode("utf-16-le")}


class NotUtf8(unittest.TestCase):
    def project(self, raw):
        p = Project(claude_md="# Shop\n")
        self.addCleanup(p.cleanup)
        self.put(p, raw)
        return p

    def put(self, p, raw, path="CLAUDE.md"):
        with open(p.path(path), "wb") as f:
            f.write(raw)

    def raw(self, p, path="CLAUDE.md"):
        with open(p.path(path), "rb") as f:
            return f.read()

    def records(self, p):
        return sorted(os.listdir(p.path(RECORDS))) if p.exists(RECORDS) else []

    def refused(self, p, raw, *args):
        code, out, err = p.run(*args)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(out, "")
        self.assertIn("CLAUDE.md is not saved as UTF-8", err)
        self.assertEqual(self.raw(p), raw)

    def test_adding_a_rule_changes_nothing_and_says_why(self):
        for name, raw in ENCODINGS.items():
            with self.subTest(encoding=name):
                p = self.project(raw)
                for extra in ([], ["--dry-run"]):
                    self.refused(p, raw, *(extra + ["add", "--rule", "Store money as cents", "--why", "floats lose some"]))
                self.assertEqual(self.records(p), [])

    def test_a_line_in_it_is_not_changed_either(self):
        raw = ENCODINGS["latin-1"]
        p = self.project(raw)
        for args in (["replace", "CLAUDE.md:4", "--rule", "Use two spaces in all files", "--why", "the formatter does"],
                     ["retire", "CLAUDE.md:4", "--reason", "the formatter does it"],
                     ["move", "CLAUDE.md:4", "--paths", "src/**"],
                     ["update", "CLAUDE.md:4", "--from", "tabs", "--to", "spaces"],
                     ["enforce", "CLAUDE.md:4", "--content", "^  "]):
            with self.subTest(command=args[0]):
                self.refused(p, raw, *args)
        self.assertEqual(self.records(p), [])
        self.assertFalse(p.exists(".claude/never-say-it-twice/archive.md"))

    def test_a_kept_rule_in_it_is_not_changed_either(self):
        for enc in ("latin-1", "utf-16"):  # in UTF-16 the rule's own line can't be found
            p = self.project(TEXT.encode("utf-8"))
            p.run("add", "--rule", "Keep the header of src/old", "--why", "it is linked", "--force")
            raw = self.raw(p).decode("utf-8").encode(enc)
            self.put(p, raw)
            before = p.index()["rules"]
            for args in (["update", "r1", "--from", "src/old", "--to", "src/new"], ["why", "r1", "it is quoted"],
                         ["enforce", "r1", "--pattern", "rm header"], ["break", "r1", "--what", "removed it"],
                         ["move", "r1", "--paths", "src/**"], ["replace", "r1", "--rule", "Keep the footer", "--why", "x"],
                         ["retire", "r1", "--reason", "gone"]):
                with self.subTest(encoding=enc, command=args[0]):
                    self.refused(p, raw, *args)
                    self.assertEqual(p.index()["rules"], before)

    def test_check_still_reports_and_names_the_rule_that_waits(self):
        p = self.project(TEXT.encode("utf-8"))
        p.run("add", "--rule", "Keep the old header", "--until", "path-exists:done.txt", "--force")
        raw = self.raw(p).decode("utf-8").encode("latin-1")
        self.put(p, raw)
        p.write("done.txt", "x\n")
        code, out, err = p.run("check")
        self.assertEqual(code, 0, out + err)
        self.assertIn("r1 has ended but stays, because CLAUDE.md is not saved as UTF-8", out)
        self.assertIn("No command keeps failing.", out)
        self.assertEqual(self.raw(p), raw)

    def test_a_folder_rule_is_kept_as_it_does_not_touch_the_file(self):
        p = self.project(ENCODINGS["latin-1"])
        code, out, err = p.run("add", "--rule", "Store money as cents", "--paths", "src/**")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.raw(p), ENCODINGS["latin-1"])

    def test_utf_8_works_with_accents_and_with_a_mark(self):
        for raw in (TEXT.encode("utf-8"), TEXT.encode("utf-8-sig")):
            p = self.project(raw)
            code, out, err = p.run("add", "--rule", "Store money as cents", "--why", "floats lose some")
            self.assertEqual(code, 0, out + err)
            self.assertTrue(self.raw(p).startswith(raw.rstrip(b"\n")))

    def test_a_block_holds_when_the_file_was_saved_anew(self):
        p = self.project(TEXT.encode("utf-8"))
        p.run("add", "--rule", "Never run npm install --force", "--why", "it broke the lockfile",
              "--tool", "Bash", "--pattern", "npm install --force")
        raw = self.raw(p).decode("utf-8").encode("latin-1")
        self.put(p, raw)
        call = {"tool_name": "Bash", "tool_input": {"command": "npm install --force"}}
        first = p.hook("PreToolUse", **call)["hookSpecificOutput"]
        self.assertIn("goes against rule", first.get("additionalContext", ""))
        second = p.hook("PreToolUse", **call)["hookSpecificOutput"]
        self.assertEqual(second.get("permissionDecision"), "deny")
        self.assertEqual(self.raw(p), raw)

    def test_a_rule_that_ended_waits_and_the_others_retire(self):
        p = self.project(TEXT.encode("utf-8"))
        p.run("add", "--rule", "Keep the old header", "--until", "path-exists:done.txt", "--force")
        p.run("add", "--rule", "Keep the old footer", "--until", "path-exists:done.txt", "--paths", "src/**", "--force")
        raw = self.raw(p).decode("utf-8").encode("latin-1")
        self.put(p, raw)
        p.write("done.txt", "x\n")
        out = p.hook("SessionStart", source="startup")
        self.assertIn("Keep the old footer", str(out))
        self.assertEqual(self.raw(p), raw)
        self.assertEqual({r["text"]: r["status"] for r in p.index()["rules"].values()},
                         {"Keep the old header.": "active", "Keep the old footer.": "retired"})


if __name__ == "__main__":
    unittest.main()
