**Their words:**

> Yes, start it

**What I did:**

- I built the fourth extension, `nsit report` (Q10 in the review). It prints every rule as one markdown page: first a table (the rule, where it applies, how often it came up, breaks, whether the hooks block or remind), then each rule with its reason, who kept it and when, its source, where it applies and the file it's in, how often it came up on this machine, its last break, its pattern and block, its end, and its last update. `--all` adds retired and replaced rules, with when and why they ended. The whole page passes the secret filter again, so a value that became a secret after the rule was kept doesn't show.
- `--out FILE.md` writes the page to a markdown file inside the project, in one swap. It refuses CLAUDE.md, CLAUDE.local.md and AGENTS.md at any depth, anything under `.claude/` or `.git/`, a path outside the project (after following links), a folder, and any existing file that doesn't start with the report's marker line, so it never overwrites a file it didn't write. `--dry-run` writes nothing. Without `--out` it reads only, so it takes no lock.
- An own call (no permission prompt) may use `--out` only with a relative `.md` path inside the project; anything else gets the normal prompt. A report isn't announced as a rule change.
- I found that the README said `index.json` holds how often a rule came up. It doesn't: those counts live only in this machine's `.state/fired.json`. I fixed that line.
- I added the command to the keep-rules skill, the README's Extensions section and command table, and the CLI's help. 14 new tests in `tests/test_report.py`. All 237 unit tests pass on Windows and on Linux in WSL; `./check` has no FAIL.

**Files changed:** `solution/nsit/cli.py`, `solution/nsit/own.py`, `solution/skills/keep-rules/SKILL.md`, `README.md`, `tests/test_report.py`; this entry, and the earlier entry `2026-12-07T115605Z-pushed-ci-green.md`, both committed with this work.

**Where it stands:** done and committed, not pushed: pushing waits for their OK. Still open for Tuesday: shooting the report in the demo video (shot 14), the scenario rerun, and the README's Security section, badge and GIF.
