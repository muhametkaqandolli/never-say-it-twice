# The three flaky scenarios pass on Haiku

## Their words

> Can you run only those 2-3 specific shots that are causing issues instead of full run?

## What I did

- I ran only the three scenarios that failed most often in the recent full Haiku runs (remember-relayed, learn-from-failure and keeps-failing), 3 tries each, on the current code (acf30fa).
- All 9 tries passed: 3/3 each, $0.05 in all, no usage-limit casualties.
- I changed no code.

## Files changed

- none (this entry only)

## Where it stands

Done for these three. Other scenarios that each failed once in earlier runs (restated-once, block-after-breaks, end-in-words, task-rule, hidden-failure, unused-rules, questions-not-rules, keeps-no-secret) were not rerun this time. Waiting for them to choose: rerun those, run one full Haiku run, or move to Sonnet.
