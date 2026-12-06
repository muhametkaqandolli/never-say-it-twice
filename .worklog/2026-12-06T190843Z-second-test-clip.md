# Check the second test clip

## Their words

> @"[removed]\Downloads\never-twice-test.mp4"
> Wait, I sent the wrong video.
> What about this one?

## What I did

- **I checked the second file the same way:** its format with the stdlib script, and its frames and sound in the built-in browser, from a scratch copy served on localhost.
- **It's the Clipchamp export of the first recording,** with a voice track added:
  - H.264 at 1920x1080 and 30 fps, 39 seconds. That is 10 seconds shorter than the take, so the cut or the speed-up worked.
  - The picture is the same still frame: an empty terminal with a home path in the tab title. Nothing changes at full resolution in any second.
  - There are no captions anywhere in the picture.
- **The voice:**
  - it runs from about 2 to 34 seconds, the same on both channels;
  - it peaks at -3.2 dBFS, so no clipping;
  - speech is around -26 dBFS, on the quiet side, with pauses near -41 dBFS.
- I stopped the server and deleted the scratch copy. Their file in Downloads is untouched.

## Files changed

- none

## Where it stands

Waiting for them. The capture still needs fixing (re-pick the window in OBS) and the dry run needs recording again. In the next Clipchamp try, the captions should show in the preview before export.
