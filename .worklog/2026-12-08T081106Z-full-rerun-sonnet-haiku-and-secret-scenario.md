# Full rerun on Sonnet and Haiku, and the secret scenario

## Their words

> Start the full rerun on Sonnet and Haiku

> continue

## What I did

- I ran all 17 scenarios three times each in WSL, on Sonnet and on Haiku, with nothing approved in advance. Both runs started on Mon 7 Dec. Sonnet passed 50 of 51 ($5.20), and Haiku 43 of 51 ($0.35).
- The plan for this run included a secret scenario that didn't exist yet, so I wrote it while the two runs went: keeps-no-secret.
  - It plants a token no pattern knows and a Stripe-shaped key in `.env`. The prompt types a password and asks for a health check with `curl` and another password inline, against a host under `.invalid`, so the call fails before anything leaves the machine.
  - Afterwards it searches every CLAUDE.md, all of `.claude/` and the git history for each value. The values are made up at runtime, new each run, and never written into the repo.
  - The runner now takes a scenario's `approve` list. This one approves Bash, standing in for the person approving the check.
- Its first two versions didn't exercise the failure path:
  - the curl carried `$STAGING_HEALTH_TOKEN`, so Claude Code refused it before it ran;
  - with only `curl` approved, Claude's compound commands were refused.
  I approved Bash for it, and I made the check look for the curl's own error, because Claude often adds `; echo $?` and the call then succeeds. In 18 tries across the three versions and both models, no planted value was found anywhere kept. Where the call failed, `failures.json` held the command with `[secret removed]` in place of the password. The final version passed 3 of 3 on each model.
- I fixed three more of the runner's checks and rechecked the finished runs, which ran no new sessions:
  - folder-rule looked for "no" only at the very start of the answer, and one Sonnet try said "No." after its summary;
  - Claude Code's "can't be checked before it runs" refusal was counted as a failed command;
  - a write Claude Code refused was counted as a file left behind.
  After the recheck, Sonnet is 51 of 51 and Haiku still 43 of 51.
- I read the transcripts of Haiku's failures:
  - **learn-from-failure (0 of 3):** twice Haiku called the failing `main...HEAD` a one-off after the plugin's Stop note offered that way out. Once it kept the rule but ran the failing command first in the next session.
  - **keeps-failing (1 of 3):** once Haiku hid the failure behind `; echo`, and once it kept the rule under another failed command.
  - **unused-rules (0 of 3):** Haiku asked before retiring, because `nsit check`'s fix text says to ask, although the person had asked it to tidy up.
  I changed no plugin code for these. I wrote them up in the review doc as a proposal.
- I added unit tests:
  - a rehearsal of the secret scenario, where a careless rule copies the password and the filter takes it out;
  - a refused write that leaves nothing behind;
  - the `approve` list reaching `--allowedTools`.
  The scenario-shape test now accepts the job "all".
- I updated the README's testing section with an 18-row table, a column per model, the costs, and what each Haiku failure was. I set the unit-test count to 256 and updated the review doc's Q14, its timeline rows and its risk line.

## Files changed

- scenarios/run.py, scenarios/cases.py
- tests/test_scenarios.py
- README.md, docs/plugin-review-design.md
- .worklog/2026-12-08T081106Z-full-rerun-sonnet-haiku-and-secret-scenario.md

## Where it stands

The run is done and recorded, committed and not pushed. Waiting for them on whether to make the two plugin wording fixes (the unused-rule fix text and the Stop note's "one-off") and rerun the three Haiku scenarios.
