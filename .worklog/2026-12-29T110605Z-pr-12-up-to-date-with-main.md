**Their words:**

> Set it up

> Rerun it

> Update it

**What I did:** I made a fresh clone of this repo as the one place to work from now on. I restarted the two cancelled macOS checks of PR 12; they were still queued when I last looked. Then I merged the latest main into the PR's branch, without conflicts. The full unit tests pass on Windows (497, one skipped), and so do the repo's own rules and `./check` (two warnings, no fail). I read the three open review comments: each has a reply saying it was fixed in 626c788.

**Files changed:** only what the merge brought in, and this entry.

**Where it stands:** ready to push, so that CI tests the PR together with today's main. Merging the PR waits for the owner.
