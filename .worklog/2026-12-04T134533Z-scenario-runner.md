**Their words:**

> Not now

**What I did:**

- Their steer: no demo script or Monday rehearsal added to the plan for now. I went back to the scenario runner, as they had planned before the video question.
- I built `scenarios/`:
  - `run.py` plays each scenario through real `claude -p` sessions with the plugin. Every try gets a fresh clone of `veturo-app`, reset to a pinned commit, with its remote removed. Claude gets only read tools, Edit/Write and `nsit`, so it can't install packages or reach a database;
  - `cases.py` holds four scenarios. Two are for job 1: a decision said in passing, and a rule relayed from a designer. Two are for job 6: a person's line broken twice and then held, and a destructive command blocked from the first time. The prompts, names and facts in them are made up by me for the test;
  - `--recheck` re-runs the checks on a finished run without new sessions. Results and transcripts go to `scenarios/results/`, which git ignores.
- I added 10 offline tests. They rehearse each scenario with the hooks and the CLI doing what a good session would, so a failed live run points at the plugin or at Claude, not at a broken check. 69 tests pass in WSL and on Windows.
- First live run, once each: 4 of 4 passed, $0.48. The transcripts showed problems the checks missed:
  - Claude Code's Bash check refused the skill's own JSON heredoc in all three sessions that tried it;
  - Claude then wrote temp JSON files and couldn't delete them, so two clones were left with stray files.
- The fixes:
  - the skill now teaches plain flags;
  - every scenario now also checks that nothing is left but CLAUDE.md and `.claude/`;
  - the runner prints how many calls Claude Code refused.
  - Rechecking the first run with the new check failed those two scenarios, as it should.
- Second live run: 4 of 4 passed, $0.41, with no stray files and fewer turns (5 instead of 7 and 11 for job 1; 6 instead of 11 for the destructive block).
- Still seen: Claude chains `echo "exit $?"` after `nsit`, which needs approval and costs a turn. I added one line to the skill to run `nsit` on its own. No run has confirmed this yet.
- I noticed `veturo-app`'s `.gitignore` ignores `.claude`, so on that repo the index and folder rules would stay on the machine. I put it in the design doc as an open thread for Tuesday's README.
- I recorded both runs in the design doc and marked plan step 10 done.

**Files changed:** `scenarios/run.py`, `scenarios/cases.py`, `scenarios/config.json`, `tests/test_scenarios.py` (new); `solution/skills/keep-rules/SKILL.md`; `.gitignore`; `docs/never-say-it-twice-design.md`; plus this log entry.

**Where it stands:** the runner works, and jobs 1 and 6 pass once each in real sessions. Nothing from this part is committed yet. Waiting for them to say whether to commit and push, and whether to spend about $1.30 on the full three-try run. Next is job 4 (learn from what went wrong).
