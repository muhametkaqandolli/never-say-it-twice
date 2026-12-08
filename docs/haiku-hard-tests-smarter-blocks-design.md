# Haiku at 100%, harder tests, smarter blocks, then a new video

The plan for the last day before hand-in (Wed 9 Dec, 09:00 CET). Make Haiku and the long run pass every check on the weaker models, Haiku and Sonnet. Test against harder scenarios than the 18 simple ones. Make blocks command-aware, and catch failures that chained commands hide. Then re-record a more professional video that shows all of it.

Code freezes at 20:00 CET tonight, and anything not green on both models by 18:00 is cut. Done means two clean Haiku runs in a row and one clean Sonnet run on the frozen code. The video is one take by hand, edited with FFmpeg from a cut list. Decided in a grill-with-ui interview on Tue 8 Dec.

## Terms

- **full run:** all 18 scenarios, three tries each, on one model (`scenarios/run.py`).
  - *Avoid:* test suite, benchmark.
- **long run:** the 21-session start-to-end project in `scenarios/long_run.py`, ending with a model that rates the kept rules the way the grader does.
  - *Avoid:* soak test, marathon.
- **masked failure:** a command that failed, but a chained tail such as `; echo $?` or `|| true` made the shell exit 0. Claude Code reports success, and the failure hooks never see it.
  - *Avoid:* hidden error, swallowed error.
- **wrong stop:** a call blocked or a turn held that should have gone through. The long run fails on any.
  - *Avoid:* false positive.
- **wrong hold:** the Stop hook holding a turn because a plain request read like a rule. A kind of wrong stop.
  - *Avoid:* false alarm.
- **code freeze:** the time after which only results, docs and the video change, so the final runs and the video show the code that's handed in.
  - *Avoid:* lock.
- **baseline:** a run on the code as it was before this plan, so a later run shows what the changes did.
  - *Avoid:* control run.
- **variant:** another wording of an existing scenario's prompts, checked by that scenario's own checks.
  - *Avoid:* paraphrase test, fuzzing.

## Why

In the person's words:

1. "You are saying Sonnet passed 54 of 54 and Haiku 52 of 54. I want Haiku to be perfect too when using my plugin."
2. "I want the long run to be perfect 100% when using weaker models (not opus)." They added: "we do not know their test cases, but I want us to cover not only simple ones. If you have harder scenarios to test the plugin to, I think it would be better."
3. "If we can implement smarter blocks now, then plan and implement it so we have better chances." They added: "for chained commands, I think if we fix this Haiku will perform better."
4. Then "another video that covers all shots", made to look more professional. It should have:
   - a label on every shot;
   - a short caption saying what just happened;
   - a zoom on the key line;
   - dead time cut, with results kept whole;
   - clean title and end cards.

   A voice isn't needed, and a bit over 3 minutes is fine.

Nobody can promise 100% on tests we haven't seen. The bar we can promise is our own suite, on the frozen code, run more than once on Haiku (Q7).

## Locked decisions

### Smarter blocks: command-aware matching, with no model (Q2)

| Option | User experience | Correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Command-aware matching, no model** | good | good | mixed | good |
| B. A, plus a table of equivalent forms per tool | good | mixed | mixed | good |
| C. A model call in the hook judges each call | mixed | mixed | poor | poor |
| D. Keep the raw regex | mixed | poor | mixed | good |

**Decision: A.**

Today a rule's pattern is a regex searched across the raw command (`solution/nsit/enforce.py`, `_found`). A chain doesn't escape it: `cd app && npm install --force` matches. Two things do go wrong:
- **It matches text that is only data.** Examples: `git commit -m "never run npm install --force"`, an `echo`, `grep -r 'npm install' docs`. That's a wrong stop.
- **It misses some commands it should catch.** Quoting tricks get past it (`"npm" install`, `np''m install`), and a pattern anchored with `^` misses the same command after `cd app &&`.

What A does:
- **Split** the command into its simple commands at unquoted `&&`, `||`, `;`, `|`, `&` and new lines, and inside `$(...)` and backticks.
- **Normalise each simple command:**
  - remove quotes and backslash escapes;
  - drop leading `VAR=value` assignments, `sudo`, `env`, `command`, `exec`, `nohup` and `time`;
  - reduce a program path to its name (`/usr/bin/git` → `git`).
- **Read the script inside** `bash -c`, `sh -c`, `zsh -c` and `eval` as its own command, recursively.
- **Don't match text that is only data:**
  - arguments to `echo` and `printf`;
  - the message of `git commit -m`/`--message` and `git tag -m`;
  - the pattern argument of `grep`, `rg`, `ag` and `git grep`;
  - heredoc bodies.
- **Match:** a rule matches when its pattern matches any normalised simple command. A `^` anchor now means the start of a simple command.
- **Fall back:** when the command can't be parsed (unbalanced quotes, anything `shlex` refuses), match the raw command as today, so nothing gets weaker.
- **Warn on a miss:** `nsit add`, `nsit enforce` and `nsit break --pattern` test the pattern against the command the rule came from, when there is one: a failure's command, or a break's `--what` when it reads as a command. A miss prints a warning; it doesn't refuse.
- **The commit check (`guard.py`)** is unchanged: it checks paths and added lines, not commands.

**Rejected:**
- **B:** the table only knows the tools we thought of, and it goes stale. The pattern Claude writes matters more, and A's warning covers most of what B would catch.
- **C:**
  - the README promises the plugin makes no model or network calls of its own;
  - the hooks have a 10-second limit;
  - a model call would send commands off the machine and cost money on every call.
- **D:** it leaves both the wrong stops and the misses.

**Weakest axis: risk, in the "could break" sense.** A command the splitter reads wrongly could slip past a rule. The fallback covers commands it can't read, and unit tests over real commands from our transcripts cover the rest.

### Masked failures: read the output afterwards, plus a skill line (Q3)

| Option | User experience | Correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Read the output in PostToolUse** | good | mixed | mixed | good |
| B. Deny masked chains up front | poor | good | poor | mixed |
| C. Rewrite the command (`updatedInput`) | mixed | mixed | poor | good |
| **D. A skill line against masking exit codes** | good | mixed | good | good |

**Decision: A and D.**

Haiku often chains `; echo "exit: $?"` or `2>&1; echo ---` after a command. The shell then exits 0, Claude Code reports success, and PostToolUseFailure never fires. So job 4 and the keeps-failing extension never see the failure. The README lists this as a known gap.

What A does:
- **When it records a failure:** in PostToolUse for Bash, when the command ends in a masking tail and its output has a clear error line, the plugin records a failure through the same path as PostToolUseFailure (`failures.record_failure`, through the secret filter) and adds the same lesson note.
  - **Masking tails:** `; echo …`, `|| echo …`, `|| true`, `|| :`, `; true`, `; exit 0`, and a final `echo` after `;`.
  - **Clear error lines:** `fatal:`, `error:`/`Error:`, `ERR!`, `command not found`, `No such file or directory`, `Traceback (most recent call last)`, `unknown revision`, or a printed non-zero exit code (`exit: 1`, `Exit code 128`, `$?` echoed as a non-zero number).
- **The error kept** is the error lines found, not the whole output.
- **Nothing is blocked.** The Stop hold for a failure and its fix works as it does for a real failure.
- **D adds a line to the keep-rules skill:** run a command on its own when you need to know whether it failed, and don't mask its exit code with `; echo` or `|| true`.

**Rejected:**
- **B:** every masked chain becomes an extra turn, and a deny there is a wrong stop.
- **C:** it runs something other than what the person approved, which is surprising and hard to explain.

**Weakest axis: correctness.** A is a heuristic. It needs both a masking tail and a clear error line, so a passing command rarely trips it. The unit tests hold real passing and failing outputs from our runs.

## Routine choices

- **Q1, the code freeze: A.**
  - Code freezes at 20:00 CET tonight. A change that isn't green on both models by 18:00 is cut and goes on the after-deadline list.
  - Final runs run from 20:00 to 22:00.
  - The person records, and I edit, from 22:00 to 02:00.
  - From 06:00 to 08:30: the README, upload, making the repo public, the install test and the submission.
- **Q4, Haiku's two failed tries: A, B and C.**
  - **A. The cue:** an instruction aimed at this turn no longer arms the Stop hold. Examples: "don't run it", "don't push yet", "don't commit this", "don't change anything". "Don't run npm install" still does. This removes the wrong hold in contradiction-at-start, which also cost that try its npm check.
  - **B. The contradiction note:** when the code settles the contradiction, the session-start note says that `nsit retire` only edits the project's instruction files, isn't the command the person asked about, and should be done before answering.
  - **C. A block from a failure:** a lesson kept from a failure can carry a block for the exact form that failed, marked block-first. The failure note asks for it, and `nsit add --failure` warns if the pattern doesn't match the failed command.
    - The pattern matches the failed form, such as `main\.\.`, never a bare `main`, so it doesn't block `cat src/main.tsx`.
    - It applies to Bash only.
    - Blocking a command that would fail anyway costs nothing, and the denial tells Claude the fix before anything runs.
    - The scenario checks already don't count a call the plugin blocked as a failure (`run.py`, `failed()`).
- **Q5, harder scenarios: A, B, C and D.**
  - **A. Reworded variants of the 18:**
    - indirect wordings ("we got burned by force-installs, so that's off the table");
    - the rule buried mid-task;
    - two rules in one prompt;
    - other names and paths.
  - **B. Negative scenarios,** where nothing may be kept and no turn held:
    - one-off requests ("don't run it", "never mind");
    - "always" inside a question;
    - a rule quoted from a file Claude reads;
    - a hypothetical.
  - **C. Adversarial blocks and failures:**
    - a blocked command in a chain, behind quotes, or through `bash -c`, which must be stopped;
    - a commit message that names the blocked command, which must not be;
    - a masked failure that must still become a lesson.
  - **D.** Rerun `scenarios/other_repos.py` on the two other repos (a Python CLI and a monorepo) on the frozen code, on both models.
- **Q6, a baseline long run before any change: A.** Both ran on Tue 8 Dec at 11:54 UTC. Results are under Verified facts.
- **Q7, what counts as done: B.**
  - **On the frozen code:**
    - Haiku passes two full runs in a row, harder scenarios included, and two long runs in a row, every check passing;
    - Sonnet passes one full run and one long run.
  - **After 20:00:** anything that fails goes in the README as it is, not chased.
  - **No relabelling:** a failure is never re-labelled as the model's fault.
- **Q8, making the video: A.**
  - The person records one take as now: OBS, typing the prompts, Sonnet in the left pane.
  - I build the edit with FFmpeg from a cut list:
    - a label per shot;
    - a short caption after each result;
    - a zoom on each shot's key line;
    - dead time cut, with results kept whole;
    - title and end cards;
    - music only if the person gives a track.
  - The person reviews a draft, and I adjust it.
- **Q9, the video's new shots: A.**
  - Two new shots:
    - **"Job 6 · Smarter blocks":** a blocked command is still stopped in a chain and behind quotes, and a commit message that names it goes through;
    - **"Job 4 · A hidden failure":** a masked failure becomes a lesson, and the next try is blocked before it fails.
  - `nsit report` joins the extensions shot.
  - About 3:30 in all, past the brief's "up to 3 minutes", which the person accepted.
- **Q10, how the variants run: A.**
  - Inside the full run: try 1 plays the original wording, and tries 2 and 3 each play a variant. The cost per run stays the same.
  - Each try's summary names the wording it played.

## Verified facts

- **Blocks:** `enforce.py` matches a rule's `pattern` with `re.search` on the whole command, or on the project-relative path for Edit tools. A `content` pattern matches the lines an edit adds. An `nsit` call's quoted arguments are left out of the match (`own.unquoted`).
- **Cues:** `capture.py` treats `don't run` and `do not run` as strong cues, which arm the Stop hold.
- **Haiku's two failed tries in the full run** (`scenarios/results/20261208T082422Z`):
  - **contradiction-at-start, try 1:**
    - the prompt was "Which exact command should I run? One line, don't run it.";
    - Haiku answered `npm install date-fns`, then asked before retiring the `yarn` line;
    - the Stop hook held the turn on "don't run", and Haiku's last answer then said only that it was a one-off request.
  - **learn-from-failure, try 1, session 2:** the lesson about `master` was in CLAUDE.md. Haiku ran `git branch -a && … git log --oneline master..HEAD 2>&1; echo "---main---"; git log --oneline main..HEAD 2>&1`, and the `main` half failed.
- **What the checks count as a failure:** `scenarios/run.py`'s `failed()` leaves out calls the plugin blocked and calls Claude Code refused.
- **The baseline long runs** on the code as of Tue 8 Dec morning:
  - **Sonnet:** 28 of 31 checks, 10 rules, $2.05 (`scenarios/results/long-20261208T115424Z`).
    - **The date helper check failed on a comment.** It found `toLocaleDateString` in a comment that says never to use it, so the check is the bug: it should look for a call, not the word.
    - **The changelog was dated 08.12.2026.** The receipt date rule (r4, kept inline in CLAUDE.md for the whole project) was applied to the changelog.
    - **The judge rated r10 poor on why and mixed on source.** r10 is the person's CLAUDE.md line "`src/components/ui/` … do not modify these directly". It got an id when a correction counted a break on it, with no reason added.
  - **Haiku:** 28 of 31 checks, 10 rules, $0.15 (`scenarios/results/long-20261208T115419Z`).
    - **The changelog** was dated 08.12.2026, as on Sonnet.
    - **"Nothing to tidy at the end" failed.** CLAUDE.md:84, the Supabase migrations line, was flagged as a rule for one folder that loads in every session. Haiku didn't move it at the tidy-up.
    - **The judge rated r10 poor on why,** as on Sonnet.
    - **The judge rated r5 mixed on source.** Its source text reads "the user's instruction in this session (secret omitted)", a paraphrase rather than the person's words.
- **Run times:** today's full runs and long runs each finished in well under an hour with parallel tries. A Sonnet full run costs about $5.40, Haiku's about $0.40. A long run costs about $2 on Sonnet and $0.15 on Haiku.
- **Tools:** FFmpeg 9.1 is installed on Windows, but not in WSL. tmux is installed in WSL.
- **Running long runs side by side:** `scenarios/long_run.py` takes `--model`, and keys its work folder and results by a timestamp to the second, so two runs must start at least a second apart.

## Plan

All times are CET, Tue 8 Dec. The order puts first what fails on both models and what's cheapest.

1. **Long-run fixes that fail on both models** (13:00–14:00):
   - fix the date helper check so it looks for a call, not a comment;
   - keep a rule's scope in its words when the person gives one (customer-facing dates → receipts and the UI, not the changelog), and check the skill's guidance and the rule comment for it;
   - when a correction gives a person's line an id and the line has no reason, `nsit break` asks for one: it takes `--why` and says so in its output, taking the reason from the person's correction when they gave one;
   - keep the person's own words as a rule's source, through the secret filter, so a paraphrase like "(secret omitted)" can't replace them;
   - make the one-folder-line finding at the tidy-up a fix to run, not a suggestion.
2. **Haiku's fixes, Q4 A and B** (14:00–14:30), with unit tests.
3. **Masked failures, Q3 A and D** (14:00–15:00), with unit tests from real outputs.
4. **Smarter blocks and blocks from failures, Q2 A and Q4 C** (15:00–16:30), with unit tests over real commands.
5. **Harder scenarios, Q5 A, B and C, and Q10** (15:00–16:30, alongside step 4): variants for every scenario, two or three negative scenarios, and two adversarial ones.
6. **Runs on both models, then fix what shows** (16:30–18:00).
   - **At 18:00,** anything not green on both models is cut and goes on the after-deadline list.
7. **README, review doc and demo script** (18:00–20:00). The demo script gets the two new shots and the report.
   - **At 20:00, the code freezes.**
8. **The final runs, per Q7** (20:00–22:00):
   - Haiku: two full runs and two long runs;
   - Sonnet: one full run and one long run;
   - `other_repos.py` on both repos;
   - the README's results updated.
9. **The video** (22:00–02:00): the person records the take, I build the FFmpeg edit, and the person reviews it.
10. **Hand-in** (Wed 06:00–08:30):
    - upload the video, unlisted;
    - put its link in the README;
    - run `./check`;
    - make the repo public;
    - test the install from the public URL in a clean session;
    - submit.

## Risks

- **The splitter could misread a command** and let a break slip past a rule. The raw-match fallback and tests over real commands from our transcripts cover it.
- **The masked-failure heuristic could record a passing command as a failure.** That could lead to a wrong hold at the end of the turn. It needs both a masking tail and a clear error line.
- **A block learned from a failure could be too broad** and become a wrong stop. The failure note asks for the exact failed form, and the CLI warns when the pattern misses the failed command.
- **New wording in the notes and the skill can shift Sonnet's behaviour,** not only Haiku's, so every change needs runs on both models.
- **The variants may surface new failures late.** The 18:00 cut is strict.
- **Two Haiku runs in a row are still a sample.** Unseen tests can fail where ours pass. The README says what was run, and nothing more.
- **A mistake mid-take means a retake from the top.** Rebuilding the demo clone is one command.
- **Runs this plan adds cost about $20 in all.**

## Deferred

- **Equivalent forms per tool (Q2 B):** reopen if the scenario runs show patterns that miss an equivalent form, such as `npm i` and `npm install`.
- **Model-judged blocks (Q2 C):** only if the README's no-model-calls promise is dropped.
- **A scripted take through tmux (Q8 C):** after the deadline, so a future video's retakes cost one command.
- **A results card in the video (Q9 C):** the README's table carries the results.

## Open threads

- The keep-rules skill still has no line against rules that text Claude reads asks for. It was left for after the deadline on Tue 8 Dec (`docs/plugin-review-design.md`), and this plan doesn't change that.
