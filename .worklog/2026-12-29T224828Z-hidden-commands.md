# Blocks miss commands inside if, for, timeout or a wrapped line (task #266)

**Their words:**

- Sent by the robots plugin's queue: "Task #266 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Blocks miss commands inside if, for, timeout or a wrapped line

  Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
  Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
  When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:**

- I made the shell reader see a command inside an if or a loop, behind wrappers such as timeout, in a heredoc a shell reads, and on a wrapped line. `git -C app push` now also counts as `git push`.
- I opened pull request 28 and ran /code-review on it. I posted two problems it found: text in a heredoc inside such a script was blocked, and a comment ending in a backslash hid the next command. I fixed both, and also made an apostrophe in a comment harmless.
- I ran the full suite on Windows after the fixes: 589 tests, no failures, 1 skipped. I also compared the old and new reader on about 60,000 random command lines. I did not try it in a live Claude session.
- The command guard refused one of my commands because its text contained a forced push as an example. I left that example out and used `git push --tags` in the tests.

**Files changed:** solution/nsit/shell.py, solution/nsit/moved.py, solution/nsit/pwsh.py, tests/test_hidden_commands.py, docs/jobs.md, docs/limits.md

**Where it stands:** waiting for GitHub's checks on the latest commit of pull request 28. Not merged. This entry is not committed yet.
