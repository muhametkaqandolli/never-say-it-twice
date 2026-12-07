# Clipchamp's voice chosen; the paste-ready sheet

## Their words

Clipchamp's voice

## What I did

- **Checked Clipchamp's help pages** for text to speech and export:
  - text to speech is free, with pace and pitch settings;
  - a premium feature is marked with a diamond and can't be exported on the free plan;
  - audio-only export exists, but only for projects that contain nothing but audio.
- **Chose to use only the sound of Clipchamp's export.** I'll lay it under the picture edit with ffmpeg, so Clipchamp's encode of the picture never reaches the video. That removes the design's "encoding twice" risk, and Tuesday's GitHub clip swap no longer needs Clipchamp.
- **Found that the word budgets counted names as one word,** but text to speech says CLAUDE.md as four. At about 2.5 words a second, shots 1, 4, 5 and 10 would have run to the end of their slots or past them. I shortened those lines, plus one word in shot 9, and made `make_srt.py` count words as they're said and check that each line ends before its shot. All 13 fit now; the tightest is shot 4, at about 10.8 s in 11.7 s.
- **Made `make_srt.py` generate `clipchamp-voice.md`** in the `demo-edit` folder:
  - the steps;
  - each shot's start and "ends by" time;
  - the text to paste, with the names written as they're said.
- **Rebuilt the SRT (44 captions)** and started a new burn of the caption preview.
- **Updated `docs/demo-video-design.md`:**
  - the voice decision;
  - the Clipchamp and Tuesday steps;
  - the risks;
  - how words are counted;
  - the empty Deferred section.

  I also updated the transcript's word table and its note on the sheet.

## Files changed

- docs/demo-transcript.md
- docs/demo-video-design.md
- this entry
- outside the repo:
  - `make_srt.py`, the new `clipchamp-voice.md` and the README in the `demo-edit` folder;
  - the SRT and the caption preview next to the picture edit

## Where it stands

Waiting for them: they add the voice in Clipchamp with the sheet and export it. Then I lay the sound under the picture and burn the captions. Nothing is committed.
