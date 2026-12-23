**Their words:**

"Yes, when green"

"I have sent it."

"Merge both"

"Yes, start it"

**What I did:** I merged pull requests 9 and 10 after they said to go ahead without two duplicate macOS jobs that never got a machine. Then I worked on the judges' second finding, conventions said with no cue word. A helper agent that was told not to look at our code wrote two sets of 100 prompts. Before any change, the plugin caught 15 of 50 conventions in set A and 14 of 50 in set B. I read set A and wrote a check for general statements in the present tense. I scored set B again without reading it: 42 of 50, with 5 ordinary prompts of 50 drafted, against 6 before. On the contest winner's public prompt sets nothing got worse. All 448 tests pass on Windows. No live Claude session was run.

**Files changed:** `solution/nsit/general.py`, `solution/nsit/draft.py`, `solution/nsit/capture.py`, `tests/test_general.py`, `README.md`, `docs/jobs.md`, `docs/limits.md`, `docs/testing.md`

**Where it stands:** waiting for the checks on the pull request and for their merge.
