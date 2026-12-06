# Claude's own nsit calls run without a prompt

## Their words

> Yes, add it and test

Their answer when I asked them to accept the folder-trust dialog for the test project:

> Done, I trusted it

## What I did

- **I added `solution/nsit/own.py` and wired it into the PreToolUse hook.**
  - The hook now allows a Bash call when the whole command is one plain `nsit` call.
  - It refuses:
    - a second command, a pipe, a redirect, `$(…)`, or backticks outside single quotes;
    - `--project`;
    - a file outside the project or not markdown (`--file`, a `FILE:LINE` ref, `--json`);
    - `nsit guard --install`, which writes a git hook.
  - It reads the arguments with `nsit`'s own parser, so an abbreviation like `--proj` counts too.
  - Any other call gets nothing from this part, so Claude Code's normal prompt still shows. A call a rule holds or blocks stays held or blocked.
- **Tests:**
  - 9 new unit tests: 16 commands allowed and 36 refused.
  - Two older tests now expect the explicit allow.
  - All 212 pass in WSL and on Windows (4 skipped on Windows).
- **Docs:**
  - **README:**
    - a Permissions section;
    - the line that said Claude Code asks for each `nsit` call;
    - a limit;
    - the test count;
    - the smoke test.
  - **Skill:** it tells Claude to run each `nsit` call on its own, with single-quoted text.
  - **Demo script and video guide:** step 3, shot 2, the editing note and the cut list no longer mention approving `nsit`.
  - **Design doc:**
    - a decision with its options;
    - two amended lines;
    - the Slack answer under settled threads;
    - the verified fact.
- **Smoke test:** `./try-plugin` in tmux in WSL, on Sonnet, on a throwaway Node project in `/tmp`.
  - **The trust dialog:** Claude Code asked to trust the new folder. I didn't answer it.
    - I cancelled it twice: first in `/tmp`, then in a folder beside the repo, which I left because an OBS MCP server configured above it would have loaded.
    - They accepted it in the Terminal panel.
  - **Auto mode:** the session opened in auto mode, so I restarted it with `--permission-mode default`.
  - **Results:**
    - `nsit add` and `nsit list` ran with no prompt.
    - `pnpm add lodash` got the normal prompt, and I declined it with Esc.
  - **The git status:** git showed three other files as changed. I reproduced the cause: copying through `/mnt/c` changed their file mode, not their content.
  - I closed the session and deleted the test project.
- **`./check`:** no FAIL, 2 WARN.
  - 4 log entries aren't committed yet.
  - The private-text check flags two old entries for an email address, and my 190506Z entry for a personal path. That one is my slip: I removed the name from a home path, and the check still matches it. Earlier entries can't be edited, so it stays. I noted it so it doesn't happen again.

## Files changed

- solution/nsit/own.py (new)
- solution/nsit/hooks.py
- solution/skills/keep-rules/SKILL.md
- tests/test_own_call.py (new)
- tests/test_job_3.py
- tests/test_jobs_1_and_6.py
- README.md
- docs/demo-script.md
- docs/video-guide.md
- docs/never-say-it-twice-design.md

## Where it stands

Done and tested, not committed. Waiting for them to say whether to commit and push.
