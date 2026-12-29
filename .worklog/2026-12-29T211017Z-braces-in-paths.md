# Braces in --paths (task #249)

**Their words:**

- Sent by the robots plugin's queue: "Task #249 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Keep braces whole in --paths (src/**/*.{ts,tsx})

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made nsit keep a comma inside braces, so `src/**/*.{ts,tsx}` stays one path, and made the hooks match every ending it names.
- I opened pull request 25 and ran /code-review on it. It found one problem: a path with many brace groups could hang a hook. I posted it on the pull request and set a limit of 1000 combinations.
- I ran the full suite on Windows after that: 567 tests passed, 1 skipped. The first five new tests fail on the old code.

**Files changed:** solution/nsit/util.py, solution/nsit/cli.py, solution/nsit/triggers.py, tests/test_brace_paths.py

**Where it stands:** waiting for GitHub's checks on pull request 25. Not merged. This entry is not committed yet.
