**Their words:**

> installed claude code cli in wsl and signed in.

**What I did:**

- I checked the CLI they installed in WSL Ubuntu: Claude Code 2.1.336.
- `claude plugin validate solution` passes. Its warnings were:
  - no author;
  - no marketplace description;
  - a licence and an icon, which only the claude.ai plugin directory needs;
  - `bin/`, which that directory refuses but Claude Code loads.
- I ran a throwaway spike plugin in a temp folder inside WSL, using `claude -p` on Haiku, the way `try-plugin` loads a plugin. Three runs. Findings:
  - all six hook events we rely on fire headless;
  - context added at session start and on each prompt reaches Claude;
  - a PreToolUse deny blocks the call, and Claude sees the reason word for word;
  - a Stop block makes Claude continue;
  - a plugin's `bin/` folder is on the Bash tool's PATH;
  - block comments in CLAUDE.md are stripped, including one directly under a list line.
- Because of the PATH finding, Claude can run the CLI as plain `nsit`. I moved the hook runner from `bin/` to `scripts/` so it isn't on that PATH, and added a test that `bin/` holds only `nsit`.
- I added the author and `"network": {"hosts": []}` to `plugin.json`, and a description to the marketplace. The validator accepts both, and the hosts note is gone.
- I wrote the findings and the settled file names into the design doc. I removed the two risks the spike resolved.
- 44 tests pass in WSL. `./check` now passes the plugin validation and the secret scan. It still fails only on the README, which is planned for Tuesday.
- `./check` warns about two entries, not one. My previous entry quoted the SSH clone URL while describing the first warning. Earlier entries may not be edited, so both stay. I saved a note to my own memory so I don't write email-shaped text in the log again.
- Nothing is committed this turn.

**Files changed:** `solution/bin/nsit-hook` moved to `solution/scripts/nsit-hook`, `solution/hooks/hooks.json`, `solution/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `tests/test_hooks.py`, `docs/never-say-it-twice-design.md`, plus this log entry. The spike files were temporary and are outside the repo.

**Where it stands:** Friday's foundation is done. Waiting for them to say whether to commit and push these changes, and to post the organiser question. Saturday is jobs 1 and 6.
