**Their words:**

> Yes, close them

**What I did:**

- **A chained `nsit` call no longer waits for an approval.** The PreToolUse hook now refuses, before anything runs, a command that runs `nsit` together with something else: chained with `&&` or `;`, piped, redirected, fed a heredoc, or with `$(…)` or backticks inside double quotes. Its reason tells Claude to run the `nsit` part on its own in single quotes, then the rest. Text that only mentions nsit inside quotes (a commit message, a grep) is left alone. A rule's own block still wins, a folder-rule note is kept beside the refusal, and plan and bypass modes keep their own flow. `nsit guard --install` still waits for an approval on purpose, because it writes a git hook. I checked Claude Code's docs: a refused call doesn't fire PostToolUseFailure, so it's never saved as a failed command.
- **The scenario runner approves nothing in advance,** as Proxify runs a plugin. Before, it pre-approved `nsit`, reads, Edit and Write. Now only a scenario whose task must write code (its `creates`) gets Edit and Write, standing in for the person accepting the change; `nsit` is never pre-approved. The long run counts as such a task.
- **Live check:** I ran `remember-decision` and `end-in-words` once each with the new runner in WSL, on a checkout of the demo's practice repo at the scenarios' commit. Both passed every check, with no permission denial and no chained call, for $0.22 in total. The other 15 scenarios wait for Tuesday's full rerun.
- **Docs:** the keep-rules skill, the README (permissions, hooks table, how the scenarios run, a note that the 5 Dec results still used the old pre-approvals, the test count) and the review doc (Proxify's answer, the two gaps, the checked docs, the model-only question 1, Tuesday's rerun without pre-approvals).
- **Tests:** 4 new tests (the refusal, its exceptions, modes, and which sessions get the task tools); the config test now requires no pre-approvals. All 241 unit tests pass on Windows and on Linux in WSL; `./check` has no FAIL.
- I committed it with this entry and the previous one. Nothing is pushed.

**Files changed:** `solution/nsit/own.py`, `solution/nsit/hooks.py`, `solution/skills/keep-rules/SKILL.md`, `scenarios/run.py`, `scenarios/long_run.py`, `scenarios/config.json`, `tests/test_own_call.py`, `tests/test_scenarios.py`, `README.md`, `docs/plugin-review-design.md`, and two work-log entries.

**Where it stands:** done and committed, not pushed: pushing waits for their OK. The full 17×3 rerun with the new runner is still Tuesday's.
