"""Private rules (`nsit add --private`): kept for one person in one project, in folders git ignores."""

import json
import os
import subprocess
import unittest

from tests.helpers import Project, git, planted

from nsit import places as P
from nsit import rules as R
from nsit import tidy as T

CLAUDE_MD = "# Demo\n\n## Notes\n\n- Keep the README short.\n"
LOADED = ".claude/rules/never-say-it-twice/private/"
KEPT = ".claude/never-say-it-twice/private/"
SHARED_RECORDS = ".claude/never-say-it-twice/records"
ARCHIVE = ".claude/never-say-it-twice/archive.md"
SCOPES = ([], ["--paths", "src/**"], ["--words", "deploy"], ["--on", "Bash:git push"])


class PrivateRules(unittest.TestCase):
    def setUp(self):
        self.p = self.project()

    def project(self, claude_md=CLAUDE_MD, **files):
        p = Project(claude_md=claude_md, files=dict({"src/a.ts": "export const a = 1;\n"}, **files), stand_ins=False)
        self.addCleanup(p.cleanup)
        return p

    def ok(self, *args, **kw):
        code, out, err = self.p.run(*args, **kw)
        self.assertEqual(code, 0, out + err)
        return out

    def refused(self, *args):
        code, out, err = self.p.run(*args)
        self.assertEqual(code, 2, out + err)
        return err

    def rules(self):
        return R.Index(self.p.root, P.Files(self.p.root)).rules

    def add(self, rule, *extra):
        """Keep a rule and return its record."""
        before = set(self.rules())
        self.ok("add", "--force", "--rule", rule, "--why", "zebra reasons", *extra)
        rules = self.rules()
        rid, = set(rules) - before
        return rules[rid]

    def staged(self):
        """Everything `git add -A` would put in the next commit: the names and the text."""
        git(self.p.root, "add", "-A")
        return subprocess.run(["git", "diff", "--cached", "HEAD"], cwd=self.p.root, check=True,
                              stdout=subprocess.PIPE).stdout.decode("utf-8").lower()

    def assertNothingShared(self, *words):
        staged = self.staged()
        for word in words or ("zebra",):
            self.assertNotIn(word.lower(), staged)

    # ---------- where it lives ----------

    def test_git_takes_no_word_of_a_private_rule(self):
        for scope in SCOPES:
            with self.subTest(scope=scope):
                self.p = self.project()
                rec = self.add("Zebra tests run on port 5433", "--private", *scope)
                self.assertIs(rec["private"], True)
                self.assertTrue(rec["file"].startswith((LOADED, KEPT + "store/")), rec["file"])
                self.assertIn("Zebra tests run", self.p.read(rec["file"]))
                self.assertTrue(self.p.exists(KEPT + "records/%s.json" % rec["id"]))
                self.assertNothingShared("zebra", "private/")

    def test_a_whole_life_leaves_nothing_shared(self):
        for scope in SCOPES:
            with self.subTest(scope=scope):
                self.p = self.project()
                rid = self.add("Never run zebra install", "--private", *scope)["id"]
                self.ok("break", rid, "--what", "ran zebra install", "--pattern", "zebra install")
                self.ok("why", rid, "zebra drifts")
                self.ok("update", rid, "--from", "zebra", "--to", "zebras")
                self.ok("move", rid, "--paths", "src/**")
                self.ok("retire", rid, "--reason", "zebra is gone")
                self.ok("restore", rid, "--reason", "zebra is back")
                self.ok("replace", rid, "--rule", "Never run zebra at all")
                self.assertNothingShared()
                self.assertIn("zebra is gone", self.p.read(KEPT + "archive.md"))
                self.assertFalse(self.p.exists(ARCHIVE))
                new, = [r for r in self.rules().values() if r["status"] == "active"]
                self.assertIs(new["private"], True)
                self.assertTrue(new["file"].startswith(LOADED), new["file"])

    def test_a_project_wide_one_loads_in_every_session_and_leaves_an_agents_md_on(self):
        self.p = self.project(claude_md=None, **{"AGENTS.md": "# Demo\n"})
        rec = self.add("Explain zebra things in Albanian", "--private")
        self.assertNotIn("paths:", self.p.read(rec["file"]))
        self.assertFalse(self.p.exists("CLAUDE.md") or self.p.exists("CLAUDE.local.md"))

    def test_an_ignore_file_that_lets_things_through_is_put_right(self):
        self.p.write(KEPT + ".gitignore", "!*\n")
        self.add("Zebra tests run on port 5433", "--private")
        self.assertNothingShared()

    def test_a_dry_run_writes_nothing(self):
        out = self.ok("--dry-run", "add", "--private", "--rule", "Zebra tests run on port 5433")
        self.assertIn("dry run", out)
        self.assertFalse(self.p.exists(KEPT) or self.p.exists(LOADED))

    def test_the_output_says_it_stays_here(self):
        self.assertIn("only on this machine", self.ok("add", "--private", "--rule", "Zebra tests run on port 5433"))
        self.assertIn("[private]", self.ok("list"))

    def test_json_can_say_it_too(self):
        self.ok("add", "--json", "-", stdin=json.dumps({"rule": "Zebra tests run on port 5433", "private": True}))
        self.assertNothingShared()

    def test_a_secret_stays_out_of_it_too(self):
        secret = planted()["github"]
        self.add("Use %s for zebra" % secret, "--private")
        self.assertNotIn(secret, self.p.kept_text())

    def test_similar_says_which_are_private(self):
        self.add("Use pnpm, not npm", "--private")
        self.assertIn("(private)", self.ok("similar", "use pnpm, not npm"))

    def test_a_draft_can_be_kept_private(self):
        self.p.hook("UserPromptSubmit", prompt="from now on always run the zebra tests on port 5433")
        self.ok("keep", "d1", "--private", "--rule", "Run the zebra tests on port 5433")
        self.assertNothingShared()

    # ---------- CLAUDE.local.md ----------

    def local(self, text="# Mine\n\n- Run the zebra tests on port 5433.\n"):
        self.p = self.project(**{".gitignore": "CLAUDE.local.md\n"})
        self.p.write("CLAUDE.local.md", text)

    def test_a_rule_in_claude_local_md_has_a_private_record(self):
        self.local()
        rec = self.add("Explain zebra things in Albanian", "--file", "CLAUDE.local.md")
        self.assertEqual((rec["file"], rec["private"]), ("CLAUDE.local.md", True))
        self.assertIn("Explain zebra things", self.p.read("CLAUDE.local.md"))
        self.assertNothingShared()

    def test_whatever_is_done_to_a_line_in_it_stays_private(self):
        line = "CLAUDE.local.md:3"
        for call in (["break", line, "--what", "used zebra"], ["why", line, "zebra"], ["adopt", line],
                     ["enforce", line, "--pattern", "zebra"], ["retire", line, "--reason", "zebra"],
                     ["replace", line, "--rule", "Run the zebra tests on port 1"],
                     ["replace", line, "--rule", "Run the zebra tests on port 1", "--paths", "src/**"],
                     ["move", line, "--paths", "src/**"], ["update", line, "--from", "5433", "--to", "5434"]):
            with self.subTest(call=call):
                self.local()
                self.ok(*call)
                self.assertNothingShared()
                self.assertFalse(self.p.exists(SHARED_RECORDS) and os.listdir(self.p.path(SHARED_RECORDS)))

    def test_it_says_when_git_would_take_claude_local_md(self):
        note = "git doesn't ignore CLAUDE.local.md"
        self.assertIn(note, self.ok("add", "--rule", "Zebra tests run on port 5433", "--file", "CLAUDE.local.md"))
        self.local()
        self.assertNotIn(note, self.ok("add", "--force", "--rule", "Say zebra", "--file", "CLAUDE.local.md"))

    def test_a_shared_file_is_refused(self):
        for name in ("CLAUDE.md", "AGENTS.md", ".claude/rules/team.md"):
            self.assertIn("shared", self.refused("add", "--private", "--rule", "Say zebra", "--file", name))
        self.assertNothingShared()

    def test_a_local_file_that_links_to_a_shared_one_is_shared(self):
        try:
            os.symlink("CLAUDE.md", self.p.path("CLAUDE.local.md"))
        except OSError:
            self.skipTest("no links here")
        self.refused("add", "--private", "--rule", "Say zebra", "--file", "CLAUDE.local.md")
        self.assertNotIn("private", self.add("Say hello", "--file", "CLAUDE.local.md"))

    # ---------- it holds like any rule ----------

    def test_it_blocks_and_comes_up(self):
        self.add("Never run zebra install", "--private", "--pattern", "zebra install", "--block-first")
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "zebra install"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.add("Say the zebra word first", "--private", "--words", "deploy")
        self.assertIn("zebra word", json.dumps(self.p.hook("UserPromptSubmit", prompt="deploy it")))

    def test_it_blocks_when_it_is_the_only_rule(self):
        rec = self.add("Never run zebra install", "--private", "--pattern", "zebra install", "--block-first")
        self.assertFalse(self.p.exists(SHARED_RECORDS))
        for other in ("retire %s --reason x" % rec["id"],):  # and taking the block off asks first
            out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "nsit " + other})
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_its_end_retires_it_into_its_own_archive(self):
        self.add("Use the zebra API", "--private", "--until", "path-gone:src/a.ts")
        git(self.p.root, "rm", "-q", "src/a.ts")
        git(self.p.root, "commit", "-q", "-m", "gone")
        note = json.dumps(self.p.hook("SessionStart", source="startup"))
        self.assertIn(KEPT + "archive.md", note)
        self.assertEqual([r["status"] for r in self.rules().values()], ["retired"])
        self.assertIn("zebra", self.p.read(KEPT + "archive.md").lower())
        self.assertNothingShared()

    # ---------- nothing private where others read ----------

    def test_the_commit_check_and_the_report_leave_it_out(self):
        self.add("Never write zebra", "--private", "--tool", "Edit", "--content", "zebra")
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/guard.py"))
        self.assertNotIn("Never write zebra", self.ok("guard"))
        self.add("Never write giraffe", "--tool", "Edit", "--content", "giraffe")
        out = self.ok("report", "--out", "rules.md")
        self.assertIn("1 private rule", out)
        self.assertIn("giraffe", self.p.read("rules.md"))
        self.assertNotIn("zebra", self.p.read("rules.md").replace("zebra reasons", "").lower())
        self.assertNotIn("Never write zebra", self.ok("report", "--all"))

    def test_it_never_takes_the_place_of_a_shared_rule(self):
        shared = self.add("Use giraffe for tests")
        for ref in (shared["id"], "CLAUDE.md:5"):
            self.assertIn("shared", self.refused("replace", ref, "--private", "--rule", "Use zebra for tests"))
        self.assertEqual(self.rules()[shared["id"]]["status"], "active")
        self.assertNothingShared("use zebra")

    def test_a_private_add_is_not_sent_to_replace_a_shared_line(self):
        self.p = self.project(claude_md="# Demo\n\n- Store dates in local time.\n")
        out = self.ok("add", "--private", "--rule", "Save dates in UTC", "--source", "from now on, dates are saved in UTC")
        self.assertNotIn("nsit replace", out)

    def similar(self, rule, *extra):
        code, out, err = self.p.run("add", "--rule", rule, "--pattern", "npm install", "--correction", *extra)
        self.assertEqual(code, 3, out + err)
        return out

    def test_an_add_is_never_sent_to_change_a_rule_of_the_other_side(self):
        for there, new in (([], ["--private"]), (["--private"], [])):
            with self.subTest(new=new):
                self.p = self.project()
                other = self.add("Use pnpm, not npm", *there)
                out = self.similar("Use pnpm, not npm", *new)
                self.assertIn("--force", out)
                for verb in ("replace", "enforce", "break"):
                    self.assertNotIn(verb + " ", out)
                own = self.add("Use pnpm, not npm, for packages", *new)  # with one of each side, only its own is named
                out = self.similar("Use pnpm, not npm", *new)
                self.assertIn("nsit enforce %s" % own["id"], out)
                self.assertNotRegex(out, "(replace|enforce|break) %s" % other["id"])

    def test_a_rule_an_older_version_kept_in_claude_local_md_counts_as_shared(self):
        rec = self.add("Use pnpm, not npm", "--file", "CLAUDE.local.md")
        path = "records/%s.json" % rec["id"]
        self.p.write(".claude/never-say-it-twice/" + path, self.p.read(KEPT + path))
        os.remove(self.p.path(KEPT + path))
        self.assertNotIn("nsit enforce", self.similar("Use pnpm, not npm", "--private"))

    def test_a_project_decision_is_never_sent_into_a_private_rule(self):
        rid = self.add("Use npm to install packages", "--private")["id"]
        said = "We no longer use npm to install packages, from now on always use pnpm to install packages"
        self.assertNotIn(rid, json.dumps(self.p.hook("UserPromptSubmit", prompt=said)))
        self.assertNotIn("replace " + rid, json.dumps(self.p.hook("SessionStart", source="startup", session_id="s2")))
        _, out, _ = self.p.run("add", "--rule", "Use pnpm to install packages", "--source", said)
        self.assertNotIn("replace " + rid, out)
        self.ok("keep", "d1", "--force", "--rule", "Use pnpm to install packages")
        self.assertIn("Use pnpm to install packages", self.p.read("CLAUDE.md"))

    def test_a_correction_still_names_the_private_rule_it_is_about(self):
        rid = self.add("Use pnpm, not npm, to install packages", "--private")["id"]
        said = "no, I told you: use pnpm, not npm, to install packages"
        self.assertIn(rid, json.dumps(self.p.hook("UserPromptSubmit", prompt=said)))

    def test_of_two_copies_the_private_one_goes(self):
        private = self.add("Use pnpm, not npm, to install packages", "--private")
        self.ok("add", "--force", "--rule", "Use pnpm, not npm, to install packages")  # no reason, so the weaker one
        files = P.Files(self.p.root)
        found = [i for i in T.scan(self.p.root, files, R.Index(self.p.root, files)) if i["kind"] == "duplicate"]
        self.assertEqual([i["fix"].split()[:3] for i in found], [["nsit", "retire", private["id"]]])

    def test_a_contradiction_never_changes_the_shared_rule(self):
        for lockfile in ("package-lock.json", "pnpm-lock.yaml", None):  # the code agrees with yours, theirs, neither
            with self.subTest(lockfile=lockfile):
                self.p = self.project(**({lockfile: ""} if lockfile else {}))
                shared = self.add("Use pnpm to install packages")
                private = self.add("Use npm to install packages", "--private")
                files = P.Files(self.p.root)
                item, = [i for i in T.scan(self.p.root, files, R.Index(self.p.root, files)) if i["kind"] == "contradiction"]
                self.assertIn("nsit retire %s" % private["id"], item["fix"])
                self.assertNotIn("nsit retire %s" % shared["id"], item["fix"])

    # ---------- shared rules stay as they were ----------

    def test_a_shared_record_says_nothing_about_it(self):
        rec = self.add("Use giraffe for tests")
        self.assertNotIn("private", rec)
        self.assertEqual(rec["file"], "CLAUDE.md")
        self.assertFalse(self.p.exists(KEPT))

    def test_the_folder_decides_not_the_record(self):
        rec = self.add("Use giraffe for tests")
        path = SHARED_RECORDS + "/%s.json" % rec["id"]
        self.p.write(path, json.dumps(dict(json.loads(self.p.read(path)), private=True)))
        self.assertNotIn("private", self.rules()[rec["id"]])

    def test_of_two_records_with_one_id_the_shared_one_counts(self):
        rec = self.add("Use giraffe for tests")
        self.p.write(KEPT + "records/%s.json" % rec["id"], json.dumps(dict(rec, text="Use zebra.")))
        self.assertEqual(self.rules()[rec["id"]]["text"], rec["text"])


if __name__ == "__main__":
    unittest.main()
