# The 13-shot take is recorded

## Their words

Yes, record

## What I did

- **Set up and recorded:**
  - Wrote the 18 prompts to scratch files, with the made-up Stripe key filled in only there. The full key is not in the repo.
  - Started OBS and drove the take through tmux: 7 Claude sessions on Sonnet 5.5 in auto mode, plus the right-pane commands for each shot. No permission prompt came up.
  - The take is 14:28, in the Videos folder as `2026-12-06 23-31-28.mp4`.
- **Shot 2 failed the first time, so I rebuilt the clone and started again:** Claude read "No other changes needed right now" as "change nothing". It didn't keep the rule, even after the plugin's Stop hook asked. On the retake it kept the rule on the first try.
- **Every shot then showed its point:**
  - the db reset blocked from the first try;
  - the key kept out of the rule and its source ("[secret removed]");
  - the person's npm line counted, then blocked after 2 breaks;
  - the folder rules and `-- Purpose:`;
  - the release rule brought up by "release";
  - learned from failure, with the master rule;
  - the i18n rule retired by the merge, and CLAUDE.md:59 updated after the move;
  - the shadcn rule kept once;
  - Prettier replaced by Biome;
  - the command that failed in 2 sessions kept as a rule, and the unused rule flagged;
  - the commit guard stopping a hand edit, after `nsit enforce` (planned, since Claude again gave the rule no pattern).
- **Weak spots the edit has to handle:**
  - Claude says the main branch is "main" in shots 6 and 7. Those lines get cut.
  - The push rule came up as hook context, which the screen doesn't show, so a caption has to say it.
  - In shot 12, Claude added a note that keeping the rule went against "don't change any code". That gets cut.
  - In shot 6, one right-pane command failed because of how I passed it through WSL. I re-ran it, and the edit uses the re-run.
- **Checked six frames:** the framing is right, the text is readable, and the caption band is empty.
- **Wrote the cut list** with times and edit notes, next to the repo as `demo-take-2026-12-06-13shot-cut-list.md`.
- **Cleaned up:**
  - ended the tmux session, which closed the demo window;
  - deleted the Windows Terminal fragment profile and its empty folder;
  - checked that the terminal settings file's hash is unchanged.

  The demo clone is still in WSL's `/tmp`.
- Marked the take as done in `docs/demo-video-design.md`'s order of work, with the retake and the cuts.

## Files changed

- docs/demo-video-design.md
- this entry
- outside the repo: the new cut list and the recording

## Where it stands

Done: the take is recorded and checked, and the cut list is written. Nothing is committed. Next is the ffmpeg picture edit, then the transcript.
