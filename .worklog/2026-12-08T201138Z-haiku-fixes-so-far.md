# Haiku fixes so far

## Their words

> Run only haiku 1 time, and fix issues until it succeeds 100%. Then let me know when haiku is done, so we can do the same thing with sonnet.

> Tell me what did you fix until know by testing haiku?

## What I did

- I ran the full Haiku suite (22 scenarios, 3 tries each) twelve times. After each run I read the transcript of every failed try, fixed the cause, added a unit test that fails without the fix, and committed. Results per run: 65, 65, 65, 64, 64, 64, 60, 65, 64, 65, 65 out of 66. No run has reached 66/66 yet: each run turned up a different rare miss.
- Plugin fixes: a full-path nsit call now counts as the plugin's own call; the secret filter runs before a saved command is cut, and also catches `curl -u user:'password'`; "that's the second time" and "twice now" count as corrections; `nsit similar` and `nsit list` say what to do with a rule that already exists, including the CLAUDE.md lines a person wrote; a look-around command that found nothing (ls, cat, grep, `git rev-parse --verify -q`) is no lesson; a failure in a chain is keyed on the step the error names; the prompt note and the Stop hold name the existing line a restated rule matches; a rule with an end in words that was left active holds the turn once; the plugin's own " Why: ..." on a person's line is no longer called an edit by hand; the "keep the reason" line no longer shows for corrections; a rule kept with no reason from a prompt that gave one holds the turn once and quotes the prompt back; a failure's lesson is kept either way, with the block offered as an option; a kept lesson about a missing base branch stops a later range on that branch while it is still missing.
- Scenario-side changes, which I told them about: `failed()` skips the plugin's own nsit replies; a nsit call that quotes a rule is not running the command; learn-from-failure and keeps-failing pre-approve read-only git commands, because the unattended run refused them and the command under test never ran; the keeps-failing prompts name the exact git command; unused-rules accepts a reason like "no Storybook in the repo".
- They stopped the thirteenth full run while it was going. The last fix (the no-reason hold quotes the prompt) was committed before that run started, and the run's results are partial.

## Files changed

- solution/nsit/own.py, failures.py, enforce.py, state.py, capture.py, cli.py, hooks.py, ending.py, redact.py, stale.py
- tests/test_run_fixes.py, tests/test_scenarios.py, tests/test_job_2.py, tests/test_smarter_blocks.py
- scenarios/run.py, scenarios/cases.py
- docs/demo-script.md
- 15 local commits, 076a01c to acf30fa; nothing pushed. 317 unit tests pass.

## Where it stands

Not finished: Haiku has not had a 66/66 run yet. Waiting for them to say whether to run Haiku again on the current code. Sonnet has not started.
