**Their words:**

"Yes, start #215"

**What I did:** I kept five rules about this repo's own code with our own plugin, taken from the design doc, the README, the test helpers and the plan made after the judges' feedback. I wrote a pre-commit hook: a secret scan, the guard for those rules, and the quick tests. I made CI run once per pull request instead of twice, and check the rules there too. The review of each pull request is a rule to run Claude Code's review and post it, not a CI job, because the repo has no API key. I turned the hook on in this clone. All 454 tests pass on Windows.

**Files changed:** `.githooks/pre-commit`, `.github/workflows/tests.yml`, `.claude/rules/`, `.claude/never-say-it-twice/`, `CLAUDE.md`, `README.md`, `tests/test_repo.py`

**Where it stands:** waiting for the checks and the review on the pull request, then for their merge.
