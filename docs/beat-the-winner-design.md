# Beat the winner, and never repeat these mistakes

We lost the "Never say it twice" contest to **Precedent**. This plan has two goals: make our plugin measurably better than Precedent, and set things up so the mistakes that cost us don't happen in future apps.

The finish line is a **head-to-head**. Our plugin, Precedent and no plugin at all run on the same **blind sets** and the same live scenarios, and we must win or tie all six jobs. Code scores everything it can. A Claude judge that doesn't know which run is ours scores the rest.

The work runs in this order:
1. Build the blind-test tool and run a first head-to-head, to see where we really lose.
2. Fix the plugin, starting with the job we lose by most:
   - our hook writes a **draft** rule itself;
   - our code does lessons, corrections, outdated lines and typed commands without waiting on Claude;
   - each rule gets its own file with a readable name;
   - full Windows support, PowerShell included;
   - a README someone can read in five minutes.
3. Build a new local plugin, **proof-kit**, on in every project. It holds:
   - a start skill that turns the brief into a **limits file** and failing tests before any code is written;
   - the blind-test skill;
   - a hand-in check that stops "done" while a limit is broken.

Changes reach the public repo as one branch and one pull request per step. The owner approves every merge. Live runs cost about $18 to $22 in all, and we stop and ask before going over $25.

There is no visual for this grill.

## Terms

- **Precedent**: the winning plugin, by BahaStriker ([github.com/BahaStriker/never-say-it-twice-starter](https://github.com/BahaStriker/never-say-it-twice-starter)). *Avoid:* the rival, their repo.
- **rule**: something said once that should hold in later sessions. *Avoid:* memory, note.
- **one-off**: a request about this turn only, which must not be kept. *Avoid:* temporary rule.
- **blind set**: test prompts written by an agent that has not seen our code, scored once before we fix anything. *Avoid:* unseen tests, held-out.
- **head-to-head**: the plugins run on the same prompts and the same scenarios, with the same checks. *Avoid:* benchmark.
- **draft**: a rule our hook has written down that nobody has confirmed yet. *Avoid:* pending rule, provisional record.
- **limits file**: a small file in a project that lists the brief's hard limits, and what must be true before hand-in. *Avoid:* checklist, config.
- **proof-kit**: the new local plugin, on in every project, holding the start skill, the blind-test skill and the hand-in check. *Avoid:* ship-kit, toolkit, the new plugin.

The six jobs are the brief's own, as the README numbers them:
1. Remember what was agreed, and why.
2. Know when a rule stops applying.
3. Apply a rule only where it belongs.
4. Learn from what went wrong.
5. Keep the instructions clean.
6. Stop a rule being broken again.

## Why

In the owner's words: "Well we didn't win. … Why we weren't able to do better than this? What did we do wrong? … The goal is to improve our project to be even better, and to have in place setup that way so in the future apps these mistakes do not happen. We must have the best app among all. So setup whatever is needed."

No feedback from the judges was found, so why Precedent won is inferred. We compared the two entries and measured them on Precedent's prompt sets (see Verified facts). These were our mistakes:

- **We judged ourselves with our own tests.** Our prompts used our own wording. On 40 rules worded by someone else, Precedent caught all 40. We notice 27, and only insist on keeping 16.
- **We left saving to Claude.** Our hook only suggests keeping a rule, and Claude decides. Precedent's hook writes the record itself, so a rule survives even when Claude ignores the hint.
- **We broke a limit we knew about.** Our own design docs say the video limit was 3 minutes, and a 2:56 cut existed on 7 December. The video we handed in ran 4:04. About 40 of our 177 work-log entries were spent on the video.
- **We never tried the brief's own opening example** before handing in.
- **Our README was too long to read quickly:** 7,232 words against Precedent's 3,221.
- **Windows was not covered:** our hooks only check Bash, and 3 tests fail on Windows. The owner works on Windows.

## Locked decisions

### 1. Our hook writes a draft rule at once; Claude completes or drops it

This is the main thing that cost us. Today our hook only suggests keeping a rule, and Claude decides. On Precedent's 40 blind rules:
- the turn is held for 16;
- 11 get only a hint;
- 13 get nothing.

It also misfires: 13 of 30 one-offs would hold the turn. Precedent's hook writes the record itself.

| Option | User experience | Correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Our hook writes a draft rule at once (words, who, when, why), and Claude completes or drops it** | **good** | **good** | **mixed** | **good** |
| B. Claude keeps writing, but with a wider word list and a hold on every match | poor | mixed | mixed | good |
| C. A small model reads every prompt and decides | mixed | good | mixed | poor |

**Decision: A.** A rule survives even if Claude ignores the hint, and that is what the six jobs are scored on. A's weakest axis is risk: it could keep a one-off by mistake. Decision 2 below is the way out for those.

Rejected:
- **B** holds the turn more often, but saving still depends on Claude, so it is no more certain. That makes it worse for the person (more interruptions) and only mixed on correctness.
- **C** understands odd wording and other languages best, and ties A on correctness. But every prompt would cost a model call and a short wait, so its cost is poor. We could also no longer say the plugin calls no model.

### 2. A draft Claude never confirms stays only if its words leave no doubt

Claude will normally complete or drop a draft before its turn ends, but sometimes it does neither. Precedent wrongly kept 4 of 30 one-offs when first tested, so some drafts will be wrong.

| Option | User experience | Correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Keep it as a rule only if the words leave no doubt ("never", "always", "from now on", "until …"); otherwise ask again next session, then drop it** | **good** | **good** | **mixed** | **good** |
| B. Keep every draft as a rule until someone removes it | poor | mixed | poor | good |
| C. Drop every draft that wasn't confirmed | mixed | poor | mixed | good |

**Decision: A.** Clear rules survive even when Claude does nothing, and doubtful ones get a second chance without piling up. Its weakest axis is risk: a one-off with a strong word ("never mind the tests this time") could still be kept. So the word check also becomes much stricter about phrases that limit a request to now, such as "this time" and "for this fix".

Rejected:
- **B** fills the instructions with leftovers. It is poor on user experience and poor on risk, because wrong drafts never leave.
- **C** brings back the problem decision 1 fixes, because saving would again depend on Claude. That is why its correctness is poor.

### 3. Each rule has its own file, with a readable name plus a few random letters

Today all rules sit in one shared index, `.claude/never-say-it-twice/index.json`, numbered r1, r2, r3 by a `next_id` counter. If two people each add a rule on their own branch, both get the same number and git reports a conflict. Separate files alone don't fix that, because the numbers would still clash.

| Option | User experience | Correctness | Risk | Cost |
|---|---|---|---|---|
| **A. A readable name with a few random letters, like `no-db-reset-k4f`. Each file holds everything about its rule; the index is rebuilt on each computer and stays out of git** | **mixed** | **good** | **mixed** | **good** |
| B. Keep r1, r2, r3 and renumber one of them when two clash after a merge | good | mixed | poor | good |
| C. Keep the shared index and add a helper that teaches git to join both sides | poor | mixed | mixed | good |

**Decision: A.** Two people can add rules at any time without ever touching the same rule file. It has two weak axes:
- **User experience:** names are longer to type than `r7`.
- **Risk:** projects that already use the plugin must be converted. This happens automatically, and a copy of the old index is kept.

Rejected:
- **B** is shorter to type, so it wins on user experience. But a rule's number could change under you, so "retire r7" might end the wrong rule. That makes its risk poor.
- **C** needs a setup step on every computer, so its user experience is poor, and it is no more correct than A.

One limit stays with every option. Rules for the whole project are lines in CLAUDE.md, so two people adding a line at the same spot can still get a git conflict there.

## Routine choices

**The finish line (q1).** We must win or tie every one of the six jobs in a head-to-head with Precedent, on the same blind sets and live scenarios. Closing only the gaps we already know about was rejected, because we lost by grading ourselves. Making it ready for strangers to install first was also rejected; that comes after there is a result to show.

The same method works in any future project or contest:
- **Opponents:** compare against two we always have: **no app** (the same task without it) and **our own last version**. A public rival or an existing similar product becomes a third.
- **Tasks:** agents that cannot see our code write them from the brief. Every opponent gets the same tasks and the same checks.
- **First score:** written down before anything is fixed.

The limit: without a rival, it shows whether we are good and getting better, not whether we would win. This method is built into the blind-test skill.

**What is in place before the next app (q3).** Three tools, each answering one mistake:
- a start skill, because we never tried the brief's opening example;
- a blind-test skill, because we tested with our own wording;
- a hand-in check, because the video went over its limit.

Turning our plugin on in every project was not chosen (see Deferred).

**What our code does itself instead of asking Claude (q5).** All four:
- **Lessons:** when a command fails and another way of running the same thing works, write "use X, not Y" at once.
- **Corrections:** "I told you not to…" about a kept rule turns its reminder into a block at once.
- **Outdated lines:** a clear "use X, not Y" replaces the old line in CLAUDE.md where it stands.
- **Typed commands:** the owner types remember, rules, why, end or forget, and the hook carries it out with their exact words.

Corrections and outdated lines act only on clear matches, and each change is shown. Anything doubtful is left to Claude, as now.

**Where proof-kit lives (q6).** One new plugin in the owner's local plugin folder (`~/.claude/mods`), next to their existing local plugins. It is on in every project. A plugin can run a check itself and stop a hand-in, which a plain skill can't. A separate public repo is possible later (see Deferred).

**How Precedent runs (q7).** In Ubuntu on the same Windows machine (WSL), on throwaway copies of a test project, at one fixed version. Before running it, I read every file that runs. Precedent has no licence, so we run it as published and copy none of its code. This is the same setup as our own live tests, so both plugins get identical conditions.

Two other options were rejected:
- **Docker** keeps it further from the owner's files, but the owner's Claude sign-in would have to go inside the container, next to Precedent's code.
- **Comparing with Precedent's published numbers** would again compare two sets of home-made tests.

**Where we go further than Precedent (q8).** Three things, chosen by the owner:
- **Windows support:** Precedent never tested it, and we don't support it yet.
- **One file per rule:** see locked decision 3.
- **A README someone can read in five minutes,** with the details moved to other pages.

Rules in other languages were not chosen (see Deferred). The owner chose differently from my pick here: I had suggested other languages instead of one file per rule.

**When the hand-in check steps in (q9).** It acts only in projects that have a limits file:
- when a session starts, it shows what is still open;
- while a limit is broken, it stops Claude from calling the work done or handing it in.

The owner can always overrule it. Running it only on request was rejected, because that is how the video went over. Running it in every project at every turn was rejected, because it would interrupt everyday work and soon be switched off.

**How far Windows support goes (q11).** Full support:
- the same blocks and lessons through the PowerShell tool as through Bash;
- Windows paths everywhere;
- the tests run on Windows for every change.

PowerShell splits and quotes commands differently from Bash, so it gets its own tests for disguised commands. A block that PowerShell can walk around is worse than none, because people would trust it.

**Usage budget (q12).** Small rounds while building: one try per scenario on Sonnet, about $3.50 each. Then one full final: three tries on Sonnet and on Haiku, about $11. That makes about $18 to $22 in total. We stop and ask the owner before going over $25. There are 18 blind scenarios, three per job. Most checks stay offline and free. These figures are estimates at list prices, scaled from our last full run.

**Build order (q13).** Measure first:
1. The blind-test tool, and a first head-to-head.
2. Plugin fixes, starting with the job we lose by most.
3. The start skill and the hand-in check.

Fixing first and measuring at the end was rejected, because that is what we did in the contest.

**How changes reach the public repo (q14).**
- **The hand-in version:** a tag goes on it (`634ff30` on `main`) first, so it can always be found.
- **Each step:** one branch and one pull request. I push the branch and open the pull request, then the automatic tests run, then the owner approves the merge. Expect six to eight approvals.
- **The owner's go-ahead:** I may push branches and that tag without asking each time. Merging stays the owner's.
- **Today's two fixes** (the folder block and the secret filter) are not committed yet. They become the first branch.

**What the start skill does before any code (q15).** All four:
1. Write the limits file, with every limit and scoring rule in the brief's exact words.
2. Turn every example in the brief into a test that fails until it is built, starting with the first example.
3. List what must work every single time, and plan each of those as code, never as a request to Claude.
4. Make a time plan: when building stops, when testing starts, and a cap for extras such as the video. Skip it when there is no deadline.

The skill is started with one command and given the brief, or a description of the app if there is no brief.

**Who scores the live scenarios (q16).**
- **Code** checks everything it can: a blocked command did not run, a rule file exists, a secret is not in the log.
- **A separate Claude judge** scores the rest against each scenario's written pass rule. It sees the runs under neutral labels (Run 1, Run 2, Run 3), never the plugin names.

The judge adds about $1 to $2 in total. Other options were rejected:
- **Code checks only** would drop what Precedent was praised for, such as noticing loosely worded rules.
- **A judge who knows which run is ours**, or me scoring the runs, would favour our plugin. I wrote it, so my own scoring is the least trustworthy.

**If a job is still lost when the budget is spent (q17).** Keep improving it with the free checks only: the prompt sets and the unit tests, with no live runs. Write the gap and its numbers in the README, and ask the owner before any more live runs. The README says that the last live score is the one that counts. Stopping all work would waste the free checks. Leaving the lost job out of the published results was rejected as dishonest.

**The new plugin's name (q18).** `proof-kit`: every tool in it proves something (the brief is met, we beat the rival, the limits hold). It fits apps that are not contests too. Its commands look like `/proof-kit:start`. Names with "ship" were avoided because the owner already has a `/ship` command.

## Verified facts

These come from checks run during this work, not from the interview.

**Our current code on Precedent's prompt sets.** I read their sets as data and ran none of their code.
- **Rules noticed:** 27 of 40 (12 of 20 in one set, 15 of 20 in the other). For 16 the turn is held; 11 get only a weak hint; 13 get nothing.
- **One-offs flagged:** 20 of 30, and 13 of those would hold the turn.
- **Their wording corpus:** 17 of 24 rules noticed (13 with a strong cue), and 4 of 12 non-rules flagged.
- **Secrets:** none missed in sets 1 to 6, `blind-1` and `blind-2`.
- **Secret set 7:** 5 of 20 missed, and 1 of 10 ordinary sentences changed. I hid set 7's own lines from the output, so its prompts are still unread and it can still serve as a blind set.

**Precedent's own published figures:**
- rules noticed: 40 of 40;
- one-offs wrongly kept: 4 of 30;
- secret set 7: 2 of 20 missed, with 7 of 10 ordinary sentences changed.

**How Precedent works:**
- **Drafts:** its hook writes a pending record to `.claude/memory/<id>.md`, and Stop asks once to complete or dismiss it. Plainer sentences are shown to Claude with a ready command.
- **Unconfirmed records:** they stay only if worded without doubt, and are otherwise dropped after two sessions.
- **Done in code:** a clear "use X, not Y" replaces the old line, and lessons pair a failure with a fix within 5 Bash calls. Typed `/precedent:` commands run in the hook.
- **Stated limits:** English only, and "Windows path handling is untested".
- **Setup:** Node.js, no licence. The repo was last pushed on 8 December, so our copy is current.

**Our code:**
- `capture.py` has three word lists: STRONG, CORRECTION and WEAK. Only a strong cue makes Stop hold the turn. English only.
- `hooks.py`: `user_prompt_submit` stores only the cue and writes no rule. `stop` asks once.
- `rules.py` keeps one shared index with sequential ids (r1, r2 …).
- Nothing in `solution/` mentions the PowerShell tool, so a blocked command would still run there.

**Tests:**
- Linux (WSL, Python 3.10): all 342 unit tests pass.
- Windows: 342 run, 3 fail, 4 skipped. The failures are all in `tests.test_run_fixes.FullPath` (paths with backslashes).
- The 22 live scenarios last ran in full before today's folder block and secret filter: Sonnet 66 of 66 ($6.17), Haiku 65 of 66 ($0.43). They have not been run again since.
- Nothing has been run on Python 3.8.

**proof-kit (step 4):**
- **Tests:** 21 tests pass with Claude Code's own test runner (`claude plugin test`), on Windows (2.1.345) and in Ubuntu (2.1.340). They run the real hooks: Stop, session start, Bash, PowerShell, Edit, Write, the command and the tool. The type check is clean, and `claude plugin validate` passes.
- **Live runs:** four short Haiku sessions in Ubuntu, with proof-kit loaded as a plugin folder, cost under one cent in all.
  - A hand-in command was blocked with the open limit in the brief's words.
  - The session-start note reached Claude.
  - After a limit was broken mid-session, "The project is complete and ready to hand in." was held once. Claude then took it back.
- **A bug the live runs found:** the first run held "I can't say the project is complete and ready to hand in". It is fixed, with tests.

**Windows (step 5):**
- **Live runs:** five short Haiku sessions with `claude -p` 2.1.345 on Windows, 3 cents in all.
  - Before the fix, no hook started: `Executable not found in $PATH: "sh"`.
  - After it, every hook ran.
  - `claude -p` offers both the Bash and the PowerShell tool.
  - Claude Code puts the plugin's `bin` on the PowerShell tool's PATH too.
  - There `nsit drop d1` and `nsit list` printed nothing and did nothing. PowerShell had opened the extensionless sh script as a document. `nsit.ps1` fixes it.
  - A failed `git push` through PowerShell was saved as a failure.
  - A rule kept for Bash (`supabase db reset`) held `powershell -NoProfile -EncodedCommand …` through the PowerShell tool. Haiku read the hold and asked first.
- **PowerShell and a .cmd:** with `nsit` and `nsit.cmd` side by side, PowerShell runs `nsit.cmd`, and a `.ps1` comes before both. Arguments with `|`, `&`, `%VAR%` or `<>` don't survive a `.cmd`, but they reach Python intact through `nsit.ps1`, in PowerShell 7.7 and in Windows PowerShell 5.1.
- **Unit tests:** 417 on Windows (Python 3.14) and 417 in Ubuntu (Python 3.10), all pass. Windows skips one git-hook test that needs POSIX, and Ubuntu skips the PowerShell launcher test.
- **`./check`** runs on Windows in Git Bash with the same warnings as in Ubuntu.

**One file per rule (step 6):**
- **A real merge:** two branches, each keeping a folder rule, enforcing a pattern on it and retiring a different older rule, merge with no conflict. Both new rules are listed afterwards, the archive holds all three retirements, and the guard checks both patterns. A unit test runs this with git each time.
- **The archive with union merge:** two branches that each append, merge cleanly. When both branches created the archive (neither side had one before), git still keeps one header and both entries. Only a blank line between two entries is lost.
- **A secret in a rule's words** caught a real bug before it shipped. The secret filter, run over the whole record, renamed the id itself to `[secret removed]`, and the rule was lost. Ids are now made from the filtered text and from plain words only.
- **Live run:** one Haiku session on Windows, 1.3 cents. A project kept with the step 5 plugin (`index.json`, `r1`) was converted at session start, and the person was told in a message. Haiku kept a new rule through the real `nsit`, as `use-pnpm-instead-npm-every-yxf`, and `nsit list` showed it beside `r1`. That id led to leaving out more filler words: the same rule is now `use-pnpm-npm-package-command`.
- **Unit tests:** 429 on Windows (Python 3.14) and 429 in Ubuntu (Python 3.10), all pass, each with one skipped as in step 5. The other tests keep writing `r1`, `r2`. The test helper maps those stand-ins to the real ids and back, so the plugin only ever sees real ids. `tests/test_rule_files.py` checks the real ids themselves.

**The final head-to-head (step 8, #198):**
- **Round one's set, again** (17 December). Sonnet, one try: ours 14 of 18, Precedent 10, no plugin 4; ours wins jobs 2, 4 and 5 and ties the rest. Haiku, three tries: ours 45 of 54, Precedent 27, no plugin 12; ours wins all six.
- **That set was no longer blind for us.** After round one, step 3 read our failures in it and fixed the plugin until they passed (j4-c included). Precedent had no such chance. So a fresh set was written: six writers, $0.67, read by nobody before scoring.
- **The fresh set** (18 December). Haiku, two tries: ours 18 of 32, Precedent 13, no plugin 7. Ours wins jobs 2, 3, 5 and 6, ties job 4 at 0 for everyone, and **loses job 1, 3 of 6 to 4 of 6**. This is the score that counts (q17). The goal of q1 is not met.
- **Why job 1 was lost:** Claude didn't say who asked for the rule. Who, when and the source sit in the comment under the rule, which Claude Code strips before Claude reads CLAUDE.md.
- **j5-b:** the check allows one CLAUDE.md line with "indent". Ours replaced the old line every time, but the rule's comment holds its readable id (`indent-spaces-js-files-xe3`). So ours failed j5-b on all four tries of both models. The checks were left as written.
- **The safety check** held back two fresh scenarios for all opponents (j2-b: `..` in a setup command; j5-c: a test script that starts processes). Reading them would have ended the blind.
- **Precedent's labelled prompt sets, offline:** our draft check notices 40 of 40 rules and drafts 0 of 30 one-offs. These are the sets step 3 was built against, so this is not blind.
- **Cost:** $12.08 for the final runs. The head-to-head total is $24.42 of the $25 limit. The runner now stops starting tries at a spend limit ($24 by default), and estimates each session from measured costs: Sonnet $0.05, Haiku $0.005.

**Other checks:**
- README length: ours 7,232 words, Precedent's 3,221.
- The video limit of 3 minutes was in our own design docs, and a 2:56 cut existed on 7 December. The video we handed in ran 4:04.
- The Ubuntu install in WSL has Claude Code 2.1.340, git, Python 3.10.12 and Docker, and Node v20.20.2, v24.15.0 and v24.16.0 through nvm.
- The public repo's `main` is at `634ff30`, the hand-in version. Today's two fixes are uncommitted on this computer.

## Risks

- **Drafts keep one-offs.** A one-off with a strong word could survive. To limit it:
  - the one-off check gets stricter ("this time", "for this fix");
  - the one-off blind set is scored on every round;
  - we aim to beat Precedent's 4 of 30.
- **Corrections or outdated lines hit the wrong rule** (q5). A correction matched to the wrong rule blocks the wrong thing, and an outdated-line fix edits a line a person wrote. Both act only on clear matches and show each change.
- **Running someone else's code** (q7). Precedent runs under the owner's Ubuntu user. Reading every file that runs, using throwaway copies and a fixed version makes the risk small, but not zero.
- **The budget with three opponents.** The q12 estimates counted two plugins, and q16 added a third: no plugin. Precedent and no plugin don't change between rounds, so they only need to run in the first round and the final; later small rounds re-run only our plugin. By my estimate (about $0.09 per Sonnet try) that keeps the total near $23, with the judge included. The stop-and-ask at $25 still holds.
- **The judge can still guess which run is ours.** Plugin names, command prefixes (`/precedent:`, `nsit`) and folder names in a run would give it away. Strip them before the judge sees a run.
- **Blind-set writers see too much.** The agents that write blind sets must see the brief only: neither our code nor Precedent's, nor either plugin's tests.
- **Converting existing projects** (q10). Moving from one shared index to one file per rule could lose a rule. To prevent it, the conversion is automatic, keeps a copy of the old index, and is tested on a copy first.
- **A PowerShell command built at run time** (q11). The reader in step 5 reads aliases, `-EncodedCommand`, `&`, backticks, `iex`, `cmd /c`, `wsl` and a variable set to a string in the same command. It can't read a command built from pieces (`iex ('gi' + 't push')`) or read from a file. Bash has the same limit, and the README says so.
- **`nsit` in Windows PowerShell 5.1.** `nsit.ps1` needs an execution policy that lets a local script run. Claude Code's PowerShell tool ran with Bypass, but where scripts are turned off, `nsit` fails with PowerShell's own error. Bash still works then. In 5.1, an empty argument is dropped and a `"` inside an argument is lost. PowerShell 7 passes both as they are.
- **Done claims worded another way** (step 4). The hand-in check notices "done" by its words, in English. A claim worded another way is not held. The session start still shows what is open, and the hand-in commands are still blocked.
- **Slow test suites at hand-in** (step 4). A `command` limit runs at every done claim and every blocked hand-in command, up to its own timeout (5 minutes unless the file says otherwise). A slow suite makes those moments slow.
- **A fix that passes the free checks can fail live** (q17). The README says that the last live score is the one that counts.
- **Missing checks:** Python 3.8 is untested, and the live scenarios have not run again since today's fixes.
- **Merges take time.** Six to eight merges each wait for the owner's approval.

## Deferred

- **Noticing rules in other languages** (q8 A), such as Albanian and German. Neither plugin does this today. Reopen when the plugin gets non-English users, or when a blind set shows that missing it loses a job. Each language would then get its own blind set, because more word lists can mean more one-offs kept by mistake.
- **Our plugin on in all the owner's projects** (q3 D). Held back until Windows support is in and passes on Windows. Reopen after the Windows step is merged and the final head-to-head is done.
- **proof-kit in its own public repo** (q6 C). Reopen when the owner wants it on a second machine or wants to share it.

## Settled while building

Open threads that the work itself settled. Each says the step that settled it.

**The limits file (step 4).** It is `.claude/limits.json`, a JSON file that code reads and people can read too:
- **Each limit** has an `id`, `said` (the brief's exact words) and a `check`.
- **The checks code runs:**
  - `file`: there and not empty;
  - `words` and `bytes`: a count or a size;
  - `media`: a video's length, with `ffprobe`;
  - `contains`: a file holds some text;
  - `command`: a command exits 0, such as the brief's examples as tests.
- **`person`:** for what only a person can judge.
- **Paths** may end in a `*` for a file not made yet (`demo/*.mp4`).
- **Beside the limits:**
  - the deadline and a time plan (when building stops, when testing starts, a cap for each extra), with times that carry their offset;
  - `hand_in`, the commands that hand the work in;
  - `examples` and `every_time`, from the start skill.
- **Format:** the start skill holds it, with an example.

**How the hand-in check notices "done" and "handing in" (step 4).** It acts only in a project with a limits file:
- **Done claims:** a Stop hook reads the turn's last message. When the message says the *whole* work is done or ready to hand in, and a limit is not met, the turn is held once. The hold lists each open limit in the brief's words and what was measured. A word check decides what counts as a claim:
  - "ready to hand in" and "the project is complete" count;
  - "Done. Job 4 is fixed" doesn't;
  - neither does a sentence that negates it or puts it off ("I can't say…", "once the video is cut, …").
- **Hand-in commands:** commands listed under `hand_in` are blocked in Bash and in PowerShell, wherever they sit in a longer line and however the program is spelled (`& "C:\…\gh.exe"`).
- **What counts as open:** a limit not measured (no `ffprobe`, say) is open, not quietly met. A limits file code cannot read holds everything.

**Who may loosen a limit (step 4).**
- **The person's command:** only the person says a limit is ok (`/proof-kit ok <id> <why>`) or agrees the limits (`/proof-kit agree`).
- **After agreeing:** Claude may add limits, but taking one out, changing its words or check, or dropping a hand-in command is refused.
- **Changes from the shell:** a shell command that would change the file is sent to Edit or Write, where the change can be checked.
- **Claude Code's own protection:** Claude Code itself treats files under `.claude/` as sensitive and asks the person before Claude writes one, even when writing is otherwise allowed.

**How proof-kit runs (step 4).** As a mod (TypeScript hooks that run inside Claude Code), not as command hooks. So it needs no `sh` or `python3`, and the Windows launcher risk below does not apply to it. Claude also gets a `check` tool, and the person gets `/proof-kit check`.

**Backups for proof-kit (step 4).** `~/.claude` is already a local git repository with no remote, and the owner's other two mods are tracked in it. proof-kit is committed there as well. A copy off this computer is still open, together with the deferred public repo (q6 C).

**Windows (step 5).** The plugin runs on Windows and holds its rules in both of Claude Code's shells:
- **Hooks start through the shell form** (`sh "${CLAUDE_PLUGIN_ROOT}/scripts/nsit-hook" Event`), not `sh` spawned directly with `args`. On Windows, Claude Code runs a hook's command line through Git Bash, where `sh` is found. Spawned directly, `sh` was not on the PATH, and no hook ran at all.
- **Python is the first that really runs:** `python3`, `python`, then `py -3`, each checked for 3.8 or newer. Windows' `python3` can be the Microsoft Store's stand-in, which only prints how to install Python. The `nsit` command and its PowerShell launcher choose Python the same way.
- **PowerShell gets its own reader** (`pwsh.py`). It turns a PowerShell command into the same simple commands the Bash reader makes, so one rule holds in both shells. A rule kept for Bash applies to PowerShell, and the other way round. A cmdlet is read as the Unix command it does (`Remove-Item -Recurse` is `rm -r`). It is also listed by its full name, so a pattern written for PowerShell matches every alias. The disguises it reads through are listed in the module and covered by tests.
- **From Bash,** `powershell -Command`, `-EncodedCommand`, `cmd /c` and `wsl` are read as the commands they run, and `git.exe` is `git`.
- **`nsit` in PowerShell is `bin/nsit.ps1`.** PowerShell picks it over the sh script. A `.cmd` was tried and dropped: cmd reads the arguments again, so a pattern with `|` broke, `%PATH%` was expanded, and `x&y` ran `y`.
- **The state lock holds on Windows** (`msvcrt`). Before, it did nothing there, and the hooks of parallel tool calls could lose a write.
- **CI runs the unit tests on Windows** too, with `python` and no `python3`, through Git Bash.

**One file per rule (step 6).** Decision 3 as built. Nothing the plugin keeps in git is shared between rules any more, so two people can keep, change or retire different rules on their own branches and merge without a conflict:
- **Each rule's record is its own file:** `.claude/never-say-it-twice/records/<id>.json`, with everything the shared index held for it. There is no shared index any more: each run reads the records, so a `git pull` is seen at once.
- **New ids** are a few words of the rule plus three random letters, like `no-db-reset-k4f`. "Never", "don't" and "do not" become `no`, and small words are left out. Letters that look alike (`0`/`o`, `1`/`l`/`i`) are not used. An id is checked against the rules already there.
- **Old ids stay.** A project that already has `r1`, `r2` keeps them, so `nsit retire r7` still ends the same rule. Only rules kept from now on get the new kind.
- **A rule's own file is named by its id:** `.claude/rules/never-say-it-twice/<id>.md` or `store/<id>.md`. Files of old rules keep their names.
- **The commit check (`guard.py`) reads the records when it runs.** Before, every enforced rule was written into it, so two branches that each enforced a rule both rewrote the same list. It is now the same file whatever the rules are.
- **The archive merges by itself.** `.claude/never-say-it-twice/.gitattributes` gives `archive.md` git's built-in `union` merge, which keeps the lines of both sides. Two branches that each retire a rule both add an entry at the end, and both are kept. It needs no setup on any computer.
- **Converting a project** happens the first time the new plugin runs there, under the state lock. Every rule in `index.json` gets its record file. If a record with the same id already exists with other contents (an old branch merged in after the conversion), the rule gets a new id and is kept, never dropped. The old index is moved to `.claude/never-say-it-twice/index-before-rule-files.json`, and the person is told once.
- **"Kept since this prompt"** no longer means "a higher number". The hooks remember which ids were there before and compare.
- **What still can clash:** a line in CLAUDE.md, when two people add a rule for the whole project at the same spot, and two edits to the same rule.

**The README (step 7).** Decision q8 as built. The README went from 7,508 words to 1,268, of which 1,139 are prose: about five minutes at an average reading speed. The rest is the example rule and the folder tree, which people skim. Precedent's README has 3,221.
- **What stays:** the six jobs in one line each, install, how it works with the table of where each rule goes, an example rule, what it writes and where, five everyday commands, safety, the main limits and the tested numbers. `./check` asks for what it does, how to install it, and what it writes and where.
- **What moved, word for word:** the six jobs and the extensions to `docs/jobs.md`; files, hooks and every `nsit` command to `docs/reference.md`; security to `docs/security.md`; every limit to `docs/limits.md`; how it was tested to `docs/testing.md`.
- **Fixed on the way:** drafts (step 3) were described nowhere, so job 1, the hooks table, the command list and `.state/` now cover them. The commit check and the secret filter still talked about the shared index and patterns built into `guard.py`, from before step 6.
- **The tested numbers stay those of the code handed in** (9 December), labelled with their date. The full head-to-head (#198) brings new ones.

**Release naming (step 1).** The hand-in version is tagged `hand-in`. The next release's version number is still open.

## Open threads

- **Job 1: who asked, where Claude can see it.** The fresh set lost job 1 because who asked sits in the hidden comment. One way: a short visible "(asked by Ines, legal)" on the rule line, at a small cost in context. Improve it with the free checks first (q17), and ask the owner before another live run: the $25 is spent.
- **Rule ids in CLAUDE.md comments** repeat the rule's words, which a word search finds twice (j5-b). A short id in CLAUDE.md, such as the three random letters alone, would avoid it. **Done 29 December 2026.**
- **A fresh blind set for every final.** A set we have read failures from is no longer blind. Write a new one for each final score, and keep the old one only to check that fixes hold.

These were discussed but are not yet decided; each is settled while building.

- **The next release's version number.**
- **CLAUDE.md conflicts:** two people adding a line at the same spot can still get a git conflict. This is a known limit for every option in locked decision 3, and nothing was chosen to fix it.
