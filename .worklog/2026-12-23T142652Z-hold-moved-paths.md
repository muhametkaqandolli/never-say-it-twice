**Their words:**

"Merge it"

"Yes, start it"

**What I did:** I merged pull request 11. Then I built the judges' idea for later: the first use of a path or script that an instruction names, and that moved or was deleted, is held once with the new place and the commit. The same call then goes through. It covers edits, writes, reads, shell commands and package scripts. Commands that only look, and `nsit` itself, are not held. I wrote the tests first and saw them fail. All 461 tests pass on Windows. No live Claude session was run.

**Files changed:** `solution/nsit/moved.py`, `solution/nsit/stale.py`, `solution/nsit/hooks.py`, `solution/skills/keep-rules/SKILL.md`, `tests/test_moved.py`, `docs/jobs.md`, `docs/limits.md`, `docs/reference.md`

**Where it stands:** waiting for the checks on the pull request and for their merge.
