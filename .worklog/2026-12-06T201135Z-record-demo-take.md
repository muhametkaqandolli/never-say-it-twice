# Record the demo take

## Their words

> list obs scenes

> Can you record a demo the hackathon demo?

Their answers when I asked them to answer the folder-trust prompt in the demo window, and which font size to use (both chosen from my options):

> Done, I trusted it

> 16 pt: Ctrl+= 4 times (Recommended)

## What I did

- **OBS scenes:** I listed them through the OBS connection: `Browser` and `Terminal`, with `Terminal` live. Nothing was recording or streaming.
- **Before recording:**
  - I read the demo script, the video guide and `docs/demo.sh`.
  - I found OBS's Window Capture pointed at a "Windows PowerShell" window and capturing nothing.
  - I built a fresh demo clone with `demo.sh setup`, in `/tmp/nsit-demo/veturo-app` rather than the home folder, so no username shows on screen.
  - I ran both panes in a tmux session of their own, which I drove from my shell, and showed it in a new Windows Terminal window titled `nsit-demo`.
  - I pointed the Window Capture at that window by title, scaled it to leave the caption band, and checked the frame with an OBS screenshot.
- **They did two things in the demo window:** they answered Claude Code's folder-trust prompt, and they set the font size. I didn't answer the prompt.
- **I rebuilt the clone from scratch, then recorded shots 2 to 9 in one take** (8 min 48 s, 1080p, 30 fps, silent).
  - I pasted the script's prompts word for word and ran the right-pane commands.
  - Claude ran on Sonnet, in auto mode, the session's default. No permission prompt came up.
- **What the plugin did on camera:** every job worked.
  - **The block:** `supabase db reset` was blocked by rule r2.
  - **The folder rules:** r3 (migrations) and r4 (i18n) were kept in `.claude/rules/`, and the new migration got its `-- Purpose:` line.
  - **The failure:** the `main` failure became r5 after the Stop hook held the turn.
  - **The merge and the move:**
    - r4 retired at session start, citing the merge commit;
    - `nsit update` fixed CLAUDE.md:59 after the file moved.
  - **The repeated rule** was kept once, with `nsit move --leave` then `nsit replace`.
  - **`nsit check`** showed the command failing in 2 sessions, kept as r8, and the storybook rule unused for 35 sessions.
  - **The commit guard** stopped the hand edit.
- **Two things differed from the rehearsals:**
  - **No pattern on the shadcn rule:** Claude kept it without an Edit pattern. Before the guard, I ran `nsit enforce r7 --tool Edit --pattern 'src/components/ui/'` in the right pane, as the person, so the commit guard had a rule to check.
  - **The window left full screen:** after the font change, its tab bar showed for the first 2 min 25 s. From shot 4 on, I cropped it off in OBS.
- **After recording:**
  - I checked the file's format and six frames with ffmpeg. The text is sharp, and the frames show no email and no username.
  - I wrote a cut list with each shot's start time beside the repo, outside it.
  - I closed the demo session and its tmux session.

## Files changed

- none in the repo, apart from this entry
- outside the repo: the cut list, and the OBS `Terminal` scene's Window Capture (target window, scale, top crop)

## Where it stands

Done: the terminal take is recorded and checked. Waiting for them to edit it in Clipchamp, using the cut list. The two GitHub clips for shots 1 and 9 are still for Tuesday, once the repo is public.
