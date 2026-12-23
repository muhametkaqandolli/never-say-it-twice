**Their words:** "Yes, start #215" (its own entry is on the pull request for #215)

**What I did:** While macOS had no machine, I reviewed pull request 12 with Claude Code's review and wrote its three findings on it. A write through a command that only prints, a write from a heredoc, and a script and a make target of one name could each miss their hold. I added tests that failed first, then fixed all three. All 463 tests pass on Windows.

**Files changed:** `solution/nsit/moved.py`, `solution/nsit/hooks.py`, `tests/test_moved.py`

**Where it stands:** waiting for the checks on the new commit. They asked me to merge once each system has passed.
