**Their words:**

> Yes, push

**What I did:**

- I pushed `88264f0` and `50095fa` to `main` on GitHub. It was a plain push: no force, and the history is unchanged.
- GitHub Actions ran the new `tests` workflow on the push, the first time the tests ever ran on macOS. All three jobs passed: Linux with Python 3.8.18 (223 tests, OK), macOS with its own python3 3.9.6 (223 tests, OK) and Linux with Python 3.13 (223 tests, OK). `./check` reported no FAIL in each.
- There was nothing to fix.

**Files changed:** none besides this log entry, which isn't committed yet and will go in the next commit.

**Where it stands:** done: Monday's fixes are on GitHub with CI green on Linux and macOS. Still open: the message to Proxify (drafted, not posted), Tuesday's `nsit report` extension and its video shot, and the scenario rerun.
