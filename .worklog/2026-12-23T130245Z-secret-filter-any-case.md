**Their words:**

"Yes, save it"

**What I did:** An earlier session had left a fix uncommitted in a temporary folder: the secret filter removes a password it recognised in any case of letters, and the scenario check looks for it the same way. I committed it, moved it onto the new main and ran every test module on Windows: all 434 tests pass. Without the fix, the two new filter tests fail. I opened a pull request.

**Files changed:** `solution/nsit/redact.py`, `scenarios/cases.py`, `tests/test_failure_secrets.py`, `tests/test_scenarios.py`

**Where it stands:** waiting for the checks on the pull request and for their merge.
