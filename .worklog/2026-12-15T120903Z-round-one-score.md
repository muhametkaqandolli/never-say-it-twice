**Their words:**

None. A background job finished: round one.

**What I did:**

- Round one finished: 18 blind scenarios × 3 opponents, one try each on Sonnet, $6.81. I ran the blind judge on the 5 scenarios that need one ($0.18) and saved the score.
- Score before any fix:
  - ours 9/18, Precedent 11/18, no plugin 4/18;
  - we lose jobs 1, 3 and 5 by one scenario each, tie jobs 2 and 4, and win job 6.
- Spent: $8.17 of $25.
- I committed the score before touching the plugin, and pushed it to pull request 2.
- I read our failures. Six of the nine come from one gap: our plugin doesn't notice a lasting rule said in ordinary words, so it stays silent:
  - j1-a: a decision's reason was lost;
  - j1-b: a folder to leave alone was missed;
  - j2-c: "stay off the stream exporter for now" was missed;
  - j3-a: a step before migrations wasn't shown;
  - j5-a: an outdated CLAUDE.md line wasn't replaced;
  - j5-b: a "2 spaces" rule wasn't kept.
- Three scenarios fail for every opponent, so they don't change the comparison. j2-c's check also counted a code comment that mentions the stream exporter, which is fragile.
- I put the score and the diagnosis in pull request 2's description and updated the board.

**Files changed:** `scenarios/h2h/scores/20261215T115401Z.md`, `scenarios/h2h/spend.jsonl`.

**Where it stands:** step 2 is done and waits for their merge, after pull request 1. Step 3 (plugin fixes, starting with rule capture) has not started.
