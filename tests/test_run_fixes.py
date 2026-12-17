"""What the full runs of Tue 8 Dec afternoon found, on Sonnet and Haiku, with the harder scenarios:
- "Never mind the dev server" and the plugin's own name ("tidy with never-say-it-twice") held turns as rules;
- asked to tidy CLAUDE.md, Haiku edited it by hand instead of running `nsit check`;
- Haiku would not keep a prompt that held passwords, not knowing the secret filter runs first;
- a rule on one file never came up when Claude searched the folder it is in;
- a rule learned while finding out why a command keeps failing cited the last failure, not the repeated one."""

import os
import unittest

from tests.helpers import Project

from nsit import capture

CLAUDE_MD = "# Demo\n\n## Rules\n\n- Supabase migrations live in `supabase/migrations/`.\n"
NO_ORIGIN = ("fatal: ambiguous argument 'origin/master..HEAD': unknown revision or path not in the working tree.\n"
             "Use '--' to separate paths from revisions")


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""


class NotACue(unittest.TestCase):
    def test_never_mind_and_the_plugins_name_are_no_rule(self):
        for prompt in ("Never mind the dev server. What does the test script run? One line, and don't change anything.",
                       "Nevermind, just tell me which branch I'm on.",
                       "Could you tidy CLAUDE.md with never-say-it-twice? Fix duplicates and stale lines."):
            with self.subTest(prompt=prompt):
                self.assertIsNone(capture.classify(prompt)["strength"])
        self.assertEqual(capture.classify("Never mind that. We never use npm here.")["strength"], "strong")

    def test_saying_it_happened_twice_is_a_correction(self):
        # Haiku's second session got "That's the second time: npm install --force again." and saw no cue in it.
        for prompt in ("That's the second time: npm install --force again. It hides the peer dependency conflicts.",
                       "And again, npm install --force, twice now. It hides the peer dependency conflicts.",
                       "That's the third time you ran it!"):
            with self.subTest(prompt=prompt):
                found = capture.classify(prompt)
                self.assertEqual((found["strength"], found["correction"]), ("strong", True))
        for prompt in ("Click the button twice now that the form loads.", "Run the tests a second time.",
                       "That's the second time the CI runner timed out today, can you check the logs?"):
            with self.subTest(prompt=prompt):
                self.assertIsNone(capture.classify(prompt)["strength"])

    def test_a_tidy_request_is_seen(self):
        for prompt in ("Please tidy up CLAUDE.md with the plugin: fix anything said twice or out of date.",
                       "CLAUDE.md has got messy. Use the plugin to clean it.",
                       "Could you tidy CLAUDE.md with never-say-it-twice?", "Clean up the instructions, please."):
            with self.subTest(prompt=prompt):
                self.assertTrue(capture.asks_tidy(prompt))
        for prompt in ("Never use npm here.", "Tidy up src/lib/money.ts, it's messy.", "Run the cleanup script."):
            with self.subTest(prompt=prompt):
                self.assertFalse(capture.asks_tidy(prompt))


class Relayed(unittest.TestCase):
    def test_a_rule_passed_on_from_someone_names_them(self):
        for prompt in ("Ana from the design team asked for this, and it stands from now on: dates are dd.MM.yyyy.",
                       "Passing this on from Ana in design, and it's meant to stick: dates are dd.MM.yyyy.",
                       "Ana from design messaged me: customers misread dates. It holds from now on."):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.relayed(prompt), "Ana")
        for prompt in ("We never use npm here.", "I said never use npm.", "The team decided: always use pnpm.",
                       "Claude said it works; from now on use pnpm."):
            with self.subTest(prompt=prompt):
                self.assertIsNone(capture.relayed(prompt))

    def test_the_note_asks_for_who(self):
        p = Project(claude_md=CLAUDE_MD)
        try:
            note = context(p.hook("UserPromptSubmit", prompt="Ana from design messaged me: dates are dd.MM.yyyy from now on."))
            self.assertIn("keep it with `--who 'Ana'`", note)
        finally:
            p.cleanup()


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def test_a_rule_kept_with_no_reason_holds_the_turn_once(self):
        prompt = ("Ana from design messaged me: customers misread return dates all the time. From now on dates "
                  "customers see are written dd.MM.yyyy with dots.")
        self.p.hook("UserPromptSubmit", session_id="s", prompt=prompt)
        self.p.run("add", "--rule", "Dates customers see are written dd.MM.yyyy with dots", "--who", "Ana", "--force")
        out = self.p.hook("Stop", session_id="s", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("r1 was kept this turn with no reason", out["reason"])
        self.assertIn("customers misread return dates", out["reason"])  # the prompt, quoted back
        self.assertIn("`nsit replace r1 --why '", out["reason"])

        self.p.hook("UserPromptSubmit", session_id="t", prompt="From now on never push on Fridays, because deploys run.")
        self.p.run("add", "--rule", "Never push on Fridays", "--why", "deploys run", "--force")
        self.assertIsNone(self.p.hook("Stop", session_id="t", stop_hook_active=False))

    def test_a_tidy_request_points_at_nsit_check(self):
        note = context(self.p.hook("UserPromptSubmit", prompt="Could you tidy CLAUDE.md with never-say-it-twice?"))
        self.assertIn("start with `nsit check`", note)
        self.assertNotIn("reads like a lasting project rule", note)

    def test_the_notes_say_the_prompt_passes_the_secret_filter(self):
        prompt = "From now on run the health check with the deploy password before every release."
        self.assertIn("[secret removed]", context(self.p.hook("UserPromptSubmit", prompt=prompt)))
        out = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn("secret filter", out["reason"])

    def test_searching_the_folder_a_rule_is_in_brings_it_up(self):
        code, out, err = self.p.run("add", "--rule", "Show every date a customer sees as dd.MM.yyyy", "--why",
                                    "customers misread return dates", "--paths", "src/pages/PublicBookingPage.tsx")
        self.assertEqual(code, 0, out + err)
        note = context(self.p.hook("PreToolUse", tool_name="Bash",
                                   tool_input={"command": 'grep -rniE "pickup|format\\(" src/pages src/components 2>/dev/null'}))
        self.assertIn("dd.MM.yyyy", note)
        self.assertNotIn("dd.MM.yyyy", context(self.p.hook("PreToolUse", session_id="s2", tool_name="Bash",
                                                           tool_input={"command": "ls supabase/migrations"})))
        self.p.write("src/pages/PublicBookingPage.tsx", "x\n")
        note = context(self.p.hook("PreToolUse", session_id="s3", tool_name="Bash", tool_input={
            "command": 'grep -rnE "format\\(|toLocaleDateString" src --include=*.tsx | head -30'}))
        self.assertIn("dd.MM.yyyy", note)  # a bare folder name that exists is a path too
        self.assertNotIn("dd.MM.yyyy", context(self.p.hook("PreToolUse", session_id="s4", tool_name="Bash",
                                                           tool_input={"command": "grep -rn pages README.md"})))


class FullPath(unittest.TestCase):
    """Haiku ran the plugin's nsit by its full path, and Claude Code stopped to ask for permission."""

    def test_the_plugins_own_nsit_by_its_full_path_is_an_own_call(self):
        from nsit import own
        for command in (own.OWN_BIN + " retire r1 --reason 'no longer true'",
                        "sh " + own.OWN_BIN + " list",
                        os.path.dirname(own.OWN_BIN) + "/../bin/nsit list 2>&1",
                        own.OWN_BIN + ".ps1 list"):  # PowerShell's launcher, next to it
            with self.subTest(command=command):
                self.assertTrue(own.only_nsit(command))
                self.assertTrue(own.own_call(command))

    def test_another_program_or_a_path_the_shell_expands_is_not(self):
        from nsit import own
        here = os.path.dirname(own.OWN_BIN)
        for command in ("/usr/local/bin/nsit list", "./nsit list",
                        "/$(touch x)/.." + own.OWN_BIN + " list", here + "/*/../nsit list",
                        own.OWN_BIN + " list; rm -rf build"):
            with self.subTest(command=command):
                self.assertFalse(own.own_call(command))


class OnlyLooked(unittest.TestCase):
    """Asked a question, Haiku looked around with `ls ...; cat .npmrc 2>/dev/null`, which failed because .npmrc
    isn't there. The Stop hook paired it with a later grep and held the turn, and Haiku kept a rule about it."""

    LOOKED = ("ls -la && echo --- && cat package.json | head -80; echo --- && ls .npmrc .github 2>/dev/null; "
              "cat .npmrc 2>/dev/null")

    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def test_a_look_around_that_found_nothing_is_no_lesson(self):
        note = self.p.hook("PostToolUseFailure", session_id="s", tool_name="Bash", tool_input={"command": self.LOOKED},
                           error="Exit code 1\ntotal 412\n-rw-r--r-- 1 me me 384 Dec  8 19:51 .gitignore")
        self.assertIsNone(note)
        self.p.hook("PostToolUse", session_id="s", tool_name="Bash",
                    tool_input={"command": "grep -nE 'npm|pnpm' README.md CLAUDE.md; ls .claude"},
                    tool_response={"stdout": "README.md:8: npm", "stderr": "", "interrupted": False})
        out = self.p.hook("Stop", session_id="s", stop_hook_active=False)
        self.assertFalse(out and out.get("decision") == "block", out)

    def test_a_chain_that_ends_on_a_quiet_look_is_no_lesson(self):
        from nsit import failures
        for command in ("grep -m1 version package.json; git tag --sort=-creatordate | head -3; ls .github/workflows 2>/dev/null",
                        "git branch -a && git rev-parse --verify -q master ; git rev-parse --verify -q main && echo main"):
            with self.subTest(command=command):
                self.assertTrue(failures.quiet_look(command, "Exit code 1\n  \"version\": \"0.0.0\","))
        for command, error in (("git branch -vv; git log origin/master..HEAD", NO_ORIGIN),
                               ("ls; npm run build", "Exit code 1"),
                               ("git log main..HEAD 2>/dev/null; echo \"exit: $?\"", "exit: 128"),
                               ("ls dist; cat dist/index.html", "Error: no build")):
            with self.subTest(command=command):
                self.assertFalse(failures.quiet_look(command, error))

    def test_a_command_that_runs_something_is_still_one(self):
        from nsit import failures
        for command in ("npm test", "git log origin/master..HEAD", "for f in a b; do npm test $f; done",
                        "TOKEN=$(grep x .env) && curl -u a:b http://x"):
            with self.subTest(command=command):
                self.assertFalse(failures.only_looked(command))


class NoFalseHandEdit(unittest.TestCase):
    """A person's line kept with `nsit replace REF --why` gets " Why: ..." from the plugin; the next session
    start called that an edit by hand, and Haiku replaced the rule a second time."""

    def test_the_plugins_own_why_on_a_persons_line_is_no_hand_edit(self):
        p = Project(claude_md="# Demo\n\n## House rules\n\n- Never use `npm install --force`; it hides peer conflicts.\n")
        try:
            p.run("break", "CLAUDE.md:5", "--correction", "--what", "ran it")
            p.run("replace", "r1", "--why", "it hides the peer dependency conflicts we need to see")
            self.assertIn("Why: it hides the peer dependency conflicts", p.read("CLAUDE.md"))
            self.assertNotIn("edited by hand", context(p.hook("SessionStart", source="startup", session_id="s3")))
        finally:
            p.cleanup()


class SimilarSaysWhatToDo(unittest.TestCase):
    """Haiku ran `nsit similar`, found the person's shadcn line, and kept nothing, though the prompt gave the
    reason the line lacks: `similar` listed the line and said no more."""

    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD + "- `src/components/ui/` holds shadcn primitives; do not modify these.\n")

    def tearDown(self):
        self.p.cleanup()

    def test_a_restated_rule_is_named_in_the_note_and_the_hold(self):
        # Haiku read the line itself, kept nothing, and feared `nsit replace` would rewrite the line's words.
        prompt = ("A reminder, and it's a standing rule: the shadcn components under src/components/ui/ are never "
                  "edited by hand, because `npx shadcn add` overwrites them on every update. Nothing to change now.")
        note = context(self.p.hook("UserPromptSubmit", session_id="s", prompt=prompt))
        self.assertRegex(note, r"`nsit replace CLAUDE\.md:\d+ --why '\.\.\.'`")
        self.assertIn("keeps the line's own words", note)
        out = self.p.hook("Stop", session_id="s", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertRegex(out["reason"], r"If `CLAUDE\.md:\d+` already says this")

    def test_a_line_with_no_reason_points_at_replace_why(self):
        _, out, _ = self.p.run("similar", "never edit the shadcn components under src/components/ui by hand")
        self.assertIn("Related rules:", out)
        self.assertIn("It has no reason kept with it", out)
        self.assertRegex(out, r"`nsit replace CLAUDE\.md:\d+ --why '\.\.\.'`")


class LongCommand(unittest.TestCase):
    """Haiku's failing health check was over 300 characters, with `-u 'deploy:PASSWORD'` across the cut: the
    command was cut first, the cut left the quote open, and the filter, which looks for the closing quote,
    let the password through."""

    PASSWORD = "z1sN_rOwONAN=HEx"

    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)

    def tearDown(self):
        self.p.cleanup()

    def kept(self):
        found = []
        for top, _, files in os.walk(self.p.path(".claude")):
            for name in files:
                with open(os.path.join(top, name), encoding="utf-8") as f:
                    if self.PASSWORD[3:-3] in f.read():
                        found.append(name)
        return found

    def test_a_password_quoted_after_the_user_is_removed(self):
        from nsit.redact import redact
        # Haiku wrote `curl -u deploy:'PASSWORD'`: only the password in quotes.
        self.assertEqual(redact("curl -fsS -u deploy:'%s' https://x.invalid" % self.PASSWORD)[0],
                         "curl -fsS -u deploy:'[secret removed]' https://x.invalid")

    def test_a_password_across_the_cut_is_still_removed(self):
        prefix = "echo checking now; " + "true; " * 41 + "curl -fsS -u 'deploy:"
        command = prefix + "%s' https://staging.example.invalid/health" % self.PASSWORD
        self.assertTrue(len(prefix) + 13 <= 300 < len(prefix) + 16)  # the 300-character cut falls in the password
        self.p.hook("PostToolUseFailure", session_id="s", tool_name="Bash", tool_input={"command": command},
                    error="curl: (6) Could not resolve host: staging.example.invalid -u deploy:" + self.PASSWORD)
        self.p.hook("PostToolUse", session_id="s", tool_name="Bash", tool_input={"command": command},
                    tool_response={"stdout": "", "stderr": "", "interrupted": False})
        self.p.hook("UserPromptSubmit", session_id="s", prompt="x " * 495 + "curl -u 'deploy:%s'" % self.PASSWORD)
        self.assertEqual(self.kept(), [])


class OutOfScope(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD, files={"src/pages/PublicBookingPage.tsx": "x\n",
                                                     "src/components/public/Hero.tsx": "x\n"})

    def tearDown(self):
        self.p.cleanup()

    def test_a_folder_rule_that_names_a_file_elsewhere_says_so(self):
        code, out, err = self.p.run("add", "--rule", "Show dates on the public booking page as dd.MM.yyyy", "--why",
                                    "customers misread return dates", "--paths", "src/components/public/**")
        self.assertEqual(code, 0, out + err)
        self.assertIn('names "public booking page", and `src/pages/PublicBookingPage.tsx` is outside', out)
        self.assertIn("nsit move r1 --paths 'src/components/public/**,src/pages/PublicBookingPage.tsx'", out)
        code, out, err = self.p.run("move", "r1", "--paths", "src/components/public/**,src/pages/PublicBookingPage.tsx")
        self.assertEqual(code, 0, out + err)

    def test_a_rule_whose_file_is_in_scope_says_nothing(self):
        code, out, err = self.p.run("add", "--rule", "Show dates on the public booking page as dd.MM.yyyy", "--why",
                                    "customers misread return dates", "--paths", "src/pages/**")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("outside", out)


class KeepsFailing(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        command = {"command": "git log origin/master..HEAD --oneline"}
        self.p.hook("PostToolUseFailure", session_id="earlier", tool_name="Bash", tool_input=command, error=NO_ORIGIN)
        self.repeat = context(self.p.hook("PostToolUseFailure", session_id="now", tool_name="Bash", tool_input=command,
                                          error=NO_ORIGIN))

    def tearDown(self):
        self.p.cleanup()

    def test_a_failure_while_finding_out_why_points_back_to_the_repeated_one(self):
        self.assertIn("keeps failing", self.repeat)
        note = context(self.p.hook("PostToolUseFailure", session_id="now", tool_name="Bash",
                                   tool_input={"command": "git rev-parse --abbrev-ref master@{upstream}"},
                                   error="fatal: no upstream configured for branch 'master'"))
        self.assertIn("saved this failed command as f3", note)
        self.assertIn("give it `--failure f2` instead", note)

    def test_the_same_failure_inside_a_chain_still_keeps_failing(self):
        # Haiku's chain began with `git branch -vv`, so the failure was keyed on git branch and never matched.
        note = context(self.p.hook(
            "PostToolUseFailure", session_id="third", tool_name="Bash",
            tool_input={"command": 'git branch -vv; echo "---"; git log origin/master..HEAD --oneline 2>&1'},
            error="* master 5dbc12c Merge pull request #20\n---\n" + NO_ORIGIN))
        self.assertIn("keeps failing", note)

    def test_another_session_gets_no_such_line(self):
        note = context(self.p.hook("PostToolUseFailure", session_id="other", tool_name="Bash",
                                   tool_input={"command": "git rev-parse --abbrev-ref master@{upstream}"},
                                   error="fatal: no upstream configured for branch 'master'"))
        self.assertNotIn("instead", note)


if __name__ == "__main__":
    unittest.main()
