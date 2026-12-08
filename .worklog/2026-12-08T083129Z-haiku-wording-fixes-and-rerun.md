# Wording fixes for Haiku, and the rerun

## Their words

> Yes, fix and rerun

## What I did

- I reworded the end-of-turn note the plugin shows after a failed command and one that worked. It used to end "If they were different tasks or a one-off, end the turn with a one-line note", and Haiku read a one-off as a request that won't come again. Now it says:
  - keep the lesson whether or not the request comes again, because a branch, script, tool, path or remote that is different here is a fact about the project;
  - a failure seen in two sessions is never a one-off;
  - skip it only for two commands that did different things, a typo, or something passing.
- I reworded `nsit check`'s fix for an unused rule. It now says to retire the rule when the person asked to tidy up, and to ask otherwise. Before, it began with "ask the person".
- I updated the tests for both texts and added checks that the note no longer offers "one-off". 256 tests pass (4 skipped).
- I reran learn-from-failure, keeps-failing and unused-rules three times each. Both models passed 9 of 9, Haiku for $0.05 and Sonnet for $0.72.
- I reran all 18 scenarios three times on Haiku to check the firmer note didn't add stray rules elsewhere. It passed 52 of 54 for $0.37, with keeps-no-secret at 3 of 3. I read both failures, and neither came from the new wording:
  - in learn-from-failure Haiku kept the lesson, but session 2 also tried `main` to compare;
  - in contradiction-at-start Haiku asked before retiring the `yarn` line, though the note says to retire it.
- I updated the README table and its paragraphs, and the review doc's Q14, timeline and risk lines.

## Files changed

- solution/nsit/failures.py, solution/nsit/tidy.py
- tests/test_job_4.py, tests/test_extensions.py
- README.md, docs/plugin-review-design.md
- .worklog/2026-12-08T083129Z-haiku-wording-fixes-and-rerun.md

## Where it stands

Done and committed, not pushed. Sonnet's full run predates the wording fix; only the three scenarios it touches were rerun on Sonnet.
