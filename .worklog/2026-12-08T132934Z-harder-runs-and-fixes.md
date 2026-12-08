# Harder scenarios run on both models; fixes for what they found

## Their words

> I hit my usage limit while you were working, but it has reset now. Please continue from where you left off.

> continue

## What I did

- I fixed the two scenario tests that the new scenarios broke. I added tests for the reworded tries, for Stop holds in the stream and for question prompts. Then I committed the harder scenarios (fa7095e).
- I found that the runner never saw a Stop hold, because `claude -p` only streams hook events with `--include-hook-events`. I added the flag.
- I ran four runs at once:
  - Haiku full run: 57 of 66;
  - Sonnet full run: 58 of 66;
  - a long run on each model.
- The long runs passed every check they got to. Their last sessions and the judge hit the account's 5-hour usage limit, which resets at 19:00 CET. That limit stops every model run until then.
- From the transcripts, I fixed the plugin:
  - "never mind" and the plugin's own name no longer read as a rule;
  - a request to tidy CLAUDE.md points at `nsit check`;
  - the notes say a saved prompt passes the secret filter first. Haiku had refused to keep a rule because the prompt held a password;
  - searching a folder brings up the rules for files inside it;
  - a failure met while looking into a repeated failure points back to the repeated one.
- I fixed three scenario checks or prompts. A failure hidden by `; echo` counts as a failure, and a replaced rule isn't a second copy. Hidden-failure's first prompt now asks for the answer, so there is a fix to find.
- Rechecking the saved results with the corrected checks moved end-on-merge to 3/3 and keeps-failing to 2/3. 294 unit tests pass. I committed this as 9f39697.
- I updated the README and the demo script, then committed them as 6ccac22.
  - The README describes the new behaviour.
  - The demo script gained shot 5 "Job 6 · Smarter blocks". Shot 9 became "Job 4 · A hidden failure", whose next try is blocked. `nsit report` joined shot 13, and the script now has the edit plan.
- I edited the plugin while the Haiku long run was still going, so its last sessions mixed old and new code.

## Files changed

- scenarios/run.py, scenarios/cases.py
- solution/nsit/capture.py, solution/nsit/hooks.py, solution/nsit/triggers.py, solution/nsit/failures.py
- tests/test_scenarios.py, tests/test_haiku_fixes.py, tests/test_run_fixes.py
- README.md, docs/demo-script.md, docs/demo.sh

## Where it stands

Not finished. The fixes haven't run on a model yet: the usage limit blocks runs until 19:00 CET, after the plan's 18:00 cut. I'm waiting for them to say whether the cut and the freeze move. Nothing is pushed.
