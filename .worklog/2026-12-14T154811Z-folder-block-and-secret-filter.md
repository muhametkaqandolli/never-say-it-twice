**Their words:**

> Well we didn't win. This project got the first place in this challenge: https://github.com/BahaStriker/never-say-it-twice-starter I have questions: 1. What did he do better than us? 2. Why did he win? 3. Why we weren't able to do better than this? What did we do wrong?

> Tool loaded.

> Yes, fix both

**What I did:**

- I compared our plugin with the winner's, running only our code and reading theirs. I answered the three questions and offered to fix two gaps I had measured. They said yes to both.
- Folder block: a rule that leaves files alone ("leave src/billing alone until the redesign is merged") now stops every edit and every shell command that plainly writes there, until the rule ends. Before, only the first edit of a session was held. It is a new module, `frozen.py`, and a reader in `shell.py` for what a command writes. I wrote our own code and copied none of theirs.
- Secret filter: it now also finds secrets that nothing names as one (a new module, `spoken.py`), and the passwords inside `.env` URLs.
- I scored the filter on the winner's prompt sets. I built it with sets 1, 2 and 5 and the two general sets. On sets 3, 4, 6 and 7, not read before, the secrets missed went from 67 of 80 to 25 of 80. I then opened 3, 4 and 6 to improve it, and scored set 7 a second time, still without reading it: 5 of 20 missed, and 1 of its 10 ordinary sentences changed. I had read the winner's notes on what the sets cover, so "not read before" is not fully blind.
- I ran the old and the new filter over about 94,000 lines of Markdown on this machine: 7 lines are newly changed, and 500 that the old filter changed by mistake are left alone now.
- I updated the README (both jobs, the limits, the test count) and one line of the skill.
- Tests: 342 pass on Linux (Python 3.10). On Windows 3 checks fail, the same 3 as before my changes (a path with backslashes). `./check` shows no FAIL.
- Not done: I did not re-run the scenarios with live Claude sessions, and did not run Python 3.8, only checked that the code parses as 3.8.

**Files changed:** README.md, solution/nsit/cli.py, solution/nsit/enforce.py, solution/nsit/frozen.py (new), solution/nsit/guard.py, solution/nsit/hooks.py, solution/nsit/redact.py, solution/nsit/rules.py, solution/nsit/shell.py, solution/nsit/spoken.py (new), solution/skills/keep-rules/SKILL.md, tests/test_frozen.py (new), tests/test_secret_wording.py (new)

**Where it stands:** done in the working folder. Nothing is committed or pushed: that waits for them.
