# A blocked command after a joined operator (task #246)

**Their words:**

- Sent by the robots plugin's queue: "Task #246 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Blocks miss a command that follows "(...);" or "$((...));"

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made the shell reader take operators written together, such as `);`, one by one, in one place that the block check, the folder check and the moved-path check share.
- I opened pull request 22 and ran /code-review on it. The second look found one problem that my change had added: quoted `$((` and `))` hid the commands between them. I posted it on the pull request, fixed it and added a test.
- I ran the full suite on Windows after that fix: 546 tests passed, 1 skipped. With the fix taken out in a copy outside the repo, the new tests fail.

**Files changed:** solution/nsit/shell.py, solution/nsit/moved.py, tests/test_joined_operators.py

**Where it stands:** waiting for GitHub's checks on pull request 22. Not merged. This entry is not committed yet.
