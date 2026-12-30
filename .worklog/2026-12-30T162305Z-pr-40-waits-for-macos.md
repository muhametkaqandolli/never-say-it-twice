**Their words:** nothing new. Background notices about the tests and GitHub's checks started these turns.

**What I did:** I reviewed pull request 40 with /code-review. It found two important problems, both a real run that slipped past: an escaped `$( )` in a `bash -c` script, and a quoted script given to `find -exec`, `ssh` or `docker exec`. I posted them, fixed them with tests that failed first, and ran the whole suite again (673 tests, no failures, 1 skipped). On the fixed commit, Windows and both Linux checks are green. The macOS check got no machine at GitHub three times; I started a fourth try and asked whether to merge without it. On the commit before the fixes, macOS had passed.

**Files changed:** solution/nsit/shell.py, solution/nsit/moved.py, tests/test_mentioned_commands.py

**Where it stands:** waiting: for a macOS machine at GitHub, or for their yes to merge without that check.
