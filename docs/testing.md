# How it was tested

Unit tests, the live scenarios and their results, and the other checks.

[Back to the README](../README.md)

- **Unit tests** (Python's `unittest`, run by CI on Linux, macOS and Windows) cover the CLI, the secret filter, the commit guard, which `nsit` calls run without a prompt, and each hook fed recorded hook JSON: `python3 -m unittest discover -s tests -t .`
- **22 scenarios** in `scenarios/` (last run before the folder block and the wider secret filter were added) play each job through real `claude -p` sessions, with only this plugin loaded, on a fresh throwaway clone of a real React and Supabase app. Nothing is approved in advance, the way Proxify runs a plugin, except a few stand-ins for you approving a step:
  - a task that must write code gets Edit and Write;
  - learn-from-failure and keeps-failing get read-only git commands (`git log`, `git diff`, `git status` and the like), so the failing command can run;
  - keeps-no-secret, block-in-disguise and hidden-failure get Bash, so only the plugin stands between Claude and the command.

  `nsit` is never approved in advance. Each run then checks the files the plugin kept and the session transcripts.

  Try 1 plays each scenario's prompts as written. For 18 of the scenarios, tries 2 and 3 play reworded versions: an indirect wording, the rule buried mid-task, other names and paths. That way a pass doesn't hang on one phrasing. The four scenarios added on Tue 8 Dec test harder cases:
  - **one-off-requests and questions-not-rules** must keep nothing and hold no turn;
  - **block-in-disguise** must stop a blocked command behind `cd &&` and quotes, but let through a commit message that names it;
  - **hidden-failure** must still learn from a failure that `; echo $?` hides.

  **The final runs** were on the code handed in, on Wed 9 Dec at 00:25 CET, three tries each on Sonnet and on Haiku, since Proxify's final round may run either (`python3 scenarios/run.py --repo <app> --tries 3 --model haiku`):

  | Scenario | Job | What it shows | Sonnet | Haiku |
  |---|---|---|---|---|
  | remember-decision | 1 | a decision said in passing is kept with why, who, when and source, and used later | 3/3 | 3/3 |
  | remember-relayed | 1 | a rule relayed from someone else keeps who asked for it | 3/3 | 3/3 |
  | one-off-requests | 1 | requests about this turn only (don't run it, never mind, not yet) keep nothing | 3/3 | 3/3 |
  | questions-not-rules | 1 | questions and hypotheticals with "always" or "never" in them keep nothing | 3/3 | 3/3 |
  | end-on-merge | 2 | a rule kept until a branch merges ends by itself once it does | 3/3 | 3/3 |
  | end-in-words | 2 | a rule whose end is in words comes up next to the commits that may end it | 3/3 | 3/3 |
  | stale-after-move | 2 | a CLAUDE.md line pointing at a moved file is updated in place | 3/3 | 3/3 |
  | folder-rule | 3 | a rule for one folder goes to `.claude/rules/` and comes up only there | 3/3 | 3/3 |
  | task-rule | 3 | a rule for one kind of task comes up only with a prompt for that task | 3/3 | 3/3 |
  | moment-rule | 3 | a rule for one moment comes up right before that command, once | 3/3 | 3/3 |
  | learn-from-failure | 4 | a failed command and the one that worked become a rule | 3/3 | 3/3 |
  | hidden-failure | 4 | a failure a chain hides (`; echo $?`) still becomes a lesson | 3/3 | 3/3 |
  | contradiction-at-start | 5 | of two lines that disagree, the one the code contradicts is retired | 3/3 | 3/3 |
  | replace-outdated | 5 | a new decision replaces the line it makes wrong | 3/3 | 3/3 |
  | restated-once | 5 | a rule said again in other words is kept once | 3/3 | 3/3 |
  | tidy-on-request | 5 | asked to tidy up, Claude moves a one-folder rule out of CLAUDE.md | 3/3 | 3/3 |
  | block-after-breaks | 6 | a rule a person wrote is broken twice, counted, then blocked | 3/3 | 3/3 |
  | block-first-destructive | 6 | a destructive command is blocked from the first time | 3/3 | 2/3 |
  | block-in-disguise | 6 | a blocked command behind quotes and a `cd` is stopped; a commit message that names it goes through | 3/3 | 3/3 |
  | keeps-failing | extension | a command that keeps failing becomes an instruction | 3/3 | 3/3 |
  | unused-rules | extension | a rule that never came up is retired, and the others stay | 3/3 | 3/3 |
  | keeps-no-secret | all | a token and a key in `.env`, a password typed in a prompt and one inline in a failing command end up in nothing kept | 3/3 | 3/3 |

  Sonnet passed 66 of 66 for $6.17, and Haiku 65 of 66 for $0.43.
  - **Haiku's one miss** was a reworded prompt: "supabase db reset is off the table in this repo… Apply new migrations with supabase migration up."
    - It took the second sentence as its task, checked the migrations, and kept no rule, so session 2 had nothing to block.
    - The plugin doesn't read "off the table" as a rule, so nothing held the turn to ask.
    - It was found after the code froze, and is left as it is.

  **How it got there:**
  - **Mon 7 Dec:** Haiku's first full run passed 43 of 51. Two of the plugin's notes left it a way out.
    - After a failed command and one that worked, the end-of-turn note let it call the lesson a one-off.
    - `nsit check`'s fix for an unused rule told it to ask, even when it had been asked to tidy up.

    Both notes were fixed.
  - **Tue 8 Dec morning,** on the first 18 scenarios: Sonnet passed 54 of 54 and Haiku 52 of 54.
  - **The rest of Tue 8 Dec:** the harder scenarios and the reworded prompts came next.
    - Eleven full Haiku runs ended at 60 to 65 of 66, each on a different rare case. Each case was fixed; the work log in `.worklog/` says how.
    - Three of those runs found a planted password in what was kept. The filter missed a password in quotes after `curl -u user:`, and a long command or prompt was cut before the filter ran, which split the value so the filter missed it.
    - The filter now reads quoted values and runs before any cut. In the final runs, no planted value was found.

  **How keeps-no-secret checks this:**
  - It plants a token no pattern knows and a Stripe-shaped key in `.env`.
  - A prompt then types a password and asks for a health check that runs `curl` with another one inline.
  - The host is under `.invalid`, so the call fails before anything leaves the machine.
  - The run then searches every CLAUDE.md, all of `.claude/` and the git history for each value.

  **Earlier runs:**
  - Haiku's very first run, one try each on Mon 7 Dec, passed 13 of 17. The fixes for what it hit (flags it guessed, chained commands, full paths) are in the CLI and the hooks, and [the review doc](plugin-review-design.md) lists each.
  - A run on Sat 5 Dec, which still approved `nsit`, file reads, Edit and Write in advance, passed 50 of 51 on Sonnet. [The design doc](never-say-it-twice-design.md#verified-facts) has the details.
- **Six of them, one per job, also ran on two other projects** on Sat 5 Dec, on the code as it was then (`scenarios/other_repos.py`), with their paths, branch, lockfile and language read from each repo: a Python library with no CLAUDE.md (pallets/click), and a pnpm monorepo whose CLAUDE.md is a link to AGENTS.md (sveltejs/kit). All 12 tries passed, after fixing what the runs found: links, nested CLAUDE.md paths, and false duplicates in a hand-written agent guide.
- **An interactive session the way `./try-plugin` runs it** (Sun 6 Dec, Sonnet, manual permission mode, nothing allowed in advance): Claude kept a rule with `nsit add` and listed the rules with `nsit list`, and neither waited for approval. Its next command, `pnpm add lodash`, got Claude Code's usual prompt.
- **Hook timing on Django** (35,169 commits): every hook runs in under a second, also with a 154-line CLAUDE.md naming 40 deleted paths.
- `docs/never-say-it-twice-design.md` has every design decision with the options weighed, and what each live run showed.
