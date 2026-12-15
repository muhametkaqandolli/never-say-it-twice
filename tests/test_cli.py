import json
import os
import re
import unittest

from tests.helpers import Project, fake, planted

from nsit.redact import PLACEHOLDER

PERSON_MD = "# Demo\n\nSome intro text that is not a rule at all.\n\n- Always use npm for installs.\n- Dates are stored in UTC, always.\n"


def index(p):
    return json.loads(p.read(".claude/never-say-it-twice/index.json"))


def frontmatter(text):
    lines = text.splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    return lines[1:end]


class Add(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n\nSome intro.\n")

    def tearDown(self):
        self.p.cleanup()

    def test_project_wide_rule_goes_to_claude_md_with_its_bookkeeping(self):
        code, out, err = self.p.run("add", "--rule", "Dates are stored in UTC", "--why", "the reports compare across time zones",
                                    "--source", "store every date in UTC please")
        self.assertEqual(code, 0, err)
        md = self.p.read("CLAUDE.md")
        self.assertIn("## Agreed rules", md)
        self.assertIn("- Dates are stored in UTC. Why: the reports compare across time zones.", md)
        comment = [l for l in md.splitlines() if l.startswith("<!-- nsit:r1")][0]
        for part in ("who: Test Person", "when: 20", "source: the person's words (nsit show r1)"):
            self.assertIn(part, comment)
        self.assertNotIn("store every date", md)  # the words are in the record, not said twice in CLAUDE.md
        rec = index(self.p)["rules"]["r1"]
        self.assertEqual(rec["source"]["text"], "store every date in UTC please")
        self.assertEqual((rec["place"], rec["file"], rec["status"]), ("inline", "CLAUDE.md", "active"))
        self.assertIn("Added r1 (project-wide) to CLAUDE.md", out)
        self.assertTrue(md.startswith("# Demo\n\nSome intro.\n"))

    def test_claude_md_says_each_rule_once(self):
        # Round one rerun: the comment's source, anchors and pattern said `npm run verify` a second time.
        code, out, err = self.p.run("add", "--rule", "Check every change with `npm run verify`", "--anchor",
                                    "npm run verify", "--tool", "Bash", "--pattern", "npm run test:unit",
                                    "--block-first", "--source", "everything gets checked through npm run verify now")
        self.assertEqual(code, 0, out + err)
        md = self.p.read("CLAUDE.md").splitlines()
        self.assertEqual(len([l for l in md if "npm run verify" in l]), 1, md)
        self.assertEqual(len([l for l in md if "test:unit" in l]), 0, md)
        comment = [l for l in md if l.startswith("<!-- nsit:r1")][0]
        self.assertIn("enforced: blocked since 20", comment)
        self.assertIn("(blocks from the first time)", comment)

    def test_claude_md_is_created_when_missing(self):
        os.unlink(self.p.path("CLAUDE.md"))
        code, _, err = self.p.run("add", "--rule", "Dates are stored in UTC", "--why", "x", "--source", "s")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.p.read("CLAUDE.md").startswith("## Agreed rules"))

    def test_similar_rule_stops_the_add_until_forced(self):
        self.p.run("add", "--rule", "Never push directly to main", "--why", "CI runs on PRs", "--source", "s")
        code, out, _ = self.p.run("add", "--rule", "Don't push to the main branch, open a PR", "--why", "w", "--source", "s")
        self.assertEqual(code, 3)
        self.assertIn("r1", out)
        self.assertEqual(len(index(self.p)["rules"]), 1)
        code, _, _ = self.p.run("add", "--rule", "Don't push to the main branch, open a PR", "--why", "w", "--source", "s", "--force")
        self.assertEqual(code, 0)
        self.assertEqual(len(index(self.p)["rules"]), 2)

    def test_folder_rule_gets_its_own_rules_file_with_valid_paths(self):
        code, _, err = self.p.run("add", "--rule", "Fetch data only through `src/api.ts`", "--why", "it adds the auth header",
                                  "--paths", "frontend/**,web/**", "--source", "s")
        self.assertEqual(code, 0, err)
        rec = index(self.p)["rules"]["r1"]
        self.assertEqual(rec["place"], "rules")
        self.assertTrue(rec["file"].startswith(".claude/rules/never-say-it-twice/r1-"))
        text = self.p.read(rec["file"])
        fm = frontmatter(text)
        self.assertEqual(fm[0:3], ["paths:", '  - "frontend/**"', '  - "web/**"'])
        for line in fm[3:]:  # every other field is key: JSON, which is valid YAML
            key, _, value = line.partition(": ")
            self.assertRegex(key, r"^[a-z-]+$")
            json.loads(value)
        self.assertIn("Why: it adds the auth header.", text)
        self.assertNotIn("Agreed rules", self.p.read("CLAUDE.md"))

    def test_task_rule_goes_to_the_store_with_triggers(self):
        code, _, err = self.p.run("add", "--rule", "Run the changelog script before a release", "--why", "notes come from it",
                                  "--words", "release", "--on", "Bash:git (push|tag)", "--source", "s")
        self.assertEqual(code, 0, err)
        rec = index(self.p)["rules"]["r1"]
        self.assertEqual(rec["place"], "store")
        self.assertEqual(rec["scope"]["tools"], [{"tool": "Bash", "pattern": "git (push|tag)"}])
        self.assertIn('  tools: ["Bash: git (push|tag)"]', self.p.read(rec["file"]))

    def test_json_input_survives_quotes(self):
        payload = json.dumps({"rule": "Don't use \"any\" in TypeScript", "why": "it hides the bugs we're hunting",
                              "source": "we don't do `any` here", "until": "date:2027-01-31"})
        code, _, err = self.p.run("add", "--json", "-", stdin=payload)
        self.assertEqual(code, 0, err)
        rec = index(self.p)["rules"]["r1"]
        self.assertEqual(rec["text"], "Don't use \"any\" in TypeScript.")
        self.assertEqual(rec["until"]["kind"], "date")
        self.assertIn("until: until 2027-01-31 has passed", self.p.read("CLAUDE.md"))

    def test_source_defaults_to_the_last_prompt(self):
        self.p.write(".claude/never-say-it-twice/.state/last-prompt.json", json.dumps({"prompt": "from now on use tabs"}))
        self.p.run("add", "--rule", "Indent with tabs", "--why", "the team agreed")
        self.assertEqual(index(self.p)["rules"]["r1"]["source"], {"kind": "prompt", "text": "from now on use tabs"})

    def test_who_relayed(self):
        self.p.run("add", "--rule", "Dates are stored in UTC", "--why", "w", "--source", "s", "--who", "Ana")
        self.assertEqual(index(self.p)["rules"]["r1"]["who"], "Ana, relayed by Test Person")

    def test_bad_input(self):
        self.assertEqual(self.p.run("add", "--why", "no rule")[0], 2)
        self.assertEqual(self.p.run("add", "--rule", "x y z", "--pattern", "(unclosed")[0], 2)
        self.assertEqual(self.p.run("add", "--rule", "x y z", "--until", "sometime:soon")[0], 2)
        self.assertEqual(self.p.run("add", "--rule", "x y z", "--on", "no colon here")[0], 2)

    def test_dry_run_writes_nothing(self):
        before = self.p.read("CLAUDE.md")
        code, out, _ = self.p.run("--dry-run", "add", "--rule", "Dates are stored in UTC", "--why", "w", "--source", "s")
        self.assertEqual(code, 0)
        self.assertIn("dry run", out)
        self.assertEqual(self.p.read("CLAUDE.md"), before)
        self.assertFalse(self.p.exists(".claude/never-say-it-twice/index.json"))


class ReplaceAndRetire(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=PERSON_MD)

    def tearDown(self):
        self.p.cleanup()

    def test_replace_a_line_a_person_wrote_in_place(self):
        code, out, err = self.p.run("replace", "CLAUDE.md:5", "--rule", "Use pnpm, not npm", "--why", "the lockfile is pnpm-lock.yaml",
                                    "--source", "we switched to pnpm")
        self.assertEqual(code, 0, err)
        lines = self.p.read("CLAUDE.md").splitlines()
        self.assertEqual(lines[4], "- Use pnpm, not npm. Why: the lockfile is pnpm-lock.yaml.")
        self.assertTrue(lines[5].startswith("<!-- nsit:r1 "))
        self.assertEqual(lines[6], "- Dates are stored in UTC, always.")
        self.assertNotIn("Always use npm", self.p.read("CLAUDE.md"))
        self.assertIn("Always use npm for installs.", self.p.read(".claude/never-say-it-twice/archive.md"))
        self.assertEqual(index(self.p)["rules"]["r1"]["supersedes"]["ref"], "CLAUDE.md:5")
        self.assertIn("- - Always use npm for installs.", out)

    def test_replace_a_plugin_rule_keeps_its_place_and_archives_the_old_one(self):
        self.p.run("add", "--rule", "Run tests with jest", "--why", "w", "--source", "s", "--force")
        code, _, err = self.p.run("replace", "r1", "--rule", "Run tests with vitest", "--why", "we moved to vite", "--source", "s2")
        self.assertEqual(code, 0, err)
        md = self.p.read("CLAUDE.md")
        self.assertNotIn("jest", md)
        self.assertIn("- Run tests with vitest. Why: we moved to vite.", md)
        self.assertNotIn("nsit:r1 ", md)
        rules = index(self.p)["rules"]
        self.assertEqual(rules["r1"]["status"], "superseded")
        self.assertEqual(rules["r1"]["superseded_by"], "r2")
        archive = self.p.read(".claude/never-say-it-twice/archive.md")
        self.assertIn("## r1: Run tests with jest.", archive)
        self.assertIn("Replaced by: r2", archive)

    def test_replace_with_paths_moves_a_line_into_a_folder_rule(self):
        code, _, err = self.p.run("replace", "CLAUDE.md:6", "--rule", "Dates are stored in UTC", "--why", "w",
                                  "--paths", "backend/**", "--source", "s")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Dates are stored", self.p.read("CLAUDE.md"))
        self.assertTrue(self.p.read(index(self.p)["rules"]["r1"]["file"]).startswith('---\npaths:\n  - "backend/**"'))

    def test_retire_a_plugin_rule_and_a_person_line(self):
        self.p.run("add", "--rule", "Freeze the API until the v2 branch is merged", "--why", "w", "--source", "s", "--force",
                   "--until", "branch-merged:v2")
        code, out, err = self.p.run("retire", "r1", "--reason", "branch v2 was merged into main")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Freeze the API", self.p.read("CLAUDE.md"))
        self.assertNotIn("nsit:r1", self.p.read("CLAUDE.md"))
        self.assertEqual(index(self.p)["rules"]["r1"]["status"], "retired")
        code, _, err = self.p.run("retire", "CLAUDE.md:6", "--reason", "we store local time now")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Dates are stored", self.p.read("CLAUDE.md"))
        archive = self.p.read(".claude/never-say-it-twice/archive.md")
        self.assertIn("branch v2 was merged into main", archive)
        self.assertIn("we store local time now", archive)
        self.assertIn("Written by Test Person", archive)
        self.assertEqual(self.p.run("retire", "r1", "--reason", "again")[0], 2)

    def test_unknown_refs(self):
        self.assertEqual(self.p.run("retire", "r9", "--reason", "x")[0], 4)
        self.assertEqual(self.p.run("retire", "CLAUDE.md:99", "--reason", "x")[0], 4)


class Breaks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=PERSON_MD)

    def tearDown(self):
        self.p.cleanup()

    def test_second_break_turns_on_the_block(self):
        self.p.run("add", "--rule", "Use pnpm, not npm", "--why", "lockfile", "--source", "s", "--force",
                   "--pattern", r"\bnpm (install|i|ci)\b")
        code, out, _ = self.p.run("break", "r1", "--what", "ran npm install")
        self.assertEqual(code, 0)
        self.assertIn("remind", out)
        self.assertIsNone(index(self.p)["rules"]["r1"]["enforce"]["since"])
        code, out, _ = self.p.run("break", "r1", "--what", "ran npm i lodash", "--correction")
        self.assertIn("block", out)
        rec = index(self.p)["rules"]["r1"]
        self.assertIsNotNone(rec["enforce"]["since"])
        self.assertEqual([b["kind"] for b in rec["breaks"]], ["action", "correction"])
        self.assertRegex(self.p.read("CLAUDE.md"), r"nsit:r1 .*blocked since .* after 2 breaks")

    def test_break_on_a_person_line_adopts_it_with_blame(self):
        code, out, err = self.p.run("break", "CLAUDE.md:5", "--what", "used npm", "--correction",
                                    "--pattern", r"\bnpm install\b")
        self.assertEqual(code, 0, err)
        lines = self.p.read("CLAUDE.md").splitlines()
        self.assertEqual(lines[4], "- Always use npm for installs.")
        self.assertTrue(lines[5].startswith("<!-- nsit:r1 | who: Test Person"))
        rec = index(self.p)["rules"]["r1"]
        self.assertEqual(rec["origin"], "person")
        self.assertEqual(len(rec["breaks"]), 1)
        # the adopted line now resolves to its id
        self.assertEqual(self.p.run("break", "CLAUDE.md:5", "--what", "again")[0], 0)
        self.assertEqual(len(index(self.p)["rules"]["r1"]["breaks"]), 2)
        self.assertIsNotNone(index(self.p)["rules"]["r1"]["enforce"]["since"])

    def test_block_first_for_destructive_rules(self):
        self.p.run("add", "--rule", "Never force-push", "--why", "it rewrites shared history", "--source", "s", "--force",
                   "--pattern", r"git push .*(--force|-f)\b", "--block-first")
        self.assertIsNotNone(index(self.p)["rules"]["r1"]["enforce"]["since"])

    def test_enforce_command(self):
        self.p.run("add", "--rule", "Never edit generated files", "--why", "they are overwritten", "--source", "s", "--force")
        code, out, err = self.p.run("enforce", "r1", "--tool", "Edit", "--pattern", r"^src/generated/")
        self.assertEqual(code, 0, err)
        self.assertIn("Edit matching", out)


class Secrets(unittest.TestCase):
    def test_nothing_secret_is_kept_anywhere(self):
        env_secret = "hunter-" + fake("", 9, seed=7)
        p = Project(claude_md="# Demo\n", files={".env": "DB_PASSWORD=%s\n" % env_secret})
        try:
            for name, secret in planted().items():
                code, out, err = p.run("add", "--force", "--rule", "Deploy with token %s from the vault" % secret,
                                       "--why", "the %s deploy needs %s" % (name, env_secret),
                                       "--source", "use %s and %s" % (secret, env_secret), "--paths", "deploy/**")
                self.assertEqual(code, 0, err)
                self.assertIn("Secret filter", out)
            p.run("break", "r1", "--what", "pasted %s again" % planted()["github"])
            p.run("retire", "r2", "--reason", "rotated %s" % env_secret)
            kept = p.kept_text()
            for secret in list(planted().values()) + [env_secret]:
                self.assertNotIn(secret, kept)
            self.assertIn(PLACEHOLDER, kept)
        finally:
            p.cleanup()


class ListAndShow(unittest.TestCase):
    def test_list_and_show(self):
        p = Project(claude_md="# Demo\n")
        try:
            p.run("add", "--rule", "Dates are stored in UTC", "--why", "w", "--source", "s")
            code, out, _ = p.run("list")
            self.assertEqual(code, 0)
            self.assertIn("r1", out)
            code, out, _ = p.run("show", "r1")
            self.assertEqual(json.loads(out)["id"], "r1")
            code, out, _ = p.run("similar", "store dates in UTC")
            self.assertIn("r1", out)
        finally:
            p.cleanup()


if __name__ == "__main__":
    unittest.main()
