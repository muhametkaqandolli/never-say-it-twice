**Their words:** "Task #285 of the never-say-it-twice board, from the queue I started on this robot in the Robots pane: A rule typed under a long paste gets the paste as its source" with the queue's usual text: read the task and its note first, move it to doing, follow the project's own CLAUDE.md, start from up-to-date main on a branch of its own, whatever needs their yes still needs it, and call the queue tool once with the outcome.

**What I did:** I reproduced it with tests first: with a long log above the rule, the saved source was the log. Now a long paste is cut to its start, so the typed words are kept, and a typed prompt over 1,000 characters keeps its start and end. The source shown in a rule's file does the same. The whole suite passes on Windows (661 tests, 1 skipped) and `./check` shows no FAIL. Not tried in a live Claude session.

**Files changed:** solution/nsit/capture.py, solution/nsit/state.py, solution/nsit/places.py, tests/test_pasted_text.py, docs/reference.md

**Where it stands:** not finished: the pull request is being opened, and its review and GitHub's checks come next.
