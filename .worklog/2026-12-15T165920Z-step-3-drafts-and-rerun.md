**Their words:**

- "Yes, start step 3"
- "continue"
- (automatic, from the app, not typed: "Tool loaded." twice)

**What I did:**

- I built step 3 on a new branch, step-3-rule-capture. A new word check finds the sentences of a prompt that state a lasting rule. The prompt hook saves each one at once as a draft, with who said it and when. Claude then keeps it (nsit keep) or drops it (nsit drop) before the turn ends.
- A draft left open is kept at the next session start if its words leave no doubt. Otherwise it is asked about once, then dropped.
- On the labelled phrasing sets we measure with, the check finds 40 of 40 rules and drafts 0 of 30 one-off requests.
- A draft that says something is gone or done now names the old CLAUDE.md line, and the note points at nsit replace. I also made the plugin's own nsit, called by a Windows path, count as its own call.
- I reran round one's scenarios with only our plugin. Ours went from 9 to 11 of 18. I then fixed what the rerun showed and reran only the failed ones, three times.
  - Our head-to-head runner passed the prompt as an argument, so a prompt starting with "--help" never ran for any opponent in round one.
  - The runner refused "npm test" where only "npm run test" was approved.
  - The comment under each CLAUDE.md rule repeated the rule's words.
  - Claude dropped a requirement someone else had relayed, and once kept a one-off as part of a rule.
  - Every scenario we failed now passes on the latest code except j4-c, a job-4 lesson.
- PR 2's red macOS check led me to a real leak: the failure store saved a lower-cased, unfiltered copy of a password typed in a failed command. I fixed it and added tests.
- I opened PR 3, stacked on PR 2, and pushed five commits to it. Head-to-head spend is $11.61 of the $25 limit.
- Full test suite: 390 OK in Ubuntu and on Windows. ./check shows no FAIL and the same 2 WARN.

**Files changed:**

- solution/nsit/draft.py (new), cli.py, hooks.py, own.py, failures.py, places.py, rules.py
- solution/skills/keep-rules/SKILL.md, README.md
- tests/test_drafts.py (new), tests/test_failure_secrets.py (new), tests/test_cli.py, tests/test_h2h.py
- scenarios/h2h/common.py, scenarios/h2h/run.py, scenarios/h2h/spend.jsonl, scenarios/h2h/scores/20261215T162945Z.md
- three earlier work-log entries of mine, now committed

**Where it stands:** not finished. Step 3 is in PR 3 and its CI is still running. Merging PRs 1, 2 and 3 is theirs. Job 4 (j4-c) is still to fix. Then come the proof-kit plugin and the final head-to-head on a fresh blind set.
