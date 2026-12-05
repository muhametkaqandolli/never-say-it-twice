# Long run results, and the fixes they led to

## Their words

(none since the last entry: this continues "Start the long run" once the run finished)

## What I did

- **The long run played all 21 sessions on Sonnet,** $2.46 including the judge's call. The script then crashed while printing its last note, because `git grep` exits 1 when it finds nothing. I fixed that and re-ran the checks on the finished run.
- **The strict bar held:**
  - no wrong hold or block;
  - the made-up key was not kept anywhere;
  - CLAUDE.md at 98 lines;
  - session-start notes of at most 3 lines;
  - all 10 rules complete.

  Every job worked: the retire at the merge, the retire after the decision, the stale line updated after the move, the blocked override, Prettier replaced by Biome, the shadcn rule kept once, release 1.1.0 done from the task rule, and the tidy-up keeping every rule that still holds.
- **The judge rated 9 of 10 rules good.** The cents rule's scope came out "mixed".
- **Two gaps, which I fixed:**
  - **The cents rule was kept as a task rule with the words "receipt" and "receipts",** so a prompt about amounts without that word wouldn't bring it up. I added a line to the keep-rules skill: words are for work the person asks for, not for a subject the code deals with. Such a rule takes the paths where that code lives, or stays project-wide.
  - **Asked to push, Claude found no remote and never ran `git push`,** so the lint-and-test rule never came up, and its answer left lint out. A moment rule on a command now also comes up with a prompt that asks for the command (`push` from `git push`). It isn't held again before the call. I added tests, and updated the moment-rule scenario's check and its offline replay to match.
- **Seen and left as designed:** putting `button.tsx` back by hand, as the person asked, counted as a break of the shadcn rule. That matches how breaks work in job 6.
- **Headless transcripts carry only the session-start hook's output.** So the script now reads breaks from the plugin's index, and no longer reports the other notes it couldn't see.
- **I recorded the run, the gaps and the fixes** in the design doc, and the moment-rule change in the README. All 164 unit tests pass, and `./check` has no failures.

## Files changed

- solution/nsit/triggers.py
- solution/skills/keep-rules/SKILL.md
- scenarios/long_run.py
- scenarios/cases.py
- tests/test_job_3.py
- tests/test_scenarios.py
- docs/never-say-it-twice-design.md
- README.md

## Where it stands

The fixes are in and the unit tests pass, but the 21 sessions haven't been re-run to confirm the two fixes live. That's about $2.50, and I'm waiting for their go-ahead. Nothing is committed.
