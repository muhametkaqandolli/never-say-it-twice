# The picture edit is done

## Their words

Yes, start the edit

try again

## What I did

- **Planned the edit from the take and the cut list:**
  - 60 pieces of the take across shots 2 to 13, each with an in and out time, a length on screen and a crop.
  - Two 8 s placeholder cards for the GitHub opening and end.
  - Shot labels in the top right, like "Job 1 · Remember".
  - I placed each zoom from frames of the take, so the wrong "main" lines in shots 6 and 7 and Claude's closing note in shot 12 stay off screen. I left out the guard's output, with its `origin/main` hint.
- **Built it with ffmpeg-skill's scripts:**
  - each piece cut, cropped and sped up as ProRes;
  - joined and placed at 1600x900 on a dark background, leaving the bottom band free for captions;
  - labels burned in with the one final H.264 encode.
- **The first build came out garbled:** a green field with magenta streaks in every terminal frame. I traced it to the crop. The terminal's left edge is at an odd x (107), and an odd crop offset breaks ProRes 4:2:2. I moved every crop one pixel left, to x=106, and rebuilt the 60 pieces in 3 parallel workers. I hadn't checked the test pieces' frames before the first full build. That cost one rebuild.
- **Checked the result:**
  - `check.py --platform youtube` passes, with two expected warnings: no sound and no subtitles yet;
  - a 12-frame contact sheet;
  - full-size frames of the opening card, the shot 4 deny, the shot 7 push, the shot 12 stopped commit and the end card.

  All clean.
- **Wrote a rebuild note** and copied the edit's scripts to `demo-edit` next to the repo, so Tuesday's GitHub clip swap doesn't depend on a temp folder.
- **Updated `docs/demo-video-design.md`:**
  - the order of work (picture edit done, with its notes);
  - the slot lengths (8 s each);
  - the guard open thread (its line is not on screen).

## Files changed

- docs/demo-video-design.md
- this entry
- outside the repo: the picture edit video, and the new `demo-edit` folder with the scripts and the rebuild note

## Where it stands

Done: the picture edit is 2:56 and checked. Nothing is committed. Next is the transcript, `docs/demo-transcript.md`, timed to the shot starts.
