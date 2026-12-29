**Their words:**

> Remove them

**What I did:** I took the plugin's two working files, `announce.json` and `lock`, out of PR 12. They were committed by accident in 626c788; the folder is ignored by git. The merge of main was pushed before this, and Linux had passed on it.

**Files changed:** `.claude/never-say-it-twice/.state/announce.json` and `.claude/never-say-it-twice/.state/lock` (no longer in git), and this entry.

**Where it stands:** ready to push. Then CI has to pass on Linux, Windows and macOS before the owner merges.
