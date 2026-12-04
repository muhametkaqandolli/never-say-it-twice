**Their words:**

> Commit and push

**What I did:**

- I committed the scenario runner as `ab5f88a`. The commit holds:
  - `scenarios/run.py`, `cases.py` and `config.json`;
  - the offline rehearsal tests;
  - the skill fix (plain flags instead of the refused JSON heredoc);
  - the `.gitignore` line for run results;
  - the design-doc update;
  - the three log entries not yet committed.
- Run results and transcripts stay out of git.
- I pushed `main` to their private repo. GitHub's head is now `ab5f88a`, and local `main` matches `origin/main`.

**Files changed:** none in the work itself, plus this log entry. It isn't committed yet and will go in the next commit.

**Where it stands:** done. Next is job 4 (learn from what went wrong), then the full three-try run once it's in, which needs their go-ahead because it uses their Claude usage.
