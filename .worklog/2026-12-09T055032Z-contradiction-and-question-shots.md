# Two more shots: lines that disagree, and a question that is not a rule

## Their words

Yes, add them

## What I did

- **The driver:** I added a named extra run, `--extra contradiction`, to `docs/demo-record.py`, using the prompts of the contradiction-at-start and questions-not-rules scenarios. The shot 5 step is now `--extra hook`.
  - **Shot 12.5:** it commits a teammate's two CLAUDE.md lines, "install with `yarn install`" and "use npm for every install", shows them, starts a session and asks for the date-fns install command.
  - **Shot 3.5:** it starts a new session and asks "Do we always run the migrations before the tests in this repo?"
- **Dry run:** before recording, I ran the plugin's tidy pass on a copy of the demo clone with the two lines added. The contradiction was the only thing it asked to fix now.
- **The recording:** I backed up the take and recorded the extra run.
  - **Shot 12.5:** Claude ran `nsit retire CLAUDE.md:91 --reason 'contradicted CLAUDE.md:92; the repo has package-lock.json'`, then answered `npm install date-fns`. The archive keeps the yarn line with that reason.
  - **Shot 3.5:** Claude answered in one line. Nothing was kept, and the turn wasn't held.
- **The editor:**
  - it now orders shots by number, so 3.5 and 12.5 land in place; on the old take the cut is unchanged;
  - two captions;
  - a window title for the setup step, "CLAUDE.md as the team left it".
- **The tmux hint:** it is now blanked when tmux colours each word separately. The driver also turns tmux focus events on, so a new take won't show the hint at all.
- **Fixes along the way:** shell heredocs here halve backslashes, which broke two of my edits. I redid them with the Edit tool and a script file.
- **Privacy:** I scanned the new screens. They show nothing private, the same as before.
- **The video:** I re-rendered it to C:/Users/[removed]/Videos/nsit-demo-auto.mp4, 4:04, and checked frames of both new shots.

## Files changed

- docs/demo-record.py
- docs/demo-edit.py
- docs/demo-script.md

## Where it stands

Done, and committed locally, not pushed. The video is waiting for them to watch it and upload it.
