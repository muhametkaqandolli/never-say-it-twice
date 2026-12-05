# The commit guard is built; the 17-scenario three-try run is going

## Their words

> Start Monday's work

## What I did

- **I built the commit guard,** following the hand-in decision Q15 B.
  - `nsit guard` writes `.claude/never-say-it-twice/guard.py`. It is a self-contained script with every checkable rule's pattern built in, and it needs only python3 and git.
  - `--install` adds a git pre-commit hook that runs it. A hook the plugin didn't write is left alone, and the line to add is printed.
  - It checks path patterns on Edit rules against every staged change, and content patterns against the added lines. Rules with command patterns are listed as not checked.
  - `--range A...B` is for CI.
  - The index rewrites the script on every save once a rule has a pattern, so add, replace, enforce and retire all keep it current.
- **I added content patterns** (`--content`), which the guard needed: "never use console.log in src/" can now be caught. The PreToolUse hook checks them against the lines an edit adds, and the keep-rules skill tells Claude about them and about `nsit guard`.
- **I tested it:**
  - 17 new unit tests, including a real commit stopped by the hook. All 201 tests pass in WSL and on Windows.
  - By hand in a scratch repo.
  - On a fresh demo clone, with the shadcn rule as Claude kept it in every rehearsal. The commit was stopped with the rule and its reason.
  - `./check` has no failures. It shows the two known warnings about 4 December entries.
- **Two things the tries found, both fixed:**
  - The install printed the hook's absolute path, which would show a home folder on camera.
  - On Windows, the Store's `python3` stub would have failed every commit.
- **I added the guard to shot 8 of the demo script.** I took 5 seconds each from shots 4 and 6, and updated the video guide's cut list to match.
- **I described the guard and content patterns** in the README (extensions, files, commands, limits) and in the design doc (verified facts, a risk, the open thread).
- **I started the approved run of all 17 scenarios, three tries each,** in WSL in the background. It isn't finished yet.

## Files changed

- solution/nsit/guard.py (new)
- solution/nsit/guard_script.py (new)
- solution/nsit/enforce.py
- solution/nsit/rules.py
- solution/nsit/cli.py
- solution/skills/keep-rules/SKILL.md
- tests/test_guard.py (new)
- docs/demo-script.md
- docs/video-guide.md
- README.md
- docs/never-say-it-twice-design.md

## Where it stands

Not finished. The three-try run is still going. When it ends, I'll fix any failure and rerun that scenario's three tries, then put the results table in the README. Nothing is committed yet. After that come the commit (I'll ask first) and the evening rehearsal.
