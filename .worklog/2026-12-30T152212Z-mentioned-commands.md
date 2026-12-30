**Their words:** "Task #253 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Don't block a PR text that only mentions a banned command

Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own.
Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished.
When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:** A blocked command that is only mentioned in the title, body, subject or notes of `gh`, or in `git log --grep`, goes through now. So does one in backticks inside single quotes or behind a backslash, which the shell doesn't run. A real run is still stopped, also one inside such a text. I wrote the tests first and saw them fail. I also compared the reader with real Bash on 2,880 random quote mixes and no real run was missed. The whole suite passes on Windows (672 tests, 1 skipped) and `./check` has no FAIL. I did not try it in a live Claude session.

**Files changed:** solution/nsit/shell.py, solution/nsit/moved.py, solution/nsit/failures.py, docs/jobs.md, docs/limits.md, tests/test_mentioned_commands.py (new)

**Where it stands:** not finished: the pull request still needs its review and GitHub's checks.
