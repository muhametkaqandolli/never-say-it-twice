# Haiku's baseline long run: 28 of 31

## Their words

> [no new message: the Haiku baseline long run they asked for in Q6 finished]

## What I did

- I read Haiku's first long run on the current code: 28 of 31 checks, 10 rules active, $0.15 (`scenarios/results/long-20261208T115419Z`).
- Its three failures:
  - **"version 1.1.0 and a dated changelog entry":** the changelog is dated 08.12.2026. Sonnet did the same, so on both models the receipt date rule reaches the changelog.
  - **"nothing to tidy at the end":** CLAUDE.md:84, the Supabase migrations line, is flagged as a rule for one folder only. Haiku didn't move it at the tidy-up.
  - **The judge's ratings:**
    - r10 is poor on why, the same unexplained shadcn line as on Sonnet;
    - r5 is mixed on source, because its source reads "the user's instruction in this session (secret omitted)", a paraphrase instead of the person's words.
- I updated the grill page's note with both baselines.
- I changed no plugin code.

## Files changed

- .worklog/2026-12-08T120327Z-haiku-baseline-long-run.md

## Where it stands

Waiting for them to press Finish. Both baselines are in, and their failures go into the plan.
