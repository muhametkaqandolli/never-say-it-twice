**Their words:**

Yes, Windows next

**What I did:**

- I ran short live Haiku sessions with `claude -p` on Windows, with the plugin loaded. No hook ran at all: the hooks started `sh` directly, and `sh` is not on Claude Code's PATH on Windows. I moved the hooks to the shell form, which runs through Git Bash, and made both launchers use the first Python 3.8+ that really runs (`python3`, `python`, `py -3`), checked only on Windows.
- I wrote a PowerShell reader, `solution/nsit/pwsh.py`. It turns a PowerShell command into the same simple commands as the Bash reader, through aliases, cmdlets, `&`, backticks, `iex`, `-EncodedCommand`, `cmd /c`, `wsl`, `Start-Process`, script blocks and string variables. I wired it into every hook that reads a command, so a rule holds in both shells. From Bash, `powershell -Command`, `cmd /c`, `wsl` and `git.exe` are read too.
- A live run showed that `nsit` in the PowerShell tool silently did nothing: PowerShell opened the sh script as a document. A `.cmd` launcher broke on `|`, `&` and `%PATH%`, so I added `bin/nsit.ps1`. It passes every argument intact, in PowerShell 7 and 5.1.
- I made the state lock work on Windows (`msvcrt`). Before, it did nothing there.
- I added `tests/test_powershell.py` and a Windows CI job, and updated the README and the design doc. 417 tests pass on Windows and in Ubuntu, and `./check` has no FAIL.
- In the last live run, a rule kept for Bash held `powershell -EncodedCommand ...` through the PowerShell tool. The five live runs cost 3 cents, logged in `scenarios/h2h/spend.jsonl` (total $12.33).
- I pushed branch `step-5-windows` and opened PR 5 on top of PR 4. I merged nothing.

**Files changed:**

- `solution/hooks/hooks.json`, `solution/scripts/nsit-hook`, `solution/bin/nsit`, `solution/bin/nsit.ps1` (new)
- `solution/nsit/pwsh.py` (new), `shell.py`, `enforce.py`, `frozen.py`, `failures.py`, `generated.py`, `guard.py`, `hooks.py`, `triggers.py`, `cli.py`, `own.py`, `util.py`
- `tests/test_powershell.py` (new), `tests/test_hooks.py`, `tests/test_run_fixes.py`
- `.github/workflows/tests.yml`, `README.md`, `docs/beat-the-winner-design.md`, `scenarios/h2h/spend.jsonl`
- this entry

**Where it stands:**

Done and pushed as PR 5. CI was still running when I wrote this, the new Windows job included. Merging PRs 1 to 5 is theirs.
