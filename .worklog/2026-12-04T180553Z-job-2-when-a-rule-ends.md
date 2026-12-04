**Their words:**

> Start job 2

> Try again

**What I did:**

- I built job 2, knowing when a rule stops applying, in two new modules. They follow design Q7 and Q8.
- **A checkable end retires itself** (`ending.py`):
  - `nsit add --until` now records where the code was, and refuses an end that has already come.
  - At session start, and after a merge, tag, move or write, the hooks retire any rule whose end came. It goes to the archive with the evidence (the merge commit, the tag, the deleting commit). Claude gets a note and the person a system message.
  - A branch with nothing new on it doesn't count as merged.
  - A rule whose end has come never blocks or comes up, even before it is retired.
- **An end in words** (`--until-text`, or a person's line saying "for now" or "until v2 ships") comes up at session start next to the commits made since, once per new commit. Claude judges it.
- **Stale instructions** (`stale.py`):
  - every instruction file is scanned for paths, package scripts and make targets that git history shows moved or removed, with the commit as evidence;
  - a word git never knew is ignored;
  - a kept line edited by hand is flagged too.
  - The new `nsit update FILE:LINE --from X --to Y` swaps only that text and records why in the archive. `nsit check` runs the whole pass on demand.
  - Stop holds the turn once if a reported line was left as it was. The plugin never edits a stale line by itself.
- I updated the skill and added 21 tests. The runner can now run a step between sessions (a merge, a commit). I added three scenarios on `veturo-app`, with prompts and facts I made up for the test.
- They said "Try again" while I was checking how the runner plays sessions. I carried on from that step.
- **One live run, $0.38, no call refused:**
  - **stale-after-move** passed: the next session fixed the moved path in one CLAUDE.md line.
  - **end-in-words** passed: Claude retired the rule citing the decision commit.
  - **end-on-merge** passed every check but one, and that check was mine and wrong. It expected Ana as who, but the person typing stated the rule and Ana's rewrite is its reason, which is how Claude recorded it. I fixed the check, and a recheck of the same run passed. The plugin retired the rule at the next session start, citing the merge commit, and Claude then edited the file freely.
- 127 tests pass in WSL, the rehearsals pass on Windows, and the plugin validates. On the real 83-line CLAUDE.md the stale scan found nothing, in 0.3 seconds.
- I wrote it all up in the design doc and marked plan step 13 done.

**Files changed:** `solution/nsit/ending.py`, `solution/nsit/stale.py`, `tests/test_job_2.py` (new); `solution/nsit/cli.py`, `solution/nsit/hooks.py`, `solution/nsit/places.py`, `solution/nsit/triggers.py`, `solution/nsit/enforce.py`, `solution/skills/keep-rules/SKILL.md`; `scenarios/cases.py`, `scenarios/run.py`, `tests/test_scenarios.py`; `docs/never-say-it-twice-design.md`; plus this log entry.

**Where it stands:** job 2 works end to end, and its three scenarios pass one live run each. Nothing is committed yet; waiting for them to say whether to commit and push. Five of six jobs are done; job 5 (keep the instructions clean) is the last one, then the two extensions.
