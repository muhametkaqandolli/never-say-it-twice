# nsit update also changes longer paths that start the same (task #272)

**Their words:**

- Sent by the robots plugin's queue: "Task #272 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: nsit update also changes longer paths that start the same

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I reproduced it with tests that failed, for a line a person wrote and for a kept rule. `nsit update` replaced plain text; it now swaps only a whole path or command.
- When only a longer path is there, it changes nothing and says so.
- I checked the new match on 1,641 paths and commands from real instruction files and made-up lines. It misses 4, which stand inside a longer path.
- I opened pull request 34 and ran /code-review on it. It found one problem, which I posted and fixed: `./src/gen` right after bold marks or a bracket was no longer found.
- I ran the full suite on Windows after the fix: 629 tests, no failures, 1 skipped. I did not try it in a live Claude session.

**Files changed:** solution/nsit/cli.py, solution/nsit/enforce.py, tests/test_update_patterns.py

**Where it stands:** waiting for GitHub's checks on the latest commit of pull request 34. Not merged when this entry was written.
