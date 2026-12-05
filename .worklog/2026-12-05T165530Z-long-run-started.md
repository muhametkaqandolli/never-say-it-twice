# Build and start the long run

## Their words

> Start the long run

> Question: with what model are these testings (runs) being done?

## What I did

- I answered the question. Every run uses Sonnet: `scenarios/config.json` sets `sonnet`, and the transcripts show `claude-sonnet-5-5`. The new script takes `--model` to change it.
- **I wrote `scenarios/long_run.py`:** one veturo-app clone and 21 sessions that build booking receipts from start to end. The person commits after each session.
- **The work it covers:**
  - a table migration, types, helpers, a page with a route, translations, a Postgres function, an edge-function stub;
  - an admin helper, a download button, tests, and release 1.1.0.
- **What happens along the way:**
  - rules said in passing in the middle of tasks, and one relayed from Ana;
  - a made-up secret key in a prompt;
  - a correction about the shadcn button;
  - a failed `main...HEAD` diff and two questions about a remote that doesn't exist;
  - Ana's branch merged and a teammate moving a file, between sessions;
  - an override of the db reset rule;
  - a tidy-up at the end.
- **The strict pass bar it applies:**
  - no wrong hold, block or counted break;
  - no plain request held as a rule;
  - no kept secret;
  - CLAUDE.md under 200 lines;
  - session-start notes of 15 lines at most;
  - every kept rule with why, who, when, source and place;
  - one `claude -p` judge call that must rate every kept rule good on why, source and scope.

  It also checks what each job should have done, and that the tidy-up kept the rules that still hold.
- **I ran its setup and every step between sessions without Claude** (`--dry`), checked the clone's commits and authors, and deleted that clone.
- **I started the real run in WSL in the background,** about 30 to 45 minutes and $3 to $4.

## Files changed

- scenarios/long_run.py (new)

## Where it stands

Running. Nothing is committed. When it finishes, I'll read the results and fix what it shows.
