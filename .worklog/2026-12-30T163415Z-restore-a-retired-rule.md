**Their words:** (sent by the queue they started in the Robots pane) "Task #275 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: Add a command that brings a retired rule back

Read the task and its note on the board first and move it to doing, then follow the project's own CLAUDE.md. Start from the project's up-to-date main branch, on a branch of its own. Whatever needs my yes still needs it: the queue approves nothing. A pull request that is ready and only waits for my approval counts as finished. When you are finished, or can't go on without me, call the tool mcp__robots__queue_task once with the outcome. The queue starts the next task only after "finished", so never say it for work that failed or isn't checked."

**What I did:** I added `nsit restore <id>`. It brings a retired rule back with its id, breaks, who, when and source, and refuses while the rule's end is still met. I wrote 12 tests that failed first, and saw three fail again with the end check taken out. The whole suite passes (685 tests, 1 skipped) and `./check` has no FAIL. I did not try it in a live Claude session.

**Files changed:** solution/nsit/cli.py, solution/nsit/ending.py, solution/nsit/hooks.py, solution/nsit/tidy.py, solution/skills/keep-rules/SKILL.md, README.md, docs/reference.md, tests/test_restore.py

**Where it stands:** not finished: the pull request is being opened, then comes its review and GitHub's checks.
