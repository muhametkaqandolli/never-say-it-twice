"""`nsit restore <id>` brings a retired rule back as it was, unless its end is still met."""

import json
import os
import unittest

from tests.helpers import Project, git

from nsit import state
from nsit import tidy as T

CLAUDE_MD = "# Demo\n\n## Notes\n\n- Keep the README short.\n"
ARCHIVE = ".claude/never-say-it-twice/archive.md"


class Restore(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD, files={"src/i18n.ts": "export const t = 1;\n"})
        self.addCleanup(self.p.cleanup)
        git(self.p.root, "branch", "-M", "master")

    def ok(self, *args):
        code, out, err = self.p.run(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def refused(self, *args, code=2):
        got, out, err = self.p.run(*args)
        self.assertEqual(got, code, out + err)
        return err

    def add(self, *extra, rule="Never run npm install"):
        self.ok("add", "--rule", rule, "--why", "the lockfile is pnpm's", "--who", "Dana", "--source", "use pnpm", *extra)

    def rule(self, rid="r1"):
        return self.p.index()["rules"][rid]

    def commit(self, message):
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "--allow-empty", "-m", message)

    def start(self, sid):
        return self.p.hook("SessionStart", source="startup", session_id=sid)

    def test_each_kind_of_rule_comes_back_as_it_was(self):
        for scope in ([], ["--paths", "src/**"], ["--words", "deploy"], ["--on", "Bash:git push"]):
            with self.subTest(scope=scope):
                p = self.p = Project(claude_md=CLAUDE_MD)
                self.addCleanup(p.cleanup)
                self.add(*scope)
                self.ok("break", "r1", "--what", "ran npm install", "--pattern", "npm install")
                self.ok("break", "r1", "--what", "again", "--correction")
                before = self.rule()
                live = p.read(before["file"])
                self.ok("retire", "r1", "--reason", "a mistake")
                self.assertNotIn("Never run npm install", p.read(before["file"]) if p.exists(before["file"]) else "")
                out = self.ok("restore", "r1")
                self.assertIn("Restored r1", out)
                after = self.rule()
                update, = after.pop("updates")
                self.assertEqual((update["from"], update["to"]), ("retired", "active"))
                self.assertEqual(after, before)
                self.assertEqual(len(after["breaks"]), 2)
                body = [l for l in live.splitlines() if "Never run npm install" in l]
                self.assertEqual([l for l in p.read(before["file"]).splitlines() if "Never run npm install" in l], body)
                self.assertIn("## Updated r1", p.read(ARCHIVE))
                self.assertIn("a mistake", p.read(ARCHIVE).split("## Updated r1")[1])

    def test_it_blocks_again(self):
        self.add("--pattern", "npm install", "--block-first")
        call = {"tool_name": "Bash", "tool_input": {"command": "npm install"}}
        self.ok("retire", "r1", "--reason", "a mistake")
        self.assertIsNone(self.p.hook("PreToolUse", **call))
        self.assertIn("block every change", self.ok("add", "--rule", "Leave src/i18n.ts alone", "--why", "w", "--force"))
        self.ok("retire", "r2", "--reason", "a mistake")
        self.assertIn("block every change", self.ok("restore", "r2"))
        self.ok("restore", "r1")
        out = self.p.hook("PreToolUse", **call)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_it_is_refused_while_the_end_is_met(self):
        self.add("--until", "path-exists:docs/new.md")
        self.p.write("docs/new.md", "x\n")
        self.commit("Add the docs")
        self.start("s1")
        self.assertEqual(self.rule()["status"], "retired")
        err = self.refused("restore", "r1")
        self.assertIn("`docs/new.md` exists", err)
        self.assertEqual(self.rule()["status"], "retired")
        self.assertNotIn("Never run npm", self.p.read("CLAUDE.md"))
        os.remove(self.p.path("docs/new.md"))
        self.commit("Take them out")
        self.ok("restore", "r1")
        self.start("s2")
        self.assertEqual(self.rule()["status"], "active")

    def test_a_merge_from_before_it_came_back_does_not_end_it_again(self):
        git(self.p.root, "checkout", "-q", "-b", "v2")
        self.commit("Work")
        git(self.p.root, "checkout", "-q", "master")
        self.add("--until", "branch-merged:v2")
        git(self.p.root, "merge", "-q", "--no-ff", "-m", "Merge branch 'v2'", "v2")
        self.start("s1")
        self.assertIn("was merged", self.refused("restore", "r1"))
        self.commit("The rule's record")
        git(self.p.root, "checkout", "-q", "v2")
        self.commit("More work")
        git(self.p.root, "checkout", "-q", "master")
        self.ok("restore", "r1")
        git(self.p.root, "branch", "-D", "v2")  # dropped, never merged: only the old merge names it
        self.start("s2")
        self.assertEqual(self.rule()["status"], "active")

    def test_an_end_in_words_waits_for_the_next_commit(self):
        self.add("--until-text", "until v2 ships")
        self.commit("Start on v2")
        self.ok("retire", "r1", "--reason", "v2 shipped")
        self.ok("restore", "r1")
        self.assertNotIn("r1", json.dumps(self.start("s1") or {}))
        self.commit("Ship v2")
        self.assertIn("r1", json.dumps(self.start("s2") or {}))

    def test_what_cannot_come_back(self):
        self.add()
        self.assertIn("still active", self.refused("restore", "r1"))
        self.ok("replace", "r1", "--rule", "Install with pnpm only", "--why", "w", "--source", "s")
        self.assertIn("replaced by r2", self.refused("restore", "r1"))
        self.refused("restore", "r9", code=4)
        self.refused("restore", "CLAUDE.md:5")

    def test_a_dry_run_writes_nothing(self):
        self.add()
        self.ok("retire", "r1", "--reason", "a mistake")
        before = self.p.kept_text()
        self.assertIn("nothing written", self.ok("--dry-run", "restore", "r1"))
        self.assertEqual(self.p.kept_text(), before)

    def test_a_line_git_brought_back_is_not_doubled(self):
        self.add()
        live = self.p.read("CLAUDE.md")
        self.ok("retire", "r1", "--reason", "a mistake")
        self.p.write("CLAUDE.md", live)
        self.ok("restore", "r1")
        self.assertEqual(self.p.read("CLAUDE.md").count("- Never run npm install"), 1)

    def test_its_file_is_gone(self):
        self.add("--file", "docs/CLAUDE.md")
        self.ok("retire", "r1", "--reason", "a mistake")
        os.remove(self.p.path("docs/CLAUDE.md"))
        self.ok("restore", "r1")
        self.assertFalse(self.p.exists("docs/CLAUDE.md"))
        self.assertEqual(self.rule()["file"], "CLAUDE.md")
        self.assertIn("- Never run npm install", self.p.read("CLAUDE.md"))

    def test_an_agents_md_claude_code_no_longer_reads(self):
        for imported, left in ((False, False), (False, True), (True, False)):
            with self.subTest(imported=imported, left=left):
                p = self.p = Project(files={"AGENTS.md": "# Demo\n\n- Keep the README short.\n"})
                self.addCleanup(p.cleanup)
                self.add("--file", "AGENTS.md")
                live = p.read("AGENTS.md")
                self.ok("retire", "r1", "--reason", "a mistake")
                if left:
                    p.write("AGENTS.md", live)
                p.write("CLAUDE.md", "@AGENTS.md\n" if imported else CLAUDE_MD)
                self.ok("restore", "r1")
                there, other = ("AGENTS.md", "CLAUDE.md") if imported else ("CLAUDE.md", "AGENTS.md")
                self.assertEqual(self.rule()["file"], there)
                self.assertIn("- Never run npm install", p.read(there))
                self.assertNotIn("Never run npm install", p.read(other))

    def test_it_names_a_rule_kept_again_in_the_meantime(self):
        self.add()
        self.ok("retire", "r1", "--reason", "a mistake")
        self.assertNotIn("look related", self.ok("restore", "r1"))
        self.ok("retire", "r1", "--reason", "a mistake")
        self.add()
        out = self.ok("restore", "r1")
        self.assertIn("look related", out)
        self.assertIn("r2", out)

    def test_a_rule_retired_as_unused_is_not_flagged_again_at_once(self):
        self.add("--words", "deploy")
        for i in range(T.UNUSED_AFTER):
            state.note_session(self.p.root, "a%d" % i, _Plain(), when="2999-01-01T00:00:00Z")
        self.assertIn("unused", json.dumps(self.start("s1")))
        self.ok("retire", "r1", "--reason", "did not come up in 30 sessions")
        self.ok("restore", "r1")
        path = self.p.path(".claude/never-say-it-twice/records/%s.json" % self.p.real("r1"))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        when = json.loads(text)["updates"][-1]["when"]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(when, "2999-01-02T00:00:00Z"))  # after those sessions
        self.assertNotIn("unused", json.dumps(self.start("s2") or {}))

    def test_the_person_is_told_how_to_undo_a_retirement(self):
        self.add()
        call = {"tool_name": "Bash", "tool_input": {"command": "nsit retire r1 --reason 'a mistake'"}}
        self.p.hook("PostToolUse", **call)
        self.ok("retire", "r1", "--reason", "a mistake")
        said = self.p.hook("PostToolUse", **call)["systemMessage"]
        self.assertIn("nsit restore r1", said)
        self.assertNotIn("takes a rule back", said)
        self.ok("restore", "r1")
        said = self.p.hook("PostToolUse", **call)["systemMessage"]
        self.assertIn("Restored r1", said)
        self.assertIn("nsit retire <id>", said)


class _Plain:
    @staticmethod
    def obj(value):
        return value

    text = obj


if __name__ == "__main__":
    unittest.main()
