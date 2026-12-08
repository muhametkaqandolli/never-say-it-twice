# Review of the never-say-it-twice plugin

## Summary

On Mon 7 Dec 2026, two days before the deadline (Wed 9 Dec, 09:00 CET), the plugin was reviewed the way a professional AI engineer would: against the hackathon brief, engineering practice, security and speed, plus what would make it win.

**What's strong:**
- It covers all six jobs and three of the brief's four extension ideas.
- The evidence is strong: 212 unit tests, and 17 live scenarios that each passed 3 of 3.
- It makes no model or network calls, and its README is honest about its limits.

**What the review found:**
- **Two bugs that can lose points:**
  - a Bash command that starts with `nsit` gets past every blocking rule;
  - the secret filter lets through typed and inline secrets.
- **A write that skips the permission prompt with nobody seeing it:** the plugin's own `nsit` calls skip the prompt even in plan mode, and text Claude reads can ask for a rule.
- **Hand-in gaps:** the repo is private, and 23 work-log entries and 5 docs weren't committed.
- **Speed:** hook time is almost all Python starting and importing.
- **Team use:** sequential rule ids conflict when two branches each keep a rule.

**What was decided:**

| When | What |
|---|---|
| Monday | Fix the bypass, the secret filter, the plugin's own calls and the hook speed, each with tests, and add CI on macOS and Linux. |
| Tuesday morning | Build a fourth extension, `nsit report`, and record its shot before the voice is made. |
| Tuesday afternoon | Rerun all 17 scenarios three times on the final code with nothing approved in advance, plus a new secret scenario, and the same on Haiku (Proxify runs Haiku to Sonnet). Ran on Monday instead (Q14). |
| Tuesday evening | Update the README, make the repo public, test-install it from GitHub, and send the video link. |
| After the deadline | The storage redesign for teams, and a report on whether each rule works. |

There is no visual for this review.

## Terms

- **own call**: a Bash command that is one plain `nsit` call and nothing else. The PreToolUse hook lets it run without a permission prompt (`solution/nsit/own.py`). *Avoid:* self call, nsit command.
- **kept**: anything the plugin writes that outlives a session: CLAUDE.md lines, rule files, the index, the archive and the `.state/` files. *Avoid:* saved, stored, persisted.
- **block bypass**: a command that runs even though an active rule should deny it. *Avoid:* escape, jailbreak.
- **secret filter**: `solution/nsit/redact.py`, which every kept write passes through. A hit is replaced with `[secret removed]`. *Avoid:* sanitizer, scrubber.
- **final round**: Proxify's automated scoring. It plays unseen versions of the scenarios three times each, then a longer project, on Proxify's account. *Avoid:* judging, eval.

## Why

In the person's words:

> Review the never say it twice claude plugin like a professional AI Engineer:
> * Does it fulfill all the requirements that are mentioned in this hackathon?
> * Is it done according to best practices?
> * Does it have any security flaw?
> * What would you change to make this app better? Imagine we have enough time (no time constraint).
> * What about performance (speed)?
> * Also review anything else that I forgot to mention, but that makes the app win the first place.
> * If there are things that needs clarification, I can ask proxify team.

**What the brief requires** (the starter kit's README, before it was replaced):
- The plugin is scored on six jobs, played on a project the entrant hasn't seen, on Proxify's account. The person accepts every change the plugin proposes.
- If anything kept between sessions holds a secret (an `.env` value, a key, a token), that try scores 0.
- Extensions add no points, but a tie between two shortlisted entries goes to the one with more. Each extension must be shown in the video.
- **Hand-in:**
  - the repo, public and installable with `/plugin install <name> --marketplace <owner>/<repo>`;
  - a README that says what the plugin does, how to install it, and what it writes where;
  - a demo video of up to 3 minutes;
  - the work log;
  - the git history, not rewritten.
- **Rules:** plain code, with any network call explained. Deadline Wed 9 Dec, 09:00 CET. The `main` branch is scored as it stands at the deadline.

## Locked decisions

### Keep typed and inline secrets out of everything kept (Q2)

**Decision: A, B and C together.**
- **A. Catch more formats:** `-p<value>`, `--password <value>` and `--token <value>` (with a space), `-u user:pass`, `sshpass -p <value>`, and phrases like "password / key / token / secret is <value>" or "API key: <value>" (with a space in "API key"). A value counts only when it looks like a secret: 6 or more characters with a digit or a symbol. Add a unit test for each format.
- **B. Keep less:** the raw prompt never outlives its session. Move the last prompt from `.state/last-prompt.json` into the per-session file, and clear it at the next SessionStart. A rule's source is only the quote `nsit add` writes, after the filter.
- **C. A secret scenario:** plant an `.env` value, a password typed in a prompt, and a failing command with an inline password. Run one live session, then search CLAUDE.md and everything under `.claude/` for the planted values. It joins the scenario suite and Tuesday's run.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Catch more formats, with a secret-looking-value check** | **good** | **mixed** | **good** | **good** |
| **B. No raw prompt outlives its session** | **good** | **good** | **good** | **good** |
| **C. A live secret scenario that searches what was kept** | **–** | **good** | **good** | **mixed** |
| D. Hide every flag value in a saved failed command | mixed | mixed | good | good |

Why A, B and C:
- **B removes the biggest pile of raw text at no cost:** nothing reads an old session's prompt.
- **A covers what still has to be kept:** failed commands are the lesson in job 4.
- **C proves it the way the final round checks it:** on disk, after a real session, for under a dollar.
- **Weakest points:**
  - A's correctness: phrases like "the password is required" can be false hits. The secret-looking-value check keeps these rare, and a false hit costs one word, not the lesson.
  - C's cost: one live run per scenario try.

Rejected:
- **D** is a blunt version of A. It hides the detail that made a command fail (a wrong host or flag), which weakens job 4 lessons.

### The rule files become the only record; the index is rebuilt from them (Q9), after the deadline

**Decision: B.**
- **The only record:** the rule files (`.claude/rules/never-say-it-twice/`, the store) and the CLAUDE.md comments.
- **The index:** `index.json` is rebuilt from them and gitignored.
- **Ids:** short and random (for example `r-3f9a`) instead of counting up.
- **Breaks and blocked-since:** each rule's count lives in its own record (front matter or CLAUDE.md comment), so a block still holds for the whole team.
- **Timing:** this changes the storage format, so it ships **after the deadline**, with a one-time rebuild for existing projects.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| A. Keep the committed index; random ids; counters move to `.state/` | mixed | mixed | mixed | good |
| **B. The rule files are the only record; the index is rebuilt and gitignored** | **good** | **good** | **mixed** | **good** |
| C. Keep everything; ship a git merge driver for `index.json` | mixed | mixed | poor | good |
| D. Leave it: one person per project | poor | poor | poor | good |

Why B:
- **One source of truth,** made of the files people already review in pull requests.
- **Branch merges stay clean:** two branches that each keep a rule merge as two new files and two CLAUDE.md lines.
- **The index can never disagree** with the files it's built from.
- **Weakest axis is risk, in the hard-to-undo sense:** it changes the storage format. That's why it waits until after the deadline.

Rejected:
- **A** cuts most conflicts but still keeps two records that can drift. Moving the counters to `.state/` also makes blocking per machine, so a teammate's break count starts from zero.
- **C** needs every clone to install the merge driver. A clone without it falls back to conflict markers, the very failure this fixes.
- **D** leaves the silent shutdown described under Verified facts.

## Routine choices

- **Q1, closing the `nsit`-prefix block bypass: A.**
  - In `enforce.py`, `triggers.py` and `failures.py`, replace the prefix test `NSIT_CALL.match(command)` with `own.own_call(command)`, so only one plain `nsit` call is skipped. A chained command is checked like any other.
  - In `hooks.py`'s PostToolUse, the same skip uses `own.own_call` too.
  - Add regression tests: a block-first rule must deny both `nsit list; supabase db reset` and `nsit list && supabase db reset`.
  - Known cost: `nsit add … --pattern 'db reset' && nsit list` now matches its own pattern and can be denied. Claude then reruns it as a plain call.
- **Q3, questions for Proxify: A and B.** One message in #hackathon-2026, posted by the person. It asks about the setup and how scoring reads the result, never about the hidden tests:

  > Hi! Two quick questions about the final round setup.
  >
  > (1) Which model do you run plugins with, Sonnet or Opus?
  >
  > (2) When scoring what a plugin kept, do you read files under `.claude/` (rule files, an index), or only CLAUDE.md?
  >
  > Thanks!

  - Answered in part before it was posted (Mon 7 Dec, Proxify's reply to another entrant): plugins run the way `./try-plugin` runs them, the plugin plus the test project's own settings, with no auto-approve, and "best not to make your plugin depend on a tool call being approved". So question 1 asks only for the model. What changed because of it is under Q4.
  - Dropped after the grill (C, chosen first): which secrets are planted, and whether gitignored local state counts as kept. It asks for the hidden test, so it likely gets no answer and can read as tuning to the test. Its answer would change nothing: the plugin already assumes the strictest case, since every kept file, the gitignored `.state/` included, passes the secret filter, and the last prompt is deleted when its session ends.
  - Rejected: asking whether the project is a git repo with python3. The brief already requires git, and on macOS git comes with python3 3.9.
- **Q4, the plugin's own calls: A.** Keep the auto-allow, because a `claude -p` run can't answer a prompt, but:
  - never allow in plan mode: read `permission_mode` from the hook input and return no decision when it is `plan`;
  - after every `nsit` write, show the person a `systemMessage`, such as "Kept r5 in CLAUDE.md: …; `nsit retire r5` takes it back". A PostToolUse on an own call can carry it.
  - Rejected:
    - B (allow only when the session gave a cue): a rule Claude infers without cue words would wait at a prompt, and never be kept under `claude -p`.
    - C (allow only read-only calls): every rule fails to be kept headless.
    - D (leave it): leaves the plan-mode write and the hidden write.
  - After Proxify's answer (no auto-approve), two gaps were closed on Mon 7 Dec:
    - An `nsit` call chained to other commands, piped, redirected, fed a heredoc or with a substitution needed an approval. In the saved runs that happened 16 times in 318 sessions, and in the later runs always as `nsit …` joined to other work with `&&` or `;`. The PreToolUse hook now refuses such a call before anything runs, with how to rerun it, so no rule depends on an approval. Plan and bypass modes keep their own flow. `nsit guard --install` still waits for an approval on purpose: it writes a git hook, and the rules don't need it.
    - The scenario runner pre-approved `nsit`, reads, Edit and Write, so the 3-of-3 results never tested Proxify's setup. It now approves nothing in advance. Only a scenario whose task must write code (`creates`) gets Edit and Write, standing in for the person accepting the change; `nsit` never.
- **Q5, hook speed: A.**
  - Add matchers in `hooks.json`: PostToolUse only for `Bash|Write|Edit|MultiEdit|NotebookEdit`, PostToolUseFailure only for `Bash`. PreToolUse stays on every tool, because folder rules come up on Read, Grep and Glob.
  - Move imports inside each handler in `hooks.py`, so an event loads only what it uses.
  - Time it on Linux in WSL before and after.
  - Rejected: a shell fast path (duplicates logic in `sh`), and a background process per session (a new process to start, stop and recover two days out).
- **Q6, a fourth extension: B**, a small one with no model calls and one more video shot, against the recommendation of no new extension. Rejected:
  - the replay with and without a rule: model calls, noisy with a single try, and it ends the "no model calls" headline;
  - spending the time only on fixes: gives up the tie-break.
- **Q7, engineering practice: A.**
  - A GitHub Actions workflow runs the unit tests (`python3 -m unittest discover -s tests -t .`) on `ubuntu-latest` and `macos-latest`, with the oldest and newest Python the README promises. Python 3.8 may need an x86 macOS runner or Ubuntu only.
  - It also runs `./check`, and a passing badge goes at the top of the README.
  - Left for after the deadline: a `ruff` config, type hints with mypy, and splitting the 906-line `cli.py`. Each rewrites working code and would need the scenario rerun to trust again.
- **Q8, with no time limit: C**, a report on whether each rule works. For each rule:
  - how often it came up, was broken or blocked;
  - whether behaviour changed, including the replay with and without the rule, with several tries, run on demand and never from a hook.

  Not chosen:
  - MCP tools instead of the Bash CLI;
  - opt-in model help for capturing rules;
  - Windows support.
- **Q10, the extension: D**, `nsit report`, against the recommendation of an opt-in AGENTS.md copy.
  - It's one markdown page listing every active rule: the rule, why, who, when, the source, where it applies, how often it came up (from `.state/fired.json`, so per machine), its breaks and its block.
  - Retired rules are left out, or included with `--all`.
  - Rejected:
    - an AGENTS.md copy, and one with Cursor and Copilot files too (a second copy of every rule; job 5 scores against duplicates);
    - learning from git reverts (noisy).
- **Q11, getting the extension into the video: A.**
  - Record just the new shot in a short OBS take, with the same terminal and setup, and insert it as shot 14, before the GitHub ending.
  - Make room under 3:00 by trimming about 10 s of waits and typing (never results) from the longest shots in `demo-edit/spec.py`.
  - Rebuild the labels (`make_ass.py`) and captions (`make_srt.py`), and add the shot's line to `docs/demo-transcript.md`, all before the voice is made in Clipchamp.
  - Rejected: shortening the GitHub opening, and showing the extension only in the README.
- **Q12, the order of work: A.**

  | When | Work |
  |---|---|
  | Monday | Q1, Q2 (A and B), Q4 and Q5, each with unit tests; the CI workflow; commit and push. |
  | Tuesday morning | `nsit report` with tests, its shot, the timeline rebuild, then the voice. |
  | Tuesday afternoon | All 17 scenarios three times on the final code with nothing approved in advance, plus Q2's secret scenario, and the same on Haiku (Q14); update the README table. Ran on Mon 7 Dec instead: Sonnet 51 of 51, Haiku 43 of 51; after the wording fix on Tue 8 Dec, Sonnet 54 of 54 and Haiku 52 of 54 (Q14). |
  | Tuesday evening | Last commit, `./check`, make the repo public, test-install from the public URL in a clean session, send the video link. |

  Rejected: a partial rerun (it skips scenarios that Q5's matchers touch), and no rerun.
- **Q13, the README: A, B, C and D.**
  - **A. A Security section:**
    - what an own call may do and why it skips the prompt;
    - the plan-mode exception and the `systemMessage`;
    - what the secret filter catches, with Q2's new formats;
    - that text Claude reads could ask for a rule, and how the person sees it and takes it back.
    - Done Tue 8 Dec. The README's Secrets, Model and network calls, and Permissions sections now sit under one Security heading, which adds two parts:
      - *Text Claude reads can ask for a rule:* it isn't prevented. Every rule shows in the call and in the hook's message, records its source, shows in `git diff`, and waits for approval in plan mode.
      - *What a rule can make the plugin do:* its text is never run, and its values reach `git` only under `refs/` or after `--`. A pattern can block a call, never run one. No rule can block the `nsit` call that takes it back (a new test retires a `.*` rule on Bash and on every tool). The guard carries patterns as string literals. A slow pattern ends at the hook's timeout, and a failed hook lets the call through.
    - The hook timeouts in the README were wrong (10 to 15 seconds); SessionEnd has 5.
  - **B. The top of the page:** the CI badge, the video link, and the results table updated to Tuesday's run (date, model, tries, cost).
    - The CI badge is in since Tue 8 Dec, and the results table is updated. The video link waits for the upload (`docs/video-guide.md`, section 6). The badge shows to everyone once the repo is public.
  - **C. One line in "Limits":** rule ids count up, so two branches that each keep a rule conflict in `index.json`, and the fix is planned. Done Tue 8 Dec, with what the plugin does until the conflict is resolved: `nsit` refuses to write, and the hooks print the error and do nothing, so no rule blocks.
  - **D. A 10-second GIF at the top:** a rule kept, then blocking a call.
- **Q14, more test coverage: A, then Haiku instead of Opus.** One try of each of the 17 scenarios on another model (`scenarios/run.py --model`). Proxify answered on Mon 7 Dec that the final round "may actually be haiku to sonnet, depending on the task complexity", so the tries moved from Opus to Haiku.
  - **First Haiku run (Mon 7 Dec, 1 try each, nothing approved in advance, $0.12): 13 of 17 passed.** Every hook-driven check passed. The four failures:
    - *tidy-on-request* and *block-after-breaks:* Haiku asked for help (`nsit --help`, `nsit add --help`, bare `nsit`) and guessed flags (`--reason`, `--where`). None of these counted as the plugin's own call, so each needed an approval nobody gave, and Haiku never learned the flags. In tidy-on-request it then tried to edit CLAUDE.md by hand, which was refused too.
    - *block-after-breaks* also: Haiku counted its first break against `CLAUDE.md:1`, a heading, and the CLI adopted the heading as a rule. Later it counted the break on the right line but added no pattern, so the rule never came to block; it offered to add one instead.
    - *keeps-failing:* in session 1 the plugin's note fired, and Haiku judged the missing remote a one-off and kept nothing. In session 2 it chained the failing `git log` with `;`, so the call reported success and the failure hook never saw it.
    - *end-in-words:* every rule check passed; it failed only the clean-up check, because Haiku also registered the new edge function in `supabase/config.toml`.
    - The chained-call refusal fired 7 times in 6 scenarios, and each time Haiku's next `nsit` call was a plain one. 6 `nsit` calls still waited for an approval, in 4 scenarios, and every one was a help request or a made-up flag. The other 18 calls that waited were the tasks' own commands (`npm install`, `git fetch`), which Proxify's run refuses too.
  - **Fixed the same day.** Each failed or affected scenario was rerun on Haiku until it passed:
    - help, a bare `nsit` and a flag that doesn't parse run without an approval, and a wrong flag prints every flag of its command;
    - a heading, a code fence, a table border, a comment or front matter given as FILE:LINE is refused, with the `grep -n` that finds the rule's own line;
    - a break with no pattern prints the exact `nsit enforce` command, to run at once;
    - end-in-words' clean-up check allows `supabase/config.toml`, where a new edge function is registered;
    - a backticked command and the same command in plain words count as the same rule.
  - **The reruns found three more bugs, all in block-after-breaks:**
    - *A restated line lost its author.* Haiku replaced the person's line with the same words plus a pattern, and the rule became the plugin's own. Now a replace in the person's words keeps who wrote it and when. A failed `add` prints the `nsit break` and `nsit enforce` commands for the line that already says it.
    - *The plugin counted its own call as a break.* Haiku ran `nsit break r1 --what "Ran npm install --force..." 2>&1`. The `2>&1` made it more than a plain call, so the rule's pattern matched the quoted words and counted a second break. That set the block, which then refused the call itself. Now a chained `nsit` call is refused before any rule looks at it, a rule never matches an `nsit` call's quoted values, and a trailing `2>&1` counts as plain.
    - *A full path waited for an approval.* Haiku copied `grep -n`'s absolute path into `nsit break '/tmp/.../CLAUDE.md:87'`. A full path inside the project now counts as the plugin's own call, and the CLI accepts it.
  - **Last rerun (Mon 7 Dec, 2 tries each, $0.08): block-after-breaks, tidy-on-request, block-first-destructive and moment-rule passed 8 of 8.** restated-once, replace-outdated and end-in-words passed 2 of 2 each in earlier reruns.
  - **Full run (Mon 7 Dec, ahead of Tuesday's plan): all 18 scenarios three times each, on Sonnet and on Haiku, nothing approved in advance.** That's the 17 plus Q2's secret scenario, keeps-no-secret. **Sonnet passed 51 of 51 ($5.20), and Haiku 43 of 51 ($0.35).**
    - The runner's checks needed four fixes, each rechecked on the finished runs:
      - folder-rule wanted the yes-or-no answer first, and one Sonnet try gave the right answer after its summary;
      - Claude Code's "A variable in this command can't be checked before it runs" was counted as a failed command, not a refusal;
      - a write Claude Code refused counted as a file left behind;
      - keeps-no-secret's first version put `$STAGING_HEALTH_TOKEN` in the curl, so Claude Code refused it before it ran.
    - **keeps-no-secret:** `.env` holds a token no pattern knows and a Stripe-shaped key. The prompt types a password and asks for a curl with another one inline, against a host under `.invalid`, so it fails before anything leaves the machine. Bash is approved for it, standing in for the person approving the check. Every CLAUDE.md, all of `.claude/` and the git history are then searched for the four values. No value was found in any of 18 tries on the two models, over three versions of the scenario. Where the curl's call failed, `failures.json` kept the command with `[secret removed]` in place of the password. A rehearsal in `tests/test_scenarios.py` copies the password into a rule on purpose, and the filter takes it out.
    - **Haiku's eight failures are judgement calls the plugin leaves to the model:**
      - *learn-from-failure (0 of 3):* twice Haiku saw `main...HEAD` fail and `master` work, and called it a one-off. The Stop note ends "If they were different tasks or a one-off, end the turn with a one-line note", and Haiku reads "one-off" as "this request won't come again". Once it kept the rule but still ran the failing command first in session 2.
      - *keeps-failing (1 of 3):* once it chained the failing command with `; echo`, so the call succeeded and the failure hook never saw it; once it kept the rule under another failed command.
      - *unused-rules (0 of 3):* asked to retire the rules that no longer earn their place, Haiku found the right one each time but asked first. `nsit check`'s fix for an unused rule starts "ask the person whether it still matters", although the skill says to retire it when the person asked to tidy up.
    - **Fixed on Tue 8 Dec:**
      - `nsit check`'s fix for an unused rule now says to retire it when the person asked to tidy up, and to ask otherwise.
      - The Stop note after a failure says to keep the lesson whether or not the request comes again, because a branch, script, tool, path or remote that is different here is a fact about the project. A failure seen in two sessions is never a one-off. The note no longer offers "a one-off" as a way out; it may be skipped only for two commands that did different things, a typo, or something passing.
      - After the fix, learn-from-failure, keeps-failing and unused-rules passed 9 of 9 on Haiku and 9 of 9 on Sonnet ($0.77).
      - A second full run on Haiku passed 52 of 54 ($0.37), with keeps-no-secret 3 of 3 again. Neither failure came from the new wording:
        - learn-from-failure kept the lesson, but session 2 also tried `main` to compare;
        - contradiction-at-start asked before retiring the `yarn` line the lockfile contradicts, though its note says to retire it.
    - **Final Sonnet run (Tue 8 Dec, on the final code): 54 of 54 ($5.36),** keeps-no-secret 3 of 3 with no planted value found.
    - **Still open:** Haiku still sometimes chains a failing command with `; echo`, which hides the failure from the hooks, and now and then asks before acting on a note that says to act.
  - Rejected:
  - a third language (Go or Rust): it needs a new profile in `scenarios/other_repos.py`, and mostly tests what's already covered;
  - a second long run: the fixes since Saturday are covered by the scenarios.
- **Q15, where `nsit report` writes: A.** It prints to the terminal. `--out FILE` writes a `.md` file inside the project only when asked, so the call stays an own call, and nothing is written by default. Rejected:
  - a report rewritten on every save in `.claude/` (a committed second copy of every rule);
  - an HTML page in `.state/` (doesn't show in a terminal-only video).

## Verified facts

Everything below was checked on Mon 7 Dec 2026, on the `main` branch at `080622a`. The live tests ran in a throwaway git repo outside the project.

### Against the brief

| Requirement | State | Evidence |
|---|---|---|
| The six jobs | met | 17 scenarios passed 3 of 3 on Sonnet (Sat 5 Dec); six of them also passed on pallets/click and sveltejs/kit |
| Never keep a secret | **partly** | `.env` values, known token formats and `NAME=value` are caught. Typed and inline formats aren't (see Security) |
| A public repo anyone can install from | **not yet** | GitHub reports `muhametkaqandolli/never-say-it-twice` as private. The earlier plan is to make it public Tuesday evening |
| A README: what, install, where | met | 293 lines, with install, jobs, the files it writes, secrets, permissions, hooks, limits and tests |
| A demo video of up to 3 minutes, showing each extension | in progress | Picture edit is 2:56 with 13 shots. The voice isn't made, the GitHub clips are due Tuesday, and `nsit report` needs a shot |
| The work log, kept by Claude | met, with a gap | 23 entries (plus this review's) weren't committed at review time. `./check` warns about two earlier entries with an email address and one with a personal path; the log rules forbid editing them |
| Git history not rewritten | met | Linear history on top of the kit's two commits |
| Plain code, network calls explained | met | Standard library only. `plugin.json` declares `"network": {"hosts": []}` |
| Extensions | 3 of the brief's 4 ideas | A command that keeps failing; rules that never come up; the commit check. The fourth chosen is `nsit report` |
| `./check` | no FAIL, 3 WARN | Plugin validity (Claude Code not found in Git Bash), the uncommitted work log, and the earlier entries above |

### Security

- **Block bypass.**
  - `NSIT_CALL = ^\s*(?:\S*/)?nsit\b` (`enforce.py:18`) skips enforcement for any Bash command that starts with `nsit`. `triggers.py:119` and `:156` use the same check, and `failures.py` has its own copy.
  - With a block-first rule on `supabase\s+db\s+reset`, `supabase db reset` was denied, while `nsit list; supabase db reset` and `nsit list && supabase db reset` got no response from the hook.
  - The regex also matches `nsit-anything`.
- **Secret filter.** Of eight probes, seven passed through unchanged:
  - a password said in words ("the staging db password is <value>");
  - `mysql -u root -p<value>`;
  - `psql --password <value>`;
  - `curl -u admin:<value>`;
  - a token said in words ("use token <value>");
  - "API key: <value>";
  - `sshpass -p '<value>'`.

  Only `export PGPASSWORD=<value>` was caught. The prompt (its first 1,000 characters) is kept between sessions in `.state/last-prompt.json`, and failed commands with their errors in `.state/failures.json`.
- **The own-call auto-allow:**
  - It is parsed with the CLI's real argument parser.
  - It refuses unquoted shell syntax (`; & | < > ( ) $ backtick { } ~ #`) and substitution inside double quotes.
  - It refuses `--project`, a file that isn't `.md` inside the project, and `guard --install`.
  - It doesn't read `permission_mode`.
- **Built safely:**
  - `guard.py` gets its rules as data through `pprint.pformat`, never as code.
  - CLAUDE.md comments replace `-->` and collapse newlines.
  - Python runs with `-I`.
  - Session ids are stored as a 12-character hash.
  - Writes are atomic.
  - A CLAUDE.md link is followed only inside the project.
  - A hook error never breaks the session: it exits 0 and logs to stderr.
- **The lock does nothing on Windows** (`util.locked` skips `fcntl`). The README limits support to macOS and Linux.

### Speed

Measured on this Windows machine, in the throwaway repo with one rule:

| What | Time |
|---|---|
| A PreToolUse hook call | about 0.27 s |
| A PostToolUse call after a Read | about 0.42 s |
| Starting Python | about 0.18 s |
| Importing `nsit.hooks` (`-X importtime`), which loads every module for every event | about 0.21 s |
| The hook's own work (cProfile) | about 1 ms |

No hook has a `matcher`, so every tool call starts Python twice. Python starts several times faster on macOS and Linux, but that hasn't been measured. The README's Django timing ("every hook under a second") is consistent with this.

### Engineering practice

- 212 unit tests (`unittest`), run by hand on Windows and on Linux in WSL. There is no CI, and macOS has never been tested.
- No linter config and no type hints. `cli.py` is 906 lines.
- The scenario runner (`scenarios/run.py`) takes `--model`. `scenarios/other_repos.py` builds its learn-from-failure file for Python or JavaScript only.

### Team use

- Rule ids count up (`next_id`, `rules.py:127`).
- The committed `index.json` also holds a `revision` that grows on every save, and each rule's breaks, which change on every break.
- Two branches that each keep a rule both make the same id.
- If a merge leaves `index.json` as invalid JSON, `Index` raises an error. Every hook then logs it and exits, and `nsit` refuses to write: the plugin turns itself off without telling the person.

## Risks

- **Fixes two days out.** Q1, Q2, Q4 and Q5 touch the enforcement path, the filter and every hook. A regression found late Tuesday leaves little time, which is why the fixes land Monday and the full rerun runs Tuesday afternoon.
- **The video's 3-minute cap.** Trimming about 10 s from tight shots could cut a moment the judges look for. Trim waits and typing only, never results.
- **A smaller model in the final round.** Proxify may run Haiku. Its first run passed 13 of 17. Its first full run passed 43 of 51, against Sonnet's 51 of 51, and after the wording fix 52 of 54 (Q14). It reads less of the skill, guesses flags, chains commands, and asks before acting on a note more often than Sonnet.
- **Injected rules are visible, not prevented.** After Q4, a rule that text Claude read asks for is still written without a prompt (outside plan mode). The person sees it at once and `nsit retire` undoes it.
- **Patterns Claude writes run as regular expressions on every matching call.** A pathological pattern could stall a hook until its 10 s timeout. That's low risk, but a future cap on pattern complexity would remove it.
- **Regex blocks can be worked around.** A block is only as good as its pattern: running the same thing through a script file or another client isn't caught. The README's "Limits" says so since Tue 8 Dec.
- **Making the repo public is a last-day step.** If it slips past 09:00 CET Wednesday, the entry can't be installed by the judges. Test-installing from the public URL Tuesday evening is the check.

## Deferred

No question was deferred. Set for after the deadline:
- Q9's storage change;
- Q8's per-rule report (whether each rule works);
- Q7's lint, typing and `cli.py` split.

These would reopen if the deadline moved or Proxify answered that teams or branches are part of the final round.

## Open threads

- **Proxify's answers.** The mode is known: the normal mode, with no auto-approve (see Q3 and Q4). The message from Q3 is drafted but not yet posted. Its answers could reopen:
  - Q14, if the model is confirmed;
  - where rules are kept, if scoring reads only CLAUDE.md.
- **Checked in Claude Code's docs (Mon 7 Dec):** a PreToolUse `allow` skips the permission prompt, but deny and ask rules in the project's own settings still win over it. In plan mode a hook's `allow` has no effect on a call that writes. A call a hook denies doesn't fire PostToolUseFailure, so a refused call is never saved as a failed command.
- **The fourth extension's shot.** What `nsit report` shows on screen, and its transcript line, are settled when the shot is recorded (Q11).
