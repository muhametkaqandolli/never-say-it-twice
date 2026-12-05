# Which model the test runs use

## Their words

> Start the long run

> Question: with what model are these testings (runs) being done?

## What I did

- For "Start the long run":
  - I read the scenario runner, the 17 scenarios, the plugin's hooks and its rule code, and veturo-app's files at the practice commit.
  - I planned a 21-session story that builds booking receipts.
  - I started writing `scenarios/long_run.py`. Nothing is written to disk yet, and nothing has run.
- For the question:
  - I checked `scenarios/config.json`: its model is `sonnet`.
  - I checked a transcript from the 4 Dec runs: its model is `claude-sonnet-5-5`.
  - I answered that the scenario runs, the 5 Dec rehearsal and the planned long run all use Sonnet 5.5. My own session runs on Opus 5.5, but that only writes and reads the tests.

## Files changed

- none (this entry only)

## Where it stands

Answered. The long run is not built yet: this session was forked while it was being written.
