**Their words:**

- "Yes, fix job 4"

**What I did:**

- I read both j4-c tries. Nothing failed in session 1: Claude saw that `npm run gen:config` writes config/settings.json from settings.base.json and did it right. So our job-4 code, which learns only from a failed command and its fix, never fired, and session 2 edited both files by hand.
- I added a check that needs no failure. Before a call that runs a project script, the hook notes the time. After it, the hook looks at the tracked files that changed while it ran and that the command does not write by name. One to three such files are kept as a rule on the file and its likely source: to change it, change the source and run the script. The person sees the rule when it is kept.
- My first version used the words "never edit by hand". `nsit add` read that as a freeze and would have blocked edits to the source file as well, so I reworded it.
- Formatters, installs, lockfiles and the plugin's own files are left out. A rule the hooks keep doesn't settle the person's draft, or count as kept by Claude at Stop.
- I added 8 tests and replayed j4-c's first session with real npm commands in Ubuntu: the rule was kept and the token was not.
- Full suite: 398 OK in Ubuntu and on Windows. ./check shows no FAIL.
- I reran job 4's three scenarios twice each with only our plugin: 6 of 6 passed. In j4-c, session 2's first look at config/ brought up the rule, and Claude edited only the base file and ran gen:config.
- I pushed two commits to the step-3 branch, updated PR 3's title and description, and moved the board task to waiting. Head-to-head spend is $12.29 of $25.

**Files changed:**

- solution/nsit/generated.py (new), solution/nsit/hooks.py, solution/nsit/cli.py, solution/nsit/rules.py, solution/nsit/places.py
- tests/test_generated.py (new), README.md, scenarios/h2h/spend.jsonl

**Where it stands:** job 4 is fixed in PR 3, whose CI is still running. Merging PRs 1, 2 and 3 is theirs. Next are the proof-kit plugin and the final head-to-head on a fresh blind set.
