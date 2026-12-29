# nsit update and the rule's patterns (task #251)

**Their words:**

- Sent by the robots plugin's queue: "Task #251 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: nsit update: move the rule's pattern along with the path

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made nsit update swap the old place in a rule's block and trigger patterns too. Where that isn't safe, the pattern stays and nsit names it, with the command to change it.
- I opened pull request 27 and ran /code-review on it. It found four problems: a script name swapped inside a longer one, a swap that made a pattern unreadable, one that made it match nothing, and a suggested command that broke on a quote. I posted them on the pull request, fixed them and added tests.
- I ran the full suite on Windows after that: 581 tests passed, 1 skipped. Seven of the ten new tests failed with the old update command, before the review fixes.

**Files changed:** solution/nsit/enforce.py, solution/nsit/cli.py, solution/skills/keep-rules/SKILL.md, docs/reference.md, tests/test_update_patterns.py

**Where it stands:** waiting for GitHub's checks on pull request 27. Not merged. This entry is not committed yet.
