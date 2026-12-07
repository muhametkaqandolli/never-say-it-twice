# The transcript is written

## Their words

Yes, write it

## What I did

- **Worked out what's on screen at each moment** of the picture edit, from its 60 pieces, and read the cut list, the script's draft lines and the design's budgets.
- **Checked three facts before wording them:**
  - the README says Claude Code strips HTML comments, so shot 2 says "a comment Claude never sees";
  - a frame of shot 12 shows r1 unused "in the 37 sessions since" and the command that "failed in 2 sessions";
  - the README gives the results as 50 of 51 on the first run, with the one failure fixed and rerun. Shot 13 keeps the design's "all passing", which matches the overlay, and the transcript notes the full account.
- **Wrote `docs/demo-transcript.md`:**
  - one block per shot, with what's on screen and the line as captions;
  - a table of starts, lengths, budgets and word counts (373 words against about 405);
  - how to say the names for text to speech.
- **Reworded several of the script's draft lines to match this take:**
  - shot 3 no longer claims nothing ever holds a secret;
  - shot 7 says the push rule came up when you asked to push, which the screen doesn't show;
  - shot 12 names all three extensions with the take's numbers.
- **Wrote `make_srt.py` in the `demo-edit` folder.** It builds the SRT from the transcript and checks the shot times against the edit, the budgets, the table's counts and the reading speed. It caught one miscount of mine in the table (shot 2 is 27 words), which I fixed.
- **Wrote the SRT next to the picture edit:** 45 captions; the fastest reads at 13.8 characters a second.
- **Burned a caption preview.** Two-line captions fit the bottom band, clear of the terminal.
- **Updated `docs/demo-video-design.md`:** the transcript is done, and the voice choice is now open and waiting.

## Files changed

- docs/demo-transcript.md (new)
- docs/demo-video-design.md
- this entry
- outside the repo:
  - the SRT and the caption preview, next to the picture edit;
  - `make_srt.py` and a note in the `demo-edit` folder's README

## Where it stands

Done: the transcript and its SRT are written and checked. Nothing is committed. Waiting for them: their own voice or Clipchamp's text to speech.
