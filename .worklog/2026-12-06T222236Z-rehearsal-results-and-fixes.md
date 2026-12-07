# 13-shot rehearsal: results, two prompts fixed

## Their words

(none since the last entry: the rehearsal finished in the background)

## What I did

- **The rehearsal finished:** 18 prompts in 7 `claude -p` sessions on Sonnet, $1.31. These shots did their job as scripted:
  - shot 2: the db reset rule;
  - shot 3: the source reads "the Stripe test key [secret removed]", and Claude left the key out itself;
  - shot 4: the block;
  - shot 5's counting: the person's line adopted, two breaks, then blocked;
  - shot 6: the folder rule and `-- Purpose:`;
  - shot 7's two rules: a task rule on "release", a moment rule on `git push`;
  - shot 8: learn from failure;
  - shot 9: the retire message and `nsit update`;
  - shot 10: said once;
  - shot 11: Prettier replaced by Biome and archived;
  - shot 12: the command that keeps failing kept as a rule, and the unused rule flagged.
- **Two shots didn't show their point, so I changed their prompts:**
  - **Shot 5:** Claude declined the forced install, so the block never showed. The last prompt is now worded like shot 4's override.
  - **Shot 7:** the lint-before-push rule made Claude run lint, then try `npm install`, which in the take's auto mode would install from the network. The moment rule is now "check the current branch before any git push".
- **Re-ran just those sessions,** $0.36:
  - shot 5's forced install was denied with "broken 2 times …, so it is now blocked instead of reminded";
  - shot 7 checked the branch, then pushed to the clone's local origin.
- **Found two smaller things:**
  - Claude again kept the shadcn rule without a pattern, so the guard checked nothing and the commit went through. As decided in Q10, the take runs `nsit enforce` first.
  - Shot 3's `grep` matched Claude's own `sk_test_...` text, so it now searches for a piece of the made-up key.
- **Updated the docs:**
  - `docs/demo-script.md`: the new prompts and every shot's rehearsal notes;
  - `docs/video-guide.md`: shot 7's cut-list row;
  - `docs/demo-video-design.md`: the rehearsal facts, the risks, the order of work, and an open thread.
- **The open thread:** `nsit guard --install` always prints "in CI: --range origin/main...HEAD", which shows on camera in a `master` repo. It can be fixed in the plugin, or cropped in the edit.
- **Cleaned up:** I deleted both rehearsal clones. `./check` has no FAIL, and "no secrets" passes.

## Files changed

- docs/demo-script.md
- docs/demo-video-design.md
- docs/video-guide.md
- this entry

## Where it stands

Done: the script is rehearsed and fixed. Rehearsal total $1.67. Nothing committed. Next is the take itself, which waits for their go-ahead.
