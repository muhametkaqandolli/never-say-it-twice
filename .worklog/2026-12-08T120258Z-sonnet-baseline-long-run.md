# Sonnet's baseline long run: 28 of 31

## Their words

> [no new message: the Sonnet baseline long run they asked for in Q6 finished]

## What I did

- I read the result of the Sonnet long run on the current code: 28 of 31 checks, 10 rules active, $2.05 (`scenarios/results/long-20261208T115424Z`).
- I looked into the three failures:
  - **"the receipt date helper writes dd.MM.yyyy":** the helper is right. The check found `toLocaleDateString` in a code comment that says never to use it. That's a bug in the check.
  - **"version 1.1.0 and a dated changelog entry":** Sonnet dated the changelog 08.12.2026. It applied the receipt date rule, kept project-wide in CLAUDE.md, to the changelog too. The rule's scope or wording is too broad.
  - **The judge rated r10 poor on why and mixed on source.** r10 is a person's CLAUDE.md line ("do not modify `src/components/ui/`"). It got an id when a correction counted a break on it, but no reason was added.
- I put these findings in the grill page's note. They go into the plan.
- I changed no plugin code.

## Files changed

- .worklog/2026-12-08T120258Z-sonnet-baseline-long-run.md

## Where it stands

Waiting for them to press Finish. Haiku's baseline long run is still running.
