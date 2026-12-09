# Thumbnail and resolution checked

## Their words

Thumbnail uploaded, check it. 
also, can you check the video resolution? I want it to look good.

## What I did

- The person uploaded the thumbnail themselves. I reloaded the video's YouTube Studio page and saw it in place: the "Tell Claude once." card shows on the video and in the side panel, and Studio lists it as "Uploaded thumbnail".
- The description box had a red outline. I checked it: the only message there is YouTube's note that links become clickable after a one-off verification. The text was saved as written, 1365 of 5000 characters.
- I read the uploaded file with ffprobe: 1920x1080, 30 fps, H.264 High, 4:04.
- In a new Chrome tab, I opened the video's watch page while signed in, muted it, and played it at 1080p from about 1:35. YouTube already serves 1080p, 720p, 480p, 360p, 240p and 144p, and the 1080p stream is H.264 at 1920x1080, 30 fps. I zoomed in on the terminal text, and it's sharp.
- I set the player back to auto quality, unmuted it, and closed that tab. The Studio tab stays open.
- I changed nothing on the video, and it's still Private.

## Files changed

- `.worklog/2026-12-09T085614Z-thumbnail-and-resolution.md` (this entry)

## Where it stands

Done. The video's details are finished. Near 11:30 CET, the video goes Unlisted and the repo goes public, on the person's OK.
