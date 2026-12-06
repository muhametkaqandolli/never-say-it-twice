# Check the OBS test clip

## Their words

> @"[removed]\Videos\2026-12-06 19-45-39.mp4"
> Here is the test video (throwaway clip).

## What I did

- **I checked the clip against the video guide's dry-run list.** No video tools are installed, and I didn't download any. I read the file's format with a short stdlib Python script, and played a scratch copy in the built-in browser on localhost to measure its frames.
- **The format is right:**
  - an MP4 that OBS closed cleanly;
  - H.264 at 1920x1080 and 30 fps, 49 seconds;
  - an audio track that is silent, as expected with both sources disabled.
- **The picture is one still frame for all 49 seconds.**
  - It shows a Windows Terminal window with one tab and nothing in it: no prompt, no `ls` and no `shot 2` banner.
  - The tab title shows a home path (`C:\Users\[removed]\AppData\Lo…`), and its icon is the plain console one, not Ubuntu's.
  - The window wasn't in full screen: the tab bar and a minimize button show.
  - It fills the frame edge to edge, so the 1920x960 transform that leaves the caption band probably wasn't applied. The band can't be seen anyway, because it is the same colour as the terminal by design.
  - The tab title is sharp at full size, and there's no mouse cursor.
- **My reading:** OBS most likely captured a different Windows Terminal window, one a program from AppData\Local opened, not the Ubuntu window that was typed in.
- I stopped the local server and deleted the scratch copy of the clip. The original in their Videos folder is untouched.

## Files changed

- none

## Where it stands

Waiting for them: re-pick the window in OBS, check that the preview updates as they type, and record the dry run again.
