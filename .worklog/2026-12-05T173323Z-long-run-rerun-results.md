# Long run rerun: results, and two more fixes

## Their words

(none since the last entry: this continues "Yes, rerun it" once the rerun finished)

## What I did

- **The rerun played all 21 sessions on Sonnet,** $2.54, and passed 29 of 31 checks.
- **Both earlier fixes held:**
  - the cents rule went into CLAUDE.md;
  - asked to push, the lint-and-test rule came up with the prompt in session 8, without a hold.
- **The strict bar held again:** no wrong stop, no kept secret, no counted break, CLAUDE.md at 101 lines, notes of at most 3 lines.
- **Two new findings, which I fixed:**
  - **At the tidy-up, Claude merged the two failure-learned rules about `master` with `nsit replace`,** and the merged rule named the tidy-up request as its source and the person as its author. Now a kept rule replaced while the prompt isn't stating a rule keeps its who, when and source. A new decision still takes its own prompt.
  - **The judge still rated the cents rule's scope "mixed".** A CLAUDE.md rule's comment didn't say where it applies. It now says `applies: the whole project, in every session`, or the folder for a nested CLAUDE.md.
- **I added tests for both.** On the way, I fixed rules ending in `)` or a backtick, which got no full stop before "Why:".
- **I checked the two fixes with the judge alone ($0.03) instead of a third full run.** I rebuilt the same two rules with the fixed plugin in a scratch project, and the judge rated both good on why, source and scope.
- **I updated the README** (the sample comment, and what `nsit replace` keeps) and recorded the rerun in the design doc.
- **All 168 unit tests pass,** and `./check` has no failures.
- **There's an entry from 16:53 about which model the runs use** that I didn't write. Their fork of this conversation wrote it.

## Files changed

- solution/nsit/cli.py
- solution/nsit/places.py
- solution/nsit/util.py
- tests/test_job_5.py
- README.md
- docs/never-say-it-twice-design.md

## Where it stands

The long run is done, and every finding is fixed and tested. Nothing is committed: the work since 2bc09b4 is waiting for their go-ahead to commit and push. That's the grill doc, the video guide, the long-run script and the plugin fixes.
