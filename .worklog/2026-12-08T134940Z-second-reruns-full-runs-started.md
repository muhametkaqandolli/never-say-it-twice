# Second reruns done; third round of fixes; full runs started

## Their words

> [no new message: the second reruns finished]

## What I did

- The second reruns of six scenarios finished. Sonnet passed 17 of 18 and Haiku 14 of 18. hidden-failure, keeps-failing and learn-from-failure passed every try on both models.
- From the transcripts, I fixed three things in the plugin and one check:
  - Claude searched `src` without a slash (`grep -rn ... src`), so the date rule for a file in it never came up. A bare word that names an existing project folder now counts as a path.
  - Haiku kept a rule passed on from Ana without `--who`. The prompt note now names who the rule is passed on from and asks for `--who`.
  - Haiku gave `nsit move` the whole line as `--leave`, rule part included, so nothing moved. `nsit move` now keeps only the description part.
  - Haiku answered folder-rule's yes-or-no correctly, but before its tool call, and the check only read the last message. The runner now reads all of Claude's text in a session for that check.
- The practice repo's clone prints an "empty repository" warning. I checked: the commits are still there and every try clones the right commit.
- 301 unit tests pass. I committed this as 2485873.
- I started full runs (22 scenarios, 3 tries each) on Haiku and Sonnet, and a long run on each, on this code.

## Files changed

- solution/nsit/triggers.py, solution/nsit/capture.py, solution/nsit/hooks.py, solution/nsit/cli.py
- scenarios/run.py, scenarios/cases.py
- tests/test_run_fixes.py, tests/test_job_5.py

## Where it stands

Not finished: the full and long runs are going. They decide what is green by the 18:00 CET cut. Nothing is pushed.
