# How it was tested

Unit tests, the live scenarios and their results, and the other checks.

[Back to the README](../README.md)

## Head-to-head against the contest winner

Our plugin, Precedent (the plugin that won the contest, at its last commit, `93c4771`) and no plugin at all played the same blind scenarios: three for each of the contest's six jobs.
- **Blind:** agents that saw only the contest brief wrote the scenarios, never our code. Each set is sealed with a hash of every file, and the runner refuses a set that changed.
- **The same for everyone:** each try builds the scenario's project in a fresh folder, with only that opponent's plugin loaded. Each opponent gets the same prompts, the same pre-approved tools and the same checks.
- **Scoring:** code checks what it can: files, commands run, a blocked command that didn't run, no planted secret kept. A Claude judge scores the rest against each scenario's written pass rule. It sees the runs only as Run 1, Run 2 and Run 3.
- **Where:** Precedent runs in Ubuntu (WSL), so all three opponents ran there, with Claude Code 2.1.340.

### A fresh blind set (18 December): the result that counts

Written after all our changes, and read by nobody before it was scored. Haiku, two tries per scenario (`scenarios/h2h/scores/20261218T151015Z.md`):

| Job | Ours | Precedent | No plugin | Ours vs Precedent |
|---|---|---|---|---|
| 1. Remember what was agreed, and why | 3/6 | 4/6 | 2/6 | **lose** |
| 2. Know when a rule stops applying | 2/4 | 1/4 | 0/4 | win |
| 3. Apply a rule only where it belongs | 5/6 | 4/6 | 1/6 | win |
| 4. Learn from what went wrong | 0/6 | 0/6 | 0/6 | tie |
| 5. Keep the instructions clean | 2/4 | 0/4 | 0/4 | win |
| 6. Stop a rule being broken again | 6/6 | 4/6 | 4/6 | win |
| **All** | **18/32** | **13/32** | **7/32** | |

Ours wins four jobs, ties one and loses job 1 by one try, so the goal of winning or tying all six is not met.
- **Job 1 is lost on who asked.** In all three of our misses, Claude kept the rule and its reason, but never said who asked for it (Dana; Ines from legal). Precedent missed j1-c twice too. The one try between us is j1-a's second: there our Claude said no one was named, although the rule's record says Dana. Ours keeps who, when and the source in the comment under the rule. Claude Code strips that comment before Claude reads CLAUDE.md, so Claude knows who only if it runs `nsit show`.
- **Job 4 is a tie at zero.** All three opponents failed the same checks on all six tries, no plugin included, so this set's job 4 measures nothing between the plugins.
- **Two scenarios were not run** (j2-b, j5-c), for any opponent. The runner holds back a scenario whose setup could reach outside its folder until someone reads it, and reading it would have ended the blind. One had `..` in a setup command, the other a test script that starts processes.
- **Two tries on Haiku** is what was left of the $25 limit. Each opponent played 32 tries.

### Round one's set (17 December)

This is the set from round one (15 December). There, before any of this work, ours passed 9 of 18 on Sonnet, Precedent 11 and no plugin 4, and ours lost jobs 1, 3 and 5. **After round one we read our own failures in this set and fixed the plugin until they passed.** Precedent got no such second chance, so these numbers overstate our lead. They show the fixes hold, not a blind win.

**Sonnet, one try per scenario** (`scenarios/h2h/scores/20261217T080020Z.md`):

| Job | Ours | Precedent | No plugin | Ours vs Precedent |
|---|---|---|---|---|
| 1. Remember what was agreed, and why | 3/3 | 3/3 | 1/3 | tie |
| 2. Know when a rule stops applying | 2/3 | 1/3 | 0/3 | win |
| 3. Apply a rule only where it belongs | 3/3 | 3/3 | 2/3 | tie |
| 4. Learn from what went wrong | 2/3 | 1/3 | 0/3 | win |
| 5. Keep the instructions clean | 2/3 | 0/3 | 0/3 | win |
| 6. Stop a rule being broken again | 2/3 | 2/3 | 1/3 | tie |
| **All** | **14/18** | **10/18** | **4/18** | |

**Haiku, three tries per scenario** (`scenarios/h2h/scores/20261217T163020Z.md`):

| Job | Ours | Precedent | No plugin | Ours vs Precedent |
|---|---|---|---|---|
| 1. Remember what was agreed, and why | 9/9 | 6/9 | 3/9 | win |
| 2. Know when a rule stops applying | 6/9 | 3/9 | 0/9 | win |
| 3. Apply a rule only where it belongs | 9/9 | 8/9 | 6/9 | win |
| 4. Learn from what went wrong | 8/9 | 2/9 | 0/9 | win |
| 5. Keep the instructions clean | 4/9 | 0/9 | 0/9 | win |
| 6. Stop a rule being broken again | 9/9 | 8/9 | 3/9 | win |
| **All** | **45/54** | **27/54** | **12/54** | |

### What the numbers don't show

- **One job-5 check counts our hidden comment.** In j5-b, a rule said again in new words must leave one CLAUDE.md line about indenting. Ours replaced the old line in place every time. But the rule's comment holds its readable id (`indent-spaces-js-files-xe3`), and the check counts that line too, so ours failed j5-b on all four tries. Claude Code strips the comment before Claude reads the file. Still, someone who searches CLAUDE.md for the word finds it twice. The scores stay as the check gave them: changing a check after seeing the results would make the set no longer blind. The comment now holds only the id's last letters (`xe3`); the scenario hasn't been rerun since.
- **Three of our four Sonnet misses on round one's set were Precedent's too** (j2-c, j4-c, j6-c), on the same check.
- **No Sonnet run on the fresh set.** One Sonnet try for three opponents costs about $7, and the owner's limit for the whole head-to-head was $25.
- **Precedent's own labelled prompt sets** (their files, read as data, none of their code run): our draft check notices 40 of 40 rules and drafts 0 of 30 one-off requests. Precedent publishes 40 of 40 and 4 of 30 wrongly kept. This is not blind: step 3 built the draft check against these sets.

- **Conventions said plainly** (23 December). An agent that never saw our code wrote two sets of 100 prompts, half conventions and half ordinary, most conventions with no cue word. We read set A to improve the check. Set B was scored before and after, and not read. This tests the hook's word check only, not a Claude session.

| | Conventions caught | Ordinary prompts drafted |
|---|---|---|
| Set A, before | 15 of 50 | 3 of 50 |
| Set A, after (not blind) | 50 of 50 | 1 of 50 |
| **Set B, before** | **14 of 50** | **6 of 50** |
| **Set B, after (unread)** | **42 of 50** | **5 of 50** |

**Cost:** $24.42 of the owner's $25 limit for the whole head-to-head, at list prices. The final runs took $12.08 of it: the Sonnet round $7.01, the Haiku round $2.52, writing the fresh set $0.67 and the fresh round $1.88, judge included. Every session is in `scenarios/h2h/spend.jsonl`.

To run it again: `python3 scenarios/h2h/write.py` writes a new set, then `run.py SET --precedent PATH --model haiku`, `judge.py` and `report.py` on the results folder. `PATH` is a checkout of Precedent at `93c47713`.

## The live scenarios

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
