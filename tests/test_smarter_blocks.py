"""Job 6, smarter blocks: a rule's pattern sees each command the shell runs, not the raw text. A blocked command is
still stopped in a chain, behind quotes, through `bash -c` or `sudo`; text that is only data (a commit message, an
echo, a grep pattern, a heredoc) is never a break. A lesson from a failure can block the form that failed."""

import unittest

from tests.helpers import Project, git

from nsit import failures as F
from nsit import shell as S

CLAUDE_MD = "# Demo\n\n## Rules\n\n- Supabase migrations live in `supabase/migrations/`.\n"
NO_MAIN = "fatal: ambiguous argument 'main...HEAD': unknown revision or path not in the working tree."


class SimpleCommands(unittest.TestCase):
    def test_what_the_shell_runs(self):
        for command, want in (
                ("cd app && npm install --force", ["cd app", "npm install --force"]),
                ('"npm" install --force', ["npm install --force"]),
                ("np''m install --force", ["npm install --force"]),
                ("sudo -u deploy /usr/bin/supabase db reset", ["supabase db reset"]),
                ("FOO=1 env BAR=2 supabase db reset", ["supabase db reset"]),
                ('bash -c "cd x && supabase db reset"', ["cd x", "supabase db reset"]),
                ("eval 'supabase db reset'", ["supabase db reset"]),
                ("echo $(git rev-parse HEAD); git push --force", ["echo", "git push --force", "git rev-parse HEAD"]),
                ("git diff main...HEAD 2>&1 | head -20", ["git diff main...HEAD", "head -20"]),
                ("npm test\nnpm run lint", ["npm test", "npm run lint"])):
            with self.subTest(command=command):
                self.assertEqual(S.simple_commands(command), want)

    def test_text_that_is_only_data(self):
        for command, want in (
                ('git commit -m "never run npm install --force"', ["git commit -m"]),
                ('git commit -am "wip: supabase db reset" && git push', ["git commit -am", "git push"]),
                ('echo "npm install --force"', ["echo"]),
                ("printf '%s\\n' 'supabase db reset'", ["printf"]),
                ('grep -rn "npm install --force" docs', ["grep -rn docs"]),
                ("rg -e 'db reset' supabase", ["rg -e supabase"]),
                ("git grep 'db reset'", ["git grep"]),
                ("cat <<'EOF' > notes.md\nnever run supabase db reset\nEOF\nls", ["cat", "ls"])):
            with self.subTest(command=command):
                self.assertEqual(S.simple_commands(command), want)

    def test_a_command_it_cant_read_is_matched_raw(self):
        self.assertIsNone(S.simple_commands('echo "unclosed'))
        self.assertEqual(S.matches(r"supabase db reset", 'supabase db reset "oops'), 'supabase db reset "oops')

    def test_an_anchor_means_the_start_of_a_command(self):
        self.assertTrue(S.matches(r"^npm (install|i)\b", "cd app && npm i lodash"))
        self.assertFalse(S.matches(r"^npm (install|i)\b", "pnpm install"))


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        code, out, err = self.p.run("add", "--rule", "Never run supabase db reset here", "--why",
                                    "it wipes the shared dev database", "--pattern", r"supabase\s+db\s+reset",
                                    "--block-first")
        self.assertEqual(code, 0, out + err)

    def tearDown(self):
        self.p.cleanup()

    def decision(self, command):
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
        return ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision")

    def test_stopped_however_it_is_written(self):
        for command in ("cd supabase && supabase db reset", '"supabase" db reset', "sudo supabase db  reset",
                        "bash -c 'supabase db reset'", "ls; supabase db reset --linked"):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), "deny")

    def test_data_that_names_it_goes_through(self):
        for command in ('git commit -m "docs: never run supabase db reset"', 'echo "supabase db reset wipes it"',
                        "grep -rn 'supabase db reset' docs", "supabase migration up"):
            with self.subTest(command=command):
                self.assertIsNone(self.decision(command))


class BlockFromAFailure(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD)
        out = self.p.hook("PostToolUseFailure", tool_name="Bash",
                          tool_input={"command": "git diff --name-only main...HEAD"}, error=NO_MAIN)
        self.note = out["hookSpecificOutput"]["additionalContext"]

    def tearDown(self):
        self.p.cleanup()

    def test_the_note_asks_for_a_block_on_the_form_that_failed(self):
        self.assertIn("--pattern 'main\\.\\.' --block-first", self.note)
        self.assertEqual(F.block_hint({"command": "npm test", "error": "x"}), "")

    def test_the_lesson_blocks_the_next_try_and_stays_in_claude_md(self):
        code, out, err = self.p.run("add", "--rule", "Use master, not main, as the base branch", "--why",
                                    "this repo has no main branch", "--failure", "f1", "--pattern", r"main\.\.",
                                    "--block-first")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("doesn't match", out)
        self.assertIn("Use master, not main", self.p.read("CLAUDE.md"))  # where Claude Code reads it
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={
            "command": "git log --oneline master..HEAD; echo ---; git log --oneline main..HEAD 2>&1"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "cat src/main.tsx"}))

    def test_a_missing_base_branch_is_a_known_lesson_when_the_repo_has_one_other(self):
        git(self.p.root, "commit", "-q", "--allow-empty", "-m", "base")
        git(self.p.root, "branch", "-M", "master")
        out = self.p.hook("PostToolUse", session_id="s9", tool_name="Bash",
                          tool_input={"command": 'git log --oneline main..HEAD 2>&1; echo "exit: $?"'},
                          tool_response={"stdout": NO_MAIN.replace("main...HEAD", "main..HEAD") + "\nexit: 128",
                                         "stderr": "", "interrupted": False})
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("`master` is its only base branch", note)
        self.assertIn("keep `Use master, not main, as the base branch` now", note)
        stop = self.p.hook("Stop", session_id="s9", stop_hook_active=False)  # no fix was tried: still held
        self.assertEqual(stop["decision"], "block")
        self.assertIn("this repo has no `main` branch", stop["reason"])
        self.assertNotIn("Skip it only", stop["reason"])

    def test_a_kept_lesson_on_a_missing_base_stops_that_range_with_no_pattern(self):
        # Haiku kept "Use master, not main" with no block, cited it the next session, and still ran main..HEAD.
        git(self.p.root, "commit", "-q", "--allow-empty", "-m", "base")
        git(self.p.root, "branch", "-M", "master")
        self.p.hook("PostToolUseFailure", session_id="s9", tool_name="Bash",
                    tool_input={"command": "git log --oneline master..HEAD; git log --oneline main..HEAD"},
                    error=NO_MAIN.replace("main...HEAD", "main..HEAD"))
        failed = F.all_failures(self.p.root)[-1]
        self.assertEqual(failed["instead"], {"missing": "main", "base": "master"})  # the range that failed
        self.assertIn("--pattern 'main\\.\\.'", F.block_hint(failed))
        before = {"command": "git log --oneline master..HEAD; echo ---; git log --oneline main..HEAD 2>&1"}
        self.assertIsNone(self.p.hook("PreToolUse", session_id="s10", tool_name="Bash", tool_input=before))
        self.p.run("add", "--rule", "Use master, not main, as the base branch", "--why", "no main branch here",
                   "--failure", failed["id"])
        out = self.p.hook("PreToolUse", session_id="s10", tool_name="Bash", tool_input=before)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("never-say-it-twice blocked this call", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIn("run it with `master` instead", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.p.hook("PreToolUse", session_id="s10", tool_name="Bash",
                                      tool_input={"command": "git log --oneline master..HEAD"}))
        git(self.p.root, "branch", "main")  # once main exists, the range may work: nothing is stopped
        self.assertIsNone(self.p.hook("PreToolUse", session_id="s10", tool_name="Bash", tool_input=before))

    def test_no_lesson_is_assumed_when_the_repo_has_two_base_branches(self):
        git(self.p.root, "commit", "-q", "--allow-empty", "-m", "base")
        git(self.p.root, "branch", "-M", "master")
        git(self.p.root, "branch", "develop")
        out = self.p.hook("PostToolUseFailure", session_id="s9", tool_name="Bash",
                          tool_input={"command": "git log --oneline main..HEAD"}, error=NO_MAIN)
        self.assertNotIn("only base branch", out["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.p.hook("Stop", session_id="s9", stop_hook_active=False))

    def test_a_pattern_that_misses_the_failed_command_is_pointed_out(self):
        code, out, err = self.p.run("add", "--rule", "Use master, not main, as the base branch", "--why",
                                    "this repo has no main branch", "--failure", "f1", "--pattern", r"^main$")
        self.assertEqual(code, 0, out + err)
        self.assertIn("doesn't match `git diff --name-only main...HEAD`", out)


if __name__ == "__main__":
    unittest.main()
