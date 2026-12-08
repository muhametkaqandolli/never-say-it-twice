# Five questions: chances, judging, next steps, video, weaker models

## Their words

> I want short straight to the point answers:
>
> 1. What do you think about this plugin now? Is it promising to win the first place?
>    1. How many lines of code did we write?
> 2. How are the judges going to test this plugin?
>    1. Did we prepare 100% for that?
> 3. If we win, the idea is for the plugin to be developed even further with the help of the judges (professional AI team). I want to know what can be improved in my app?
> 4. About the demo video, did we include all the features and extensions there?
>    1. If the video is a bit more than 3 minutes, it is fine.
>    2. "showing the capability working on screen is enough." - which means the voice over is not mandatory.
>    3. Also I want the video to look professional, even if it is without voice.
> 5. Is the plugin working as expected even with the weaker models?

## What I did

- I counted the non-blank lines in the repo: about 4,600 in the plugin (`solution/`), 2,988 in unit tests, 2,336 in the scenario runner and scenarios, and 2,191 in the README and docs.
- I reread the judging notes in `docs/hand-in-strategy-design.md`, the shot list in `docs/demo-script.md`, the README's Extensions and Testing sections, and the long-run results in `docs/never-say-it-twice-design.md`.
- I answered all five questions briefly:
  - The entry is strong, but first place can't be promised: the scenarios are unseen.
  - Not 100% prepared. Gaps: the long run last ran on Sat 5 Dec (29 of 31) and not on the final code, and the install hasn't been tested from the public URL.
  - Improvements: rules asked for by text Claude reads, chained commands that hide failures, team sync and rule-id conflicts, semantic blocks, native Windows, and a judge-model eval in CI.
  - The video covers all six jobs and three of the four extensions. `nsit report` has no shot yet.
  - Haiku passes 52 of 54 and kept no secret.
- I changed no code.

## Files changed

- .worklog/2026-12-08T113312Z-five-questions-on-chances.md

## Where it stands

Answered. Not done: the `nsit report` shot, the video's finish and upload, the long-run rerun on the final code, making the repo public, and the install test. This entry is not committed.
