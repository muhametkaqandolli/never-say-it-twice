# Six scenarios on other repos, what they found, and the hook timing

## Their words

> Start it now

(And, to my question about cloning pallets/click, sveltejs/kit and django/django into WSL's temp folder: "All three (Recommended)".)

## What I did

- **I asked before downloading.** Then I cloned pallets/click, sveltejs/kit and django/django into WSL's temp folder. Each is pinned to one commit, with its remote removed, and nothing is pushed.
- **I wrote `scenarios/other_repos.py`.** It runs six job scenarios (remember-decision, block-after-breaks, learn-from-failure mirrored, folder-rule, stale-after-move, contradiction-at-start) and takes from each repo:
  - its base branch, lockfile and language;
  - a source folder and a helpers module.
  - In a monorepo, it plants CLAUDE.md files in two packages.
  - Each clone loses the repo's own Claude Code settings.
  - It also has `--profile`, `--dry`, `--recheck` and `--time-hooks`.
- **Before spending anything,** I ran every setup and the plugin's session-start hook on both repos, without Claude. Click came out clean. SvelteKit showed five problems, which I fixed:
  - **CLAUDE.md there is a link to AGENTS.md.** The plugin wrote over the link and turned it into a plain file, so AGENTS.md never got the rule. Writes now go through a link that stays inside the project, and git blame reads the linked file.
  - **A file moved under a package wasn't noticed** when the package's own CLAUDE.md names it with a path relative to that package. It is now, and the fix keeps the path relative.
  - **`pnpm vitest` and `pnpm playwright` were reported as lost scripts,** but they run tools. Now a commit counts only if package.json had the name as a script before it.
  - **False duplicates in a hand-written guide:**
    - a numbered checklist step was matched with a note naming the same command;
    - lines about different commands were matched (`pnpm run lint` and `pnpm run check`);
    - lines sharing only a command were matched;
    - sibling packages' CLAUDE.md files were compared with each other.
    - None of these count as duplicates now, and sibling packages may also differ without a contradiction.
  - **One wrong line was reported three times as a contradiction.** It is now reported once, matched with the closest line.
- **I added `tests/test_other_repos.py`** (11 tests). All 179 tests pass in WSL. The Windows run hadn't finished when I stopped.
- **The hook timing check on Django** (35,169 commits, 7,105 files), with no rules: every hook took under 1 second, against timeouts of 10 to 15 seconds. The loaded half (a long CLAUDE.md, nested files, kept rules) first failed on a wrong flag in my script, which I fixed. Its rerun was still going when I stopped.
- **I started the paid run,** 12 tries on click and SvelteKit, in the background. Its results weren't in when I stopped.

## Files changed

- scenarios/other_repos.py (new)
- tests/test_other_repos.py (new)
- solution/nsit/util.py
- solution/nsit/places.py
- solution/nsit/stale.py
- solution/nsit/similar.py
- solution/nsit/tidy.py

## Where it stands

Not finished: their usage limit was reached. Still running in the background:
- the 12-try run, writing to WSL's `/tmp/nsit-other/run-click.log` and `run-kit.log`, and to `scenarios/results/other-*`;
- the loaded Django timing check;
- the Windows unit tests.

Still to do:
- read those results and fix anything they show;
- record the findings in the design doc and the README's test section (it still says 162 tests);
- ask before committing.

Nothing is committed.
