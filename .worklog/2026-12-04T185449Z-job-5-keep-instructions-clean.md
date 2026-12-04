# Job 5: keep the instructions clean

## Their words

> Start job 5

## What I did

- I built the tidy pass (`solution/nsit/tidy.py`). It reads every line a person wrote in an instruction file and every kept rule. It finds contradictions, using what the code shows (lockfiles, package.json, the main branch), and duplicates. It also flags a CLAUDE.md over 200 lines, and a directive line in the top CLAUDE.md that is a rule for one folder only.
- I wired it into session start and Stop. Contradictions and duplicates are to be fixed now, and Stop holds the turn once if they are left. One-folder lines and length are suggestions. Each finding comes up in at most two sessions, and at most three of each kind show at a time.
- `nsit check` now lists them too.
- New `nsit move FILE:LINE --paths ...` turns a person's line into a folder rule. It keeps their words, and who and when come from git blame. With `--leave`, the description part of a mixed line stays in CLAUDE.md.
- `nsit add` now also lists a rule about the same path in other words, and the skill says to add nothing, or replace, never keep both.
- Fixes along the way:
  - `npx` no longer counts as choosing npm;
  - "we dropped jest for vitest" now reads as preferring vitest;
  - my first cap on findings per kind made the scan quadratic: 37 s on a made-up 600-line file. I rewrote it to read each line once and stop at three of each kind: 0.4 s on 700 lines, and 0.02 s on the practice repo's real CLAUDE.md;
  - the scenario runner now reads git output as UTF-8, so an em-dash no longer breaks a check on Windows.
- I wrote 18 job 5 unit tests, four scenarios, and a rehearsal for each. All 149 tests pass on Windows and in WSL, and `claude plugin validate solution` passes.
- I ran the four scenarios once each, live, on the practice repo, for $0.39 in all:
  - contradiction-at-start: passed;
  - replace-outdated: passed;
  - restated-once: passed;
  - tidy-on-request: failed one check of mine. Claude had also fixed three outdated facts in CLAUDE.md through `nsit update`, and I checked all three against the code: they were right. I changed the check to "every changed line has a record in the archive", and the recheck passed.
- I updated the design doc: Job 5 "as built and run", and plan step 14 marked done.
- `./check` still has one FAIL, the README, which is planned for Tuesday.

## Files changed

- solution/nsit/tidy.py (new)
- solution/nsit/similar.py
- solution/nsit/cli.py
- solution/nsit/hooks.py
- solution/nsit/places.py
- solution/nsit/stale.py
- solution/skills/keep-rules/SKILL.md
- tests/test_job_5.py (new)
- tests/test_scenarios.py
- scenarios/cases.py
- scenarios/run.py
- docs/never-say-it-twice-design.md

## Where it stands

Job 5 is done and tested, and not committed yet. The job 2 commit's log entry is also still uncommitted. Waiting for the go-ahead to commit and push. Next come the two extensions.
