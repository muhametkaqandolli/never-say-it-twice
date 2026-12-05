"""What running the scenarios on other projects found (scenarios/other_repos.py): a CLAUDE.md that is a
link to AGENTS.md, CLAUDE.md files in a monorepo's packages, and a hand-written agent guide full of commands."""

import json
import os
import shutil
import tempfile
import unittest

from tests.helpers import Project, git

from nsit import places as P
from nsit import rules as R
from nsit import stale as ST
from nsit import tidy as T
from nsit.util import through_link

GUIDE = "# Agent guide\n\n## Rules\n\n- Use tabs for indentation.\n"


def scan_tidy(p):
    files = P.Files(p.root)
    return T.scan(p.root, files, R.Index(p.root, files))


def scan_stale(p):
    files = P.Files(p.root)
    return ST.scan(p.root, files, R.Index(p.root, files))


def link(p, name, target):
    try:
        os.symlink(target, p.path(name))
    except (OSError, NotImplementedError):
        raise unittest.SkipTest("this system cannot make symlinks")


class LinkedClaudeMd(unittest.TestCase):
    """Many repos keep one guide for every agent: CLAUDE.md is a link to AGENTS.md."""

    def setUp(self):
        self.p = Project(files={"AGENTS.md": GUIDE})
        link(self.p, "CLAUDE.md", "AGENTS.md")
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", "Link CLAUDE.md to the agent guide")

    def tearDown(self):
        self.p.cleanup()

    def test_a_kept_rule_is_written_through_the_link_not_over_it(self):
        code, out, err = self.p.run("add", "--rule", "Store money as integer cents",
                                    "--why", "float rounding broke invoice totals", "--force")
        self.assertEqual(code, 0, out + err)
        self.assertTrue(os.path.islink(self.p.path("CLAUDE.md")))
        self.assertIn("Store money as integer cents. Why: float rounding broke invoice totals.", self.p.read("AGENTS.md"))
        code, out, err = self.p.run("retire", "r1", "--reason", "money moved to a payment service")
        self.assertEqual(code, 0, out + err)
        self.assertTrue(os.path.islink(self.p.path("CLAUDE.md")))
        self.assertNotIn("integer cents", self.p.read("AGENTS.md"))

    def test_blame_reads_the_lines_the_link_shows(self):
        self.assertEqual(P.blame(self.p.root, "CLAUDE.md", 5)[0], "Test Person")

    def test_a_link_out_of_the_project_is_not_followed(self):
        outside = tempfile.mkdtemp(prefix="nsit-outside-")
        self.addCleanup(shutil.rmtree, outside, True)
        with open(os.path.join(outside, "shared.md"), "w", encoding="utf-8") as f:
            f.write(GUIDE)
        link(self.p, "OTHER.md", os.path.join(outside, "shared.md"))
        self.assertEqual(through_link(self.p.root, "OTHER.md"), "OTHER.md")
        self.assertEqual(through_link(self.p.root, "CLAUDE.md"), "AGENTS.md")


class NestedClaudeMd(unittest.TestCase):
    """A package's own CLAUDE.md names paths from its folder."""

    def setUp(self):
        self.p = Project(claude_md="# Monorepo\n", files={
            "packages/tool/CLAUDE.md": "# tool\n\n- Shared helpers live in `src/utils.js`; import them from there.\n",
            "packages/tool/src/utils.js": "export const slug = (s) => s;\n",
            "packages/tool/src/index.js": "export * from './utils.js';\n",
        })

    def tearDown(self):
        self.p.cleanup()

    def test_a_moved_file_is_found_and_fixed_with_a_path_from_the_package(self):
        os.makedirs(self.p.path("packages/tool/src/shared"))
        git(self.p.root, "mv", "packages/tool/src/utils.js", "packages/tool/src/shared/utils.js")
        git(self.p.root, "commit", "-q", "-m", "Move the helpers into shared/")
        items = scan_stale(self.p)
        self.assertEqual([it["ref"] for it in items], ["packages/tool/CLAUDE.md:3"])
        self.assertIn("`src/utils.js` moved to `src/shared/utils.js`", items[0]["evidence"])
        self.assertEqual(items[0]["fix"], "nsit update packages/tool/CLAUDE.md:3 --from 'src/utils.js' --to 'src/shared/utils.js'")
        code, out, err = self.p.run("update", "packages/tool/CLAUDE.md:3", "--from", "src/utils.js", "--to", "src/shared/utils.js")
        self.assertEqual(code, 0, out + err)
        self.assertIn("- Shared helpers live in `src/shared/utils.js`;", self.p.read("packages/tool/CLAUDE.md"))
        self.assertEqual(scan_stale(self.p), [])


class ToolsAreNotScripts(unittest.TestCase):
    """`pnpm vitest` runs a tool from the dependencies; only a script that was taken away is stale."""

    def setUp(self):
        package = {"scripts": {"lint": "eslint ."}, "devDependencies": {"vitest": "^3.0.0", "eslint": "^9.0.0"}}
        self.p = Project(claude_md=GUIDE + "- Run one test file with `pnpm vitest run path/to/a.spec.js`.\n"
                                           "- Check the style with `pnpm lint` before a commit.\n",
                         files={"package.json": json.dumps(package, indent=2) + "\n"})
        self.package = package

    def tearDown(self):
        self.p.cleanup()

    def commit_package(self, message):
        self.p.write("package.json", json.dumps(self.package, indent=2) + "\n")
        git(self.p.root, "commit", "-q", "-am", message)

    def test_a_dependency_moved_elsewhere_is_no_lost_script(self):
        del self.package["devDependencies"]["vitest"]
        self.commit_package("Move vitest to the packages")
        self.assertEqual(scan_stale(self.p), [])

    def test_a_script_taken_away_is_still_found(self):
        self.package["scripts"] = {"lint:js": "eslint ."}
        self.commit_package("Split the lint script")
        items = scan_stale(self.p)
        self.assertEqual([it["ref"] for it in items], ["CLAUDE.md:7"])
        self.assertIn("no longer has the script `lint`", items[0]["evidence"])
        self.assertIn("--to 'pnpm lint:js'", items[0]["fix"])


class AgentGuide(unittest.TestCase):
    """A hand-written guide repeats commands on purpose: a checklist, a style note, a troubleshooting list."""

    def tearDown(self):
        self.p.cleanup()

    def kinds(self, md, files=None):
        self.p = Project(claude_md=md, files=files)
        return [(it["kind"], it["refs"]) for it in scan_tidy(self.p)]

    def test_a_checklist_step_is_no_duplicate_of_a_note_naming_its_command(self):
        md = ("# Guide\n\nBefore opening a PR, all of these must pass:\n\n"
              "1. `pnpm run format` - Auto-format code\n"
              "2. `pnpm -F @scope/kit prepublishOnly` - Generate types\n\n"
              "## Style\n\n- Files are auto-formatted by `pnpm run format` before every commit\n\n"
              "## Troubleshooting\n\n- **Type errors**: Run `pnpm -F @scope/kit prepublishOnly` to generate types\n")
        self.assertEqual(self.kinds(md, {"pnpm-lock.yaml": "x\n"}), [])

    def test_lines_about_different_commands_are_no_duplicates(self):
        md = ("# Guide\n\n- `pnpm run lint` - Check code style (don't cancel early)\n"
              "- `pnpm run check` - Type checking (don't cancel early)\n"
              "- Files are auto-formatted by `pnpm run format`\n"
              "- **Lint issues**: Run `pnpm run format` first\n")
        self.assertEqual(self.kinds(md, {"pnpm-lock.yaml": "x\n"}), [])

    def test_the_same_rule_in_other_words_is_still_a_duplicate(self):
        md = GUIDE + "- Run `npm test` before committing.\n- Before committing, always run `npm test`.\n"
        self.assertEqual([k for k, _ in self.kinds(md)], ["duplicate"])

    def test_one_contradiction_per_wrong_line_with_its_closest_match(self):
        md = ("# Guide\n\n1. `pnpm run format` - Auto-format code\n2. `pnpm run lint` - Check code style\n"
              "3. `pnpm run check` - Type checking\n\n## Conventions\n\n"
              "- Install dependencies with `npm install`.\n"
              "- Use pnpm for every install, not npm: the lockfile is `pnpm-lock.yaml`.\n")
        found = self.kinds(md, {"pnpm-lock.yaml": "x\n"})
        self.assertEqual(found, [("contradiction", ["CLAUDE.md:9", "CLAUDE.md:10"])])
        self.assertIn("nsit retire CLAUDE.md:9", scan_tidy(self.p)[0]["fix"])

    def test_sibling_packages_may_differ_but_a_package_and_the_root_may_not(self):
        files = {"packages/a/CLAUDE.md": "# a\n\n- Tests in this package use vitest.\n",
                 "packages/b/CLAUDE.md": "# b\n\n- Tests in this package use jest.\n"}
        self.assertEqual(self.kinds(GUIDE, files), [])
        self.p.cleanup()
        found = self.kinds(GUIDE + "- Every test uses jest.\n", files)
        self.assertIn(("contradiction", ["CLAUDE.md:6", "packages/a/CLAUDE.md:3"]), found)
        self.assertNotIn("packages/b/CLAUDE.md:3", [r for kind, refs in found if kind == "contradiction" for r in refs])


class SameRuleReplaced(unittest.TestCase):
    """On click, after two corrections Claude widened the pattern with `nsit replace` and the same words. The new
    record lost the person's authorship and both breaks. The same words are the same rule."""

    LINE = "- Never use `pip install --break-system-packages`; it breaks the system Python.\n"

    def setUp(self):
        self.p = Project(claude_md=GUIDE + "\n## House rules\n\n" + self.LINE)
        for args in (["CLAUDE.md:9", "--what", "ran it in the last session", "--pattern", r"\bpip3?\b.*--break-system-packages"],
                     ["r1", "--what", "ran it again"]):
            code, out, err = self.p.run("break", "--correction", *args)
            self.assertEqual(code, 0, out + err)

    def tearDown(self):
        self.p.cleanup()

    def active(self):
        return [r for r in self.p.index()["rules"].values() if r["status"] == "active"]

    def test_a_wider_pattern_with_the_same_words_keeps_the_rule_s_history(self):
        code, out, err = self.p.run("replace", "r1", "--rule", self.LINE[2:].strip(), "--correction",
                                    "--pattern", r"\bpip[0-9.]*\b.*--break-system-packages")
        self.assertEqual(code, 0, out + err)
        [rec] = self.active()
        self.assertEqual(rec["origin"], "person")
        self.assertEqual(rec["who"], "Test Person")
        self.assertEqual(rec["source"]["kind"], "file")
        self.assertEqual([b["kind"] for b in rec["breaks"]], ["correction", "correction"])
        self.assertTrue(rec["enforce"]["since"], "two breaks: it still blocks")
        self.assertEqual(rec["enforce"]["pattern"], r"\bpip[0-9.]*\b.*--break-system-packages")

    def test_replace_without_new_words_keeps_the_words(self):
        code, out, err = self.p.run("replace", "r1", "--why", "it breaks the system Python other tools rely on")
        self.assertEqual(code, 0, out + err)
        [rec] = self.active()
        self.assertIn("--break-system-packages", rec["text"])
        self.assertEqual(len(rec["breaks"]), 2)


def commit_at(p, date, message):
    """Commit everything with a fixed date, so a test can place commits years apart."""
    import subprocess
    env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    for args in (["add", "-A"], ["commit", "-q", "-m", message]):
        subprocess.run(["git"] + args, cwd=p.root, env=env, check=True, stdout=subprocess.DEVNULL)


class LongHistory(unittest.TestCase):
    """On Django (35,000 commits) a CLAUDE.md naming 40 deleted paths took SessionStart 27 seconds: two history
    lookups per path. Now one walk covers every path, from when the instruction file was written."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.cleanup()

    def test_a_line_reworded_after_the_move_still_finds_it(self):
        self.p.write("CLAUDE.md", "# Demo\n\n- Helpers live in `src/a.ts`.\n")
        self.p.write("src/a.ts", "x\n")
        commit_at(self.p, "2020-01-01T10:00:00", "Start")
        os.makedirs(self.p.path("src/lib"))
        git(self.p.root, "mv", "src/a.ts", "src/lib/a.ts")
        commit_at(self.p, "2021-01-01T10:00:00", "Move the helpers")
        self.p.write("CLAUDE.md", "# Demo\n\n- The shared helpers live in `src/a.ts`.\n")
        commit_at(self.p, "2022-01-01T10:00:00", "Reword")
        items = scan_stale(self.p)
        self.assertEqual([it["ref"] for it in items], ["CLAUDE.md:3"])
        self.assertIn("`src/a.ts` moved to `src/lib/a.ts`", items[0]["evidence"])

    def test_a_path_gone_before_the_file_was_written_is_not_looked_for(self):
        self.p.write("src/old.ts", "x\n")
        commit_at(self.p, "2019-01-01T10:00:00", "Old code")
        os.remove(self.p.path("src/old.ts"))
        self.p.write("README.md", "x\n")
        commit_at(self.p, "2020-01-01T10:00:00", "Drop the old code")
        self.p.write("CLAUDE.md", "# Demo\n\n- The old helpers were in `src/old.ts`.\n")
        commit_at(self.p, "2022-01-01T10:00:00", "Add CLAUDE.md")
        self.assertEqual(scan_stale(self.p), [])

    def test_many_missing_paths_cost_a_few_git_calls_not_two_each(self):
        from unittest import mock
        names = ["src/m%02d.ts" % k for k in range(30)]
        self.p.write("CLAUDE.md", "# Demo\n\n" + "".join("- `%s` holds part %d.\n" % (n, k) for k, n in enumerate(names)))
        for n in names:
            self.p.write(n, "x\n")
        commit_at(self.p, "2020-01-01T10:00:00", "Start")
        for n in names:
            os.remove(self.p.path(n))
        commit_at(self.p, "2021-01-01T10:00:00", "Drop the modules")
        calls = []
        real = ST.git
        with mock.patch.object(ST, "git", lambda args, cwd, **kw: calls.append(args[0]) or real(args, cwd, **kw)):
            items = scan_stale(self.p)
        self.assertEqual(len(items), ST.MAX_ITEMS)
        self.assertIn("was deleted in", items[0]["evidence"])
        self.assertLessEqual(len(calls), 5, calls)


if __name__ == "__main__":
    unittest.main()
