# Recording and editing the demo video

[`demo-script.md`](demo-script.md) says what to show. This guide covers how to record it with OBS Studio, how to edit it in Clipchamp, and how to upload it. The choices behind it are in [`hand-in-strategy-design.md`](hand-in-strategy-design.md):
- one continuous take;
- voice-over with captions;
- real GitHub screens at the start and end;
- a headset mic.

Time to plan for:

| Step | Time |
|---|---|
| Setup and the dry run, the first time | 1 hour |
| The take, with a retake if one is needed | 1 hour |
| The edit | 2 to 3 hours |

## What you need

- **OBS Studio** 30.2 or later (obsproject.com, free). 30.2 added the Hybrid MP4 format.
- **Clipchamp**, which comes with Windows 11. The free plan exports 1080p without a watermark. Stock items marked as premium add one, so leave those out.
- **A headset or USB microphone.** A laptop's built-in mic picks up the room.
- **Windows Terminal with WSL Ubuntu**, as in the demo script.
- **A private browser window** (InPrivate in Edge, Incognito in Chrome) for the GitHub shots. Signed out, it shows no avatar and no private repos.

## 1. Set up once

### OBS

1. **Settings → Video:**
   - Base (Canvas) Resolution `1920x1080`;
   - Output (Scaled) Resolution `1920x1080`;
   - Common FPS Values `30`.
2. **Settings → Output**, Simple mode:
   - Recording Path: a folder outside this repo, such as `Videos\nsit-demo`;
   - Recording Quality: "High Quality, Medium File Size";
   - Recording Format: **Hybrid MP4**;
   - Video Encoder: a hardware one (NVENC, QuickSync or AMF) if it's listed, otherwise x264.

   On an OBS older than 30.2, record MKV. Then convert it with **File → Remux Recordings** to MP4 before Clipchamp.
3. **Settings → Audio:** set both Desktop Audio and Mic/Auxiliary Audio to **Disabled**. The take is silent, so no keyboard noise or notification sound gets in, and the voice is added in Clipchamp.
4. **A scene called `Terminal`,** with two sources added in this order:
   - **Color Source `Background`:**
     - 1920x1080;
     - the terminal's background colour, `#0C0C0C` for the default Campbell scheme. That way the frame and the terminal blend.
   - **Window Capture `Terminal`:**
     - Window: Windows Terminal;
     - Capture Method: "Windows 10 (1903 and up)";
     - untick **Capture Cursor**, since the demo is keyboard only;
     - right-click it, then **Transform → Edit Transform**:
       - Position `0, 0`;
       - Bounding Box Type "Scale to inner bounds";
       - Bounding Box Size `1920 x 960`;
       - Alignment in Bounding Box "Center".

     That leaves a 120-pixel band at the bottom, where the captions go, so they never cover Claude's input box. If the capture goes black when the window title changes, set Window Match Priority to "Match title, otherwise find window of same executable".
5. **A scene called `Browser`:**
   - the same Background, plus a Window Capture of the private browser window;
   - the same Edit Transform;
   - Capture Cursor ticked.

Window Capture records only that window. Clicking Start Recording in OBS, then switching to the terminal, never shows in the video.

### Windows and the terminal

- **Turn on Do not disturb:** Settings → System → Notifications.
- **Windows Terminal: Settings → Ubuntu profile → Appearance.** Font size **18**, and keep the colour scheme.
- **Close every other tab,** then press **F11** for full screen. The tab bar shows other tabs' titles, and full screen hides it.
- **Split into two panes:**
  - Alt+Shift+D splits the window;
  - Alt+Shift+Left or Right resizes, so Claude's pane (left) is about 60% of the width.
- **Run these in both panes.** They keep your user and machine name off screen, give the right pane `nsit`, and add the shot banner:

  ```bash
  PS1='\W \$ '
  alias nsit="sh /mnt/c/proxify-hackathon/never-say-it-twice-starter/solution/bin/nsit"
  shot() { clear; printf '\n\n\n          ===  SHOT %s  ===\n' "$1"; sleep 2; clear; }
  ```

  `shot 4` shows a big banner for two seconds, then clears it. In the edit, the banners are easy to spot while scrolling through the take, and each shot starts on a clean pane.
- **Claude Code's welcome box** shows the working folder, with your home path in it. It's cut in the edit. The one exception is shot 6, which needs the plugin's message at session start: zoom in on that message, below the box.

## 2. A five-minute dry run, before the take

This is the first time with both tools, so try every step once on a throwaway clip:

1. **Record about 30 seconds in OBS:** run `ls`, then `shot 2`. Stop.
2. **Check the file:**
   - it's an MP4;
   - the text is sharp;
   - there's a dark band at the bottom;
   - there's no mouse cursor.
3. **In Clipchamp, start a new video and drag the file in. Then try each step:**
   - split it (**S**);
   - speed one piece to 4x;
   - record one sentence through the headset;
   - turn on noise suppression;
   - turn on auto captions;
   - export at 1080p.
4. **Watch the export on your phone.** If the terminal text is hard to read there, raise the font size to 20 and record the dry run again.
5. **Delete the dry-run project.**

## 3. The take

1. **The evening before:** rehearse the script with `claude -p`, as on 5 Dec. Any fix since then can change what Claude says on camera. Claude can run this rehearsal for you, for about $0.60.
2. **Build a fresh demo clone** (demo script, step 1). Set up the two panes, as above.
3. **In OBS, select the `Terminal` scene and click Start Recording.**
4. **For each shot:**
   - run `shot N` in the right pane;
   - do the shot as the demo script says, pasting the prompts rather than typing them;
   - **after each result, keep your hands off for three seconds.** That gives the edit a still frame to hold while your voice line finishes.
5. **Don't talk, and don't mind the waits.** Both are handled in the edit.
6. **If something goes wrong:**
   - **Claude words something differently but the plugin did its job:** carry on.
   - **The plugin didn't do its job** (no rule kept, no block, no retire message): stop recording, rebuild the clone, and start again from shot 2. Each shot depends on the ones before it.
7. **Shot 9's `nsit list` is the last thing in the take.** Stop recording after it.

**Shots 1 and 9 on GitHub, on Tuesday, once the repo is public:**
- open the repo in the private browser window at 125% zoom;
- select the `Browser` scene;
- record two short clips:
  - **opening:** the repo page, scrolling slowly down to the install command;
  - **closing:** the README's install section, held for eight seconds.

## 4. The edit in Clipchamp

**Changed on 6 Dec** ([`demo-video-design.md`](demo-video-design.md)): the work is now split.
1. **Claude makes the picture edit** with ffmpeg-skill: the cuts, speed, zooms and shot labels in steps 2 to 5 below. Claude also writes the transcript, timed to it.
2. **In Clipchamp you add the voice** (step 6, or Clipchamp's text to speech, one clip per shot) and export.
3. **Claude then burns in the captions** from the transcript, instead of step 7.

There's no music (step 9). The steps below still describe the by-hand way, if you'd rather do it all in Clipchamp.

Work through the steps in this order. Each step builds on the one before.

1. **Import.** Drag the take into **Your media** (later, the two GitHub clips too), then drag the take onto the timeline.
2. **Rough cut.**
   - Scroll to each SHOT banner.
   - Press **S** at the start and end of the useful part, and delete what's between (select it, then **Delete**).
   - Close each gap: drag the next piece left until it touches, or click the bin icon if Clipchamp shows one on the gap.
   - Cut every welcome box, every banner, and every wait with nothing new on screen.
3. **Speed.** Select a piece, then use the **Speed** tab in the panel on the right:

   | What's on screen | Speed |
   |---|---|
   | Pasting, scrolling, Claude reading files | 4x to 8x |
   | Long waits that are still worth seeing | up to 16x |
   | What the shot is about | 1x |

4. **Zooms.** Clipchamp has no animated zoom, so use a jump zoom:
   - split around the moment;
   - select that piece;
   - drag its corner handle outwards in the preview until the important lines fill the frame;
   - drag it into place.

   Keep each one at least three seconds at 1x. The cut list below says where.
5. **Shot labels.**
   - From the **Text** tab, drag a plain style above the video for the shot's full length. Put it in the top right corner, small, for example `Job 1 · Remember`.
   - Make the rest with **Ctrl+D** (duplicate) and edit the words, so every label matches.
6. **Voice-over.**
   - Go to **Record & create → Audio** and pick the headset.
   - Record **one take per shot**: the quoted line under that shot in the demo script. Use Retake until it sounds clean.
   - Place each take at the start of its shot.
   - Select each take, then in the **Audio** tab turn on **Noise suppression**.
   - If a line runs longer than its shot, slow that shot down or shorten the line. Don't speed up the voice.
7. **Captions,** once every voice take is in place.
   - In the **Captions** tab, turn on auto captions in English.
   - In the transcript, fix what it mishears: "nsit", "CLAUDE.md", "Supabase", "shadcn", "never-say-it-twice".
   - Click the captions in the preview. In the **Text** tab, pick a size that fits the bottom band, and put them at the bottom.
8. **The GitHub clips.** Put the opening clip first and the closing clip last.

   Over the closing clip, add a text overlay for about five seconds:
   - the repo URL;
   - `MIT`;
   - `python3 + git, no model or network calls`.
9. **Music, if you want it.**
   - Find a calm track under **Content library → Audio**, without a premium mark.
   - Set it to 10 to 15% volume under the voice, with a fade in and out.
   - Drop it if it fights the voice.
10. **Transitions:** hard cuts between shots. A short fade is fine at the very start and end.
11. **Length:** 3:00 at most. The time readout under the preview shows it.
12. **Export** at 1080p. Then watch the file three times:
    - with sound;
    - muted, to check the captions carry it;
    - for the privacy check below.

### Cut list per shot

Times and labels come from the demo script's table: 13 shots, ending at 2:56, which leaves 4 seconds of slack.

| Shot | Label | Keep at 1x | Zoom in on | Length |
|---|---|---|---|---|
| 1 | none | the install command | the install command | 8 s |
| 2 | Job 1 · Remember | Claude's `nsit add` call; `tail -5 CLAUDE.md` | the rule and the comment under it | 14 s |
| 3 | Job 1 · Never a secret | `nsit show` of the key rule; the empty `grep` | `[secret removed]` | 10 s |
| 4 | Job 6 · Blocked from the start | the denied call with its reason; Claude offering `supabase migration up` | the deny message | 12 s |
| 5 | Job 6 · Broken twice, then blocked | each correction counted; the forced install denied | the deny message with the break count | 16 s |
| 6 | Job 3 · Where it belongs: a folder | the `head -4` of the rules file; the new migration's first line | `paths:`; `-- Purpose:` | 13 s |
| 7 | Job 3 · A task and a moment | the release list with the version and changelog; the branch check before the push | the first two items of the list; the rule cited before the push | 16 s |
| 8 | Job 4 · Learn from failure | the failure; the `nsit add --failure` call; `nsit show` | "learned from a failed command" | 13 s |
| 9 | Job 2 · Ends and stale | the message at session start; the `nsit update` call; the archive | the retire message; the before and after in the archive | 16 s |
| 10 | Job 5 · Said twice, kept once | the `nsit move --leave` and `nsit replace` calls; the `grep` output | the `grep` output | 13 s |
| 11 | Job 5 · An outdated line replaced | the replace call; the `grep` of CLAUDE.md and the archive | the one Biome line | 12 s |
| 12 | Extensions | the failure and the rule kept from it; `nsit check`; the stopped commit | both `nsit check` sections; the guard's message | 22 s |
| 13 | none | `nsit list`; the closing GitHub clip down to the scenario table, with the overlay | the scope column of `nsit list`; the table | 11 s |

## 5. Privacy check before upload

Watch the exported file once for each of these:

- no `.env`, key or token;
- no client or other project names, and no other terminal tabs;
- no `/home/<name>` or `C:\Users\<name>` paths, and no email address. Claude Code's welcome box is where these usually show;
- the GitHub clips are signed out.

## 6. Upload

1. **On YouTube, go to Create → Upload video.**
   - Title: "never-say-it-twice: a Claude Code plugin that keeps the rules you tell it".
   - Description: one line, then the repo link and "MIT".
   - Audience: "No, it's not made for kids".
   - Visibility: **Unlisted**.
2. **Wait until YouTube finishes the HD version.** The link plays in low quality first.
3. **Open the link in a private window** to check it plays signed out.
4. **Put the link in the submission.**
