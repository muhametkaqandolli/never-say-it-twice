# Compared a rival entry, then made the repo public

## Their words

Is this better than ours? https://github.com/bruce-forte/facts

Yes, make it public

## What I did

- I read the other entry's README, its file list and its commits, and counted its code and tests from a shallow clone. I ran none of its code.
- I told them it is a close rival, not a better one. Both cover the six jobs with standard-library Python and no model or network calls, and both have about 300 tests. Ours also reads the instruction files people already wrote, splits shell commands before blocking, catches failures hidden in a chain, and has the commit guard, CI and a video. Theirs checks a saved quote against what the person typed, and lets only the person lift a block. I advised against changing code this close to the deadline.
- I pointed out that our repo was still private 20 minutes before the 12:00 CET deadline. They said yes, and I made `muhametkaqandolli/never-say-it-twice` public with `gh repo edit`.
- I checked it signed out: the repo page, `.claude-plugin/marketplace.json` and `solution/.claude-plugin/plugin.json` all load, and `git ls-remote` works without credentials. The tests workflow passed on the last pushed commit.
- I did not install the plugin from the public URL. Three work-log commits, and this entry, are not pushed yet.

## Files changed

- `.worklog/2026-12-09T104400Z-compared-rival-repo-made-public.md` (this entry)

## Where it stands

The repo is public. Still to do before 12:00 CET: push the work-log commits, and they send the submission form.
