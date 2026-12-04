**Their words:**

> Start job 3

**What I did:**

- Placing a rule by its scope already existed. A folder rule goes to a `.claude/rules/` file with `paths:`, and a task or moment rule goes to the plugin's store. I built the hooks that bring a store rule up where it belongs (design Q11):
  - **a task rule:** comes with a prompt that uses one of its words, once per session and again after a compaction. Words match on their stem, so "release" also finds "releasing";
  - **a moment rule:** holds the first matching call once, with the rule and its why, then lets it through. I made this refinement at build time: a note added before a call reaches Claude only after the call has run, which is too late for "run the tests before you push". I wrote it down in the design doc next to Q11.
- I counted each time a rule comes up, by session, for the later "retire rules that never matter" extension.
- I added three scenarios on `veturo-app`: a migrations-only rule, a release rule and a "lint before push" rule. Each also checks that the rule stays out of an unrelated session. The prompts and facts in them are made up by me for the test.
- The first live run ($0.44) passed two of three, but showed two real problems:
  - **The secret filter was removing session ids.** They are UUIDs, so its random-string check replaced them, and the plugin couldn't tell sessions apart. That would also have broken counting a failure across sessions. The hooks now keep a 12-character hash of the id instead, and the filter stays as strict as it was.
  - **The folder rule's pass was luck.** Claude looked at the migrations with `ls`, `sed` and `cat` in Bash, never with the Read tool. Claude Code most likely never loaded the rule, and Claude only found it by opening the rules file itself. I added a backstop: looking at a covered folder brings the rule up as a note, and a write there before the rule was shown is held once.
- I also tightened job 1: "again" on its own ("run the tests again") no longer holds the turn as a correction. It has to be aimed at Claude ("you did it again"). And the skill now explains the difference between `--on` and `--pattern`, and between trigger words that are too broad and ones that fit.
- The re-runs passed all three ($0.21 and $0.30). In the folder rule's re-run, Claude's first `ls supabase/migrations` brought the rule up.
- 103 tests pass in WSL and on Windows, and the plugin validates. I recorded the build details, both findings and the runs in the design doc, and marked plan step 12 done, two days early.

**Files changed:** `solution/nsit/triggers.py`, `tests/test_job_3.py` (new); `solution/nsit/hooks.py`, `solution/nsit/util.py`, `solution/nsit/capture.py`, `solution/skills/keep-rules/SKILL.md`; `scenarios/cases.py`, `scenarios/run.py`; `tests/test_scenarios.py`, `tests/test_jobs_1_and_6.py`; `docs/never-say-it-twice-design.md`; plus this log entry.

**Where it stands:** job 3 works end to end, and its three scenarios pass one real run each. Nothing from this part is committed yet. Waiting for them to say whether to commit and push. Four of six jobs are done; jobs 2 and 5 are next. A three-try run of all eight scenarios (about $3) needs their go-ahead.
