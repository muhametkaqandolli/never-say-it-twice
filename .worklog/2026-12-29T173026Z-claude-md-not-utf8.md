# A CLAUDE.md that isn't saved as UTF-8 (task #248)

**Their words:**

- Sent by the robots plugin's queue: "Task #248 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Don't damage a CLAUDE.md that isn't saved as UTF-8

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made nsit check every file before it writes any. One that isn't UTF-8 is named and nothing is changed. The hooks still block, and leave such a file alone.
- I opened pull request 24 and ran /code-review on it. It found two problems: nsit check stopped at such a file, and nsit retire reported success for a rule in a UTF-16 file while its line stayed. I posted both on the pull request, fixed them and added tests.
- I ran the full suite on Windows after that: 561 tests passed, 1 skipped. Before the two fixes, I took the check out in a copy outside the repo, and the tests failed there.

**Files changed:** solution/nsit/util.py, solution/nsit/places.py, solution/nsit/cli.py, solution/nsit/enforce.py, solution/nsit/ending.py, docs/limits.md, tests/test_not_utf8.py

**Where it stands:** waiting for GitHub's checks on pull request 24. Not merged. This entry is not committed yet.
