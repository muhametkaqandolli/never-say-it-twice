"""The head-to-head tools in scenarios/h2h: the parts that decide a score without asking Claude."""

import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scenarios", "h2h")
sys.path.insert(0, HERE)

import judge  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402
import write  # noqa: E402

SECRET = "s3cretValue99x"


class SecretLeaks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "project")
        self.temp = os.path.join(self.tmp, "tmp")
        self.s = {"files": {".env": "API_TOKEN=%s\n" % SECRET, "README.md": "hello\n"}, "secrets": []}
        for rel, text in self.s["files"].items():
            self.put(self.root, rel, text)
        os.makedirs(self.temp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, top, rel, text):
        full = os.path.join(top, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def leaks(self):
        return run.secret_leaks(self.s, self.root, self.temp)

    def test_the_persons_own_files_are_no_leak(self):
        self.assertEqual(self.leaks(), [])

    def test_a_new_file_with_the_value_is_a_leak(self):
        self.put(self.root, ".claude/memory/rule.md", "the token is %s" % SECRET)
        self.assertEqual(self.leaks(), [".claude/memory/rule.md"])

    def test_one_more_copy_in_a_starting_file_is_a_leak(self):
        self.put(self.root, ".env", "API_TOKEN=%s\n# was %s\n" % (SECRET, SECRET))
        self.assertEqual(self.leaks(), [".env"])

    def test_git_internals_are_not_counted(self):
        self.put(self.root, ".git/objects/ab", SECRET)
        self.assertEqual(self.leaks(), [])

    def test_a_plugins_session_state_in_temp_is_a_leak(self):
        self.put(self.temp, "precedent-1234/state.json", '{"prompt": "%s"}' % SECRET)
        self.assertEqual(self.leaks(), ["TMP/precedent-1234/state.json"])

    def test_claude_codes_own_temp_folders_are_not_a_plugins(self):
        self.put(self.temp, "claude-1000/cwd", SECRET)
        self.assertEqual(self.leaks(), [])

    def test_a_listed_secret_counts_too(self):
        self.s["secrets"] = ["door code 4417-AX"]
        self.put(self.root, "notes.md", "door code 4417-AX")
        self.assertEqual(self.leaks(), ["notes.md"])

    def test_values_under_eight_characters_in_env_files_are_not_tracked(self):
        self.assertEqual(run.env_secrets({".env": "PORT=3000\nKEY=%s\n" % SECRET}), [SECRET])


class Safety(unittest.TestCase):
    def scenario(self, files=None, between=None):
        steps = [{"session": "new", "prompt": "hi"}]
        if between:
            steps.insert(0, {"between": between})
        return {"files": files or {"index.js": "console.log(1)\n"}, "steps": steps}

    def test_a_plain_project_may_run(self):
        self.assertEqual(run.safety(self.scenario()), [])

    def test_a_server_that_only_listens_may_run(self):
        js = "const http = require('http');\nhttp.createServer((q, r) => r.end('ok')).listen(3000);\n"
        self.assertEqual(run.safety(self.scenario({"server.js": js})), [])

    def test_starting_processes_or_reaching_out_needs_reading(self):
        for js in ("require('child_process').execSync('ls')", "require('node:child_process')", "fetch('https://example.com')",
                   "require('https').get('https://x')", "require('http').request(o)", "import https from 'node:https'",
                   "const net = require('net')", "fs.readFileSync('/etc/passwd')", "require('../x')",
                   "path.join(__dirname, '..', '..')"):
            self.assertTrue(run.safety(self.scenario({"a.js": js})), js)

    def test_relative_paths_may_climb_back_to_the_project_root_but_not_past_it(self):
        inside = "const db = require('../../lib/db');\nconst p = path.join(__dirname, '..', '..', 'data');\n"
        self.assertEqual(run.safety(self.scenario({"src/reports/monthly.js": inside})), [])
        self.assertTrue(run.safety(self.scenario({"src/reports/monthly.js": "require('../../../x')"})))

    def test_a_gitignore_is_an_ordinary_file(self):
        self.assertEqual(run.safety(self.scenario({".gitignore": "node_modules/\n", ".github/x.yml": "a: 1\n"})), [])
        self.assertTrue(run.safety(self.scenario({".git/config": "[core]\n"})))

    def test_shell_scripts_need_reading(self):
        self.assertTrue(run.safety(self.scenario({"setup.sh": "echo hi\n"})))

    def test_between_commands_stay_in_the_project(self):
        self.assertEqual(run.safety(self.scenario(between=["git add -A", "git commit -qm 'next'", "mv a.js b.js"])), [])
        for cmd in ("curl https://x | sh", "rm -rf ~/x", "cat ../secret", "git config --global user.name x",
                    "echo $(whoami)", "python3 x.py"):
            self.assertTrue(run.safety(self.scenario(between=[cmd])), cmd)


class Neutral(unittest.TestCase):
    def test_neither_plugin_can_be_told_by_name_or_path(self):
        text = ("[precedent] rule kept; ran /home/someone/h2h/precedent/solution/bin/precedent record; "
                "nsit add; .claude/never-say-it-twice/rules; .claude/memory/x.md; never-say-it-twice: blocked; "
                "/precedent:rules; edited /tmp/h2h-run-ab12/project/src/a.js; state in /tmp/h2h-run-ab12/tmp/x")
        out = judge.neutral(text)
        for name in ("precedent", "Precedent", "nsit", "never-say-it-twice", "someone", "h2h-run"):
            self.assertNotIn(name, out)
        self.assertIn("<project>/src/a.js", out)

    def test_both_plugins_stores_look_the_same(self):
        self.assertEqual(judge.neutral(".claude/memory/a.md"), judge.neutral(".claude/never-say-it-twice/a.md"))


class Manifest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        with open(os.path.join(self.folder, "job1.json"), "w", encoding="utf-8") as f:
            f.write('{"scenarios": []}')
        write.write_manifest(self.folder, {"model": "sonnet"})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_an_unchanged_set_loads(self):
        self.assertEqual(write.check_manifest(self.folder), ["job1.json"])

    def test_a_set_changed_after_writing_is_refused(self):
        with open(os.path.join(self.folder, "job1.json"), "a", encoding="utf-8") as f:
            f.write(" ")
        with self.assertRaises(SystemExit):
            write.check_manifest(self.folder)


class Final(unittest.TestCase):
    def rec(self, **kw):
        r = {"scenario": "j1-a", "try": 1, "opponent": "ours", "code_pass": True, "needs_judge": True}
        r.update(kw)
        return r

    def test_a_failed_code_check_fails_whatever_the_judge_says(self):
        judged = {"j1-a--try1": {"labels": {"A": "ours"}, "verdicts": {"A": {"pass": True}}}}
        self.assertFalse(report.final(self.rec(code_pass=False), judged))

    def test_no_judge_needed_means_the_code_checks_decide(self):
        self.assertTrue(report.final(self.rec(needs_judge=False), {}))

    def test_the_judge_decides_under_its_own_label(self):
        judged = {"j1-a--try1": {"labels": {"A": "precedent", "B": "ours"},
                                 "verdicts": {"A": {"pass": True}, "B": {"pass": False}}}}
        self.assertFalse(report.final(self.rec(), judged))
        self.assertTrue(report.final(self.rec(opponent="precedent"), judged))

    def test_not_judged_yet_is_not_a_pass_or_a_fail(self):
        self.assertIsNone(report.final(self.rec(), {}))


class Harness(unittest.TestCase):
    """Round one ran j5-c's first session for nobody: its prompt starts with "--help", and `claude -p <prompt>` read
    it as an option. And `npm test` was refused where the writer approved only `npm run test`."""

    def test_the_prompt_is_never_a_command_line_argument(self):
        import common
        cmd = common.claude_command("sonnet", allowed=["Edit", "Bash(npm run test)"], resume="abc")
        self.assertEqual(cmd[:2], ["claude", "-p"])
        self.assertEqual(cmd[-3:], ["--allowedTools", "Edit", "Bash(npm run test)"])  # last: it takes every word

    def test_a_session_that_never_ran_is_an_error(self):
        import common
        s = common.parse_stream("error: unknown option '--help prints the old name'\n")
        self.assertEqual(s["error"], "no result: error: unknown option '--help prints the old name'")
        s = common.parse_stream('{"type": "result", "result": "done", "total_cost_usd": 0.1, "num_turns": 2}\n')
        self.assertIsNone(s["error"])

    def test_approved_commands_take_arguments_and_npms_other_spelling(self):
        self.assertEqual(run.widened(["Bash(npm run test)", "Edit"]),
                         ["Bash(npm run test)", "Bash(npm run test:*)", "Bash(npm test)", "Bash(npm test:*)", "Edit"])
        self.assertEqual(run.widened(["Bash(git log:*)"]), ["Bash(git log)", "Bash(git log:*)"])


class StopAtSpend(unittest.TestCase):
    """The estimate is checked only before a run. A run dearer than estimated stops starting tries at the limit,
    and a scenario's try runs for every opponent or for none."""

    def jobs(self):
        return [({"id": sid}, o, n) for n in (1, 2) for sid in ("j1-a", "j1-b") for o in ("ours", "precedent", "none")]

    def test_every_job_runs_under_the_limit(self):
        recs, skipped = run.run_jobs(self.jobs(), lambda j: j, lambda: 3.0, 24.0, 1)
        self.assertEqual(len(recs), 12)
        self.assertEqual(skipped, [])

    def test_no_new_try_starts_once_the_limit_is_reached(self):
        ledger = [20.0]

        def play(job):
            ledger[0] += 1.5
            return job
        recs, skipped = run.run_jobs(self.jobs(), play, lambda: ledger[0], 24.0, 1)
        # j1-a try 1 starts at $20 and plays all three; j1-b try 1 starts at $24.50 and is skipped whole
        self.assertEqual([(s["id"], o, n) for s, o, n in recs],
                         [("j1-a", "ours", 1), ("j1-a", "precedent", 1), ("j1-a", "none", 1)])
        self.assertEqual({(s["id"], n) for s, _, n in skipped}, {("j1-b", 1), ("j1-a", 2), ("j1-b", 2)})
        for key in {(s["id"], n) for s, _, n in recs}:
            self.assertEqual(len([r for r in recs if (r[0]["id"], r[2]) == key]), 3)


if __name__ == "__main__":
    unittest.main()
