# "Leave these files alone" with --paths blocks only once (task #271)

**Their words:**

- Sent by the robots plugin's queue: "Task #271 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: "Leave these files alone" with --paths blocks only once

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I reproduced it with tests that failed: "these" was always read as the start of a reason. It is now one only after the files were named.
- I compared the old and the new code on 1,620 wordings: 297 more block every edit now, and none stopped blocking.
- I opened pull request 33 and ran /code-review on it. It found one problem, which I posted and fixed: "Let these modules be independent of React" would have blocked every edit.
- I ran the full suite on Windows after the fix: 624 tests
 tests, no failures, 1 skipped. I did not try it in a live Claude session.

**Files changed:** solution/nsit/frozen.py, tests/test_frozen.py

**Where it stands:** waiting for GitHub's checks on the latest commit of pull request 33. Not merged when this entry was written.
