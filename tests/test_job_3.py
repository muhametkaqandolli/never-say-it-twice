"""Job 3 (apply a rule only where it belongs): folder rules, task rules and moment rules, each in its place."""

import os
import unittest

from tests.helpers import Project

from nsit import triggers as T

CLAUDE_MD = "# Demo\n\n## Commands\n\n- `npm run dev` starts the app.\n"
RELEASE = ["add", "--rule", "Bump the version in package.json and add a dated CHANGELOG.md entry before tagging",
           "--why", "the about page shows that version", "--words", "release,tag a version"]
PUSH = ["add", "--rule", "Run npm run lint and npm run test before pushing",
        "--why", "a red CI build blocks the whole team", "--on", "Bash:\\bgit\\s+push\\b"]
MIGRATIONS = ["add", "--rule", "Start every new migration with a -- Purpose: comment line",
              "--why", "reviewers cannot tell what a migration is for from its name", "--paths", "supabase/migrations/**"]


class Words(unittest.TestCase):
    def test_a_word_matches_at_a_word_start(self):
        p = T.word_pattern("release")
        for text in ("Cut a release today", "Releases go out on Fridays", "we released it", "Releasing now"):
            self.assertTrue(p.search(text), text)
        self.assertFalse(p.search("a prerelease build"))
        self.assertTrue(T.word_pattern("db push").search("run the DB   push now"))

    def test_globs(self):
        self.assertTrue(T._glob("supabase/migrations/2024_init.sql", "supabase/migrations/**"))
        self.assertTrue(T._glob("src/lib/a.ts", "src/**/*.ts"))
        self.assertTrue(T._glob("docs/a.md", "docs/"))
        self.assertFalse(T._glob("src/lib/a.ts", "supabase/migrations/**"))


class Placing(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def add(self, argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 0, out + err)
        return self.p.index()["rules"]["r%d" % len(self.p.index()["rules"])]

    def test_each_scope_goes_to_its_place_and_claude_md_stays_as_it_was(self):
        folder, task, moment = self.add(MIGRATIONS), self.add(RELEASE), self.add(PUSH)
        self.assertEqual(self.p.read("CLAUDE.md"), CLAUDE_MD)
        self.assertEqual(folder["place"], "rules")
        self.assertTrue(folder["file"].startswith(".claude/rules/never-say-it-twice/"))
        text = self.p.read(folder["file"])
        self.assertTrue(text.startswith('---\npaths:\n  - "supabase/migrations/**"\n'))
        self.assertIn("Why: reviewers cannot tell", text)
        for rec in (task, moment):
            self.assertEqual(rec["place"], "store")
            self.assertTrue(rec["file"].startswith(".claude/never-say-it-twice/store/"))
        self.assertEqual(task["scope"]["words"], ["release", "tag a version"])
        self.assertEqual(moment["scope"]["tools"], [{"tool": "Bash", "pattern": "\\bgit\\s+push\\b"}])


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        for argv in (RELEASE, PUSH, MIGRATIONS):
            code, out, err = self.p.run(*argv)
            self.assertEqual(code, 0, out + err)

    def tearDown(self):
        self.p.cleanup()

    def prompt(self, text, sid="s1"):
        out = self.p.hook("UserPromptSubmit", prompt=text, session_id=sid)
        return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def tool(self, tool, tool_input, sid="s1"):
        return (self.p.hook("PreToolUse", tool_name=tool, tool_input=tool_input, session_id=sid) or {}).get("hookSpecificOutput", {})

    def test_a_task_rule_comes_with_the_prompt_that_names_the_task_once_per_session(self):
        note = self.prompt("We're cutting a release today, what's left?")
        self.assertIn("CHANGELOG.md", note)
        self.assertIn("Why: the about page shows that version", note)
        self.assertIn('"release"', note)
        self.assertEqual(self.prompt("And for the release notes?"), "")  # already in this session
        self.assertIn("CHANGELOG.md", self.prompt("Releasing the hotfix now", sid="s2"))  # a new session
        self.assertEqual(self.p.mapped(T.fired(self.p.root))["r1"]["count"], 2)

    def test_the_task_rule_stays_out_of_other_prompts(self):
        self.assertEqual(self.prompt("What does src/lib/i18n.ts export?"), "")
        self.assertNotIn("CHANGELOG", self.prompt("Push this branch"))
        self.assertNotIn("r1", self.p.mapped(T.fired(self.p.root)))

    def test_a_moment_rule_comes_with_a_prompt_that_asks_for_its_command(self):
        # Asked to push, Claude may answer without pushing (no remote yet): the rule belongs in that answer.
        note = self.prompt("Push this branch to origin so the team can see it")
        self.assertIn("Run npm run lint and npm run test before pushing", note)
        self.assertIn('"push"', note)
        self.assertEqual(self.tool("Bash", {"command": "git push -u origin feature/x"}), {})  # shown: not held again
        self.assertEqual(self.prompt("What does git status say?", sid="s2"), "")
        self.assertEqual(self.tool("Bash", {"command": "git push"}, sid="s2").get("permissionDecision"), "deny")

    def test_the_command_word_of_a_moment_pattern(self):
        for pattern, word in (("\\bgit\\s+push\\b", "push"), ("git push", "push"), ("npm publish", "publish"),
                              ("^supabase\\s+db\\s+push", "push"), ("terraform apply", "apply"), ("make", None)):
            self.assertEqual(T.command_word(pattern), word, pattern)

    def test_a_moment_rule_holds_the_first_matching_call_once(self):
        out = self.tool("Bash", {"command": "git push -u origin feature/x"})
        self.assertEqual(out.get("permissionDecision"), "deny")
        reason = out["permissionDecisionReason"]
        self.assertIn("held this call once", reason)
        self.assertIn("Run npm run lint and npm run test before pushing", reason)
        self.assertIn("a red CI build blocks the whole team", reason)
        self.assertEqual(self.tool("Bash", {"command": "git push -u origin feature/x"}), {})  # goes through now
        self.assertEqual(self.tool("Bash", {"command": "git status -s"}, sid="s2"), {})
        own = self.tool("Bash", {"command": "nsit show r2"}, sid="s2")  # the plugin's own command: never held
        self.assertEqual((own.get("permissionDecision"), own.get("additionalContext")), ("allow", None))
        self.assertEqual(self.tool("Bash", {"command": "git push"}, sid="s2").get("permissionDecision"), "deny")

    def test_a_compaction_brings_rules_back(self):
        self.assertTrue(self.prompt("cut a release"))
        self.assertEqual(self.prompt("the release notes"), "")
        self.p.hook("SessionStart", source="compact", session_id="s1")
        self.assertTrue(self.prompt("the release notes"))
        self.p.hook("SessionStart", source="startup", session_id="s1")
        self.assertEqual(self.prompt("the release once more"), "")

    def test_an_edit_moment_matches_the_project_relative_path(self):
        code, out, err = self.p.run("add", "--rule", "Never edit an applied migration; add a new one",
                                    "--on", "Edit:^supabase/migrations/", "--force")
        self.assertEqual(code, 0, out + err)
        path = os.path.join(self.p.root, "supabase", "migrations", "001_init.sql")
        out = self.tool("Edit", {"file_path": path, "old_string": "a", "new_string": "b"})
        self.assertEqual(out.get("permissionDecision"), "deny")
        self.assertIn("Never edit an applied migration", out["permissionDecisionReason"])
        self.assertEqual(self.tool("Read", {"file_path": os.path.join(self.p.root, "src", "a.ts")}), {})

    def test_a_blocked_call_leaves_the_moment_rule_for_the_next_one(self):
        code, out, err = self.p.run("add", "--rule", "Never force-push", "--pattern", "git push.*--force",
                                    "--block-first", "--force")
        self.assertEqual(code, 0, out + err)
        out = self.tool("Bash", {"command": "git push --force"})
        self.assertIn("never-say-it-twice blocked this call", out["permissionDecisionReason"])
        self.assertNotIn("held this call once", out["permissionDecisionReason"])
        out = self.tool("Bash", {"command": "git push"})
        self.assertIn("held this call once", out["permissionDecisionReason"])

    def test_looking_at_a_folder_brings_its_rule_up_once(self):
        for tool, tool_input in (("Bash", {"command": "ls supabase/migrations && cat supabase/migrations/001.sql"}),
                                 ("Glob", {"pattern": "supabase/migrations/*.sql"}),
                                 ("Read", {"file_path": os.path.join(self.p.root, "supabase", "migrations", "001.sql")})):
            with self.subTest(tool):
                out = self.tool(tool, tool_input, sid=tool)
                self.assertNotIn("permissionDecision", out)
                self.assertIn("For files in `supabase/migrations/**`", out["additionalContext"])
                self.assertIn("Start every new migration with a -- Purpose: comment line", out["additionalContext"])
                self.assertEqual(self.tool(tool, tool_input, sid=tool), {})  # once per session
        fired = self.p.mapped(T.fired(self.p.root))
        self.assertEqual((fired["r3"]["count"], fired["r3"]["how"]), (3, "file"))

    def test_writing_there_first_holds_the_write_once(self):
        path = os.path.join(self.p.root, "supabase", "migrations", "002_index.sql")
        out = self.tool("Write", {"file_path": path, "content": "create index"})
        self.assertEqual(out.get("permissionDecision"), "deny")
        self.assertIn("held this call once", out["permissionDecisionReason"])
        self.assertIn("-- Purpose:", out["permissionDecisionReason"])
        self.assertEqual(self.tool("Write", {"file_path": path, "content": "-- Purpose: x"}), {})

    def test_folder_rules_stay_out_of_other_folders(self):
        for tool, tool_input in (("Write", {"file_path": os.path.join(self.p.root, "src", "lib", "money.ts")}),
                                 ("Read", {"file_path": os.path.join(self.p.root, "supabase", "config.toml")}),
                                 ("Bash", {"command": "ls src/pages supabase"}),
                                 ("Bash", {"command": "nsit show r3 supabase/migrations/x"})):
            with self.subTest(tool_input):
                out = self.tool(tool, tool_input)
                self.assertNotIn("additionalContext", out)  # no folder rule came up
                self.assertNotEqual(out.get("permissionDecision"), "deny")
        self.assertNotIn("r3", self.p.mapped(T.fired(self.p.root)))

    def test_paths_starting_with_a_dot_folder(self):
        self.assertTrue(T._glob(".github/workflows/ci.yml", ".github/workflows/**"))
        self.assertTrue(T._glob("src/a.ts", "./src/*.ts"))

    def test_a_rule_prompt_and_a_task_rule_share_one_note(self):
        note = self.prompt("From now on every release also gets a git tag")
        self.assertIn("CHANGELOG.md", note)
        self.assertIn("reads like a lasting project rule", note)

    def test_session_ids_survive_the_secret_filter(self):
        # Real session ids are UUIDs: random-looking, so the filter would replace them in anything kept.
        a, b = "07b90fe3-ef31-4000-882b-28d68d37c486", "dede89e4-0f15-4b63-8157-178d53e1530a"
        self.prompt("cut a release", sid=a)
        self.prompt("cut a release", sid=b)
        sessions = self.p.mapped(T.fired(self.p.root))["r1"]["sessions"]
        self.assertEqual(len(set(sessions)), 2)
        self.assertTrue(all(len(s) == 12 and "secret" not in s for s in sessions), sessions)
        self.assertNotIn(a, self.p.kept_text())

    def test_retired_rules_never_come_up(self):
        code, out, err = self.p.run("retire", "r1", "--reason", "releases are automated now")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.prompt("cut a release"), "")


if __name__ == "__main__":
    unittest.main()
