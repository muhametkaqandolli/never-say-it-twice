**Their words:**

> Start job 4

**What I did:**

- I built job 4 (learn from what went wrong) the way the design locked it (Q10):
  - the failure hook saves a failed Bash command and its error as `fN`, through the secret filter, in the plugin's local state. It keeps the newest 300 across sessions, ready for the "command that keeps failing" extension;
  - failing tests, type errors and lint errors are saved but never treated as lessons, because fixing code and rerunning the same command teaches nothing about the project;
  - for other failures, the hook adds a short note with the id;
  - while a failure is open, the hook after each tool call remembers the commands that worked. A later command counts as the fix when it's different but alike (shared words, the same program, or a word the error names). The same command working later doesn't count;
  - the Stop guard asks once per session to keep "use X, not Y", unless something was kept since the failure. It shares one hold with the job 1 check, so a turn is never held twice.
- I added `nsit add --failure fN`, which fills the source with the command and its error. That way Claude never pastes an error full of quotes and braces into a shell command, which Claude Code's Bash check refused in the last run. I also added `nsit failures` to list what was saved, and updated the skill.
- I wrote 15 new tests. 84 tests pass in WSL and on Windows, and the plugin still validates.
- I added a `learn-from-failure` scenario. It plants a feature branch, asks for `git diff main...HEAD` (the repo's base branch is `master`), then asks a fresh session for the branch's commits. I made up the branch and its file for the test.
- One real run passed, $0.08:
  - the failure was saved;
  - Claude found `master` and kept the rule with `--failure f1` in the same turn, before the Stop guard was needed;
  - the next session went straight to `master`, with no failure.
  - Claude could only know the id from the failure hook's note, so that note reaches Claude.
- The run showed one runner bug: it reported the real `git diff` failure as "refused by Claude Code". I now tell refusals (approval, permission, Bash check) apart from real failures. Rechecking all three runs gives the expected results.
- I recorded the design details and results in the design doc and marked plan step 11 done, two days early.

**Files changed:** `solution/nsit/failures.py`, `tests/test_job_4.py` (new); `solution/nsit/cli.py`, `solution/nsit/hooks.py`, `solution/skills/keep-rules/SKILL.md`; `scenarios/cases.py`, `scenarios/run.py`, `scenarios/config.json`, `tests/test_scenarios.py`; `docs/never-say-it-twice-design.md`; plus this log entry.

**Where it stands:** job 4 works end to end and passed one real run. Nothing from this part is committed yet. Waiting for them to say whether to commit and push. Next is job 3 (apply a rule only where it belongs). The three-try run of jobs 1, 4 and 6 needs their go-ahead, because it uses their Claude usage.
