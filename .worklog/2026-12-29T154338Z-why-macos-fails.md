**Their words:** "Are we making changes for this macOS failing issue?
Or just reruning and hoping it succeeds?"

**What I did:** I looked at the CI setup and the last 40 macOS jobs. 16 were cancelled without a machine, 23 passed and 1 failed in a real run. Earlier commits of pull requests 20 and 21 did pass on macOS, so what I said before, that both fixes were untested there, was wrong. I changed and reran nothing.

**Files changed:** none, apart from this entry.

**Where it stands:** waiting for them to say whether I may rerun macOS jobs that never got a machine. This entry and the two before it are not committed yet.
