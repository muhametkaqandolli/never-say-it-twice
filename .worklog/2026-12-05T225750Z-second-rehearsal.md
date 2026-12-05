# Second rehearsal: every shot worked; one setup bug fixed

## Their words

(none since the last entry: the rehearsal finished in the background)

## What I did

- **The rehearsal finished: every shot worked, for $0.67.** It ran the nine prompts in five `claude -p` sessions on Sonnet, then shot 8's guard commands.
  - **Shot 6:** the retire message showed as a system message at session 4's start, with the merge commit. The first rehearsal couldn't see that message.
  - **Shot 8:** the guard checked the shadcn rule and listed the db reset rule as not checked. The hand edit's commit was stopped, and the restore left the folder clean.
- **I found one bug, in the demo setup, not the plugin.** Session 3 opened by flagging the migrations rule, kept one session earlier, as "never come up in the 33 sessions since".
  - Why: `demo.sh` counted its 30 earlier sessions at the current time, and times are kept to the minute, so a rule kept in the same minute as setup counted all 30.
  - The fix: the setup now dates the storybook rule a month back and the earlier sessions one a day since.
  - Checked on a fresh clone: a folder rule kept right after setup isn't flagged; only the storybook rule is.
- **I updated the demo script's notes:**
  - both rehearsals and their costs;
  - shot 3: Claude offers "run it yourself with `!`" or "retire the rule first", both the person's call, and ends with `supabase migration up`;
  - shot 4: the i18n rule can come out as a folder rule or a moment rule;
  - shot 5: the answer named the file this time;
  - shot 6: the retire message is confirmed;
  - shot 8: the guard step worked.
- I added the second rehearsal to the design doc's verified facts.
- I deleted the rehearsal clone. `./check` has no failures.

## Files changed

- docs/demo.sh
- docs/demo-script.md
- docs/never-say-it-twice-design.md

## Where it stands

Done, and waiting for them. The rehearsal fixes and two earlier log entries aren't committed. The recording is theirs to do, with OBS, following docs/video-guide.md.
