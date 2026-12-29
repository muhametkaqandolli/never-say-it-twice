# The commit that adds a rule passes the commit check (task #247)

**Their words:**

- Sent by the robots plugin's queue: "Task #247 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Commit check stops the commit that adds the rule itself

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made content patterns skip the files that say the rules, in the commit check and in the check before an edit, and wrote it in the docs.
- I ran the full suite on Windows: 553 tests passed, 1 skipped. With the fix taken out in a copy outside the repo, six of the seven new tests fail.
- I opened pull request 23 and ran /code-review on it. It found no important issues.
- I saw that the macOS job of pull request 22 got a machine after the merge and passed.

**Files changed:** solution/nsit/guard_script.py, solution/nsit/enforce.py, .claude/never-say-it-twice/guard.py, docs/limits.md, docs/jobs.md, tests/test_guard.py

**Where it stands:** waiting for GitHub's checks on pull request 23. Not merged. This entry is not committed yet.
