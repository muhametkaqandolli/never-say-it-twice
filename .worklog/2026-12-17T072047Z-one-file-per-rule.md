**Their words:**

Yes, start #202

**What I did:**

- I read decision 3 and the code that keeps rules. Besides the shared `index.json`, two more files clashed when two branches each changed rules: the commit check (`guard.py`), which had every enforced rule written into it, and `archive.md`, which both sides appended to.
- I wrote the design into the design doc first, then built it on a new branch, `step-6-rule-files`, from step 5:
  - each rule's record is its own file, `records/<id>.json`;
  - new ids are a few plain words plus three random letters (`no-db-reset-k4f`);
  - old projects keep their `r1`, `r2` ids, and their `index.json` is converted once, with a copy kept;
  - the guard reads the records when it runs;
  - the archive gets git's built-in union merge.
- A test showed that the secret filter renamed an id to `[secret removed]` when a rule held a random-looking value, and the rule was lost. Ids are now made from the filtered text, and only from plain words.
- The existing tests keep writing `r1`, `r2`: I made the test helper map those to the real ids and back. I added `tests/test_rule_files.py`. It runs a real two-branch git merge with no conflict and checks the conversion, an id clash and conflict markers.
- 429 tests pass on Windows and in Ubuntu. `./check` has no FAIL, and the plugin validates.
- One live Haiku run on Windows (1.3 cents, total $12.34): an old-format project was converted at session start, and a new rule was kept with a new id. The id was long, so I left out more filler words.
- I pushed the branch and opened PR 6 on top of PR 5. PR 5's CI passed, Windows included, so I moved #201 to done; #202 waits on CI. I merged nothing.

**Files changed:**

- `solution/nsit/rules.py`, `places.py`, `cli.py`, `hooks.py`, `guard.py`, `guard_script.py`, `solution/skills/keep-rules/SKILL.md`
- `tests/helpers.py`, `tests/test_rule_files.py` (new), and the tests that read the old index: `test_cli`, `test_drafts`, `test_extensions`, `test_frozen`, `test_generated`, `test_guard`, `test_job_2`, `test_job_3`, `test_job_5`, `test_own_call`, `test_powershell`, `test_scenarios`, `test_wrong_guesses`
- `scenarios/run.py`, `scenarios/cases.py`, `scenarios/h2h/spend.jsonl`
- `README.md`, `docs/beat-the-winner-design.md`
- this entry

**Where it stands:**

Done and pushed as PR 6. Its CI was still running when I wrote this. Merging PRs 1 to 6 is theirs.
