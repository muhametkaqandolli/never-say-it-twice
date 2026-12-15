**Their words:**

(On the question page, send 9) Pressed Finish.

**What I did:**

- I wrote the design doc `docs/beat-the-winner-design.md` from all 18 answers. It has:
  - a summary, the terms, and why we lost;
  - three locked decisions with their ratings: the hook writes draft rules, an unconfirmed draft stays only when its words leave no doubt, and each rule gets its own file with a readable name;
  - every other choice, the facts I checked, the risks, what was put off, and what is still open.
- While writing it, I found one gap and put it under Risks with my estimate. The budget question counted two opponents, but the scoring question added a third (no plugin). Precedent and no plugin need to run only in the first round and the final, so the total stays near $23, under the $25 stop.
- I marked the grill finished on the page and stopped the page server I had started.
- No plugin code was changed, and nothing was committed or pushed.

**Files changed:** `docs/beat-the-winner-design.md` (new), and this log entry.

**Where it stands:** the interview and the design doc are done. Building has not started. The first steps are tagging the hand-in version, putting today's two fixes on their own branch, and building the blind-test tool.
