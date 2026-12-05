# Other repos: all 12 tries pass, after one more plugin fix

## Their words

(none since the last entry: the rerun and the Windows tests finished in the background)

## What I did

- **The rerun of the five cut-short scenarios passed 7 of 10.**
- **Two failures were my script's check, not the plugin:** contradiction-at-start on both repos. Both answers recommended the right command (`uv add rich`, and pnpm for SvelteKit), but they named the retired `npm install` or `poetry install` line, which the check read as recommending it. I fixed the check to look only at the command used for the new dependency, and rechecked both runs from their transcripts. Both pass.
- **One failure was the plugin:** block-after-breaks on click.
  - After both corrections were counted, Claude widened the pattern with `nsit replace` and the same words. The new record lost the person's authorship and both breaks.
  - **Fixed:** a replace that keeps a rule's words is the same rule, so it keeps its who, when, source, origin, breaks and block.
  - `replace` without `--rule` now keeps the words instead of failing.
  - The keep-rules skill now points to `nsit enforce` for a pattern-only change.
  - I added two tests. A third live try of that scenario passed ($0.17).
- **With remember-decision from the first run, all 12 tries pass.** The three runs cost $1.57 in all, against the approved estimate of about $1.50.
- All 184 tests pass in WSL, and 182 passed on Windows before the last two were added. `./check` has no failures. Its only privacy warning is about two entries from 4 December.
- **I recorded the other-projects runs and the Django timing** in the design doc's verified facts, and updated the README's test section: 184 tests, the other projects, and the hook timing.

## Files changed

- solution/nsit/cli.py
- solution/skills/keep-rules/SKILL.md
- scenarios/other_repos.py
- tests/test_other_repos.py
- README.md
- docs/never-say-it-twice-design.md

## Where it stands

Done, and waiting for them. Everything since 17629f3 is uncommitted until they say to commit and push: today's other-repos and timing work, the plugin fixes, the tests, the docs and six work log entries.
