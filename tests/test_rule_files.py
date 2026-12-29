"""One file per rule (decision 3): ids that never clash, records that merge, and old projects converted.

These tests look at real ids, not the stand-ins the other tests use (see helpers.py).
"""

import json
import os
import re
import subprocess
import sys
import unittest

from tests.helpers import Project, git, planted

from nsit import rules as R

RECORDS = ".claude/never-say-it-twice/records"
OLD_INDEX = ".claude/never-say-it-twice/index.json"
KEPT_INDEX = ".claude/never-say-it-twice/index-before-rule-files.json"
GUARD = ".claude/never-say-it-twice/guard.py"
NEW_ID = re.compile(r"^[a-z]+(?:-[a-z]+)*-[%s]{3}$" % R.LETTERS)


def out_of(p, cwd, *args):
    r = subprocess.run(["git"] + list(args), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    return r.returncode, r.stdout


def records(p):
    folder = p.path(RECORDS)
    return sorted(n[:-5] for n in os.listdir(folder) if n.endswith(".json")) if os.path.isdir(folder) else []


class Ids(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Project\n", stand_ins=False)

    def tearDown(self):
        self.p.cleanup()

    def add(self, *args):
        code, out, err = self.p.run("add", "--force", *args)
        self.assertEqual(code, 0, out + err)
        return records(self.p)

    def test_a_new_rule_gets_a_few_of_its_words_and_three_letters(self):
        (rid,) = self.add("--rule", "Never run supabase db reset", "--why", "it wipes the shared database")
        self.assertRegex(rid, NEW_ID)
        self.assertTrue(rid.startswith("no-run-supabase-db-reset-"), rid)
        rec = json.loads(self.p.read(RECORDS + "/" + rid + ".json"))
        self.assertEqual((rec["text"], rec["why"]), ("Never run supabase db reset.", "it wipes the shared database."))
        self.assertIn("<!-- nsit:%s |" % rid[-3:], open(self.p.path("CLAUDE.md"), encoding="utf-8").read())
        self.assertFalse(self.p.exists(OLD_INDEX))  # no shared index any more

    def test_a_folder_rule_file_is_named_by_its_id(self):
        (rid,) = self.add("--rule", "Start every migration with a Purpose comment", "--why", "names say little",
                          "--paths", "supabase/migrations/**")
        self.assertTrue(os.path.isfile(self.p.path(".claude/rules/never-say-it-twice/%s.md" % rid)))

    def test_the_same_words_twice_get_different_ids(self):
        self.add("--rule", "Use tabs", "--why", "the team agreed")
        ids = self.add("--rule", "Use tabs", "--why", "again, on another day", "--paths", "web/**")
        self.assertEqual(len(ids), 2)
        self.assertEqual({i[:-4] for i in ids}, {"use-tabs"})

    def test_a_secret_in_the_rule_never_reaches_an_id_or_a_file_name(self):
        token = planted()["github"]
        (rid,) = self.add("--rule", "Never paste %s into issues" % token, "--why", "it is the deploy token")
        self.assertTrue(rid.startswith("no-paste-issues-"), rid)
        names = " ".join(n for _, dirs, files in os.walk(self.p.path(".claude")) for n in dirs + files).lower()
        for i in range(0, len(token) - 6):
            self.assertNotIn(token[i:i + 6].lower(), names)

    def test_words_with_no_plain_letters_make_rule(self):
        self.assertEqual(R.id_words("Не используй табы"), "rule")
        self.assertEqual(R.id_words("Pin node 20.11 and pnpm 9"), "pin-node-pnpm")
        self.assertEqual(R.id_words("Don't touch the v2 API"), "no-touch-api")


class Branches(unittest.TestCase):
    """Two people keep, enforce and retire different rules on their own branches, then merge."""

    def setUp(self):
        self.p = Project(claude_md="# Project\n", files={"src/a.ts": "x\n", "docs/guide.md": "y\n"}, stand_ins=False)
        self.base = out_of(self.p, self.p.root, "rev-parse", "--abbrev-ref", "HEAD")[1].strip()

    def tearDown(self):
        self.p.cleanup()

    def ok(self, *args):
        code, out, err = self.p.run(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def commit(self, message):
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", message)

    def new_since(self, before):
        (rid,) = set(records(self.p)) - set(before)
        return rid

    def work(self, branch, rule, folder, retire):
        git(self.p.root, "checkout", "-q", "-b", branch, self.base)
        before = records(self.p)
        self.ok("add", "--force", "--rule", rule, "--why", "the team agreed", "--paths", folder + "/**")
        rid = self.new_since(before)
        self.ok("enforce", rid, "--tool", "Edit", "--pattern", "^%s/legacy/" % folder)
        self.ok("retire", retire, "--reason", "%s no longer needs it" % branch)
        self.commit(branch)
        return rid

    def test_rules_kept_on_two_branches_merge_without_a_conflict(self):
        ids = {}
        for name, rule, folder in (("old-docs", "Keep docs short", "docs"), ("old-src", "Comment every export", "src")):
            before = records(self.p)
            self.ok("add", "--force", "--rule", rule, "--why", "people skim", "--paths", folder + "/**")
            ids[name] = self.new_since(before)
        self.ok("retire", ids["old-docs"], "--reason", "a first retirement, so the archive is there")
        self.ok("add", "--force", "--rule", "Name tests after what they check", "--why", "readable failures",
                "--paths", "tests/**")
        third = [r for r in records(self.p) if r not in ids.values()][0]
        self.commit("base rules")

        a = self.work("a", "Use pnpm in web", "web", ids["old-src"])
        b = self.work("b", "Use uv in api", "api", third)
        code, said = out_of(self.p, self.p.root, "merge", "-q", "--no-edit", "a")
        self.assertEqual(code, 0, said)  # no conflict in a record, the guard, the archive or its attributes
        self.assertEqual(out_of(self.p, self.p.root, "status", "--porcelain")[1], "")

        listed = self.ok("list", "--all")
        for rid in (a, b):
            self.assertIn(rid, listed)
        archive = self.p.read(".claude/never-say-it-twice/archive.md")
        for rid in (ids["old-docs"], ids["old-src"], third):
            self.assertEqual(archive.count("## %s:" % rid), 1, archive)
        guard = subprocess.run([sys.executable, self.p.path(GUARD), "--list"], cwd=self.p.root,
                               stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertIn("/^web/legacy//", guard)
        self.assertIn("/^api/legacy//", guard)

    def test_the_guard_is_the_same_file_whatever_the_rules(self):
        self.ok("add", "--force", "--rule", "Never hand-edit the generated client", "--why", "it is generated",
                "--tool", "Edit", "--pattern", "^src/gen/")
        first = self.p.read(GUARD)
        self.ok("add", "--force", "--rule", "Never edit lockfiles", "--why", "pnpm writes them",
                "--tool", "Edit", "--pattern", "pnpm-lock")
        self.assertEqual(self.p.read(GUARD), first)
        listing = subprocess.run([sys.executable, self.p.path(GUARD), "--list"], cwd=self.p.root,
                                 stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertIn("/^src/gen//", listing)
        self.assertIn("/pnpm-lock/", listing)


class Conflicts(unittest.TestCase):
    """Two edits to the same rule can still clash: then nsit and the guard say so instead of passing."""

    def setUp(self):
        self.p = Project(claude_md="# Project\n", stand_ins=False)

    def tearDown(self):
        self.p.cleanup()

    def test_a_record_with_conflict_markers_is_named(self):
        self.p.run("add", "--force", "--rule", "Never edit lockfiles", "--why", "pnpm writes them",
                   "--tool", "Edit", "--pattern", "pnpm-lock")
        (rid,) = records(self.p)
        path = self.p.path(RECORDS + "/" + rid + ".json")
        text = open(path, encoding="utf-8").read()
        with open(path, "w", encoding="utf-8") as f:
            f.write("<<<<<<< HEAD\n" + text + "=======\n" + text + ">>>>>>> b\n")
        code, out, err = self.p.run("list")
        self.assertNotEqual(code, 0)
        self.assertIn("git conflict markers", err)
        self.assertIn(rid, err)
        guard = subprocess.run([sys.executable, self.p.path(GUARD)], cwd=self.p.root,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(guard.returncode, 2)  # a commit must not pass by accident
        self.assertIn(rid, guard.stderr)


def old_record(rid, text, why, place="inline", file="CLAUDE.md"):
    rec = R.new_record(rid, text, why, "Ana", "2026-11-0%sT10:00Z" % rid[1:], {"kind": "prompt", "text": text})
    rec["place"], rec["file"] = place, file
    return rec


class Converting(unittest.TestCase):
    """A project kept with the shared index (r1, r2) is moved to one file per rule the first time it is read."""

    def setUp(self):
        self.old = {"version": 1, "next_id": 3, "revision": 7, "rules": {
            "r1": old_record("r1", "Use tabs.", "The team agreed."),
            "r2": old_record("r2", "Keep docs short.", "People skim.", "rules",
                             ".claude/rules/never-say-it-twice/r2-keep-docs-short.md")}}
        self.p = Project(claude_md="# Project\n\n## Agreed rules\n\n- Use tabs. Why: The team agreed.\n"
                                   "<!-- nsit:r1 | who: Ana | when: 2026-11-01T10:00Z -->\n",
                         files={".claude/rules/never-say-it-twice/r2-keep-docs-short.md": "Keep docs short.\n",
                                OLD_INDEX: json.dumps(self.old, indent=2) + "\n"}, stand_ins=False)

    def tearDown(self):
        self.p.cleanup()

    def test_every_rule_gets_its_record_and_keeps_its_id(self):
        code, out, err = self.p.run("list")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(records(self.p), ["r1", "r2"])
        self.assertEqual(json.loads(self.p.read(RECORDS + "/r1.json")), self.old["rules"]["r1"])
        self.assertFalse(self.p.exists(OLD_INDEX))
        self.assertEqual(json.loads(self.p.read(KEPT_INDEX)), self.old)  # a copy of the old index is kept
        code, out, err = self.p.run("retire", "r1", "--reason", "we moved to spaces")  # the same rule as before
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Use tabs", self.p.read("CLAUDE.md"))
        self.assertEqual(json.loads(self.p.read(RECORDS + "/r1.json"))["status"], "retired")

    def test_the_person_is_told_at_session_start(self):
        out = self.p.hook("SessionStart", source="startup")
        self.assertIn("each kept rule now has its own file (2 moved to .claude/never-say-it-twice/records/)",
                      out["systemMessage"])
        self.assertIn("index-before-rule-files.json", out["systemMessage"])
        again = self.p.hook("SessionStart", source="startup", session_id="s2") or {}
        self.assertNotIn("own file", again.get("systemMessage", ""))

    def test_a_rule_whose_id_is_taken_gets_a_new_one_and_is_never_dropped(self):
        other = old_record("r2", "Name tests after what they check.", "Readable failures.", "rules",
                           ".claude/rules/never-say-it-twice/r2-name-tests.md")
        self.p.write(RECORDS + "/r2.json", json.dumps(other, indent=2) + "\n")  # kept on a branch already converted
        code, out, err = self.p.run("list")
        self.assertEqual(code, 0, out + err)
        texts = {json.loads(self.p.read(RECORDS + "/" + r + ".json"))["text"]: r for r in records(self.p)}
        self.assertEqual(set(texts), {"Use tabs.", "Keep docs short.", "Name tests after what they check."})
        moved = texts["Keep docs short."]
        self.assertRegex(moved, NEW_ID)
        self.assertEqual(json.loads(self.p.read(RECORDS + "/" + moved + ".json"))["was"], "r2")
        self.assertEqual(texts["Name tests after what they check."], "r2")

    def test_a_broken_old_index_is_left_alone(self):
        self.p.write(OLD_INDEX, '{"rules": {')
        code, out, err = self.p.run("list")
        self.assertNotEqual(code, 0)
        self.assertIn("index.json is not valid JSON", err)
        self.assertTrue(self.p.exists(OLD_INDEX))
        self.assertEqual(records(self.p), [])


if __name__ == "__main__":
    unittest.main()
