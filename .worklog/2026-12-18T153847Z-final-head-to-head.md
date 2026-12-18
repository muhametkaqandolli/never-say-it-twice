**Their words:**

Yes, start #198

continue

**What I did:**

- I measured the real costs first. One Sonnet try for all three opponents had cost $6.81, so the plan's "$11 for three tries on Sonnet and Haiku" was too low. I planned within the limit instead: Sonnet one try, Haiku three tries.
- On a new branch, step 8, I made the head-to-head runner stop starting tries once $24 is spent. It plays each scenario-try for every opponent or for none. I added two tests, and set the cost estimates to the measured ones.
- In Ubuntu I cloned the branch and checked that Precedent was still at its pinned commit, with no changes. I ran round one's set again:
  - Sonnet, one try: ours 14 of 18, Precedent 10, no plugin 4.
  - Haiku, three tries: ours 45 of 54, Precedent 27, no plugin 12.
- The step 3 log showed that we had fixed our own failures in that set, so it was no longer blind for us. I had six blind writers write a fresh set ($0.67). Nobody read it before scoring. The safety check held back two of its scenarios for every opponent.
- Fresh set, Haiku, two tries: ours 18 of 32, Precedent 13, no plugin 7. We win jobs 2, 3, 5 and 6, tie job 4 (everyone 0), and lose job 1 by one try. So the goal of winning or tying all six is not met.
- After scoring I read the misses:
  - Job 1 was lost because Claude didn't say who asked for the rule. We keep that in a comment Claude Code strips.
  - j5-b fails because our readable id in that comment repeats the word the check counts.
  - I left every check as written.
- Our draft check on Precedent's own labelled prompt sets: 40 of 40 rules and 0 of 30 one-offs. I labelled it not blind, because step 3 was built against those sets.
- The computer slept while the blind writers ran, so they finished the next day.
- I wrote the results into the README, `docs/testing.md`, `docs/limits.md` and the design doc, and opened pull request 8. PR 7's CI passed, so #203 is done. #198 waits for CI and the merges. I added #205 (job 1: who asked) and #206 (ids in comments). I updated my memory note on lessons against the winner.
- Cost: $12.08, about $1 more than the $11 I said, because of the fresh set. The head-to-head total is $24.42 of the $25 limit.

**Files changed:**

- `scenarios/h2h/run.py`, `tests/test_h2h.py`
- `scenarios/h2h/sets/20261217T171457Z/` (new)
- `scenarios/h2h/scores/20261217T080020Z.md`, `20261217T163020Z.md`, `20261218T151015Z.md` (new)
- `scenarios/h2h/spend.jsonl`
- `README.md`, `docs/testing.md`, `docs/limits.md`, `docs/beat-the-winner-design.md`
- this entry

**Where it stands:**

Done and pushed as PR 8, with CI still running when I wrote this. Job 1 is still lost on the blind set. A live rerun after a fix would go over the $25 limit, so it waits for their yes. Merging is theirs.
