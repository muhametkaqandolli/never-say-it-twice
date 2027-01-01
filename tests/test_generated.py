"""Job 4 with no failure: a file a project script rewrites is probably generated: Claude is offered the rule, and keeps it or not.

Round one's j4-c: Sonnet saw that a script writes the settings file from a base file and did it right, so nothing
failed and nothing was kept; the next session edited both files by hand and never ran the script.
"""

import json
import json
import os
import shlex
import time
import unittest

from tests.helpers import RECORDS, Project

from nsit import generated as G, rules as R

FILES = {
    "CLAUDE.md": "# shop\n\nA small shop front.\n",
    "package.json": '{"scripts": {"tokens": "node scripts/tokens.js", "test": "node test.js"}}\n',
    "theme/tokens.src.json": '{"brand": "#123456"}\n',
    "theme/tokens.json": '{"version": 2, "brand": "#123456"}\n',
    "src/a.js": "var a = 1\n",
    "src/b.js": "var b = 1\n",
}


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class Runs(unittest.TestCase):
    def test_which_commands_run_a_project_script(self):
        for command, runs in (
                ("npm run tokens && npm test", ["npm run tokens", "npm test"]),
                ("pnpm gen:types", ["pnpm gen:types"]), ("yarn build", ["yarn build"]),
                ("make docs", ["make docs"]), ("node scripts/tokens.js", ["node scripts/tokens.js"]),
                ("python3 tools/gen.py --out x", ["python3 tools/gen.py --out x"]),
                ("npx prisma generate", ["npx prisma generate"]), ("go generate ./...", ["go generate ./..."]),
                ("npm install", []), ("npm ci", []), ("npm run format", []), ("npx prettier --write .", []),
                ("make lint", []), ("node -e 'console.log(1)'", []), ("git checkout theme/tokens.json", []),
                ("sed -i s/a/b/ theme/tokens.json", []), ("cat theme/tokens.json", []), ("npm run", [])):
            with self.subTest(command):
                self.assertEqual(G.script_runs(command), runs)

    def test_the_generator_named_is_the_part_that_makes_something(self):
        self.assertEqual(G.generator("npm run gen:config && npm run validate; git diff --stat"), "npm run gen:config")
        self.assertEqual(G.generator("npm run tokens && npm test"), "npm run tokens && npm test")
        self.assertEqual(G.generator("make all"), "make all")


class Offered(unittest.TestCase):
    def setUp(self):
        self.p = Project(files=FILES)

    def tearDown(self):
        self.p.cleanup()

    def bash(self, command, writes=(), call="t1", sid="s1", tool="Bash"):
        """Run `command` the way Claude Code does: PreToolUse, the command's own writes, PostToolUse."""
        tool_input = {"command": command}
        self.p.hook("PreToolUse", tool_name=tool, tool_input=tool_input, tool_use_id=call, session_id=sid)
        time.sleep(0.05)  # a file's time can lag the clock by a few milliseconds
        for rel in writes:
            self.p.write(rel, self.p.read(rel).replace("1", "2").replace("#123456", "#654321") + "\n")
        return self.p.hook("PostToolUse", tool_name=tool, tool_input=tool_input, tool_use_id=call, session_id=sid,
                           tool_response={"stdout": "wrote it", "stderr": ""})

    def edit_by_hand(self, rel):
        self.p.write(rel, self.p.read(rel).replace("#123456", "#654321"))
        time.sleep(0.05)

    def offer(self, out):
        """The `nsit add` call the note offers, as Claude would run it."""
        return next(l for l in context(out).splitlines() if "nsit add" in l).strip(" `")

    def keep(self, out):
        code, said, err = self.p.run(*shlex.split(self.offer(out))[1:])
        self.assertEqual(code, 0, said + err)

    def test_every_offered_call_keeps_its_rule(self):
        out = self.bash("npm run tokens", writes=["theme/tokens.json", "src/a.js"])
        calls = [l.strip(" `") for l in context(out).splitlines() if "nsit add" in l]
        self.assertEqual(len(calls), 2)
        for call in calls + [self.offer(self.bash("npm run tokens", writes=["src/b.js"], call="t2", sid="s2"))]:
            code, said, err = self.p.run(*shlex.split(call)[1:])
            self.assertEqual(code, 0, said + err)
        self.assertEqual(len(self.p.index()["rules"]), 3)
        start = self.p.hook("SessionStart", session_id="s3", source="startup")  # nor is one a duplicate of the other
        self.assertNotIn("nsit retire", json.dumps(start or {}))
        self.assertIn("No duplicates", self.p.run("check")[1])
        code, said, err = self.p.run(*shlex.split(calls[0])[1:])  # the same file twice is still refused
        self.assertEqual(code, 3, said + err)

    def failed(self, command, error):
        self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error=error)

    def ran(self, command):
        self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": command}, tool_response={"stdout": "ok"})

    def test_a_failure_is_still_asked_about_after_it(self):
        self.failed("npm test", "Exit code 127\nsh: vitest: command not found")
        self.ran("npx vitest run")
        self.keep(self.bash("npm run tokens", writes=["theme/tokens.json"]))
        stop = self.p.hook("Stop", stop_hook_active=False)
        self.assertIn("npx vitest run", (stop or {}).get("reason", ""))

    def test_the_failure_its_own_command_fixed_is_settled_by_it(self):
        self.failed("npm run token", 'Exit code 1\nnpm error Missing script: "token"')
        self.keep(self.bash("npm run tokens", writes=["theme/tokens.json"]))
        self.assertIsNone(self.p.hook("Stop", stop_hook_active=False))

    def test_a_correction_is_still_asked_about_after_it(self):
        self.p.hook("UserPromptSubmit", prompt="I told you not to write colours inline, you did it again")
        self.keep(self.bash("npm run tokens", writes=["theme/tokens.json"]))
        stop = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual((stop or {}).get("decision"), "block")

    def test_a_file_edited_by_hand_during_the_tests_is_not_kept(self):
        before = self.p.kept_text()
        out = self.bash("npm test", writes=["src/a.js"])
        self.assertFalse(self.p.index().get("rules"))
        self.assertEqual(self.p.read("CLAUDE.md"), FILES["CLAUDE.md"])
        self.assertNotIn("generated", before)
        self.assertNotIn("systemMessage", out)
        self.assertIn("by hand", context(out))  # when to add nothing

    def test_it_is_offered_once_in_a_session(self):
        self.assertIn("nsit add", context(self.bash("npm run tokens", writes=["theme/tokens.json"])))
        self.assertEqual(context(self.bash("npm run tokens", writes=["theme/tokens.json"], call="t2")), "")
        both = context(self.bash("npm run tokens", writes=["theme/tokens.json", "src/a.js"], call="t3"))
        self.assertIn("src/a.js", both)
        self.assertNotIn("theme/tokens.json", both)
        self.assertIn("nsit add", context(self.bash("npm run tokens", writes=["theme/tokens.json"], call="t4", sid="s2")))

    def test_the_offered_call_runs_as_it_stands(self):
        for tool in ("Bash", "PowerShell"):
            with self.subTest(tool):
                out = self.bash("node scripts/tokens.js --name 'it is'", writes=["theme/tokens.json"], call=tool, sid=tool, tool=tool)
                call = self.p.hook("PreToolUse", tool_name=tool, tool_input={"command": self.offer(out)}, session_id=tool)
                self.assertEqual(call["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_a_file_a_script_rewrites_is_offered_with_its_source(self):
        self.edit_by_hand("theme/tokens.src.json")
        out = self.bash("npm run tokens", writes=["theme/tokens.json"])
        self.assertIn("`npm run tokens` ran and `theme/tokens.json` changed", context(out))
        self.assertFalse(self.p.index().get("rules"))
        self.keep(out)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["scope"]["paths"], ["theme/tokens.json", "theme/tokens.src.json"])
        self.assertEqual(rec["source"]["kind"], "command")
        self.assertEqual(rec["who"], "the plugin, in Test Person's session")
        self.assertEqual(rec["text"], "`theme/tokens.json` is generated from `theme/tokens.src.json` by `npm run tokens`: "
                                      "to change it, change `theme/tokens.src.json` and run `npm run tokens`.")
        self.assertIsNone(rec["enforce"])  # no freeze: the source stays editable, and so does the file, after a look

        # A later session that writes the generated file first is held once, with the rule; the second try goes.
        edit = {"file_path": self.p.path("theme/tokens.json"), "old_string": "2", "new_string": "3"}
        held = self.p.hook("PreToolUse", tool_name="Edit", session_id="s2", tool_input=edit)
        self.assertEqual(held["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("run `npm run tokens`", held["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.p.hook("PreToolUse", tool_name="Edit", session_id="s2", tool_input=edit))
        # One that changes the source first is held too, so it knows to run the script after.
        held = self.p.hook("PreToolUse", tool_name="Edit", session_id="s3",
                           tool_input={"file_path": self.p.path("theme/tokens.src.json"), "old_string": "#", "new_string": "#"})
        self.assertEqual(held["hookSpecificOutput"]["permissionDecision"], "deny")
        # One that only looks at the folder gets the rule as a note.
        looked = self.p.hook("PreToolUse", tool_name="Bash", session_id="s4", tool_input={"command": "grep -rn brand theme/"})
        self.assertIn("npm run tokens", context(looked))

        # Once kept, running it again offers nothing, also in another session.
        self.edit_by_hand("theme/tokens.src.json")
        self.assertEqual(context(self.bash("npm run tokens", writes=["theme/tokens.json"], call="t2", sid="s5")), "")

    def test_with_no_source_to_name_it_says_to_change_what_it_is_made_from(self):
        out = self.bash("node scripts/tokens.js", writes=["theme/tokens.json"])
        self.keep(out)
        self.assertIn("to change it, change what it is made from and run `node scripts/tokens.js`.", self.p.kept_text())

    def test_what_is_not_a_generator_offers_nothing(self):
        cases = (
            ("npm run format", ["src/a.js"]),                       # a formatter rewrites a person's file
            ("sed -i s/1/2/ theme/tokens.json", ["theme/tokens.json"]),  # not a script: Claude's own edit
            ("node scripts/tokens.js > theme/tokens.json", ["theme/tokens.json"]),  # named by the command
            ("npm run tokens", ["src/a.js", "src/b.js", "theme/tokens.json", "theme/tokens.src.json"]),  # too many
            ("npm run tokens", []),                                  # wrote nothing tracked
        )
        for n, (command, writes) in enumerate(cases):
            with self.subTest(command):
                out = self.bash(command, writes=writes, call="c%d" % n)
                self.assertEqual(context(out), "", command)
                self.assertFalse(self.p.exists(".claude/never-say-it-twice/records"), command)

    def test_a_file_changed_before_the_command_is_not_its_output(self):
        self.edit_by_hand("theme/tokens.json")
        self.assertEqual(context(self.bash("npm run tokens")), "")

    def test_a_call_a_rule_blocks_is_not_timed(self):
        code, out, err = self.p.run("add", "--rule", "Never run the token script by hand", "--tool", "Bash",
                                    "--pattern", r"npm run tokens", "--block-first", "--source", "said so")
        self.assertEqual(code, 0, out + err)
        out = self.p.hook("PreToolUse", tool_name="Bash", tool_input={"command": "npm run tokens"}, tool_use_id="t9")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        runs = os.path.join(self.p.root, ".claude", "never-say-it-twice", ".state", "sessions")
        self.assertFalse([n for n in (os.listdir(runs) if os.path.isdir(runs) else []) if n.endswith("-runs.json")])

    def test_keeping_the_offer_settles_nothing_of_the_persons(self):
        # The person's rule-like prompt must still be asked about at Stop: this rule settles nothing of theirs.
        said = self.p.hook("UserPromptSubmit", prompt="from now on every colour goes through the theme tokens, never inline")
        self.assertIn("d1", context(said))
        self.edit_by_hand("theme/tokens.src.json")
        self.keep(self.bash("npm run tokens", writes=["theme/tokens.json"]))
        code, out, err = self.p.run("drafts")
        self.assertIn("d1", out, "this rule settled the person's draft")
        stop = self.p.hook("Stop", stop_hook_active=False)
        self.assertEqual((stop or {}).get("decision"), "block", "the person's rule was left as it was")
        self.assertIn("d1", stop["reason"])


class OddRecords(unittest.TestCase):
    """A record comes with the repo. One with an odd source or place must not stop the hooks for the others."""

    def setUp(self):
        self.p = Project(claude_md="# Demo\n\nSmall app.\n")
        self.addCleanup(self.p.cleanup)

    def test_the_prompt_is_still_drafted_and_the_turn_still_held(self):
        odd = [dict(source=s, scope={}) for s in ("CLAUDE.md", ["CLAUDE.md"], 7, True)]
        odd += [dict(source={"kind": "command"}, scope=s) for s in ("docs", ["docs"], {"paths": "docs"}, {"paths": {"a": 1}}, {"paths": [["a"]]})]
        for n, more in enumerate(odd):
            for status in ("active", "retired"):
                with self.subTest(status=status, **more):
                    self.p.write(RECORDS + "/other.json", json.dumps(dict(more, text="Use pnpm.", status=status, place="inline")))
                    sid = "%s%d" % (status, n)
                    self.p.hook("SessionStart", session_id=sid, source="startup")
                    out = self.p.hook("UserPromptSubmit", session_id=sid, prompt="never edit legacy%d/ because it is frozen" % n)
                    self.assertIn("nsit keep", json.dumps(out or {}))
                    out = self.p.hook("Stop", session_id=sid)
                    self.assertEqual((out or {}).get("decision"), "block")

    def test_a_rule_can_still_be_offered_and_kept(self):
        for source, scope in (("CLAUDE.md", {}), ({"kind": "command"}, "docs"), ({"kind": "command"}, {"paths": "docs"})):
            index = type("Index", (), {"active": lambda self: [dict(source=source, scope=scope, status="active")]})()
            with self.subTest(source=source, scope=scope):
                self.assertFalse(G.covered(index, "config/settings.json"))
                self.assertFalse(G.says(index, "npm run gen"))
                self.assertIsNone(R.made_file(index.active()[0]))


if __name__ == "__main__":
    unittest.main()
