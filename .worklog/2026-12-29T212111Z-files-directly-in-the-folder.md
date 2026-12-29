# Folder rules and files directly in the folder (task #250)

**Their words:**

- Sent by the robots plugin's queue: "Task #250 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Folder rules skip files directly in the folder (src/**/*.ts)

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made the hooks read `**/` as any number of folders, none included, so a rule on `src/**/*.ts` also covers src/a.ts.
- I ran the full suite on Windows: 571 tests passed, 1 skipped. Three of the four new tests fail on the old code.
- I opened pull request 26 and ran /code-review on it. It found no important issues. In 60,000 random pairs of path and file, nothing that matched before stopped matching.

**Files changed:** solution/nsit/triggers.py, tests/test_direct_files.py

**Where it stands:** waiting for GitHub's checks on pull request 26. Not merged. This entry is not committed yet.
