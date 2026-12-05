# Slow hooks on long history, fixed; the cut-short tries rerun

## Their words

> continue

## What I did

- **I profiled SessionStart on the loaded Django copy.** All of its 21 seconds went to the stale check's git history lookups. Each of the 40 missing paths cost two `git log` searches over 35,000 commits, about a third of a second each, up to the cap of 60.
- **I rewrote the lookup:**
  - A first pass over the same checks only notes which paths and scripts are missing, and which lines name them.
  - One `git blame` per instruction file finds when the file got its oldest line. A line can't go stale before its file was written, and a line reworded after a move must still find the move, so the bound is the file's age, not the line's.
  - One `git log` walk, back only to that date, finds every deletion of the missing paths. The lost-script lookup uses the same bound, and the renames are looked up once per commit.
- **I added three tests:**
  - a line reworded after a move still finds it;
  - a path gone before its file was written isn't searched for;
  - 30 missing paths cost at most 5 git calls.
  - All 182 tests pass in WSL.
- **The Django timing now:**
  - every hook is under a second, bare and loaded, and the slowest uses 6% of its timeout;
  - SessionStart went from about 27 s to 0.7 s, and Stop from about 25 s to 0.4 s;
  - the worst case left, an instruction file as old as the repo, is one 3.4 s walk.
- **The first try run:** on both repos, the usage limit hit during block-after-breaks, so only remember-decision gave real results. It passed on both. On SvelteKit the rule went into AGENTS.md and CLAUDE.md stayed a link, so the link fix holds live. I stopped my wait loop there, which never ended because it matched its own command line.
- **I started the five cut-short scenarios again on both repos,** 10 tries, to finish the approved run on the fixed plugin. They were still running when I wrote this.
- **I updated the README** for nested CLAUDE.md paths, written-through links, tools that aren't scripts, what isn't a duplicate, and the one-walk history read. I also added the measured hook times to the design doc's hook-timeout risk.

## Files changed

- solution/nsit/stale.py
- tests/test_other_repos.py
- README.md
- docs/never-say-it-twice-design.md

## Where it stands

Not finished:
- the 10 tries and the Windows tests are still running;
- then come their results, fixes for anything they show, the design doc's record of the run, and the README's test count;
- a commit, once they say so.
