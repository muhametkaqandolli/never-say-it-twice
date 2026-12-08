# First reruns done; second round of fixes; second reruns started

## Their words

> [no new message: the reruns they asked to hear about finished]

## What I did

- The reruns of the six changed scenarios finished. Haiku passed 13 of 18 and Sonnet 16 of 18. The "never mind", secret-filter and one-off fixes held on both models.
- From the transcripts, I fixed four more things:
  - Haiku now follows `nsit check`'s tidy fix exactly. That fix moved a whole CLAUDE.md line, description too, so the fix now carries `--leave` with the description part.
  - Sonnet asked before running `master..HEAD`, so no lesson was kept. When a range names `main` and the repo's only base branch is `master`, the plugin now says so, and Stop asks for the lesson even if no fix was tried.
  - Haiku scoped the date rule to the wrong folder. `nsit add --paths` now notes a file the rule names ("public booking page" → `PublicBookingPage.tsx`) that is outside the paths, with the command that widens it.
  - Two checks were wrong. keeps-failing counted an `nsit list` output that only named origin/master as a run of it, and it didn't follow a rule Claude refined to the rule it replaced.
- 298 unit tests pass. I committed this as 1956353.
- I started reruns of hidden-failure, remember-relayed, tidy-on-request, keeps-failing, learn-from-failure and folder-rule on both models.

## Files changed

- solution/nsit/failures.py, solution/nsit/tidy.py, solution/nsit/cli.py
- scenarios/cases.py
- tests/test_smarter_blocks.py, tests/test_run_fixes.py, tests/test_masked_failures.py, tests/test_job_5.py, tests/test_scenarios.py

## Where it stands

Not finished: the second reruns are running. Then come the full and long runs on both models, before the 18:00 CET cut. Nothing is pushed.
