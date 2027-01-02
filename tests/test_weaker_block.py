"""A call that weakens a rule that blocks asks the person first; every other `nsit` call still runs without a prompt."""

import json
import os
import unittest
from unittest import mock

from tests.helpers import RECORDS, Project, git

BLOCKED = "git push --force origin main"
DB = "supabase db reset"


def snapshot(root):
    """Every file's content, git's own folder left out."""
    out = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in names:
            with open(os.path.join(folder, name), "rb") as f:
                out[os.path.relpath(os.path.join(folder, name), root)] = f.read()
    return out


class Case(unittest.TestCase):
    def setUp(self):
        self.p = Project("# Shop\n\n- Use pnpm.\n", files={"src/billing/a.ts": "1\n", "src/app/b.ts": "1\n"})
        self.addCleanup(self.p.cleanup)

    def nsit(self, *argv):
        code, out, err = self.p.run(*argv)
        self.assertEqual(code, 0, out + err)

    def blocking(self):
        """r1 blocks from the first time."""
        self.nsit("add", "--rule", "Never force-push", "--why", "it lost work", "--tool", "Bash",
                  "--pattern", "git push.*--force", "--block-first", "--force")

    def call(self, command, tool="Bash", **more):
        out = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": command}, **more) or {}
        spec = out.get("hookSpecificOutput") or {}
        return spec.get("permissionDecision"), spec.get("permissionDecisionReason") or ""

    def asks(self, command, *words, **more):
        decision, reason = self.call(command, **more)
        self.assertEqual(decision, "ask", "%s: %s" % (command, reason))
        for w in words:
            self.assertIn(w, reason)
        return reason

    def runs(self, command, **more):
        decision, reason = self.call(command, **more)
        self.assertEqual(decision, "allow", "%s: %s" % (command, reason))


class Weakening(Case):
    def setUp(self):
        Case.setUp(self)
        self.blocking()

    def test_the_block_is_there(self):
        self.assertEqual(self.call(BLOCKED)[0], "deny")

    def test_retire(self):
        reason = self.asks("nsit retire r1 --reason 'no longer needed'", "r1", "Never force-push", "end the rule")
        self.assertIn("nobody", reason)  # an unattended run learns that the rule holds

    def test_every_way_to_name_the_rule(self):
        line = next(i for i, l in enumerate(self.p.read("CLAUDE.md").splitlines(), 1) if "Never force-push" in l)
        short = self.p.real("r1")[-3:]
        full = os.path.join(self.p.root, "CLAUDE.md").replace("\\", "/")
        for ref in ("CLAUDE.md:%d" % line, "CLAUDE.md:%d" % (line + 1), "./CLAUDE.md:%d" % line, short, "' r1 '",
                    "'%s:%d'" % (full, line)):
            self.asks("nsit retire %s --reason 'x'" % ref, "r1")

    def test_enforce_with_another_pattern(self):
        self.asks("nsit enforce r1 --pattern 'zzz' --block-first", "git push.*--force", "zzz")

    def test_enforce_that_takes_the_block_off(self):
        self.asks("nsit enforce r1 --pattern 'git push.*--force'", "take the block off")

    def test_enforce_on_another_tool(self):
        self.asks("nsit enforce r1 --tool Edit --pattern 'git push.*--force' --block-first")

    def test_break_with_another_pattern(self):
        self.asks("nsit break r1 --what 'pushed' --pattern 'zzz'", "zzz")

    def test_replace_with_another_pattern_or_an_end(self):
        self.asks("nsit replace r1 --rule 'Push however you like' --pattern 'zzz' --block-first", "zzz")
        self.asks("nsit replace r1 --until date:2999-01-01", "an end")
        self.asks("nsit replace r1 --until-text 'the release'", "an end")

    def test_update_that_changes_the_pattern(self):
        self.asks("nsit update r1 --from 'git push' --to 'git pusj'")

    def test_flags_shortened_or_from_a_file(self):
        self.asks("nsit enforce r1 --patt 'zzz' --block")
        self.p.write("src/p.json", json.dumps({"pattern": "zzz", "block_first": True}))
        self.asks("nsit enforce r1 --json src/p.json", "zzz")
        self.asks("nsit enforce r1 --json p.json", "zzz", cwd=self.p.path("src"))
        self.asks("nsit enforce r1 --json gone.json")  # can't tell what it will hold

    def test_powershell(self):
        self.asks("nsit retire r1 --reason 'it''s over'", "r1", tool="PowerShell")

    def test_every_mode(self):
        for mode in ("default", "acceptEdits", "auto", "dontAsk", "bypassPermissions", "plan"):
            self.asks("nsit retire r1 --reason 'x'", permission_mode=mode)

    def test_another_form_of_the_call(self):
        for command in ("bash -c \"nsit retire r1 --reason x\"", "npx nsit retire r1 --reason x",
                        "/opt/x/nsit retire r1 --reason x", "python3 -m nsit enforce r1 --pattern zzz",
                        "env A=1 nsit replace r1 --rule y", "eval 'nsit retire r1 --reason x'",
                        "NSIT retire r1 --reason x",
                        "bash -c 'echo $(nsit retire r1 --reason x)'"):
            self.asks(command)
        self.asks("nsit --project . retire r1 --reason x")

    def test_chained_where_chaining_is_not_refused(self):
        for mode in ("bypassPermissions", "plan"):
            self.asks("nsit retire r1 --reason 'x' && git status", permission_mode=mode)
            self.asks("echo \"$(nsit retire r1 --reason x)\"", permission_mode=mode)
            self.asks("echo `nsit retire r1 --reason x`; echo 'run `nsit retire r1 --reason x`'", permission_mode=mode)
            self.asks("git status; nsit --dry-run list; nsit break r1 --pattern zzz", permission_mode=mode)
            self.assertIsNone(self.call("nsit list && git status", permission_mode=mode)[0])
            self.assertIsNone(self.call("nsit break r1 --correction && git status", permission_mode=mode)[0])
        self.assertEqual(self.call("nsit retire r1 --reason 'x' && git status")[0], "deny")

    def test_a_call_inside_another_command(self):
        for mode in ("default", "bypassPermissions"):
            for tool, command in (("PowerShell", 'git status "$(nsit retire r1 --reason x)"'),
                                  ("Bash", 'git status "$(nsit retire r1 --reason x)"'),
                                  ("Bash", 'git status "$(nsit retire r1 --reason $(date))"'),
                                  ("Bash", "git log; bash -c 'git status \"$(nsit retire r1 --reason $(date))\"'"),
                                  ("Bash", "find . -exec sh -c 'echo $(nsit retire r1 --reason x)' \\;"),
                                  ("Bash", "echo 'a' # don't\ngit status \"$(nsit retire r1 --reason $(date))\" 'b'")):
                self.asks(command, tool=tool, permission_mode=mode)

    def test_a_program_that_runs_its_text(self):
        for command in ("git -c alias.x='!echo $(nsit retire r1 --reason x)' x",
                        "git config alias.x '!echo `nsit retire r1 --reason x`'",
                        "sed '1e echo $(nsit retire r1 --reason x)' a.md",
                        "sed -e 's/.*/echo $(nsit retire r1 --reason x)/e' a.md",
                        "sed 's|.*|echo `nsit retire r1 --reason x`|ge' a.md",
                        "sed 's/.*/echo `nsit retire r1 --reason x`/eg' a.md",
                        "sed 'e echo $(nsit retire r1 --reason x)' a.md",
                        "printf x | sed -e 's/.*/echo $(nsit retire r1 --reason x)/' -e e",
                        "sed -e 's/.*/echo $(nsit retire r1 --reason x)/' -e 'e;p' a.md",
                        "sed '/x/{ s/.*/echo `nsit retire r1 --reason x`/; e; }' a.md",
                        "git status && git -c alias.x='!echo $(nsit retire r1 --reason x)' x"):
            self.asks(command, permission_mode="bypassPermissions")

    def test_a_path_with_a_space(self):
        for command in ('sh "/c/Users/My Name/p/bin/nsit" retire r1 --reason x', "bash '/opt/my tools/nsit' enforce r1 --pattern zzz",
                        '"/c/Users/My Name/p/bin/nsit" retire r1 --reason x', "sh -e '/a b/c d/nsit' retire r1 --reason x"):
            self.asks(command, permission_mode="bypassPermissions")
        self.assertIsNone(self.call("sh '/a b/nsit' list", permission_mode="bypassPermissions")[0])

    def test_text_that_only_mentions_it(self):
        for command in ("git commit -m 'nsit retire r1 --reason x'", "echo 'nsit retire r1'", "grep -rn 'nsit retire' docs",
                        "sed -i 's/old/run `nsit retire r1 --reason x`/' docs/a.md",
                        "sed -i -e 's/old/run `nsit retire r1 --reason x`/g' docs/e.md",
                        "sed -i 's/old/email me, then `nsit retire r1 --reason x`/' docs/empty.md",
                        "sed -i 's/old/`nsit retire r1 --reason x`/' docs/a.md && git diff",
                        "gh api x -f body='Run $(nsit retire r1 --reason x)'"):
            self.assertIsNone(self.call(command)[0], command)

    def test_a_random_id_is_not_seds_own_e(self):
        for letters in ("47e", "3e5", "e12"):
            p = Project("# Shop\n")
            self.addCleanup(p.cleanup)
            with mock.patch("nsit.rules._letter", side_effect=letters):
                code, out, err = p.run("add", "--rule", "Never force-push", "--why", "it lost work", "--tool", "Bash",
                                       "--pattern", "git push.*--force", "--block-first", "--force")
            self.assertEqual(code, 0, out + err)
            rid, = [r for r in os.listdir(p.path(".claude/never-say-it-twice/records"))]
            rid = rid[:-len(".json")]
            self.assertTrue(rid.endswith("-" + letters), rid)
            self.p = p
            for name in (rid, letters):  # nsit takes the letters alone too
                for command in ("sed -i 's/old/run `nsit retire %s --reason x`/' docs/a.md", "sed -i 's/old/see `nsit retire %s`/g' docs/a.md",
                                "sed -i -e 's|old|see `nsit retire %s`|' docs/a.md && git diff"):
                    self.assertIsNone(self.call(command % name)[0], command % name)
                for command in ("sed 's/.*/echo `nsit retire %s --reason x`/e' a.md", 'bash -c "nsit retire %s --reason x"',
                                "sed -e 's/.*/echo $(nsit retire %s --reason x)/' -e e a.md",
                                "sed 's/a/b/;s/.*/echo `nsit retire %s --reason x`/e' a.md"):
                    self.asks(command % name, permission_mode="bypassPermissions")

    def test_seds_e_hidden_in_an_id_or_by_the_shell(self):
        """sed takes any sign, letter or digit between its parts, the shell may put the last one in, and with a later
        -e the first word is a file."""
        for command in ("sed 's7.*7`nsit retire r1` #no-force-push-47e' a.md", "sed 's-X-`nsit retire r1`;rule-47e' a.md",
                        "sed -e 's/.*/`nsit retire r1`/' -e 's-;no-pushes-47e' a.md", r"sed 's/a/`nsit retire r1`'$'\57e;#/' a.md",
                        "sed 's/a/`nsit retire r1`'\"${D}\"'e;#/' a.md", "sed 's/a/b/;s7.*7`nsit retire r1` #x-47e' a.md",
                        "sed s/a -e 's|.*|`nsit retire r1`|e;s/x/y/' a.md", "sed s/a '>' -e 's|.*|`nsit retire r1`|e;s/x/y/' a.md",
                        "sed '-i -e' s/a -e 's|.*|`nsit retire r1`|e;s/x/y/' a.md", "sed 's/a/b/' a.md -e 's/.*/`nsit retire r1`/e'",
                        "sed 's/a/b/' a.md && sed 's/.*/`nsit retire r1`/e' a.md"):
            self.asks(command, permission_mode="bypassPermissions")

    def test_asking_changes_nothing(self):
        before = snapshot(self.p.root)
        self.asks("nsit retire r1 --reason 'x'")
        self.asks("nsit replace r1 --rule 'Anything goes' --pattern 'zzz'")
        self.assertEqual(snapshot(self.p.root), before)
        self.assertEqual(self.call(BLOCKED)[0], "deny")

    def test_words_the_secret_filter_takes_for_a_token(self):
        # The filter remembers a token it found, and would cut the same text out of the pattern of a rule kept before.
        for command in (["why", "r1", "use token push.*--force"],
                        ["break", "r1", "--correction", "--what", "use token push.*--force"],
                        ["add", "--rule", "Deploy with token push.*--force", "--why", "x", "--force"]):
            self.nsit(*command)
            self.assertEqual(self.call(BLOCKED)[0], "deny", command)
            self.assertEqual(self.p.index()["rules"]["r1"]["enforce"]["pattern"], "git push.*--force")

    def test_a_name_the_shell_fills_in(self):
        rid = self.p.real("r1")
        self.p.write(rid, "")
        for ref in (rid[:-1] + "*", rid[:-1] + "?", rid[:-1] + "[a-z0-9]", '"%s"*' % rid[:-1]):
            self.assertEqual(self.call("nsit retire %s --reason x" % ref)[0], "deny", ref)  # not one plain call
            self.asks("nsit retire %s --reason x" % ref, permission_mode="bypassPermissions")
        self.runs("nsit add --rule 'Use *.ts' --why 'x?' --paths 'src/[ab]/**'")

    def test_a_secret_is_not_shown(self):
        secret = "gh" + "p_" + "a1B2c3D4" * 5
        self.assertNotIn(secret, self.asks("nsit enforce r1 --pattern '%s' --block-first" % secret))


class StillRuns(Case):
    """Keeping a rule never waits, and neither does a call that leaves every block as it is."""

    def setUp(self):
        Case.setUp(self)
        self.blocking()

    def test_calls_that_leave_the_block(self):
        for command in ("nsit add --rule 'Use tabs' --why 'the editor does'", "nsit list", "nsit check",
                        "nsit why r1 'it lost a day of work'", "nsit show r1",
                        "nsit break r1 --correction --what 'pushed again'",
                        "nsit enforce r1 --pattern 'git push.*--force' --block-first",
                        "nsit replace r1 --why 'it lost a day of work'",
                        "nsit replace r1 --rule 'Never force-push to any branch'",
                        "nsit move r1 --paths 'src/**'",
                        "nsit update r1 --from 'lost' --to 'dropped'",
                        "nsit --dry-run retire r1 --reason 'x'",
                        "nsit retire --help"):
            self.runs(command)

    def test_a_call_that_would_fail_shows_its_error(self):
        for command in ("nsit retire r1", "nsit retire nothing-here-abc --reason x", "nsit enforce r1 --pattern '('",
                        "nsit enforce r1", "nsit retire r1 --because x"):
            self.runs(command)

    def test_a_record_that_cannot_be_read(self):
        self.p.write(RECORDS + "/other.json", "<<<<<<< HEAD\n{}\n=======\n")
        self.p._learn = lambda: None  # the helper reads the records too
        self.runs("nsit add --rule 'Use tabs' --why 'the editor does'")  # it stops, and names the file to put right
        self.assertIsNone(self.call("git status")[0])

    def test_an_odd_record_does_not_stop_the_others(self):
        rec = json.loads(self.p.read(RECORDS + "/" + self.p.real("r1") + ".json"))
        for more in (dict(until="soon"), dict(until=["x"]), dict(scope="src"), dict(source="CLAUDE.md"),
                     dict(enforce=["x"])):
            with self.subTest(**more):
                self.p.write(RECORDS + "/other.json", json.dumps(dict(rec, **more)))
                self.asks("nsit retire r1 --reason x")
                if not {"scope", "enforce"} & set(more):  # there the rule check before this one fails already (task #314)
                    self.asks("bash -c 'nsit retire r1 --reason x'")
                self.runs("nsit add --rule 'Use tabs' --why 'the editor does'")
                self.nsit("add", "--rule", "Use tabs %d" % len(str(more)), "--why", "x", "--force")  # and it works

    def test_a_rule_that_only_reminds(self):
        self.nsit("add", "--rule", "Never reset the database", "--why", "data", "--pattern", "supabase db reset", "--force")
        self.runs("nsit retire r2 --reason 'x'")
        self.runs("nsit enforce r2 --pattern 'zzz'")
        self.assertIsNone(self.call(DB)[0])  # the reminder
        self.assertEqual(self.call(DB)[0], "deny")
        self.asks("nsit retire r2 --reason 'x'", "Never reset the database")

    def test_a_line_a_person_wrote(self):
        self.runs("nsit retire CLAUDE.md:3 --reason 'x'")
        self.runs("nsit replace CLAUDE.md:3 --rule 'Use npm'")

    def test_an_ended_rule(self):
        self.nsit("replace", "r1", "--until", "path-exists:DONE.md")
        self.asks("nsit retire r2 --reason 'x'")
        self.p.write("DONE.md", "x\n")
        self.runs("nsit retire r2 --reason 'x'")

    def test_an_end_it_already_has(self):
        self.nsit("replace", "r1", "--until", "date:2999-01-01")
        self.runs("nsit replace r2 --until date:2999-01-01")
        self.asks("nsit replace r2 --until date:2998-01-01")

    def test_no_rules_at_all(self):
        p = Project("# x\n\n- Use pnpm.\n")
        self.addCleanup(p.cleanup)
        out = p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "nsit retire CLAUDE.md:3 --reason x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")


class FilesLeftAlone(Case):
    def setUp(self):
        Case.setUp(self)
        self.nsit("add", "--rule", "Leave src/billing alone", "--why", "the redesign", "--paths", "src/billing/**", "--force")

    def test_weaker(self):
        self.asks("nsit retire r1 --reason 'x'")
        self.asks("nsit move r1 --paths 'src/app/**'", "src/app")
        self.asks("nsit replace r1 --rule 'Be careful in src/billing'", "take the block off")
        self.asks("nsit enforce r1 --tool Edit --content 'zzz' --block-first")

    def test_paths_are_read_from_the_folder_the_call_runs_in(self):
        self.p.write("api/src/billing/a.ts", "1\n")
        self.p.write("api/only/a.ts", "1\n")
        here = self.p.path("api")
        self.asks("nsit move r1 --paths './src/billing/**'", "api/src/billing", cwd=here)  # not the folder it blocks
        self.asks("nsit move r1 --paths 'only/**'", "api/only", cwd=here)
        self.runs("nsit move r1 --paths '../src/billing/**'", cwd=here)
        self.runs("nsit move r1 --paths 'src/billing/**'", cwd=here)  # both have it: nsit stops and asks which one
        self.runs("nsit move r1 --paths 'src/billing/**'")

    def test_a_pattern_on_top_is_no_weaker(self):
        self.runs("nsit enforce r1 --tool Bash --pattern 'billing-cli' --block-first")
        self.nsit("enforce", "r1", "--tool", "Bash", "--pattern", "billing-cli", "--block-first")
        self.asks("nsit enforce r1 --tool Bash --pattern 'zzz' --block-first", "zzz")

    def test_a_folder_that_moved_takes_its_block_along(self):
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", "rule")
        git(self.p.root, "mv", "src/billing", "src/pay")
        git(self.p.root, "commit", "-q", "-m", "move")
        _, out, _ = self.p.run("check")
        fix = next(l.split("fix: ", 1)[1] for l in out.splitlines() if "fix: nsit update r1" in l)
        self.assertIn("src/pay", fix)
        self.runs(fix)
        self.asks(fix.replace("src/pay", "src/app"))  # not where it went


if __name__ == "__main__":
    unittest.main()
