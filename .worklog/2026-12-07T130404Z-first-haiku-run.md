**Their words:**

> Yes, run on Haiku

**What I did:**

- I ran all 17 scenarios once on Haiku in WSL, with the new runner that approves nothing in advance, on a checkout of the practice repo at the scenarios' commit. 13 of 17 passed, for $0.12 in total. Every hook-driven check passed.
- I read the transcripts of the four failures:
  - **tidy-on-request** and **block-after-breaks:** Haiku asked for help (`nsit --help`, `nsit add --help`, bare `nsit`) and guessed flags that don't exist (`--reason`, `--where`). None of these counted as the plugin's own call, so each waited for an approval nobody gave, and Haiku never learned the flags. In tidy-on-request it then tried to edit CLAUDE.md by hand, which was refused too.
  - **block-after-breaks** also: Haiku counted its first break against `CLAUDE.md:1`, which is a heading, and the CLI adopted the heading as a rule. Later it counted the break on the right line but added no pattern, so the rule never came to block; it offered to add one instead of adding it.
  - **keeps-failing:** in session 1 the plugin's note fired and held the turn, and Haiku judged the missing remote a one-off and kept nothing. In session 2 it chained the failing `git log` with `;`, so the call reported success and the failure hook never saw the repeat.
  - **end-in-words:** every rule check passed. Only the clean-up check failed, because Haiku also registered the new edge function in `supabase/config.toml`.
- The chained-call refusal fired 7 times in 6 scenarios. Each time Haiku's next `nsit` call was a plain one. 6 `nsit` calls still waited for an approval, in 4 scenarios, all help requests or made-up flags. The other 18 calls that waited were the tasks' own commands (`npm install`, `git fetch`).
- I recorded Proxify's model answer and these results in the review doc (Q14 now covers Haiku instead of Opus; Tuesday's rerun adds Haiku).
- I committed the doc with this entry and the two entries before it. Nothing is pushed.

**Files changed:** `docs/plugin-review-design.md`; work-log entries `2026-12-07T123637Z-pushed-approval-fixes-ci-green.md`, `2026-12-07T125609Z-proxify-model-haiku-to-sonnet.md` and this one.

**Where it stands:** the run is done. Waiting for them: whether to fix what it found now (help and flag errors that run without an approval, refusing a heading as a rule's line, a clearer next step after a break with no pattern, and the scenario's clean-up check).
