"""Job 5 (keep the instructions clean): duplicates, contradictions, long files and one-folder lines."""

import unittest

from tests.helpers import Project, git

from nsit import places as P
from nsit import rules as R
from nsit import tidy as T

BASE = "# Demo\n\n## Rules\n\n"


def scan(p, everything=True):
    files = P.Files(p.root)
    return p.mapped(T.scan(p.root, files, R.Index(p.root, files), everything=everything))


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class Contradictions(unittest.TestCase):
    def tearDown(self):
        self.p.cleanup()

    def test_the_line_the_code_agrees_with_is_named_and_the_other_is_retired(self):
        self.p = Project(claude_md=BASE + "- Use npm for installs.\n- Always use pnpm, never npm.\n",
                         files={"pnpm-lock.yaml": "lockfileVersion: 9\n"})
        items = scan(self.p)
        self.assertEqual([it["kind"] for it in items], ["contradiction"])
        it = items[0]
        self.assertIn("disagree on the package manager (npm / pnpm)", it["evidence"])
        self.assertIn("the repo has `pnpm-lock.yaml`, which agrees with CLAUDE.md:6", it["evidence"])
        self.assertIn("written 20", it["evidence"])  # when each line was written, from git blame
        self.assertEqual(it["fix"], "nsit retire CLAUDE.md:5 --reason 'contradicted CLAUDE.md:6; the repo has `pnpm-lock.yaml`'")
        code, out, err = self.p.run("retire", "CLAUDE.md:5", "--reason", "contradicted CLAUDE.md:6; the repo has pnpm-lock.yaml")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(scan(self.p), [])

    def test_with_no_evidence_the_person_is_asked(self):
        self.p = Project(claude_md=BASE + "- Run tests with jest.\n- Use vitest for new tests.\n")
        items = scan(self.p)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["fix"].startswith("ask the person which one holds"))

    def test_the_base_branch_comes_from_git(self):
        self.p = Project(claude_md=BASE + "- Diff feature branches against main.\n- The base branch is master.\n")
        git(self.p.root, "branch", "-M", "master")
        it = scan(self.p)[0]
        self.assertIn("the main branch is `master`, which agrees with CLAUDE.md:6", it["evidence"])

    def test_lines_that_agree_are_left_alone(self):
        self.p = Project(claude_md=BASE + "- Use pnpm, not npm.\n- Never run npm install; it breaks the lockfile.\n"
                         "- Run a single test file with `npx vitest run src/a.test.ts`.\n")
        self.assertEqual(scan(self.p), [])
        self.p.write("CLAUDE.md", BASE + "- `npm run dev` starts the app.\n- `npx vitest run src/a.test.ts` runs one file.\n")
        self.assertEqual(scan(self.p), [])  # npx runs a tool; it says nothing about which package manager

    def test_npm_run_in_a_pnpm_project_is_a_contradiction(self):
        self.p = Project(claude_md=BASE + "- Use pnpm, not npm.\n- `npm run dev` starts the app.\n")
        self.assertEqual([it["kind"] for it in scan(self.p)], ["contradiction"])

    def test_a_kept_rule_and_a_line_a_person_wrote_are_compared_too(self):
        self.p = Project(claude_md=BASE + "- Install packages with yarn.\n", files={"pnpm-lock.yaml": "x\n"})
        code, out, err = self.p.run("add", "--rule", "Use pnpm, not yarn", "--why", "the lockfile is pnpm's",
                                    "--paths", "src/**", "--force")
        self.assertEqual(code, 0, out + err)
        it = scan(self.p)[0]
        self.assertEqual(it["refs"], ["CLAUDE.md:5", "r1"])
        self.assertIn("agrees with r1", it["evidence"])


WRAPPED = """# Demo

Sam builds the site. Kim approves what it says. Netlify builds `master` on every push, so
**a merge is a release**. This file changes like code: through a PR that Sam reviews.

## Checks

- Tests: `python manage.py test <app>` (SQLite). Run serially: on Windows
  `--parallel` dies as soon as a test fails. CI runs
  `docker compose run --rm web python manage.py test --shuffle` on Postgres.
- Browser, for any change a visitor would see: start the dev server (`npm run dev`, the `web`
  launch configuration), then `npm run journey -- <the pages your change touches>`. It screenshots
  the main pages and yours at 1280 and 390 px into `.dev/journey/`; add `--langs en,it` when
  copy changes. Look at the screenshots, phone width included.

## Shipping

- One board task per branch off `master`, one PR. The PR title says what a visitor gets; the body has
  **Checks** (tests, lint, build, the journey run), and Sam gets the screenshots of the
  changed pages with the PR.
- Netlify then builds `master`. Check the live site with
  `npm run journey -- --base https://example.com <the changed pages>`: the change is done
  when it is right there, not when it is merged.
- Anything that is the firm's own (its logo, `static/firm/`, its details) must never reach a
  customer's release: the publish script strips it.
"""


class WrappedLines(unittest.TestCase):
    """Found on two real projects whose CLAUDE.md wraps at 100 columns: each line of a wrapped sentence was read
    as a rule of its own, so four good rules were reported and `nsit retire` would have cut sentences in half."""

    def tearDown(self):
        self.p.cleanup()

    def test_a_wrapped_file_with_nothing_wrong_reports_nothing(self):
        self.p = Project(claude_md=WRAPPED, files={"static/firm/logo.svg": "x\n"})
        git(self.p.root, "branch", "-M", "master")
        self.assertEqual(scan(self.p), [])
        self.assertIsNone(self.p.hook("SessionStart", source="startup"))

    def test_a_wrapped_line_that_is_wrong_is_never_retired_by_its_line_number(self):
        self.p = Project(claude_md=BASE + "- Always use pnpm, never npm.\n- Set the project up on a new machine and install\n"
                         "  the packages with npm.\n", files={"pnpm-lock.yaml": "x\n"})
        items = scan(self.p)
        self.assertEqual([(it["kind"], it["refs"]) for it in items], [("contradiction", ["CLAUDE.md:5", "CLAUDE.md:6"])])
        self.assertIn("agrees with CLAUDE.md:5", items[0]["evidence"])
        self.assertNotIn("nsit retire CLAUDE.md", items[0]["fix"])
        self.assertIn("lines 6-7 of CLAUDE.md", items[0]["fix"])

    def test_a_wrapped_duplicate_is_never_retired_by_its_line_number(self):
        self.p = Project(claude_md=BASE + "- Store all money amounts as integer cents in every\n  table of the database.\n")
        code, out, err = self.p.run("add", "--rule", "Store all money amounts as integer cents in every database table",
                                    "--why", "floating point broke invoice totals", "--force")
        self.assertEqual(code, 0, out + err)
        items = scan(self.p)
        self.assertEqual([it["kind"] for it in items], ["duplicate"])
        self.assertNotIn("nsit retire CLAUDE.md", items[0]["fix"])
        self.assertIn("lines 5-6 of CLAUDE.md", items[0]["fix"])

    def test_short_lines_without_bullets_are_still_rules_of_their_own(self):
        self.p = Project(claude_md=BASE + "Use npm for installs\nAlways use pnpm, never npm\n",
                         files={"pnpm-lock.yaml": "x\n"})
        self.assertEqual(scan(self.p)[0]["fix"].split(" --reason")[0], "nsit retire CLAUDE.md:5")

    # The review of PR 16.

    def test_an_undecided_contradiction_never_retires_a_wrapped_line(self):
        self.p = Project(claude_md=BASE + "- Write every unit test of the web package with jest, and keep it next to the\n"
                         "  code it covers.\n- Use vitest for new tests.\n")
        it = scan(self.p)[0]
        self.assertEqual(it["kind"], "contradiction")
        self.assertTrue(it["fix"].startswith("ask the person which one holds"), it["fix"])
        self.assertIn("lines 5-6 of CLAUDE.md", it["fix"])
        self.assertIn("normal edit", it["fix"])

    def test_a_wrapped_line_kept_as_a_rule_is_no_duplicate_of_its_own_text(self):
        # The second text has no list mark, so nsit refuses to keep its last line; versions before that kept it.
        for text, above in (("- Set up the machine first, as the notes in the wiki say, then\n  always install the web packages with pnpm, never npm.\n", ""),
                            ("store money amounts as integer cents, never floats\n",
                             "These are the house rules that the whole team agreed on last year\n")):
            with self.subTest(text=above + text):
                self.p = Project(claude_md=BASE + text)
                code, out, err = self.p.run("enforce", "CLAUDE.md:%d" % (5 if above else 6), "--pattern", "npm install")
                self.assertEqual(code, 0, out + err)
                self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace(BASE, BASE + above))
                self.assertEqual(scan(self.p), [])
                self.p.cleanup()

    def test_the_lines_above_a_kept_line_are_still_never_retired_by_number(self):
        self.p = Project(claude_md=BASE + "- Always use pnpm.\n- open the page in the browser.\n", files={"pnpm-lock.yaml": "x\n"})
        code, out, err = self.p.run("enforce", "CLAUDE.md:6", "--pattern", "open")
        self.assertEqual(code, 0, out + err)
        # as versions that took one line at a time left it: only the end of the sentence is kept
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace(
            "- open", "- Install the packages with npm, as the wiki says, and then\n  open"))
        it = scan(self.p)[0]
        self.assertNotIn("nsit retire CLAUDE.md", it["fix"])
        self.assertIn("lines 6-7 of CLAUDE.md", it["fix"])

    def test_one_rule_per_line_without_bullets_stays_apart(self):
        for a, b in (("Use npm for installing all of the packages in this repository",
                      "Always use pnpm, never npm, for installing packages in this repo"),
                     ("use npm for installs", "always use pnpm, never npm"),
                     ("\u2022 Use npm for installing all of the packages in this repository, on every machine",
                      "\u2022 Always use pnpm, never npm, for installing packages in this repo")):
            with self.subTest(a=a):
                self.p = Project(claude_md=BASE + a + "\n" + b + "\n", files={"pnpm-lock.yaml": "x\n"})
                items = scan(self.p)
                self.assertEqual([(it["kind"], it["refs"]) for it in items], [("contradiction", ["CLAUDE.md:5", "CLAUDE.md:6"])])
                self.p.cleanup()

    def test_a_wrapped_paragraph_is_one_text_whatever_the_next_line_starts_with(self):
        for a, b in (("Ask Kim before you change how the packages are installed, since the setup on", "Windows uses npm."),
                     ("Everything about the setup of a new machine is in the wiki, and you install", "`left-pad` with npm."),
                     ("On the old machines,", "npm is what installs the packages.")):
            with self.subTest(b=b):
                self.p = Project(claude_md=BASE + "- Always use pnpm.\n\n" + a + "\n" + b + "\n", files={"pnpm-lock.yaml": "x\n"})
                fix = scan(self.p)[0]["fix"]
                self.assertNotIn("nsit retire", fix.split("(")[0].replace("so `nsit retire`", ""))
                self.assertIn("lines 7-8 of CLAUDE.md", fix)
                self.p.cleanup()

    def test_a_branch_rule_with_another_word_after_the_name_still_counts(self):
        self.p = Project(claude_md=BASE + "- Use master everywhere.\n- The base branch is main.\n")
        self.assertEqual([it["kind"] for it in scan(self.p)], ["contradiction"])

    def test_naming_both_branches_at_once_contradicts_neither(self):
        self.p = Project(claude_md=BASE + "- main/master is protected.\n- The base branch is master.\n")
        self.assertEqual(scan(self.p), [])


class Duplicates(unittest.TestCase):
    def tearDown(self):
        self.p.cleanup()

    def test_the_weaker_copy_is_the_one_to_retire(self):
        self.p = Project(claude_md=BASE + "- Store money as integer cents.\n")
        code, out, err = self.p.run("add", "--rule", "Store all money amounts as integer cents",
                                    "--why", "floating point broke invoice totals", "--force")
        self.assertEqual(code, 0, out + err)
        items = scan(self.p)
        self.assertEqual([it["kind"] for it in items], ["duplicate"])
        self.assertEqual(items[0]["refs"], ["r1", "CLAUDE.md:5"])
        self.assertEqual(items[0]["fix"], "nsit retire CLAUDE.md:5 --reason 'duplicate of r1'")

    def test_add_says_to_add_nothing_when_the_rule_is_already_kept(self):
        self.p = Project(claude_md=BASE + "- Store money as integer cents.\n")
        code, out, err = self.p.run("add", "--rule", "Store money amounts as integer cents")
        self.assertEqual(code, 3)
        self.assertIn("add nothing: the rule is kept once", out)

    def test_a_rule_about_the_same_path_in_other_words_is_listed(self):
        self.p = Project(claude_md=BASE + FOLDER_LINE + "- The pages live in `src/pages/`.\n",
                         files={"src/components/ui/button.tsx": "x\n"})
        code, out, err = self.p.run("add", "--rule", "Never edit the shadcn components in src/components/ui/ by hand")
        self.assertEqual(code, 3, out + err)
        self.assertIn("CLAUDE.md:5", out)
        self.assertIn("both are rules about src/components/ui", out)
        code, out, err = self.p.run("add", "--rule", "Never import from src/pages/ in tests")
        self.assertEqual(code, 0, out + err)  # a line that only says where pages live is no rule about them


FOLDER_LINE = "- `src/components/ui/` holds the shadcn primitives; do not modify these directly.\n"


class OneFolder(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=BASE + FOLDER_LINE + "- Admin calls go through `src/lib/admin.ts`, never fetch.\n"
                         "- The pages live in `src/pages/`.\n",
                         files={"src/components/ui/button.tsx": "x\n", "src/lib/admin.ts": "x\n", "src/pages/a.tsx": "x\n"})

    def tearDown(self):
        self.p.cleanup()

    def test_only_a_rule_about_a_folder_is_a_candidate(self):
        items = scan(self.p)
        self.assertEqual([(it["kind"], it["refs"]) for it in items], [("one folder", ["CLAUDE.md:5"])])
        self.assertEqual(items[0]["fix"], "nsit move CLAUDE.md:5 --paths 'src/components/ui/**' "
                                          "--leave '`src/components/ui/` holds the shadcn primitives'")
        self.assertFalse(items[0]["fix_now"])

    def test_session_start_raises_it_only_when_claude_md_is_too_long(self):
        self.assertIsNone(self.p.hook("SessionStart", source="startup"))
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md") + "".join("- Line %d: word%d other%d more%d.\n" % (n, n, n, n) for n in range(200)))
        note = context(self.p.hook("SessionStart", source="startup", session_id="s2"))
        self.assertIn("CLAUDE.md has 207 lines; Claude Code's guidance is under 200", note)
        self.assertIn("nsit move CLAUDE.md:5 --paths 'src/components/ui/**'", note)
        self.assertIn("These are suggestions", note)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False, session_id="s2"))  # suggestions never hold a turn

    def test_move_keeps_the_persons_words_who_and_when(self):
        code, out, err = self.p.run("move", "CLAUDE.md:5", "--paths", "src/components/ui/**")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("shadcn", self.p.read("CLAUDE.md"))
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["text"], "`src/components/ui/` holds the shadcn primitives; do not modify these directly.")
        self.assertEqual((rec["who"], rec["origin"], rec["place"]), ("Test Person", "person", "rules"))
        self.assertEqual(rec["source"]["kind"], "file")
        self.assertIn("CLAUDE.md:5, written by Test Person", rec["source"]["text"])
        text = self.p.read(rec["file"])
        self.assertTrue(text.startswith('---\npaths:\n  - "src/components/ui/**"\n'))
        archive = self.p.read(".claude/never-say-it-twice/archive.md")
        self.assertIn("## Updated CLAUDE.md:5", archive)
        self.assertIn("Moved. It applies only there", archive)
        self.assertEqual(scan(self.p), [])

    def test_a_leave_that_still_holds_the_rule_keeps_only_the_description(self):
        code, out, err = self.p.run("move", "CLAUDE.md:5", "--paths", "src/components/ui/**", "--leave",
                                    "`src/components/ui/` holds the shadcn primitives; do not modify these directly.")
        self.assertEqual(code, 0, out + err)
        self.assertIn("only its description stays", out)
        self.assertEqual(self.p.read("CLAUDE.md").splitlines()[4], "- `src/components/ui/` holds the shadcn primitives")
        self.assertEqual(scan(self.p), [])

    def test_move_can_leave_the_description_in_place(self):
        code, out, err = self.p.run("move", "CLAUDE.md:5", "--paths", "src/components/ui/**",
                                    "--leave", "`src/components/ui/` holds the shadcn primitives.")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.p.read("CLAUDE.md").splitlines()[4], "- `src/components/ui/` holds the shadcn primitives.")
        rec = self.p.index()["rules"]["r1"]
        self.assertIn("do not modify these directly", self.p.read(rec["file"]))
        self.assertEqual(scan(self.p), [])

    def test_move_a_kept_rule(self):
        code, out, err = self.p.run("add", "--rule", "Never import from src/pages into src/lib", "--why", "lib stays UI-free", "--force")
        self.assertEqual(code, 0, out + err)
        code, out, err = self.p.run("move", "r1", "--paths", "src/lib/**")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual((rec["place"], rec["scope"]["paths"]), ("rules", ["src/lib/**"]))
        self.assertNotIn("Never import from src/pages", self.p.read("CLAUDE.md"))
        self.assertIn("lib stays UI-free", self.p.read(rec["file"]))
        self.assertEqual(len(rec["updates"]), 1)


class SessionStart(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=BASE + "- Store money as integer cents.\n- Store all money amounts as integer cents.\n")

    def tearDown(self):
        self.p.cleanup()

    def test_a_duplicate_is_raised_and_stop_holds_the_turn_once_if_it_is_left(self):
        note = context(self.p.hook("SessionStart", source="startup"))
        self.assertIn("- duplicate: CLAUDE.md:6 and CLAUDE.md:5 say nearly the same", note)
        self.assertIn("Fix the duplicates and contradictions now", note)
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("untidy instruction reported at the start of this session is still there", out["reason"])
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))

    def test_fixing_it_lets_the_turn_end(self):
        self.p.hook("SessionStart", source="startup")
        code, out, err = self.p.run("retire", "CLAUDE.md:5", "--reason", "duplicate of CLAUDE.md:6")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))

    def test_a_finding_comes_up_in_two_sessions_at_most(self):
        seen = [bool(context(self.p.hook("SessionStart", source="startup", session_id="s%d" % n))) for n in range(4)]
        self.assertEqual(seen, [True, True, False, False])

    def test_check_lists_it(self):
        code, out, err = self.p.run("check")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Could be cleaner:", out)
        self.assertIn("fix: nsit retire CLAUDE.md:5 --reason 'duplicate of CLAUDE.md:6'", out)


if __name__ == "__main__":
    unittest.main()


class ReplaceKeepsOrigin(unittest.TestCase):
    """Found in the long run: two rules learned from failures were merged at a tidy-up, and the merged rule
    named the tidy-up request as its source. Rewording a rule is not where it came from."""

    def setUp(self):
        self.p = Project(claude_md=BASE)
        self.p.hook("UserPromptSubmit", prompt="Run git diff main...HEAD", session_id="s1")
        code, out, err = self.p.run("add", "--rule", "Compare against master, not main", "--why", "there is no main",
                                    "--source-kind", "failure", "--source", "git diff main...HEAD failed: unknown revision")
        self.assertEqual(code, 0, out + err)

    def tearDown(self):
        self.p.cleanup()

    def test_a_tidy_up_rewords_a_rule_and_keeps_who_when_and_source(self):
        before = self.p.index()["rules"]["r1"]
        self.p.hook("UserPromptSubmit", prompt="Tidy up CLAUDE.md: fix anything said twice.", session_id="s2")
        code, out, err = self.p.run("replace", "r1", "--rule", "Compare against the local master, not main or origin/master")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r2"]
        self.assertEqual((rec["who"], rec["when"], rec["source"]), (before["who"], before["when"], before["source"]))
        self.assertIn("learned from a failed command", self.p.read("CLAUDE.md"))

    def test_a_new_decision_takes_its_own_prompt_as_the_source(self):
        self.p.hook("UserPromptSubmit", prompt="From now on we compare against develop, because master is frozen.",
                    session_id="s2")
        code, out, err = self.p.run("replace", "r1", "--rule", "Compare against develop", "--why", "master is frozen")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r2"]
        self.assertEqual(rec["source"]["kind"], "prompt")
        self.assertIn("From now on we compare against develop", rec["source"]["text"])


class CommentSaysWhereItApplies(unittest.TestCase):
    """Found in the long run: the judge could not tell a CLAUDE.md rule's scope from its comment."""

    def tearDown(self):
        self.p.cleanup()

    def test_a_claude_md_rule_says_it_applies_to_the_whole_project(self):
        self.p = Project(claude_md=BASE)
        code, out, err = self.p.run("add", "--rule", "Store money as integer cents", "--why", "float rounding")
        self.assertEqual(code, 0, out + err)
        self.assertIn("applies: the whole project, in every session", self.p.read("CLAUDE.md"))

    def test_a_rule_in_a_nested_claude_md_says_its_folder(self):
        self.p = Project(claude_md=BASE, files={"packages/api/CLAUDE.md": "# API\n"})
        code, out, err = self.p.run("add", "--rule", "Return errors as RFC 7807 problems", "--why", "clients parse them",
                                    "--file", "packages/api/CLAUDE.md")
        self.assertEqual(code, 0, out + err)
        self.assertIn("applies: work in packages/api/", self.p.read("packages/api/CLAUDE.md"))
