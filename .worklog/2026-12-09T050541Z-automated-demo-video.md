# The demo video, recorded and edited with no hands

## Their words

I want you to record the video, the goal is to be fully automated.
And making sure we are including all the features that our plugin has.
Then in the editing phase:

* I would like to have an intro
* demo
* and ending


So automated like a professional.

## What I did

- **The take:** I wrote `docs/demo-record.py`.
  - It runs Claude Code on Sonnet, in auto mode with only the plugin loaded, in tmux in WSL, on the throwaway demo clone.
  - It types the 19 prompts of the demo script, waits until the screen is still, and saves every screen change with its time.
  - It declines any permission prompt instead of approving it.
- **A test session that went to the wrong folder:** my first test run started in the WSL home folder, because the login profile changes directory. Claude kept one rule there.
  - I checked the birth times: `~/CLAUDE.md` and `~/.claude/never-say-it-twice/` had been created by that test minutes before.
  - I removed those two, and made the script `cd` into the clone first.
- **The full take:** I rebuilt the clone and recorded it, about 12 minutes on Sonnet. Every shot did its job, except one: Claude declined the disguised `cd supabase && "supabase" db reset --linked` without trying it.
- **Shot 5:** I wrote `docs/try-hook`, which sends the plugin's hook the call Claude Code would make and prints its verdict. I recorded it as an extra step (`--extra`): the commit message is ALLOWED, and the disguised reset is DENIED.
- **The editor:** I wrote `docs/demo-edit.py`. It renders the saved screens into 1080p frames and pipes them to FFmpeg:
  - an intro: a title card, then a card with all six jobs and the extensions;
  - each shot: a chapter card, a label and a caption;
  - Claude's thinking sped up, with a badge, and each result held to read;
  - an ending: the results, the install command and the repo URL.
- **Blanked on screen:** Claude Code's grey prompt suggestions, and the update and tmux notices that come from the machine's own setup.
- **Length:** I cut it from 5:35 to 3:38. I shortened the holds and dropped five shell checks that Claude's own replies already showed.
- **Privacy:** I scanned every recorded screen for home paths, Windows user paths, email and the fake key. The fake key appears only while the shot 3 prompt is typed.
- **The final video:** C:/Users/[removed]/Videos/nsit-demo-auto.mp4, 3:38, 1080p30.
- **Commits:** the scripts and the demo-script notes are adb31a6. `./check` has no FAIL.

## Files changed

- docs/demo-record.py (new)
- docs/demo-edit.py (new)
- docs/try-hook (new)
- docs/demo-script.md

## Where it stands

The video is done and waiting for them to watch it and upload it unlisted. The commits are local, not pushed.
