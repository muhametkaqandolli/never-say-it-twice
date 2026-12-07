**Their words:**

> [grill page send #1: Q1 accepted (A, skip only a plain nsit call, checked by the same parser the auto-allow uses); Q2 accepted (A, B and C: catch more secret formats, keep no raw prompt past its session, and a secret test scenario)]

**What I did:**

- I recorded both answers on the grill page.
- I profiled the hooks in the throwaway repo: on this Windows machine, starting Python takes about 0.18 s, importing the plugin's modules about 0.21 s, and the hook's own work about 1 ms.
- I published round 2 with three questions: how far to trust the plugin's own `nsit` calls (plan mode, and text that tells Claude to keep a rule), what to do about hook speed, and whether to add a fourth extension for the tie-break.

**Files changed:** none in the plugin; this log entry only.

**Where it stands:** waiting for them: round 2 is on the grill page, and Q3 (what to ask Proxify) is still open. Nothing is fixed yet; the fixes come after the grill.
