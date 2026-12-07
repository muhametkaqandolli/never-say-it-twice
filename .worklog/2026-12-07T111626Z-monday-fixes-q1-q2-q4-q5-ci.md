**Their words:**

> Yes, start fixes

**What I did:**

- **Q1, the block bypass:** a Bash command that only started with `nsit` used to skip every rule check. Now only one plain `nsit` call with nothing chained to it is skipped (`own.only_nsit`), in enforcement, moment and folder rules, and failure capture. Tests: a block-first rule now denies `nsit list; supabase db reset` and three other chains, and a plain `nsit replace` that quotes the rule's own words still runs.
- **Q2, secrets:** the filter now catches a secret said in words ("the password is", "use token", "API key:") or passed in a command (a mysql password flag, `--password`, `--api-key`, a user and password for curl, sshpass), when the value looks like a secret. The last prompt is deleted when its session ends (a new SessionEnd hook) or when the next session starts, and the Stop guard keeps only the cue, not the prompt. Tests cover 12 leak cases and 13 ordinary phrases that must stay as they are.
- **Q4, own calls:** no auto-allow in plan mode. After an `nsit` call that changed the rules, the PostToolUse hook shows the person what changed as a message.
- **Q5, speed:** PostToolUse now runs only after Bash, Write and NotebookEdit, and PostToolUseFailure only after Bash. The hooks load modules on first use, and PreToolUse stops early when the project has no kept rule. I timed it before and after. On Linux in WSL a hook went from about 60 ms to about 35 ms (Python itself starts in 17 ms). On this Windows machine it went from about 260 ms to about 175 ms.
- **Q7, CI:** a GitHub Actions workflow runs the unit tests and `./check` on Linux with Python 3.8 and 3.13, and on macOS with its own python3. It hasn't run yet: nothing is pushed.
- **README:** I updated the facts these fixes change: the hooks table, what the secret filter removes, the permissions section, the `.state` files, the timing and the test count. The bigger README work (a Security section, badge, GIF) is still set for Tuesday.
- **Tests:** 223 unit tests pass on Windows and on Linux in WSL.
- **Commits:** the fixes as `88264f0`. Then the review doc, the demo video's plan, script and transcript (left uncommitted by earlier sessions), and the work log, including this entry, as a second commit.

**Files changed:** `solution/hooks/hooks.json`, `solution/nsit/cli.py`, `enforce.py`, `failures.py`, `guard.py`, `hooks.py`, `own.py`, `redact.py`, `state.py`, `triggers.py`, `util.py`; `tests/test_hooks.py`, `test_jobs_1_and_6.py`, `test_own_call.py`, `test_redact.py`; `.github/workflows/tests.yml`; `README.md`; committed: `docs/plugin-review-design.md`, `docs/demo-script.md`, `docs/demo.sh`, `docs/video-guide.md`, `docs/demo-transcript.md`, `docs/demo-video-design.md` and the work log.

**Where it stands:** Monday's fixes are done and committed, but not pushed: pushing is waiting for their OK, and CI runs only after a push. The live scenarios aren't rerun yet (Tuesday afternoon, per Q12).
