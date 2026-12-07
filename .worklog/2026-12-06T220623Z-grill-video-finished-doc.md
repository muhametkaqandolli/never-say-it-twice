# Grill on the demo video: finished, and the plan written

## Their words

On the grill page they pressed Finish.

## What I did

- Checked what the four new shots' scenario setups add to CLAUDE.md. Both new lines go at the end, so the CLAUDE.md:59 and :71 the old shots use don't move.
- **Wrote the plan to `docs/demo-video-design.md`:**
  - the 13 shots with labels, start times, lengths and word budgets, ending at 2:56;
  - the session plan for the take;
  - the edit step by step: ffmpeg picture edit, transcript, Clipchamp voice, captions burned in after, GitHub clips swapped in on Tuesday;
  - every answer with its reasons, the verified facts and the risks.
- **Kept the voice choice deferred,** as they asked, until the transcript is ready.
- **Ran `./check`:** no FAIL, and "no secrets" passed. The three WARNs were there before this work.
- Marked the grill finished and stopped its page server.

## Files changed

- `docs/demo-video-design.md` (new)
- this entry
- outside the repo: the grill's session folder

## Where it stands

The plan is done and nothing is committed. The next step waits for their go-ahead:
- update the demo script and `docs/demo.sh` for the 13 shots;
- then the rehearsal, about $0.80, and the take, about $1.00.
