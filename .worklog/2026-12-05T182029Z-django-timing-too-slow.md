# Django timing: two hooks are too slow on long history

## Their words

(none since the last entry: the Django timing check finished in the background)

## What I did

- I read the Django timing result (35,169 commits, 7,105 files).
- **With no rules kept,** every hook took under 1 second.
- **Loaded,** with a 154-line CLAUDE.md naming 60 live and 40 deleted paths, 3 nested CLAUDE.md files and 12 kept rules:
  - SessionStart took about 27 seconds, against its 15-second timeout;
  - Stop took about 25 seconds, against its 10-second timeout;
  - every other hook stayed under half a second.
- At those times, Claude Code would kill both hooks and drop their output.
- The likely cause is the stale check's git history lookups. Each missing path costs one or more `git log` calls over the whole history, up to 60 per scan. I haven't confirmed the cause or fixed it yet.

## Files changed

- none

## Where it stands

Not finished: their usage limit was reached. This needs a fix before the hand-in. The likely fix is one batched history lookup for all missing paths, plus a time budget for each scan. Then rerun the timing on the copy left in WSL's temp folder. The 12 paid tries are still running in the background.
