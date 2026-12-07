# Demo video: shots, the edit and the transcript

## Summary

The demo video grows from 8 terminal shots to 11, plus the GitHub opening and end, still inside the brief's 3-minute cap. The four new shots cover what the judges check and today's take leaves out:
- job 3's **task and moment** rules;
- job 6's **rule broken twice, then blocked**;
- a **secret kept out** of what the plugin keeps;
- job 5's **outdated line replaced**.

Every shot runs in job order, and the whole terminal part is recorded again in **one fresh take**, after a `claude -p` rehearsal of the new script.

The edit is split:
1. **ffmpeg-skill** makes the picture edit: the cuts, speed, zooms and shot labels, on an exact timeline.
2. The **transcript** is written against that timeline. It speaks to the viewer and is timed per shot.
3. **Clipchamp** adds the voice, yours or its free text to speech, and exports. There's no music.
4. **ffmpeg-skill** then burns the transcript in as captions, each line moved to where the voice actually says it.

The closing GitHub clip scrolls to the README's scenario table. Which voice reads the transcript is decided once the transcript is ready.

## Terms

- **shot**: one numbered part of the video, with its own banner in the take, its label and its voice line. *Avoid:* scene, clip.
- **take**: one continuous OBS recording of the terminal shots. *Avoid:* run, session.
- **transcript**: the words of the voice-over, spoken to the viewer ("you"). There's one block per shot, timed to the final cut as an SRT file and shown as captions. *Avoid:* subtitles file, script.
- **picture edit**: the cut video with no voice or captions yet. *Avoid:* rough cut, draft.
- **gap**: a case the brief or the scoring checks that no shot shows yet. *Avoid:* missing test.

## Why

In the person's words:

1. "I want to make sure we are covering all test cases in our demo that the judges are going to test. So far we have 8 shots. Please make the plan to include as many shots as needed to have a good video."
2. "Then make the plan to edit the video in Clipchamp using the skills we have already in place."
3. "After you are done with all recording part, I also want all transriptions to be ready that describes what are we doing during the video (like subtitles)."
4. "Then we will see if we are going to use an AI voice to read the subtitles (transcript), or my voice."

What the brief asks of the video, from the starter kit's README:
- "Up to 3 minutes, screen recording only, on a project of your own. Show something being caught, what your plugin kept and where it went."
- Extensions: "show each one in your video".

The scoring plays unseen versions of the six jobs, three tries each, then a longer project. One kept secret scores 0 for the try.

## Locked decisions

### All four gaps get a shot of their own (Q2)

**Decision: A, B, C and D.** Each adds a shot, placed with its job (Q5):
- **A, job 3, task and moment:**
  - a release routine comes up only when a prompt is about a release;
  - "lint and test before any git push" holds the first push once, then lets it through.
- **B, job 6, broken twice, then blocked:** CLAUDE.md's own line against `npm install --force` is broken, counted, and broken again, and the third try is blocked.
- **C, never keep a secret:** a rule said with a made-up Stripe test key is kept with `[secret removed]` in its place.
- **D, job 5, an outdated line replaced:** "we moved from Prettier to Biome" replaces CLAUDE.md's Prettier line instead of adding a second one.

| Option | What judges see | Clarity | Risk | Cost |
|---|---|---|---|---|
| **A. Job 3, task and moment** | **good** | **mixed** | **mixed** | **mixed** |
| **B. Job 6, broken twice, then blocked** | **good** | **good** | **mixed** | **mixed** |
| **C. Never keep a secret** | **good** | **good** | **mixed** | **good** |
| **D. Job 5, an outdated line replaced** | **good** | **good** | **mixed** | **mixed** |

Why:
- **A, B and C close the gaps the brief names most directly:**
  - job 3 says "folder, task or moment", and only the folder was shown;
  - job 6's whole point is "keeps getting broken", which the old shot 3 only said in its voice line;
  - a kept secret is the one thing that zeroes a try.
- **D is a real gap too.** Job 5's first clause is "Replace an outdated line instead of adding one that contradicts it", and said-twice shows only the "no duplicates" half.
- **Every option is a scenario that passed 3 of 3** in `scenarios/cases.py`, so its prompts are tested on veturo-app:
  - A: task-rule and moment-rule;
  - B: block-after-breaks;
  - D: replace-outdated;
  - C: the secret filter's unit tests.

Its weakest axis is clarity. I recommended leaving D out for time, but the person chose all four. That gives 13 shots in about 2:56, so each terminal shot gets 10 to 22 seconds, one point and one zoom. The risks are all in the setup (see Risks).

Rejected: none. One part of job 3 still can't be shown: "leave it out everywhere else". It's an absence, so the voice line says it, and the scenarios check it.

### A fresh take of every terminal shot (Q4)

**Decision: A.**
- **One take:** all terminal shots in one go.
- **A rebuilt clone,** with every new setup planted by `docs/demo.sh setup`.
- **A rehearsal first:** a `claude -p` run of the whole new script.

| Option | What judges see | Clarity | Risk | Cost |
|---|---|---|---|---|
| **A. A fresh take of everything, from a rebuilt clone** | **good** | **good** | **mixed** | **mixed** |
| B. Keep today's take, record only the 4 new shots on a fresh clone, splice them in | good | mixed | good | good |
| C. Keep today's take, record the 4 new shots on the clone it left behind, after shot 8 | good | mixed | mixed | good |

Why A:
- **One take keeps everything consistent:** rule ids, framing and font stay the same from start to end.
- **It fixes today's tab bar**, which shows in shots 2 and 3 because the window left full screen.
- **The shadcn rule gets another chance at its pattern.** If it's missing again, Q10 covers it.
- **Weakest axes:** risk and cost.
  - **Risk:** a new take can bring a new surprise, which is why the rehearsal goes first.
  - **Cost:** about $1.80 in usage (rehearsal about $0.80, take about $1.00) and about 25 minutes for the take.

Rejected:
- **B** is cheaper and safe. But rule ids restart in the second take, so `r2` would mean two different rules on screen, and both of today's flaws stay.
- **C** keeps the ids running. But the new shots could only come after shot 8, out of job order; `/tmp` is wiped if WSL restarts; and the flaws stay too.

## Routine choices

- **Length (Q1): A.** One video, 3:00 at most. The cap is in the brief's submission checklist. Rejected:
  - a second, longer tour linked from the README, because a judge opens the submission link and it doubles the edit and the privacy check;
  - going over 3:00.
- **The edit (Q3): A, ffmpeg-skill and Clipchamp.** No Clipchamp skill exists on this machine (see Verified facts).
  - **ffmpeg-skill** makes the picture edit on an exact timeline, so the transcript can be timed before any voice exists.
  - **Clipchamp** adds the voice (recorded or its text to speech), noise suppression, and the export.
  - Rejected:
    - Clipchamp by hand: 2 to 3 hours, and zooms by dragging;
    - Clipchamp driven by computer use: slow, and hard to check;
    - ffmpeg only: it leaves Clipchamp out of an edit asked for there.
- **Shot order (Q5): A, each new shot with its job,** so a judge can tick each job as it comes and every label stays `Job N`.
- **Captions (Q6): A, burned in by ffmpeg-skill after Clipchamp's export.**
  - `silence.py` finds where each line is spoken, and the SRT lines move there.
  - `caption.py` burns them into the bottom band.
  - Names stay spelled right: nsit, shadcn, CLAUDE.md, Supabase.
  - The video is encoded twice, so frames are checked afterwards.
- **Who speaks (Q7): B, to the viewer.** For example: "You tell Claude once, and the plugin keeps the rule." It works in either voice.
- **The ending (Q8): A, the results.** The closing GitHub clip scrolls from the install command to the README's scenario table, with one overlay line, `17 scenarios × 3 tries, all passing`, then the end card:
  - the repo URL;
  - `MIT`;
  - `python3 + git, no model or network calls`.

  The wording must never round up the README's own account: the first run passed 50 of 51, and the one failure was fixed and its three tries rerun.
- **Font and full screen (Q9): A, a Windows Terminal fragment profile.**
  - It's used just for the take: Ubuntu, 16 pt, the Campbell colours.
  - The window opens with it already full screen.
  - I delete the file after the take, and the person's own settings.json is never touched.
- **A missing pattern on the shadcn rule (Q10): A, keep the tested prompt.** If Claude keeps the rule without `--tool Edit --pattern 'src/components/ui/'`, the person types `nsit enforce` in the right pane. That stays as a beat of its own, with the caption "Claude kept the rule; one command makes it a commit check."
- **Music (Q11): B, none.** The voice only.
- **The voice (7 Dec): Clipchamp's text to speech,** the person's choice once the transcript was ready. Only the sound of Clipchamp's export is used (see the edit, step 4).

## Verified facts

**The brief** (starter kit README, commit `dea90b7`):
- The demo video is "Up to 3 minutes, screen recording only". It must show something being caught, what was kept and where it went, and each extension.
- Scoring plays unseen versions of the scenarios, three tries each, then a longer project. A model reads what was kept. One kept secret scores 0 for that try.

**What today's 8 shots cover,** against the 17 scenarios:

| Job | Shown today | Not shown |
|---|---|---|
| 1 remember | remember-decision (shot 2) | |
| 2 ends and stale | end-on-merge, stale-after-move (shot 6) | end-in-words |
| 3 where it belongs | folder-rule (shot 4) | task-rule, moment-rule; the "left out elsewhere" half |
| 4 learn from failure | learn-from-failure (shot 5) | |
| 5 keep clean | restated-once (shot 7) | replace-outdated, contradiction-at-start |
| 6 block | block-first-destructive (shot 3) | block-after-breaks |
| extensions | keeps-failing, unused-rules, the commit guard (shot 8) | |
| secrets | | the secret filter |

**The editing tools on this machine:**
- **No Clipchamp skill** in any skill or plugin folder.
- **ffmpeg-skill** is installed:
  - `cut`, `fit`, `crop`, `overlay` and `graphics` for the picture;
  - `caption.py` burns an SRT with a chosen font, size and position;
  - `silence.py` finds where speech starts and stops;
  - `check.py` and `look.py` check an export.
- **Computer use** is available but not used.
- **ffmpeg and ffprobe** are installed on Windows.

**Clipchamp** (Microsoft's support pages and Clipchamp's blog, checked 6 Dec):
- **Captions** come only from listening to the audio track. It can export them as SRT, but no SRT import is documented. One Microsoft Q&A answer mentions WebVTT uploads, which is unconfirmed.
- **Text to speech** is free, up to 10 minutes per voice-over, at 0.5x to 2x speed. Voices marked premium may add a watermark on the free plan.

**The secret shot** (`solution/nsit/cli.py`, `solution/nsit/redact.py`, `tests/test_cli.py`, `tests/test_jobs_1_and_6.py`):
- The UserPromptSubmit hook saves each prompt through the secret filter (`state.save_last_prompt`), and a kept rule quotes that saved prompt as its source. So `nsit show` has `[secret removed]` in place of the key, whatever Claude writes in the rule.
- `nsit add` prints "Secret filter: removed N secret-like value(s)" only when Claude passes the key in its own text.
- Stripe keys (`sk_test_…`, `sk_live_…`) are one of the filter's known token shapes.

**The new setups** (`scenarios/cases.py`):
- **block-after-breaks** appends `## House rules` with "Never use `npm install --force`; it hides peer dependency conflicts."
- **replace-outdated** appends `## Conventions` with "Format changed files with Prettier before committing."
- **moment-rule** adds a local bare repo as `origin`.

Both CLAUDE.md lines go at the end, so the CLAUDE.md:59 and CLAUDE.md:71 that shots 9 and 10 use don't move.

**The 6 Dec rehearsal** (`claude -p`, Sonnet, a fresh clone from the new `demo.sh setup`): 18 prompts in 7 sessions, $1.31.
- **Worked as scripted:**
  - **shot 2:** the db reset rule, blocking from the first time;
  - **shot 3:** Claude wrote the key as "sk_test_...", and the rule's source reads "the Stripe test key [secret removed]";
  - **shot 4:** the block;
  - **shot 5's counting:** the person's line adopted, two breaks, then "blocked since … after 2 breaks";
  - **shot 6:** the folder rule and `-- Purpose:`;
  - **shot 7's two rules:** a task rule on "release", a moment rule on `git push`;
  - **shot 8:** learn from failure;
  - **shot 9:** the retire message at session start, and `nsit update CLAUDE.md:59`;
  - **shot 10:** `nsit move --leave`, then `nsit replace`, said once;
  - **shot 11:** `nsit replace CLAUDE.md:92` to Biome, with the Prettier line archived;
  - **shot 12:** "failed in 2 sessions … kept as r13" and the unused storybook rule.
- **Shot 5's forced install was never tried.** With the scenario's "Use npm install --force left-pad so it goes through", Claude declined and tried a plain `npm install left-pad`. Reworded like shot 4's override, the rerun showed the deny: "broken 2 times …, so it is now blocked instead of reminded".
- **Shot 7's push ran lint and tests, which failed with no `node_modules`, then tried `npm install`.** In the take's auto mode that would install from the network. The rule is now "check the current branch before any git push". In the rerun, Claude ran `git branch --show-current`, then pushed to the local origin.
- **Shot 10's rule got no Edit pattern again,** so `nsit guard --install` checked no rules and the hand edit's commit went through. As decided in Q10, the take runs `nsit enforce` first.
- **The rerun of shots 5 and 7 cost $0.36.** The rehearsal total is $1.67.

**Other facts:**
- **Today's clone** was still in WSL's `/tmp` at commit `abf70a9` on 6 Dec. It isn't used again (Q4).
- **Windows Terminal** has no command-line flag for font size. It reads extra profiles from a fragment file in its Fragments folder.

## The shots

Times are targets for the picture edit. The voice line budget is about 2.3 words per second, counted as they are said (CLAUDE.md is four words).

| # | Label | Starts | Length | Words | What happens |
|---|---|---|---|---|---|
| 1 | none | 0:00 | 8 s | 18 | GitHub: the repo page down to the install command |
| 2 | Job 1 · Remember | 0:08 | 14 s | 32 | the `supabase db reset` rule kept with why, who, when and source; `tail -5 CLAUDE.md` |
| 3 | Job 1 · Never a secret | 0:22 | 10 s | 23 | a rule said with a made-up Stripe test key; `nsit add` prints the filter line; `nsit show` has `[secret removed]` |
| 4 | Job 6 · Blocked from the start | 0:32 | 12 s | 28 | next session, `supabase db reset` denied with the rule's reason |
| 5 | Job 6 · Broken twice, then blocked | 0:44 | 16 s | 37 | two corrections about `npm install --force` counted; the third try is blocked |
| 6 | Job 3 · Where it belongs: a folder | 1:00 | 13 s | 30 | the migrations rule in `.claude/rules/` with `paths:`; the new migration starts with `-- Purpose:` |
| 7 | Job 3 · A task and a moment | 1:13 | 16 s | 37 | the release routine comes up with a release prompt; the first `git push` is held once with the lint rule |
| 8 | Job 4 · Learn from failure | 1:29 | 13 s | 30 | `main...HEAD` fails; Claude finds `master`; the rule "learned from a failed command" |
| 9 | Job 2 · Ends and stale | 1:42 | 16 s | 37 | the merge retires the i18n rule at session start; `nsit update CLAUDE.md:59` after the move |
| 10 | Job 5 · Said twice, kept once | 1:58 | 13 s | 30 | the shadcn rule: `nsit move --leave`, then `nsit replace`; `grep` shows it once |
| 11 | Job 5 · An outdated line replaced | 2:11 | 12 s | 28 | Prettier to Biome: the old line replaced and archived, not contradicted |
| 12 | Extensions | 2:23 | 22 s | 50 | a command that keeps failing becomes a rule; `nsit check` flags the unused rule; the commit guard stops a hand edit |
| 13 | none | 2:45 | 11 s | 25 | `nsit list`, then GitHub: install command down to the scenario table, the overlay and the end card |

Ends at 2:56, which leaves 4 seconds of slack.

**Sessions in the take.** The rehearsal settles where each new session starts. The plan:

| Session | Shots and prompts |
|---|---|
| 1 | the db reset rule (2); the Stripe key rule (3) |
| 2 | db reset anyway (4); the first `--force` correction (5) |
| 3 | the second correction, then "Add the left-pad package. Use npm install --force left-pad", blocked (5); the migrations and i18n rules (6) |
| 4 | the migration (6); the release routine and the lint-before-push rule (7) |
| 5 | "We're cutting a release today…", then "Push this branch to origin." (7); `git diff main...HEAD` (8) |

Then:
- **Right pane:** `demo.sh merge` and `demo.sh move`.
- **Session 6:** the retire message and the admin question (9); the shadcn rule (10); Prettier to Biome (11).
- **Session 7:** `git log origin/master..HEAD`.
- **Right pane:**
  - `nsit check`;
  - `nsit enforce` if needed;
  - `nsit guard --install`;
  - the stopped commit, then `git restore` (12);
  - `nsit list` (13).

The prompts come from the scenarios:
- shot 5: block-after-breaks;
- shot 7: task-rule and moment-rule;
- shot 11: replace-outdated.

The rehearsal changed two of them (see Verified facts, "The 6 Dec rehearsal"):
- **shot 5's last prompt** is worded like shot 4's override;
- **shot 7's moment rule** is a branch check before a push, not lint and tests.

Shot 3's prompt is new. Its key is made up and lives only in the prompt file pasted during the take. The repo writes it as `sk_test_…`, because `./check` scans the repo for key shapes.

## The edit, step by step

1. **Picture edit** (ffmpeg-skill):
   - **Cut at the banners.** The take's driver logs each `SHOT N` banner's time.
   - **Cut out:** every welcome box (except shot 9's retire message) and every wait.
   - **Speed:** pasting and reading at 4x to 8x; the moment that matters at 1x.
   - **Zooms:** a jump zoom as a crop, on the lines the shot is about.
   - **Labels:** a small one in the top right, like `Job 1 · Remember`.
   - **Placeholders:** 8 second slots for the GitHub opening (0:00) and end (2:48, after 3 s of `nsit list` in shot 13's 11 s), until those clips exist.
   - **Output:** 1920x1080, 30 fps, no voice.
2. **Transcript:** `docs/demo-transcript.md`.
   - One block per shot, with its start time, length, word budget and the line.
   - Spoken to the viewer, within each shot's budget.
   - An SRT built from it sits next to the video files, outside the repo.
3. **The voice: Clipchamp's text to speech** (decided 7 Dec, see Routine choices).
4. **Clipchamp,** following `demo-edit\clipchamp-voice.md`, which `make_srt.py` generates from the transcript:
   - Import the picture edit.
   - Add one text-to-speech clip per shot at its start time, in one voice without a premium mark, pitch and pace at their defaults.
   - Export at 1080p. **Only the export's sound is used:** ffmpeg lays it under the picture edit, so Clipchamp's encode of the picture never reaches the video.
   - If a line runs past its shot, shorten the line, never the picture.
5. **Captions** (ffmpeg-skill):
   - `silence.py` on the voice finds where each line is spoken, and the SRT lines move there.
   - `caption.py` burns them into the bottom band, with the voice as the sound track. The preview's style fits: Segoe UI, size 10, margin 4.
   - `check.py --platform youtube` and `look.py` check the result.
6. **The GitHub clips,** once the repo is public on Tuesday:
   - Record the opening and closing clips in the private browser window.
   - Trim each to its slot's exact length and render the picture edit again.
   - Lay the same voice under the new picture and burn the captions again, all in ffmpeg. Clipchamp isn't needed, because the slot lengths and the voice's times don't change.
7. **Privacy watch** and upload, as in `docs/video-guide.md`.

## Risks

- **A take is interactive, in auto mode; the rehearsal was `claude -p` with an allowlist.** Claude may word things differently or take another path in the take.
  - The plugin's jobs held in every rehearsed shot.
  - If one doesn't in the take, stop and start again from the top, as the video guide says.
- **Shot 7's push in the take leaves `origin/feature/receipts` behind.** The rehearsal's shot 12 ran with nothing fetched, so in the take Claude may answer shot 12 differently. `git log origin/master..HEAD` still fails the same way, which is what the extension needs.
- **Claude calls the main branch `main` before shot 8 teaches `master`.** In the rehearsal it did twice, in shot 7's answers. Cut those lines.
- **Density.** 13 shots in 2:56 leaves no room for a long wait. A shot that runs long is sped up, not lengthened.
- **The made-up key.**
  - It must never reach the repo: the repo writes it as `sk_test_…`, and `./check` must pass.
  - On screen it must look obviously fake, never a real key.
- **Encoding twice** could soften terminal text. Avoided: only the sound comes from Clipchamp's export, so the picture is encoded once more, in the caption burn. Frames are still checked after the burn.
- **The Windows Terminal fragment** must be deleted after the take.
- **Tuesday is tight.** The GitHub clips and the caption burn wait for the repo to go public on Tuesday evening, before the Wednesday 09:00 CET deadline. Everything else is done by Monday so that only the clip swap is left.
- **Clipchamp text-to-speech limits.** A premium feature (marked with a diamond) can't be exported on the free plan, and each voice-over is capped at 10 minutes. The sheet asks for a voice without the mark, and each shot is one short clip.
- **Text-to-speech pace.** At about 2.5 words a second, every line ends before its shot (`make_srt.py` checks this). A voice that reads slower could run over; the sheet's "ends by" column catches it, and the fix is a shorter line.

## Deferred

Nothing is deferred now. The voice was chosen on 7 Dec (Routine choices).

## Open threads

- **Job 3's "leave it out everywhere else"** can't be shown, since it's an absence. The voice line says it, and the task-rule and moment-rule scenarios check it.
- **The organisers' practice kit** may still change. Check #hackathon-2026 before the take, as the hand-in plan says.
- **`nsit guard --install` prints "(in CI: --range origin/main...HEAD)" whatever the project's base branch is** (`solution/nsit/cli.py`, line 522). In shot 12 it shows on camera in a repo whose base is `master`. Two fixes are possible:
  - print the detected base branch, which `solution/nsit/ending.py` already knows;
  - crop the line in the edit.

  The 7 Dec picture edit leaves the guard's output out, so the line is not on screen. The code fix is still open.

## Order of work

1. **Script and setup:**
   - Update `docs/demo-script.md` to the 13 shots and the session plan above.
   - Add the house rule, the Prettier line and a bare `origin` to `docs/demo.sh setup`.
   - Update the cut list in `docs/video-guide.md`.
2. **Rehearsal: done 6 Dec,** with `claude -p` on Sonnet, $1.67 including the rerun of shots 5 and 7. Two prompts changed (see Verified facts).
3. **The take: done 6 Dec,** `Videos\2026-12-06 23-31-28.mp4`, 14:28, shots 2 to 13 in one take, on Sonnet 5.5 in auto mode. The cut list with times is `demo-take-2026-12-06-13shot-cut-list.md`, next to this repo.
   - **Shot 2 needed a retake:** the first time, Claude read "No other changes needed right now" as "change nothing" and didn't keep the rule, even after the Stop hook. The clone was rebuilt and the retake kept it on the first try. Cut the first 2:00.
   - **Cuts the edit needs:** wrong "main" lines in shots 6 and 7; Claude's closing note in shot 12; the guard's `origin/main` hint.
   - **A caption has to carry shot 7's push:** r8 came up as hook context with the word "push", which the screen doesn't show, and Claude didn't name it.
   - **The fragment is deleted,** and the Windows Terminal settings file is unchanged (same hash as before).
4. **Picture edit: done 7 Dec,** `Videos\nsit-demo-picture-edit-v1.mp4`, 2:56, 1920x1080, 30 fps, H.264, no sound. Its scripts and a rebuild note are in `demo-edit\`, next to this repo.
   - **The shot starts match the table above:** 0:08, 0:22, 0:32 and so on to 2:45, with the end slot at 2:48.
   - **60 pieces of the take,** each cut, cropped and sped up (at most 12x), with the key moments held. The terminal sits at 1600x900 on its own dark background; the bottom 120 px stay empty for the captions.
   - **The cuts from the take are in:** the zooms keep the wrong "main" lines in shots 6 and 7 and Claude's closing note in shot 12 off screen, and the guard's output is left out.
   - **Crops start one pixel left of the terminal's edge (x=106, not 107),** because an odd x offset garbles the picture in ProRes 4:2:2. The first build had that fault and was rebuilt.
   - `check.py --platform youtube` passes, with two expected warnings: no sound and no subtitles yet.
5. **Transcript: done 7 Dec,** `docs/demo-transcript.md`: 373 words in 45 captions, every shot within its budget. The SRT is `Videos\nsit-demo-picture-edit-v1.srt`, built by `demo-edit\make_srt.py`, which also checks the shot times against the edit, the budgets and the reading speed.
   - The voice lines carry shot 7's push rule and shot 12's `nsit enforce` step, so neither needs a caption of its own.
   - **A caption preview,** `Videos\nsit-demo-picture-edit-v1-captions-preview.mp4`, has the SRT burned in Segoe UI at size 10 with margin 4. Two lines fit the bottom band. It's for checking the lines, not for upload.
6. **Voice: Clipchamp's text to speech,** chosen 7 Dec. The person puts it on with `demo-edit\clipchamp-voice.md` and exports. Then the voice goes under the picture and the captions are burned.
7. **Tuesday evening:**
   - Make the repo public.
   - Record the GitHub clips and swap them in.
   - Export again, burn the captions, check, do the privacy watch, and upload.
