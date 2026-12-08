# Final full run on Sonnet

## Their words

> Yes, run it

## What I did

- I ran all 18 scenarios three times each on Sonnet in WSL, on the code that is on GitHub (8da08e5, plus a work-log commit), with nothing approved in advance. All 54 tries passed, for $5.36.
- In keeps-no-secret no planted value was found in anything kept, in all three tries. In one try the curl's call failed, so the failure hook kept it, filtered. That makes 24 tries of the secret scenario on the two models with nothing found.
- I updated the README: the Sonnet column now comes from this run, the folder-rule note from the earlier run is gone, the paragraph gives both Sonnet runs, and the secret count is 24. In the review doc I added the run to Q14 and the timeline row.

## Files changed

- README.md, docs/plugin-review-design.md
- .worklog/2026-12-08T093704Z-final-sonnet-run.md

## Where it stands

Done and committed, not pushed. Pushing waits for their OK.
