**Their words:**

Yes, start #203

**What I did:**

- A session they started from my proposal (the flaky secret-leak test) shares the main checkout. So I did this step in its own git worktree, on a new branch `step-7-readme` from step 6, and sent that session a message saying which folder and branch are mine. I don't know whether it has read the message: it was queued.
- I read the whole README (7,508 words) and moved its long sections, word for word, to five new pages:
  - `docs/jobs.md`: the six jobs and the extensions;
  - `docs/reference.md`: files, hooks and every `nsit` command;
  - `docs/security.md`: security;
  - `docs/limits.md`: every limit;
  - `docs/testing.md`: how it was tested.
- On the way I found that drafts (from step 3) were described nowhere, so I added them to job 1, the hooks table, the command list and the `.state/` list. I also fixed text that still described the shared index and patterns built into `guard.py`, which step 6 removed.
- I wrote a new README of 1,268 words (1,139 prose, about five minutes). It covers what the plugin does, install, how it works, an example rule, what it writes and where, five commands, safety, the main limits and the tested numbers from the hand-in, with their date.
- A script checked that every link and anchor resolves. No test depends on the README's text, and `./check` has no FAIL.
- I added what step 7 settled to the design doc, pushed the branch, and opened PR 7 on top of PR 6. PR 6's CI passed, so I moved #202 to done; #203 waits on PR 7's CI. I merged nothing.

**Files changed:**

- `README.md`
- `docs/jobs.md`, `docs/reference.md`, `docs/security.md`, `docs/limits.md`, `docs/testing.md` (new)
- `docs/beat-the-winner-design.md`
- this entry

**Where it stands:**

Done and pushed as PR 7. Its CI was still running when I wrote this. Merging PRs 1 to 7 is theirs.
