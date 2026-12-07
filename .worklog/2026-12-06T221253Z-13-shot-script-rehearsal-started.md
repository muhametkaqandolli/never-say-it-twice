# 13-shot demo script written, rehearsal started

## Their words

> Yes, start

(their answer when I asked whether to update the demo script and setup, then run the rehearsal for about $0.80)

## What I did

- **`docs/demo.sh setup`** now also does three things:
  - adds the house rule against `npm install --force` to the end of CLAUDE.md, in its own commit;
  - adds the Prettier convention the same way;
  - creates a local bare repo next to the clone as its only `origin`.

  I tested it on a throwaway clone:
  - the lines CLAUDE.md:59 and :71 that shots 9 and 10 use are unchanged;
  - `git log origin/master..HEAD` still fails, as shot 12 needs.

  I deleted that clone afterwards.
- **`docs/demo-script.md`** is rewritten for 13 shots in job order:
  - the four new shots, with the scenarios' own prompts;
  - the session plan;
  - the made-up Stripe key, written only as `sk_test_…` so `./check` stays clean;
  - the earlier runs' notes kept for the old shots.
- **`docs/video-guide.md`** has the 13-shot cut list, and a note that the edit is now split between an ffmpeg picture edit and the voice in Clipchamp.
- **`docs/demo-video-design.md`:** I corrected the secret fact.
  - The plugin redacts each prompt when it saves it, so `nsit show` has `[secret removed]` whatever Claude writes.
  - The "Secret filter" line shows only when Claude passes the key itself.
- **Started the rehearsal in the background:** 18 prompts in 7 `claude -p` sessions on Sonnet, on a fresh clone in WSL's `/tmp`. The runner is the 5 Dec one, extended, in my scratch folder. With twice the prompts, it will likely cost about $1.30, more than the $0.80 I said.

## Files changed

- docs/demo.sh
- docs/demo-script.md
- docs/video-guide.md
- docs/demo-video-design.md
- this entry

## Where it stands

Not finished: the rehearsal is running. When it ends, I check each shot against the script and fix what it shows. Nothing committed.
