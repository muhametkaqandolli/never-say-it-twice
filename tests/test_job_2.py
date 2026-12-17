"""Job 2 (know when a rule stops applying): ends that a machine checks, ends in words, and stale instructions."""

import json
import os
import unittest

from tests.helpers import Project, git

from nsit import ending as E
from nsit import stale as ST

CLAUDE_MD = "# Demo\n\n## Notes\n\n- Keep the README short.\n"


def project(claude_md=CLAUDE_MD, files=None):
    p = Project(claude_md=claude_md, files=files or {"src/i18n.ts": "export const t = 1;\n"})
    git(p.root, "branch", "-M", "master")
    return p


def commit(p, message, **files):
    for path, text in files.items():
        p.write(path.replace("__", "/"), text)
    git(p.root, "add", "-A")
    git(p.root, "commit", "-q", "-m", message)


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class CheckableEnds(unittest.TestCase):
    def setUp(self):
        self.p = project()

    def tearDown(self):
        self.p.cleanup()

    def add(self, *extra):
        code, out, err = self.p.run("add", "--rule", "Don't edit src/i18n.ts", "--why", "Ana is rewriting it", *extra)
        self.assertEqual(code, 0, out + err)
        return self.p.index()["rules"]["r1"]

    def start(self, sid="s1"):
        return self.p.hook("SessionStart", source="startup", session_id=sid)

    def test_a_rule_ends_when_its_branch_is_merged(self):
        git(self.p.root, "checkout", "-q", "-b", "feature/i18n")
        commit(self.p, "Rewrite i18n", **{"src__i18n.ts": "export const t = 2;\n"})
        git(self.p.root, "checkout", "-q", "master")
        rec = self.add("--until", "branch-merged:feature/i18n")
        self.assertEqual(len(rec["until"]["base"]), 12)
        self.assertIsNone(self.start())
        self.assertIn("Don't edit src/i18n.ts", self.p.read("CLAUDE.md"))

        git(self.p.root, "merge", "-q", "--no-ff", "-m", "Merge branch 'feature/i18n'", "feature/i18n")
        out = self.start("s2")
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["status"], "retired")
        self.assertIn("branch `feature/i18n` was merged into `master`", rec["ended"]["reason"])
        self.assertNotIn("Don't edit src/i18n.ts", self.p.read("CLAUDE.md"))
        archive = self.p.read(".claude/never-say-it-twice/archive.md")
        self.assertIn("## r1: Don't edit src/i18n.ts.", archive)
        self.assertIn("Its end came: branch `feature/i18n` was merged", archive)
        self.assertIn("never-say-it-twice retired a rule", context(out))
        self.assertIn("don't follow it", context(out))
        self.assertIn("r1", out["systemMessage"])

    def test_a_branch_with_nothing_new_on_it_is_not_merged_yet(self):
        git(self.p.root, "branch", "feature/empty")
        self.add("--until", "branch-merged:feature/empty")
        commit(self.p, "Unrelated work on master", **{"src__other.ts": "x\n"})
        self.assertIsNone(self.start())
        self.assertEqual(self.p.index()["rules"]["r1"]["status"], "active")
        git(self.p.root, "checkout", "-q", "feature/empty")
        commit(self.p, "Real work", **{"src__i18n.ts": "export const t = 3;\n"})
        git(self.p.root, "checkout", "-q", "master")
        git(self.p.root, "merge", "-q", "--no-ff", "-m", "Merge branch 'feature/empty'", "feature/empty")
        self.start("s2")
        self.assertEqual(self.p.index()["rules"]["r1"]["status"], "retired")

    def test_a_deleted_branch_counts_as_merged_when_a_merge_commit_names_it(self):
        git(self.p.root, "checkout", "-q", "-b", "feature/gone")
        commit(self.p, "Work", **{"src__i18n.ts": "export const t = 4;\n"})
        git(self.p.root, "checkout", "-q", "master")
        self.add("--until", "branch-merged:feature/gone")
        git(self.p.root, "merge", "-q", "--no-ff", "-m", "Merge pull request #7 from someone/feature/gone", "feature/gone")
        git(self.p.root, "branch", "-D", "feature/gone")
        self.start()
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["status"], "retired")
        self.assertIn("Merge pull request #7", rec["ended"]["reason"])

    def test_a_tag_ends_a_rule_as_soon_as_the_command_that_made_it_ran(self):
        self.add("--until", "tag:v2.0")
        git(self.p.root, "tag", "v2.0")
        out = self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git tag v2.0"})
        self.assertEqual(self.p.index()["rules"]["r1"]["status"], "retired")
        self.assertIn("tag `v2.0` exists", context(out))

    def test_path_gone_and_path_exists(self):
        commit(self.p, "legacy", **{"legacy__old.ts": "x\n"})
        code, out, err = self.p.run("add", "--rule", "Mirror every change in legacy/ into src/", "--until", "path-gone:legacy/")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.p.run("add", "--rule", "Call the old API directly from pages", "--until", "path-exists:src/api/", "--force")
        self.assertEqual(code, 0, out + err)
        git(self.p.root, "rm", "-q", "-r", "legacy")
        commit(self.p, "Drop legacy", **{"src__api__index.ts": "x\n"})
        self.start()
        rules = self.p.index()["rules"]
        self.assertEqual(rules["r1"]["status"], "retired")
        self.assertIn('deleted in', rules["r1"]["ended"]["reason"])
        self.assertIn('"Drop legacy"', rules["r1"]["ended"]["reason"])
        self.assertEqual(rules["r2"]["status"], "retired")

    def test_an_end_that_already_came_is_refused_when_the_rule_is_kept(self):
        git(self.p.root, "tag", "v1.0")
        for until in ("tag:v1.0", "date:2000-01-01", "path-exists:src/i18n.ts", "path-gone:src/nothing-here.ts",
                      "branch-merged:master"):
            code, out, err = self.p.run("add", "--rule", "Some rule with an end", "--until", until)
            self.assertEqual(code, 2, until)
            self.assertTrue("already come" in err or "main branch" in err, err)
        code, out, err = self.p.run("add", "--rule", "Some rule with an end", "--until", "date:2999-01-01")
        self.assertEqual(code, 0, err)

    def test_an_ended_rule_never_blocks_or_comes_up_even_before_it_is_retired(self):
        code, out, err = self.p.run("add", "--rule", "Never edit src/i18n.ts", "--tool", "Edit", "--pattern", "i18n",
                                    "--block-first", "--until", "tag:v3")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.p.run("add", "--rule", "Bump the version before a release", "--words", "release",
                                    "--until", "tag:v3", "--force")
        self.assertEqual(code, 0, out + err)
        deny = self.p.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": "src/i18n.ts"})
        self.assertEqual(deny["hookSpecificOutput"]["permissionDecision"], "deny")
        git(self.p.root, "tag", "v3")
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": "src/i18n.ts"}, session_id="s2"))
        note = self.p.hook("UserPromptSubmit", prompt="Plan the release", session_id="s2")
        self.assertNotIn("Bump the version", context(note))


class EndsInWords(unittest.TestCase):
    def setUp(self):
        self.p = project(claude_md=CLAUDE_MD + "- Use the old booking API until v2 ships.\n- Wait until the build finishes.\n")

    def tearDown(self):
        self.p.cleanup()

    def test_an_end_in_words_comes_up_next_to_the_new_commits_once_per_commit(self):
        code, out, err = self.p.run("add", "--rule", "Add no new edge functions", "--until-text",
                                    "until we decide on the Next.js move", "--force")
        self.assertEqual(code, 0, out + err)
        first = context(self.p.hook("SessionStart", source="startup"))
        self.assertNotIn("r1", first)  # no commit since it was kept
        self.assertIn('CLAUDE.md:6: "Use the old booking API until v2 ships."', first)
        self.assertNotIn("Wait until the build", first)

        commit(self.p, "Decide: move to Next.js", **{"docs__adr.md": "Next.js it is\n"})
        note = context(self.p.hook("SessionStart", source="startup", session_id="s2"))
        self.assertIn('r1: "Add no new edge functions." Ends: we decide on the Next.js move.', note)
        self.assertIn("Decide: move to Next.js", note)
        self.assertIn("nsit retire", note)
        self.assertEqual(context(self.p.hook("SessionStart", source="startup", session_id="s3")), "")

        code, out, err = self.p.run("retire", "r1", "--reason", "Next.js was decided in the last commit")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Next.js was decided", self.p.read(".claude/never-say-it-twice/archive.md"))

    def test_a_rule_shown_with_its_end_and_left_active_holds_the_turn_once(self):
        # Haiku saw "Decide to stay on Vite" next to the rule, said it had ended, and left it: "the decision is yours".
        self.p.run("add", "--rule", "Add no new edge functions", "--until-text", "until we decide on the Next.js move",
                   "--force")
        commit(self.p, "Decide: stay on Vite, no Next.js move", **{"docs__adr.md": "Vite stays\n"})
        self.assertIn("needs no new go-ahead", context(self.p.hook("SessionStart", source="startup", session_id="s2")))
        out = self.p.hook("Stop", session_id="s2", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("`nsit retire r1 --reason", out["reason"])
        self.assertIn('"we decide on the Next.js move"', out["reason"])
        self.assertIsNone(self.p.hook("Stop", session_id="s2", stop_hook_active=False))  # once

        commit(self.p, "Another change", **{"docs__more.md": "x\n"})
        self.p.hook("SessionStart", source="startup", session_id="s3")
        self.p.run("retire", "r1", "--reason", "the last commit decided against Next.js")
        self.assertIsNone(self.p.hook("Stop", session_id="s3", stop_hook_active=False))  # retired: nothing to ask


MOVED_MD = ("# Demo\n\n## Layout\n\nAdmin calls go through `adminEdge()` in `src/lib/admin-api.ts`, never fetch.\n\n"
            "- Run `npm run test:unit` before pushing.\n- Components live in `src/components/ui/`.\n"
            "- See `src/planned/thing.ts` once it exists; Node.js 20 or later.\n")
PACKAGE = {"name": "demo", "scripts": {"dev": "vite", "test:unit": "vitest run"}}


class Stale(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=MOVED_MD, files={
            "src/lib/admin-api.ts": "export const adminEdge = 1;\n",
            "src/components/ui/button.tsx": "x\n",
            "src/components/ui/card.tsx": "y\n",
            "package.json": json.dumps(PACKAGE, indent=2) + "\n",
        })

    def tearDown(self):
        self.p.cleanup()

    def scan(self):
        from nsit import places as P
        from nsit import rules as R
        files = P.Files(self.p.root)
        return self.p.mapped(ST.scan(self.p.root, files, R.Index(self.p.root, files)))

    def test_nothing_is_stale_while_the_code_is_where_the_lines_say(self):
        self.assertEqual(self.scan(), [])
        self.assertIsNone(self.p.hook("SessionStart", source="startup"))

    def test_a_committed_move_is_found_with_its_commit_and_fixed_in_place(self):
        os.makedirs(self.p.path("src/lib/api"), exist_ok=True)
        git(self.p.root, "mv", "src/lib/admin-api.ts", "src/lib/api/admin.ts")
        git(self.p.root, "commit", "-q", "-m", "Move admin helpers under api/")
        note = context(self.p.hook("SessionStart", source="startup"))
        self.assertIn("CLAUDE.md:5: `src/lib/admin-api.ts` moved to `src/lib/api/admin.ts` in ", note)
        self.assertIn('"Move admin helpers under api/"', note)
        self.assertIn("nsit update CLAUDE.md:5 --from 'src/lib/admin-api.ts' --to 'src/lib/api/admin.ts'", note)
        self.assertNotIn("planned", note)
        self.assertNotIn("Node.js", note)

        code, out, err = self.p.run("update", "CLAUDE.md:5", "--from", "src/lib/admin-api.ts", "--to", "src/lib/api/admin.ts")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Admin calls go through `adminEdge()` in `src/lib/api/admin.ts`, never fetch.", self.p.read("CLAUDE.md"))
        archive = self.p.read(".claude/never-say-it-twice/archive.md")
        self.assertIn("## Updated CLAUDE.md:5", archive)
        self.assertIn("Stale: `src/lib/admin-api.ts` moved to `src/lib/api/admin.ts` in ", archive)
        self.assertIn("- Before: Admin calls go through `adminEdge()` in `src/lib/admin-api.ts`", archive)
        self.assertEqual(self.scan(), [])

    def test_a_folder_move_not_committed_yet_comes_up_right_after_the_command(self):
        git(self.p.root, "mv", "src/components/ui", "src/ui")
        out = self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git mv src/components/ui src/ui"})
        note = context(out)
        self.assertIn("with that command", note)
        self.assertIn("`src/components/ui/` moved, not committed yet to `src/ui/`", note)
        self.assertIn("--to 'src/ui/'", note)

    def test_a_removed_script_suggests_the_one_that_took_its_place(self):
        pkg = {"name": "demo", "scripts": {"dev": "vite", "test": "vitest run"}}
        commit(self.p, "Merge the test scripts", **{"package.json": json.dumps(pkg, indent=2) + "\n"})
        items = self.scan()
        self.assertEqual(len(items), 1, items)
        self.assertIn("package.json no longer has the script `test:unit`", items[0]["evidence"])
        self.assertEqual(items[0]["fix"], "nsit update CLAUDE.md:7 --from 'npm run test:unit' --to 'npm run test'")
        code, out, err = self.p.run("update", "CLAUDE.md:7", "--from", "npm run test:unit", "--to", "npm run test")
        self.assertEqual(code, 0, out + err)
        self.assertIn("- Run `npm run test` before pushing.", self.p.read("CLAUDE.md"))

    def test_a_kept_folder_rule_follows_its_folder(self):
        code, out, err = self.p.run("add", "--rule", "Only shadcn primitives go in this folder", "--paths", "src/components/ui/**")
        self.assertEqual(code, 0, out + err)
        git(self.p.root, "mv", "src/components/ui", "src/ui")
        git(self.p.root, "commit", "-q", "-m", "Flatten ui")
        ours = [it for it in self.scan() if it["ref"] == "r1"]
        self.assertEqual(len(ours), 1, self.scan())
        self.assertIn("--from 'src/components/ui/' --to 'src/ui/'", ours[0]["fix"])
        code, out, err = self.p.run("update", "r1", "--from", "src/components/ui/", "--to", "src/ui/")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["scope"]["paths"], ["src/ui/**"])
        self.assertEqual(rec["updates"][0]["to"], "src/ui/")
        self.assertIn('  - "src/ui/**"', self.p.read(rec["file"]))
        self.assertIn("## Updated r1", self.p.read(".claude/never-say-it-twice/archive.md"))

    def test_a_kept_line_edited_by_hand_is_noticed(self):
        code, out, err = self.p.run("add", "--rule", "Use integer cents for money", "--why", "floats broke totals")
        self.assertEqual(code, 0, out + err)
        text = self.p.read("CLAUDE.md").replace("Use integer cents for money.", "Use integer cents for all money.")
        self.p.write("CLAUDE.md", text)
        items = [it for it in self.scan() if it["ref"] == "r1"]
        self.assertEqual(len(items), 1)
        self.assertIn("was edited by hand", items[0]["evidence"])
        self.assertIn("nsit replace r1 --rule 'Use integer cents for all money.' --why 'floats broke totals.'", items[0]["fix"])

    def test_stop_holds_the_turn_once_when_a_reported_line_was_left_stale(self):
        git(self.p.root, "mv", "src/lib/admin-api.ts", "src/admin-api.ts")
        git(self.p.root, "commit", "-q", "-m", "Move")
        self.assertIn("src/admin-api.ts", context(self.p.hook("SessionStart", source="startup")))
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("still points at something that changed", out["reason"])
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))

    def test_stop_lets_the_turn_end_once_the_line_is_fixed(self):
        git(self.p.root, "mv", "src/lib/admin-api.ts", "src/admin-api.ts")
        git(self.p.root, "commit", "-q", "-m", "Move")
        self.p.hook("SessionStart", source="startup")
        code, out, err = self.p.run("update", "CLAUDE.md:5", "--from", "src/lib/admin-api.ts", "--to", "src/admin-api.ts")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))

    def test_a_stale_line_is_reported_in_three_sessions_at_most(self):
        git(self.p.root, "mv", "src/lib/admin-api.ts", "src/admin-api.ts")
        git(self.p.root, "commit", "-q", "-m", "Move")
        seen = [bool(context(self.p.hook("SessionStart", source="startup", session_id="s%d" % n))) for n in range(5)]
        self.assertEqual(seen, [True, True, True, False, False])

    def test_update_finds_the_line_when_an_earlier_fix_moved_it(self):
        git(self.p.root, "mv", "src/lib/admin-api.ts", "src/admin-api.ts")
        git(self.p.root, "commit", "-q", "-m", "Move")
        self.p.write("CLAUDE.md", "# Added on top\n\n" + self.p.read("CLAUDE.md"))
        code, out, err = self.p.run("update", "CLAUDE.md:5", "--from", "src/lib/admin-api.ts", "--to", "src/admin-api.ts")
        self.assertEqual(code, 0, out + err)
        self.assertIn("the line had moved to CLAUDE.md:7", out)

    def test_refs_in_a_line(self):
        refs = ST.refs_in("Run `npm run lint`, `pnpm build` and `make deploy`; see `docs/a.md` and src/b.ts, "
                          "not http://x.io/a/b or `@tanstack/react-query` or `/dashboard/*`. Then npm install.")
        self.assertEqual(refs, [("script", "lint"), ("script", "build"), ("make", "deploy"), ("path", "docs/a.md"),
                                ("path", "src/b.ts")])


class Check(unittest.TestCase):
    def test_check_lists_everything_in_one_place(self):
        p = project(claude_md=CLAUDE_MD + "- Helpers live in `src/old.ts`.\n", files={"src/old.ts": "x\n"})
        try:
            git(p.root, "mv", "src/old.ts", "src/new.ts")
            git(p.root, "commit", "-q", "-m", "Rename helpers")
            code, out, err = p.run("add", "--rule", "Freeze the booking API", "--until-text", "until v2 ships", "--force")
            self.assertEqual(code, 0, out + err)
            code, out, err = p.run("check")
            self.assertEqual(code, 0, out + err)
            self.assertIn("No rule's end has come.", out)
            self.assertIn('r1  "Freeze the booking API."  ends: v2 ships', out)
            self.assertIn("CLAUDE.md:6: `src/old.ts` moved to `src/new.ts`", out)
            self.assertIn("fix: nsit update CLAUDE.md:6 --from 'src/old.ts' --to 'src/new.ts'", out)
        finally:
            p.cleanup()

    def test_main_branch(self):
        p = project()
        try:
            self.assertEqual(E.main_branch(p.root), "master")
        finally:
            p.cleanup()


if __name__ == "__main__":
    unittest.main()
