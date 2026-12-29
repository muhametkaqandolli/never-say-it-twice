# The reason goes in CLAUDE.md (task #245)

**Their words:**

- Sent by the robots plugin's queue: "Task #245 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: nsit why: put the reason in CLAUDE.md, not only in the record

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made nsit why, break --why and enforce --why put the reason on the rule's own line in CLAUDE.md. A line a person wrote keeps its words.
- I opened pull request 21 and ran /code-review on it. It found two problems, which are on the pull request, and I fixed them.
- I ran the full suite: 524 tests passed, 1 skipped. After that I changed one import and one message, and ran the nine new tests again.
- I merged this branch with pull request 20's in a copy outside the repo: no conflict, and the four closest test files passed.
- I did not rerun the cancelled macOS check of pull request 20, as they have not answered that.

**Files changed:** solution/nsit/places.py, solution/nsit/cli.py, docs/reference.md, tests/test_why_in_the_file.py

**Where it stands:** waiting for GitHub's checks on pull request 21. Not merged. This entry is not committed yet.
