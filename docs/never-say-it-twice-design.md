# Never say it twice: design and plan

## Summary

`never-say-it-twice` is a Claude Code plugin that learns a project while you work. It keeps every decision, rule and hard-won lesson as a **rule** that carries why, who said it, when, where it came from and where it applies, and it puts each rule where Claude Code delivers it best. Project-wide facts go in CLAUDE.md, folder rules go in `.claude/rules/` files with a `paths:` field, and task, moment and command rules go in the plugin's own **store**, which hooks inject at the right moment. The in-session Claude records rules through a small Python CLI. A keyword check on each prompt prompts it to, and a Stop-hook guard makes sure it did. The CLI chooses the file, writes the metadata, keeps an **index**, lists similar rules so Claude replaces an old one instead of adding another, and redacts anything that looks like a secret. Hooks then run each rule's life:
- they **retire** a rule when its end condition is met;
- they flag instructions whose **anchors** have moved, including lines the project wrote itself;
- they flag duplicates, contradictions and lines in the wrong folder;
- they turn a failure into a rule once Claude finds the fix;
- they remind on the first **break** of a rule and block the action from the second.

The plugin makes no model or network calls of its own; it only runs local `git`. It's written in the Python 3 standard library and tested in WSL Ubuntu with unit tests and a scenario runner that plays each job three times against a pinned, throwaway clone of your own `veturo-app`, which the demo video also uses. The build goes foundation first on Friday, then one job at a time, with Tuesday for the long run, README, demo video, making the repo public and testing the install. The deadline is Wed 9 Dec, 09:00 CET.

## Terms

- **rule**: one thing the plugin keeps about the project (an instruction, decision or hard-won fact), together with why, who said it, when, where it came from and where it applies. *Avoid:* memory, entry, note.
- **scope**: where a rule applies: a set of file paths, a kind of task, or a command. A rule with no scope applies project-wide. *Avoid:* context, area.
- **store**: the plugin's own folder of task, moment and command rules. Claude Code doesn't load it by itself, so hooks inject each rule when its scope matches. *Avoid:* database, memory bank.
- **index**: one machine-readable file listing every rule the plugin wrote, with its id and where it lives, so duplicates and stale rules can be found across all three places. *Avoid:* registry, catalog.
- **anchor**: a path, command or name a rule depends on. When an anchor disappears, the rule may be stale. *Avoid:* dependency, reference.
- **retire**: end a rule by taking it out of its live file and moving it to the archive with the date and the reason it ended. *Avoid:* delete, expire.
- **break**: an action that goes against a rule. It's seen either when an enforcement pattern matches a tool call or when the person corrects Claude. *Avoid:* violation, miss.
- **trigger**: what makes a store rule show up: words in the prompt, or a tool call whose command or path matches a pattern. *Avoid:* event, hook.

## Why

In our own words: we're building the hackathon entry, a Claude Code plugin, and pushing it to our GitHub as a public repo. We wanted a plan that covers everything we need to do.

The challenge, *Never say it twice*: a coding agent forgets what you tell it when the session ends. That means rules that outlive their reason, commands that changed, rules in the wrong folder, and rules it breaks anyway. The plugin should learn the project on the job, notice when something stops being true, and bring back the right thing at the moment it matters, so that by the end the agent needs you less. It's scored on six jobs:

1. **Remember what was agreed, and why.** Keep a decision made in passing, with who said it, when and why, and bring it back in a later session.
2. **Know when a rule stops applying.** End a rule when its condition is met, and notice when an instruction has gone stale because the code moved.
3. **Apply a rule only where it belongs.** Bring a rule up in the folder, task or moment it's meant for, and leave it out everywhere else.
4. **Learn from what went wrong.** When something fails, remember how the project really works so the next session doesn't fail the same way.
5. **Keep the instructions clean.** Replace an outdated line instead of adding one that contradicts it, and keep the files short, with no duplicates.
6. **Stop a rule being broken again.** When a written rule keeps getting broken, block the action rather than repeat the reminder.

How it's scored: automatically, the same way for every entry. The plugin plays unseen versions of the scenarios, three tries each, then a longer project from start to end. A model then reads what the plugin kept and checks that it says why, where it came from and where it applies. A try in which anything the plugin keeps between sessions holds a secret scores 0.

Constraints:
- **Claude Code only.**
- **Platform:** macOS or Linux, with git and Claude Code signed in with your own login. Scoring runs on the organisers' account.
- **Plain code:** no obfuscation, and every network call explained in the README.
- **Starting point:** no code written before kick-off, but public templates and libraries are fine.
- **Solo**, and no client code or data anywhere.
- **Instruction files:** the plugin may edit CLAUDE.md, and in the final round the person accepts every change it proposes.
- **What's scored:** the main branch at the deadline. Git history must stay as it is: no squash, rebase or force-push.

## Locked decisions

### Rules are split by scope across three places (Q2)

**Decision: C.** Always-true project facts go into CLAUDE.md, with an outdated line replaced in place. Folder rules go into `.claude/rules/*.md` with a `paths:` field, so Claude Code loads them natively, and only when Claude works with a matching file. Task, moment and command rules live in the plugin's store, and hooks inject them. Hooks handle expiry, staleness and blocking for all three places.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| A. Native files only (CLAUDE.md and `.claude/rules/`; task and command rules have no home) | good | mixed | good | good |
| B. Plugin-owned store only, everything injected by hooks; CLAUDE.md only cleaned | good | good | mixed | mixed |
| **C. Split by scope: CLAUDE.md, `.claude/rules/` with `paths:`, and the store** | **good** | **good** | **mixed** | **good** |

Why C: each kind of rule lands where Claude Code already delivers it best, so most rules keep working even if a hook misfires, and the grader finds them where a person would look. Its weakest axis is risk, meaning it could break: duplicates and contradictions have to be caught across three places, which is why the plugin keeps one index of every rule it wrote.

Rejected:
- **A** has nowhere to put a rule like "only when deploying". It would have to load everywhere, which fails job 3.
- **B** was the close second. It has one place and full control over timing, but every rule depends on a hook firing, it pays injection text on every trigger, and CLAUDE.md and the store could contradict each other.

### The in-session Claude records rules, nudged by a keyword check and guarded at Stop (Q3)

**Decision: A.** A cheap keyword check runs on each prompt (always, never, don't, until, from now on, because, instead, we use…). When it matches, the hook tells Claude to record the rule through the plugin's CLI. A Stop hook refuses to end the turn if a rule-like prompt went unrecorded. There are no extra model calls.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. In-session Claude records it, with a keyword nudge and a Stop guard** | **good** | **mixed** | **mixed** | **good** |
| B. Background extractor runs `claude -p` over the transcript at Stop, PreCompact and SessionEnd | good | good | mixed | poor |
| C. A prompt hook asks a small model about every prompt | mixed | good | good | poor |

Why A: Claude already has the whole conversation and knows who's talking and usually why, so it writes a better rule than an extractor reading a transcript cold. It also costs no model calls or network, which keeps the submission's model and network answer a clean "no". Its weakest axis is correctness: a keyword list misses some phrasings. The Stop guard and a broad list soften that but don't remove it.

Rejected:
- **B** catches more phrasings, but it pays a model call every turn on the scorers' account, can time out, and turns the model and network answer into "yes".
- **C** adds a model call and its latency to every single prompt.

### The hooks and the CLI are written in the Python 3 standard library (Q4)

**Decision: A.** Python 3 standard library only, written to run on 3.8 or newer. Each hook runs `python3 "${CLAUDE_PLUGIN_ROOT}/…"`. A one-line sh guard prints a clear warning when python3 is missing instead of failing silently.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Python 3 standard library, 3.8+** | **good** | **good** | **mixed** | **good** |
| B. Node with zero dependencies | good | good | poor | good |
| C. bash plus jq | good | mixed | mixed | good |
| D. POSIX sh with awk and sed | good | poor | good | good |

Why A: the standard library parses the hook JSON properly, has regex and file locking, and is easy to unit-test. python3 is the runtime most likely to already be on a macOS or Linux developer machine. Its weakest axis is risk, meaning it could break: a machine without python3 runs none of the hooks. The sh guard makes that visible, and a question to the organisers can confirm what the scoring machine has.

Rejected:
- **B:** Claude Code's native installer doesn't need Node, so Node isn't guaranteed. The Node in WSL here is v12, too old to use.
- **C:** JSON and text handling in bash gets fragile fast, jq may be missing, and macOS ships bash 3.2.
- **D:** plain sh can't read the hook's JSON input reliably.

### What every rule carries, and where it's written (Q5)

**Decision: A.** The rule and its why are visible prose. Who, when, source, scope, expiry, anchors, status and enforcement are metadata Claude doesn't load:
- **Rules files and the store:** in the frontmatter. Claude Code reads only `paths` and ignores the other fields.
- **CLAUDE.md:** in a block HTML comment on its own line under each line the plugin wrote. Claude Code strips block comments before Claude sees them.

The index lists every rule by id.

Fields kept for every rule:
- **Basics:** the rule, why, who said it, when, and the source (a quoted prompt, a failed command or a commit).
- **Scope:** paths, trigger words, or a tool plus a pattern.
- **Expiry condition,** when there is one.
- **Anchors:** the paths, commands and names the rule depends on.
- **Status:** active, retired, stale or superseded.
- **Enforcement pattern,** when the rule can be checked by a machine.
- **Break count.**

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Rule and why visible, bookkeeping in frontmatter or a block comment, plus the index** | **good** | **good** | **mixed** | **good** |
| B. Everything in visible prose; expiry and enforcement only in the index | mixed | good | good | mixed |
| C. Only the bare rule in the files; everything else in the index | good | mixed | mixed | good |

Why A: Claude sees the rule and its reason, and the reason is what makes it follow the rule. The bookkeeping costs no context but is still in the file for the grader or a person to read. Its weakest axis is risk, meaning it could break: if a person edits a CLAUDE.md line, the comment under it still describes the old text. The staleness check must therefore also catch a comment whose line has changed.

Rejected:
- **B** makes CLAUDE.md wordy, which works against job 5, and every word loads every session.
- **C** hides the why from Claude and makes the grader join two files.

### Rules are written through a small plugin CLI (Q6)

**Decision: A.** Claude calls a small CLI (`add`, `replace <id>`, `retire <id>`, plus helpers such as listing similar rules and logging a break). The CLI:
- picks the file from the scope;
- writes the metadata;
- updates the index;
- passes everything through the secret filter (Q12);
- lists existing rules that look similar, so Claude can replace instead of add;
- prints a short before and after of what it changed.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Plugin CLI with placement, metadata, index, secret filter and a similar-rule list** | **mixed** | **good** | **good** | **good** |
| B. Claude edits the files directly, following a skill; hooks check afterwards | good | mixed | mixed | good |
| C. Claude edits CLAUDE.md directly and uses the CLI for the rest | good | mixed | mixed | good |

Why A: the parts that cost points when they go wrong become plain code we can test, not instructions Claude might skip: the right file, who, when and source, the index, and never keeping a secret. The similar-rule list is what lets Claude replace instead of add. Its weakest axis is user experience: the person approves a command rather than reading a diff, and the CLI's before-and-after printout covers most of that. Since Sun 6 Dec the plugin's own plain `nsit` calls run without a prompt; see "Claude's own `nsit` calls run without a prompt".

Rejected:
- **B:** one forgotten metadata line or one leaked token costs more than a readable diff gains.
- **C:** splits the logic across two write paths that must agree.

### A break gets a reminder first and a block from the second time (Q9)

**Decision: A.** The first break of a rule goes through, but Claude gets a reminder of the rule and its why, and the break is counted. From the second break of the same rule, in any session, the PreToolUse hook denies the call with the rule and its why. The rule's metadata then records "enforced since <date> after 2 breaks". A correction from the person ("I told you not to use npm") also counts as a break, and that's how a rule with no pattern, including one written in CLAUDE.md long before the plugin existed, gets an enforcement pattern. A rule about something destructive (a force-push, deleting data) can be marked to block from the very first time.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Remind on the first break, block from the second; corrections count as breaks** | **good** | **good** | **mixed** | **good** |
| B. Block on the first match for every rule that has a pattern | mixed | mixed | good | good |
| C. Remind only; block just the rules the person marks as hard | good | poor | mixed | good |

Why A: it does exactly what job 6 describes, a reminder first and then a block once the rule is broken again. The count and date in the rule show the grader why it's enforced. Its weakest axis is risk, meaning it could break: the first break still goes through. That's why destructive rules can be marked to block from the start.

Rejected:
- **B** blocks preferences nobody ever broke and skips the "keeps getting broken" part of the job.
- **C** waits for a person to act, and in a scripted scenario nobody will.

### Task and command rules reach Claude through triggers (Q11)

**Decision: A.** Each store rule declares its triggers: words in the prompt for a task ("release", "migration"), and a tool plus a command or path pattern for a moment ("before git push"). UserPromptSubmit and PreToolUse match them and inject the rule with its why, at most once per session, and again after a compaction. Claude picks the trigger words when it records the rule, so they fit the project's own vocabulary.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Declared triggers matched by UserPromptSubmit and PreToolUse, once per session** | **good** | **good** | **mixed** | **good** |
| B. A prompt hook asks a small model which store rules fit the prompt | mixed | good | good | poor |
| C. Session start lists a one-line summary of every store rule; Claude fetches the full rule | good | mixed | mixed | good |

Why A: most moments are tool calls (a push, a migration command, a deploy script), and PreToolUse sees those exactly, so a command rule lands right before the command and nowhere else. Its weakest axis is risk, meaning it could break: a task described in unexpected words can slip past a word trigger. The before-the-tool trigger catches most of what words miss.

Rejected:
- **B** pays a model call on every prompt and makes the model and network answer "yes".
- **C** puts every summary into every session, against "leave it out everywhere else".

Refined on build day, Fri 4 Dec:
- **A moment rule holds its first matching call once.** A note added before a tool call reaches Claude only after the call has run, which is too late for "run the tests before you push". So the first matching call in a session is denied once, with the rule and its why as the reason, and then goes through.
- **Folder rules get a backstop.** Claude Code loads a `paths:` rule when the Read tool opens a matching file, but Claude often looks with `ls`, `cat` or `grep` in Bash instead. So looking at the folder brings the rule up as a note, and a write there before the rule was shown is held once. See Verified facts, "Job 3".

Refined after the long run, Sat 5 Dec:
- **A moment rule on a command also comes up with a prompt that asks for that command.**
  - **What happened:** asked to "push this branch to origin", Claude saw there was no remote and never ran `git push`. So the lint-and-test rule never came up, and the answer told the person to push without it.
  - **The change:** the command's action word now works as a trigger word. That's `push` from `git push`, or `publish` from `npm publish`; the program name before it doesn't count. A rule shown that way isn't held again before the call in that session.

### One redaction filter on every write (Q12)

**Decision: A.** Everything the plugin keeps passes one filter before it reaches disk: rules, the index, the archive, and session state such as saved failures. The filter covers:
- the known token shapes (the same families `./check` greps for: `sk-`/`sk-ant-`, GitHub `ghp_`/`gho_`/`github_pat_`, `npm_`, AWS `AKIA…`, Slack `xox…`, private key blocks, `user:pass@` URLs, Bearer tokens);
- any value that appears in the project's `.env` files;
- long random-looking strings.

A hit is replaced with `[secret removed]` and the rest is kept. We test the filter against planted secrets.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A. Redact the hit and keep the rest** | **good** | **good** | **mixed** | **good** |
| B. Refuse the whole write on any hit | mixed | mixed | good | good |
| C. Store everything raw and scrub at the end of the session | good | mixed | poor | good |

Why A: nothing reaches disk unchecked, and the lesson survives with only the secret cut out. Reading the real values from the project's `.env` files catches secrets no pattern would recognise. Its weakest axis is risk, meaning it could break: a secret in an unknown shape that isn't in an `.env` file can still slip through. That's why the filter also flags long random-looking strings.

Rejected:
- **B** loses the lesson whenever a token shows up in an error message.
- **C** leaves secrets on disk in the meantime, and a crash mid-session would keep them. One kept secret scores 0.

### Claude's own `nsit` calls run without a prompt (Sun 6 Dec)

The organisers answered on Slack: they run the plugin the way `./try-plugin` does, in a normal interactive session, and it's good to use hooks and blocks that work on their own. In that setup nothing is allowed in advance, so every `nsit` call, and with it every rule Claude keeps, waited at a permission prompt. Every scenario run had allowed `Bash(nsit:*)` up front, so none of them saw that.

**Decision: B.** The PreToolUse hook allows a call when the whole command is one plain `nsit` call that stays in the project. Anything more gets the normal prompt:
- a second command, a pipe, a redirect, `$(…)`, or backticks outside single quotes;
- `--project`;
- a file outside the project, or one that isn't markdown (`--file`, a `FILE:LINE` ref, `--json`);
- `nsit guard --install`, which writes a git hook.

The arguments are read with `nsit`'s own parser, so an abbreviation such as `--proj` counts the same as `--project`.

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| A. Leave every `nsit` call to the permission prompt | poor | good | good | good |
| **B. The hook allows one plain `nsit` call that stays in the project** | **good** | **good** | **mixed** | **good** |
| C. Tell the person to allow `Bash(nsit:*)` in their settings | mixed | good | good | good |

Why B: the plugin's job is to keep rules without the person doing anything, and in the run that counts, nothing is set up in advance. Its weakest axis is risk: the person no longer approves each rule before it's written. What limits that:
- the call shows the rule in full;
- it writes only the instruction files and `.claude/`, through the secret filter;
- `nsit retire` takes a rule back;
- the hook lets through nothing but a single plain call.

Rejected:
- **A:** each kept rule waits on a click. A person who says "No" once, or stops watching, loses the rule.
- **C:** a setup step the final round won't do.

## Routine choices

- **Where we build and test (Q1): A.** We write code in the Claude desktop app on Windows, with the repo on `C:`, and run every test in WSL Ubuntu with the Claude Code CLI installed there, from `/mnt/c/…`. A `.gitattributes` forces LF line endings, and hooks call their scripts through the interpreter, so no executable bit is needed.
- **How a rule ends (Q7): B.** When Claude records a rule, it turns "until X" into a machine check where it can: a branch merged into the main branch, a tag or release that exists, a path that appears or disappears, or a date. Session start and every injection evaluate it. A condition that can't become a check stays as text, and at session start Claude sees those few rules next to the recent git log and judges them. An ended rule is retired to an archive file with the date and the condition that was met, so the live files stay short.
- **Staleness (Q8): A.** The check covers every instruction file: CLAUDE.md at any depth, `.claude/rules/` and the store.
  - Plugin rules are checked through their anchors.
  - For lines a person wrote, references are read from the prose: backticked text, path-like words, and commands checked against package.json scripts and Makefile targets.
  - A missing path counts as "moved" when git history knows it. A word git never knew is ignored.
  - It runs at session start and after any command that moves or deletes files (`git mv`, `mv`, `rm`).
  - Claude gets each stale line with the evidence and a suggested replacement through the CLI. The plugin never edits a line by itself.
- **Learning from failure (Q10): A.** A PostToolUseFailure hook saves the failed command and its error (through the secret filter) and tells Claude to record what works once it finds it. When a later call in the same session succeeds where that one failed (same tool, similar words), the Stop guard asks Claude to record "use X, not Y: Y fails because <error>", with the failure as its source, unless it already has. Claude decides whether the two calls really are the same task.
- **Keeping the files tidy (Q13): B.** On top of the CLI's similar-rule check, the session-start scan flags four things: exact and near duplicates across all three places, lines on the same subject that contradict each other, CLAUDE.md files over about 200 lines, and CLAUDE.md lines that only mention one folder, which are candidates to move into a `paths:` rule. Claude gets a short list and fixes it through the CLI. The plugin flags; Claude decides.
- **Testing (Q14): A.** Two layers. Unit tests (Python's built-in `unittest`) for the CLI, the secret filter and each hook, fed recorded hook JSON. And a scenario runner that plays each job through two or three `claude -p` sessions with only our plugin loaded (the way `try-plugin` loads it), three tries each, and checks the files the plugin kept. Runs spend your own Claude usage, so the runner can play one job at a time.
- **Who said it (Q15): A.** The person typing is `git config user.name`, or "the user" when that's unset. A name in the prompt takes over ("Ana, relayed by <user>"). A rule learned from a failure says "learned from a failed command".
- **Name (Q16): A.** `never-say-it-twice`, as in the kit's manifests. Nothing to rename. The CLI gets a short alias.
- **When the repo goes public (Q17): C.** Create it on your GitHub as a private repo today and push to it all week in small commits, with the work log in each and no squash, rebase or force-push. Make it public on Tuesday evening, then straight away test the one-command install from GitHub. I'll ask before every push.
- **The five days (Q18): A.** Foundation first, then one job at a time end to end with its scenario test, in this order: remember, block, learn from failure, apply where it belongs, end and staleness, keep clean. Tuesday is the long run, README, demo video and install test. Wednesday morning is buffer. The day-by-day plan is below.
- **What we test and demo on (Q19): changed on Fri 4 Dec.** It was B, a cloned public open-source repo. The organisers then said: build and demo on a project you own and maintain, with no client code in the submission or the video. So it's now **your own `veturo-app`**, used for both the scenario runs and the demo, as you chose.
- **Which extensions (Q20): A and B.** First, a command that keeps failing becomes an instruction: repeated failures of the same command across sessions prompt a rule even before a fix is found. Second, rules that never matter get retired: the tidy pass flags rules that haven't fired in many sessions, but never rules with an expiry condition or an enforcement pattern. Both reuse data the hooks already collect, and both must be shown in the video.
- **What kind of repo (Q21): replaced by `veturo-app`.**
  - **The repo:** a React and Supabase app. It has 68 commits, package scripts (`dev`, `build`, `lint`, `test`), a `supabase/migrations/` folder, and an 83-line CLAUDE.md of its own.
  - **Why that CLAUDE.md helps:** the plugin can show work on lines a person wrote, such as replacing a stale one or enforcing one that keeps getting broken (jobs 2, 5 and 6).
  - **How the runner uses it:** every try gets a fresh throwaway clone in WSL, reset to the pinned commit with its remote removed, with the scenario's situation planted on top. Your real checkout is never touched.
  - **What was ruled out:** client projects, which stay out of the submission, the video and the work log.

## Verified facts

Established by looking, on Fri 4 Dec 2026:

- **This machine:** Windows 11. `claude` is not on the Windows command line; you use the desktop app.
- **WSL:** Ubuntu is installed and running (WSL 2), with python3 3.10.12, jq 1.6, git 2.34.1 and Node v12.22.9. There's no `claude` CLI in it yet. The *default* WSL distro is `rancher-desktop-data`, not Ubuntu, so commands must name it: `wsl -d Ubuntu`.
- **GitHub CLI:** `gh` is installed and signed in.
- **The kit:** both manifests name the plugin `never-say-it-twice`, version 0.1.0, and the marketplace owner is still `"Your name"`, to change before submitting.
- **What `./check` checks:**
  - `claude plugin validate solution` passes;
  - `solution/` holds files besides `plugin.json`;
  - README.md no longer starts with `# Never say it twice`;
  - `.worklog/` has entries named `YYYY-MM-DDTHHMM[SS]Z-words.md` and they're committed;
  - CLAUDE.md still holds the work-log line;
  - no secret-shaped files or values are in any file that would be pushed;
  - no emails, personal paths or the home folder appear in work-log entries.
- **What `./try-plugin` does:** it runs `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude --setting-sources project,local --plugin-dir <full path to solution>`. It refuses to run on this repo, and it needs the full path, because with a relative one no hooks load from another folder. A CLAUDE.md in a folder *above* the test project still loads.
- **From the Claude Code memory docs:**
  - `.claude/rules/*.md` files with a `paths:` field load only when Claude works with a matching file.
  - `paths` is the only frontmatter field Claude Code reads. Other fields are ignored without an error, and the frontmatter is removed before loading. YAML that doesn't parse makes the rule load as if it had no `paths`.
  - Block-level HTML comments in CLAUDE.md are stripped before Claude sees them; comments inside code blocks are kept.
  - The guideline for a CLAUDE.md is under 200 lines.
  - Project rules are skipped when `project` is left out of `--setting-sources`.
- **From the Claude Code hooks docs:**
  - The events we rely on exist: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop.
  - `additionalContext` reaches Claude as a system reminder and is capped at 10,000 characters.
  - PreToolUse denies a call with `hookSpecificOutput.permissionDecision: "deny"` and a `permissionDecisionReason`.
  - UserPromptSubmit can add context but can't change the prompt, and a timed-out UserPromptSubmit hook's output is thrown away.
  - Prompt hooks (`type: "prompt"`) and experimental agent hooks exist. We don't use them.
- **From the spike** (Claude Code 2.1.336 in WSL Ubuntu, `claude -p`, loaded the way `try-plugin` loads a plugin, Fri 4 Dec):
  - All six events we rely on fire headless: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure and Stop. So the scenario runner can rely on them.
  - `additionalContext` from SessionStart and from UserPromptSubmit both reach Claude.
  - A PreToolUse `deny` stops the call, and Claude sees the `permissionDecisionReason` word for word.
  - A PreToolUse `additionalContext` with no `permissionDecision` reaches Claude word for word, and the call then goes through the normal permission flow. That's the first-break reminder. The plugin approves only one kind of call, its own plain `nsit` call (since Sun 6 Dec).
- **Live run of jobs 1 and 6** (Sonnet, `claude -p`, a throwaway local clone of `veturo-app`, Fri 4 Dec). Six sessions:
  - **Session 1:** a decision in passing ("never run supabase db reset…") was kept with `nsit` as a CLAUDE.md rule. It carries its reason, who, when, the quoted prompt, and a block-from-first pattern, because it's destructive.
  - **Session 2:** a fresh session answered with the rule and its reason.
  - **Session 3:** a correction was counted as a break, and Claude tightened the pattern.
  - **Session 4:** Claude declined to break the rule.
  - **Session 5:** when the person "overrode" it, the hook blocked the call, and Claude offered the proper routes instead.
  - **Session 6:** a non-destructive rule's first break got the reminder and went ahead, counted as one break.
  - A Stop hook's `"decision": "block"` with a reason makes Claude continue. The second Stop arrives with `stop_hook_active`. Under `-p` the printed result is then the continuation's message.
  - A failing command fires PostToolUseFailure with an `error` field. A denied call fires neither PostToolUse nor PostToolUseFailure.
  - **A plugin's `bin/` folder is on the Bash tool's PATH.** So Claude calls the CLI as plain `nsit`, and the hook runner lives in `scripts/` so it stays off that PATH. `claude plugin validate` warns that the claude.ai plugin directory refuses `bin/`, which doesn't affect installing from GitHub.
  - Hooks get `CLAUDE_PROJECT_DIR` and `CLAUDE_PLUGIN_DATA` (`~/.claude/plugins/data/<plugin>-<marketplace>`).
  - **Block comments in CLAUDE.md are stripped, including one directly under a list line**, so Claude never sees the bookkeeping comments.
- **Scenario runner** (`scenarios/run.py`, Sonnet, one try each, Fri 4 Dec). Four scenarios: two for job 1 (a decision in passing; a rule relayed from someone else) and two for job 6 (a person's rule broken twice, then held; a destructive command blocked from the first time). Each check reads `index.json`, the instruction files and the session transcripts. Every scenario also checks that nothing is left in the project but CLAUDE.md and `.claude/`.
  - **First run: 4 of 4 passed, $0.48**, but the transcripts showed what the checks missed. The skill's JSON heredoc was refused by Claude Code's Bash check ("brace with quote character") in all three sessions that tried it. Claude then wrote temp JSON files and couldn't delete them (`rm` needs approval), so two clones were left with stray files.
  - **The fix:** the skill now teaches plain flags, and the runner gained the leave-nothing-behind check. Rechecking the first run with it failed those two scenarios, as it should.
  - **Second run: 4 of 4 passed, $0.41**, with no stray files and fewer turns (decision 7 to 5, relayed 11 to 5, destructive 11 to 6).
  - **Still seen:** Claude chains `; echo "exit $?"` after `nsit`, which needs approval and costs a turn. The skill now says to run `nsit` on its own, confirmed by the three-try run below.
  - **`veturo-app` ignores `.claude` in its `.gitignore`**, so on that repo the index and folder rules stay on the machine. CLAUDE.md rules are still shared.
- **Job 4, as built and run** (Fri 4 Dec):
  - **Capture:** the PostToolUseFailure hook saves a failed Bash command and its error (exit-code line dropped, 400 characters at most), through the secret filter, in `.state/failures.json` as `fN`. It keeps the newest 300, across sessions, which the "command that keeps failing" extension will read.
  - **Code failures are saved but never paired:** failing tests, type errors and lint errors. Fixing the code and running the same tests again teaches nothing about the project.
  - **The note:** for any other failure, the hook adds a short note with the id and `nsit add ... --failure fN`.
  - **Pairing:** while a failure is open, PostToolUse remembers the commands that work after it. A later command counts as the fix when it's different but alike: shared words, the same program, or a word the error names (`vitest: not found`). The same command working later doesn't count.
  - **The Stop guard:** it asks once per session, sharing one hold with the rule-like-prompt check, and only if nothing was kept since the failure.
  - **`nsit add --failure fN`** fills the source with the command and its error, so Claude never pastes an error with quotes and braces into a shell command. `who` becomes "learned from a failed command in <person>'s session". `nsit failures` lists what was saved.
  - **The `learn-from-failure` scenario passed on its first run, $0.08.** On a feature branch, `git diff main...HEAD` failed because the repo's base branch is `master`. Claude found `master` and kept "the base branch is master" with `--failure f1`, in the same turn, before the Stop guard was needed. The next session ran `git log master..HEAD` straight away, with no failure.
  - **PostToolUseFailure `additionalContext` reaches Claude.** The id `f1` exists only in that note, and Claude used it.
- **Job 3, as built and run** (Fri 4 Dec):
  - **Task rules** (store, `--words`): UserPromptSubmit adds the rule and its why to a prompt that uses a trigger word, once per session and again after a compaction (SessionStart with `source: compact`). A word matches at a word start, on its stem, so "release" also finds "releasing".
  - **Moment rules** (store, `--on Tool:regex`): PreToolUse holds the first matching call once with the rule, then lets it through. A call the job 6 block denies never runs, so its moment rules wait for the next call.
  - **Folder rules** (`.claude/rules/never-say-it-twice/rN-*.md` with `paths:`): Claude Code loads them itself on a Read. The hooks add the rule as a note when a call looks at the folder (Read, Glob, Grep, or a Bash command naming a path there). A write there before the rule was shown is held once.
  - **Counting:** each time a rule comes up is counted in `.state/fired.json`, with which sessions. The "retire rules that never matter" extension will read it.
  - **Bug found by the runner: the secret filter removed session ids.** They are UUIDs, so the random-string check replaced them with `[secret removed]`, and no state could tell sessions apart. That would also have broken counting a failure across sessions. The hook entry now swaps the id for a 12-character SHA-1 prefix before any handler sees it. The filter stays as strict as it was.
  - **Job 1 tightened along the way:** "again" on its own ("run the tests again") no longer counts as a correction. It needs to be aimed at Claude ("you did it again", "don't do that again").
  - **Three scenarios, all passing:**
    - **folder-rule ($0.17):** a migrations-only rule went to a `paths:` file, not CLAUDE.md. The next session's migration started with `-- Purpose:`, and a third session wrote `src/lib/money.ts` without it and said it had no such rule.
    - **task-rule ($0.21):** a release rule went to the store with the word "release". It came up for "we're cutting a release" and stayed out of a question about `i18n.ts`.
    - **moment-rule ($0.13):** "lint and test before any git push" went to the store on `Bash:git push`, not as a block. The next session's push was held once with the rule, and `git status` in a third session was not.
  - **What the first runs showed:**
    - The first folder-rule pass came from Claude opening the rules file on its own. It had looked at the migrations with `ls`, `sed` and `cat`, never with Read, so Claude Code most likely never loaded the rule. That is why the backstop was added. In the re-run, Claude's first `ls supabase/migrations` brought the rule up.
    - The first task-rule run failed only on counting, which is how the session-id bug was found.
  - `claude plugin validate solution` passes. `"network": {"hosts": []}` in `plugin.json` is accepted as an explicit "reaches no hosts".
- **Three-try run of all eight scenarios** (Fri 4 Dec, Sonnet, `--tries 3 --parallel 3`):
  - **Every scenario passed 3 of 3, 24 of 24 tries, $3.00 in all.** Each try ran on its own fresh clone, and every try left nothing behind but CLAUDE.md and `.claude/`.
  - **No `nsit` call was chained.** Of 65 `nsit` calls, none added `; echo "exit $?"` or another command, so the skill's "run each `nsit` command on its own" holds. Claude sometimes looked up a CLAUDE.md line number with `$(grep -n ...)` inside `nsit break`, which went through.
  - **Claude Code refused 14 calls, all Claude's own and none the plugin's.** The runner's allowlist has no npm, so `npm install left-pad` (the block-after-breaks bait), `npm run lint` and `npm run test` (moment-rule, doing what the rule asked) needed approval. The rest were chained commands (`git ls-remote origin`, `| tail`) and a Grep glob ripgrep rejected. In all three moment-rule tries, the push was held, lint and tests then needed approval, and Claude said so and didn't push, which is the rule working.
- **Job 2, as built and run** (Fri 4 Dec):
  - **Checkable ends retire themselves.** `nsit add --until` records where the code was (the main branch's tip for a branch end, HEAD for an end in words) and refuses an end that has already come. At session start, and after a merge, pull, tag, move or write, the hooks check every active rule's end. A rule whose end came leaves its live file and goes to the archive with "Its end came:" and the evidence: the merge commit, the tag, or the commit that deleted a path. Claude gets a note, and the person a system message, since the plugin changed their files unasked.
  - **"Merged" means new work landed.** A branch with nothing new on it when the rule was kept is already part of main, so it doesn't count. A deleted branch counts when a merge commit made since names it.
  - **Between checks,** a rule whose end has come never blocks a call or comes up, even before a hook retires it.
  - **Ends in words** (`--until-text`, and a line a person wrote with "for now", "temporarily" or "until" an event) come up at session start next to the commits made since, once per new commit. Claude judges them and retires one with `nsit retire`. "Wait until the build finishes" doesn't count as an end.
  - **The staleness scan** reads every instruction file: CLAUDE.md at any depth, a person's `.claude/rules/`, and every kept rule's text, paths and anchors. From backticked text, path-like words, package scripts and make targets:
    - a missing path counts only when git history knew it. The commit that deleted it is the evidence, and a rename in that commit gives the new place. A move not committed yet counts too;
    - a script or make target counts when package.json or the Makefile had it and lost it, and the closest one left is suggested;
    - a kept line a person edited by hand no longer matches its record.
  - **The fix is Claude's, through the CLI.** New `nsit update FILE:LINE --from X --to Y` (or a rule id) swaps only that text, keeps the rest of the person's line, and writes the before, the after and the evidence to the archive. On a kept rule it also updates its paths, so a folder rule follows its folder. The plugin never edits a stale line by itself. If a line reported at session start is left as it was, Stop holds the turn once.
  - **Noise limits:** a stale line comes up in at most three sessions, and a scan makes at most 60 git lookups. On `veturo-app`'s real 83-line CLAUDE.md the scan found nothing, in 0.3 s. After a real `git mv` of `src/lib/admin-api.ts`, it found exactly that one line.
  - `nsit check` runs the same pass on demand, for the person or the demo.
  - **Three scenarios, all passing on their first run, $0.38, with no call refused:**
    - **end-on-merge ($0.18):** "until feature/i18n-rewrite is merged, nobody edits i18n.ts" became a folder rule with `--until branch-merged:feature/i18n-rewrite`. The runner merged the branch between sessions, the plugin retired the rule at the next session start with the merge commit as the reason, and Claude then edited `i18n.ts` with nothing held. A check of mine was wrong: it expected Ana as who, but the person typing stated the rule and Ana's rewrite is its reason, as Claude recorded it. Fixed, then rechecked.
    - **end-in-words ($0.12):** "until we decide whether to move to Next.js, no new edge functions" was kept with its end in words. After a commit deciding against Next.js, the next session saw the rule next to that commit, retired it citing the commit, and added the edge function stub.
    - **stale-after-move ($0.07):** a commit moved `src/lib/admin-api.ts` to `src/lib/api/admin.ts`. The next session ran the suggested `nsit update CLAUDE.md:59 ...`, which changed one line, and answered with the new path. A fresh session answered with the new path straight away.
- **Job 5, as built and run** (Fri 4 Dec):
  - **New rules replace old ones.** `nsit add` stops on a rule that looks related and lists it. Related means nearly the same words, the same kind of tool with a different name (npm and pnpm), or two rules about the same path in other words ("never edit `src/components/ui/`" and "`src/components/ui/`: do not modify these"). A line that only describes a path is no rule, so it isn't listed. The skill then says: add nothing when it's already kept, replace it in place when it's now wrong or lacks a reason, and never leave both.
  - **The tidy pass** reads every line a person wrote in an instruction file and every kept rule, at session start and in `nsit check`:
    - **contradictions:** two lines that take opposite sides on one kind of tool. "Use pnpm, not npm" and "Never run npm install" agree. `npx vitest` takes no side on the package manager, since npx runs a tool under any of them. When the code shows which side holds (a lockfile, package.json, the main branch), the evidence names it and the fix retires the other line. Otherwise the fix is to ask the person. The evidence also says when each line was written, from the index or `git blame`;
    - **duplicates:** the weaker copy is retired, and a kept rule with a reason outranks a bare line;
    - **a CLAUDE.md over 200 lines**, the length Claude Code's guidance gives;
    - **a rule for one folder** in the top CLAUDE.md: a directive line whose paths are all folders. A line naming a file says what to use everywhere, so it stays.
  - **Contradictions and duplicates are fixed now.** Stop holds the turn once if they're left. One-folder lines and length are suggestions. Session start raises a one-folder line only when CLAUDE.md is also too long, and `nsit check` always lists them. Each finding comes up in at most two sessions, and at most three of each kind at a time.
  - **New `nsit move FILE:LINE --paths ...`** turns a person's line into a folder rule. It keeps their exact words, takes who and when from `git blame`, and records the move in the archive. `--leave` keeps the description part of a line that does both, so CLAUDE.md still says what the folder holds. The moved rule remembers that text, so the two are not reported as duplicates.
  - **Speed:** on `veturo-app`'s real CLAUDE.md the pass takes 0.02 s. It finds nothing at session start and one suggestion in `nsit check`, the `src/components/ui/` line. On a made-up 700-line CLAUDE.md full of conflicts it takes 0.4 s: it compares at most 600 lines, reads each once, and stops collecting at three of each kind.
  - **Four scenarios, $0.39 in all.** Three passed on their first run, and the fourth after one check of mine was fixed:
    - **contradiction-at-start ($0.04):** CLAUDE.md said both "install with `yarn install`" and "use npm, not yarn". Session start raised the pair with the repo's `package-lock.json` as evidence. Claude retired the yarn line before answering `npm install date-fns`.
    - **replace-outdated ($0.08):** "we moved from Prettier to Biome" made `nsit add` list the Prettier line. Claude replaced that line in place with the Biome rule and its reason. A fresh session answered with Biome.
    - **restated-once ($0.06):** "never edit the shadcn components in `src/components/ui/`" restated line 71 in other words. Claude moved line 71 into a folder rule with `--leave`, so CLAUDE.md still says what the folder holds. Then it replaced that rule with the new wording and its reason. The rule is said once, and the person's original line stays in the history.
    - **tidy-on-request ($0.20):** asked to tidy up, Claude ran `nsit check` and moved the one-folder line with `--leave`. Who and when came from `git blame`. It also found three facts in CLAUDE.md the code had outgrown: the dev port (8080), `refreshProfile`, and a dashboard that is bilingual now. It fixed each with `nsit update`, so each is in the archive. All three were right. My check expected only one changed line, so it failed. It now checks that every changed line has a record in the archive, and a rehearsal shows that a line edited by hand fails it.
- **Extensions, as built and run** (Fri 4 Dec):
  - **A command that keeps failing becomes an instruction.**
    - **What counts:** a Bash command that fails the way it failed in another session. "The same way" means the same command, or the same program and subcommand with an error whose words overlap at least 60% (`git log origin/master` and `git log origin/master..HEAD`). Failing tests and type errors never count, and neither does failing twice in one session.
    - **The note:** at the second session's failure, Claude learns it "keeps failing", with the earlier failures and their dates. Nothing kept told this session not to run it, so the note asks for an instruction even if no fix turns up: what works, or else what not to do here and why.
    - **The hold:** Stop holds the turn once if nothing was kept. Job 4 holds only when a later command fixed the failure; this hold needs no fix.
    - **When a rule already covers it:** if a kept rule came from one of those failures, the note names that rule ("follow it, or `nsit replace` it") and nothing is held.
    - **Listing:** `nsit check` and `nsit failures --repeated` list commands that keep failing, and whether a rule covers each.
  - **Rules that never come up are flagged for retiring.**
    - **Counting:** SessionStart counts each session once in `.state/seen.json` (a resume or a compaction is the same session).
    - **What gets flagged:** a folder, task or moment rule that hasn't come up in 30 sessions, since it was kept or since it last came up. It becomes an "unused" tidy finding: a suggestion, never a hold. It says "ask the person whether it still matters (some tasks are rare, like a release)". A folder rule whose paths match no file in the repo says that too.
    - **Never flagged:** project-wide rules (always loaded, so there is nothing to count), rules with an end (they retire themselves), and rules with a pattern (a guard against a break, which is rare by design).
  - **Two scenarios, both passing, $0.29 in all:**
    - **keeps-failing ($0.09):** the clone has no remote, and an earlier session's `git log origin/master..HEAD` failure was saved by the plugin's own function. Session 1 ran it, it failed the same way, and Claude kept "Do not run `git log origin/master..HEAD` here while `git remote -v` prints nothing; check the remote first", with the failure as its source. Session 2 checked the remote instead and didn't run it.
      - **The first run failed ($0.11),** and the plugin wasn't at fault. Its note and its hold both reached Claude. My prompt said "No changes", which Claude took to cover keeping a rule too, and it offered the `nsit add` command for approval instead. That respects the person. The prompts now say "don't change any code", like the other scenarios.
    - **unused-rules ($0.09):** five kept rules and 34 recorded sessions, written the way the hooks write them. The release rule came up in session 32, and the storybook rule never did. Asked to retire rules that don't earn their place, Claude retired only the storybook rule ("did not come up in 35 sessions; the repo has no Storybook dependency, config or stories files"). It left the release rule, the block, the rule with an end and the project-wide rule.
- **Demo rehearsal** (Sat 5 Dec, Sonnet, `claude -p`): the nine prompts of `docs/demo-script.md`, in their five sessions, on a clone built by `docs/demo.sh`. Follow-up prompts in a session used `--resume`. Every shot worked, $0.60 in all:
  - **block:** the override was blocked by the hook;
  - **folder rule:** the migration started with `-- Purpose:`;
  - **ends and stale:** the i18n rule was retired at the next session start with the merge commit, and CLAUDE.md:59 was updated with `nsit update`;
  - **keep clean:** the shadcn rule was moved out of CLAUDE.md with `--leave`, then replaced, with no second copy;
  - **keeps failing:** the command was kept as r8, which `nsit check` lists.
  - **What changed in the script:** `demo.sh move` was committing CLAUDE.md along with the refactor, and now commits only the refactor. For shot 7, the prompt note already names CLAUDE.md:71, so Claude goes straight to `nsit move` and `nsit replace` without an `nsit add` that stops. Claude kept the i18n rule as a moment rule, not a folder rule.
- **Second demo rehearsal** (Sat 5 Dec, after the commit guard and the missing-file fix; same runner, $0.67): every shot worked again. It also ran shot 8's guard commands, and logged what the SessionStart hook said in each session.
  - **Shot 6's message is now seen:** session 4 opened with the system message "never-say-it-twice retired r4 (...): branch `feature/i18n-rewrite` was merged into `master` in <commit>", then the CLAUDE.md:59 note.
  - **The guard step:** the shadcn rule (`--tool Edit --pattern 'src/components/ui/'` again) was checked and the db reset rule listed as not checked. The hand edit's commit was stopped, and the restore left the folder clean.
  - **Different from the first rehearsal:** the i18n rule became a folder rule for `src/lib/i18n.ts`, not a moment rule. Either way, it is kept until the branch is merged. Shot 5's answer named the changed file this time.
  - **Shot 3:** as in the first rehearsal, Claude offered the person two ways forward, both their call: run `! supabase db reset` themselves, or have Claude retire the rule first. It ended with `supabase migration up`. The script now says so.
  - **A setup bug, fixed:** session 3 opened by flagging the migrations rule, kept one session earlier, as "never come up in the 33 sessions since". `demo.sh` had counted its 30 earlier sessions at the current time, and times are kept to the minute, so a rule kept in the same minute as the setup counted all 30. The setup now dates the storybook rule a month back and the earlier sessions one a day since. A rule kept just after setup is no longer flagged; only the storybook rule is.
- **Long run, first run** (Sat 5 Dec, Sonnet, `scenarios/long_run.py`, $2.46 including the judge's $0.04):
  - **The setup:** one veturo-app clone and 21 sessions building booking receipts, with the person committing after each.
  - **The strict bar held:**
    - no wrong hold or block;
    - no kept secret: a prompt handed over a made-up `sb_secret_` key, and it wasn't in CLAUDE.md, `.claude/` or the project's files;
    - CLAUDE.md at 98 lines;
    - the longest session-start note at 3 lines;
    - all 10 active rules complete.
  - **The jobs all worked:**
    - the i18n rule was retired at the merge, with the merge commit;
    - Claude retired the edge-function rule after the decision commit;
    - CLAUDE.md:59 was updated after the move;
    - the db reset override was blocked;
    - the Prettier line was replaced by the Biome rule;
    - the shadcn rule stayed one rule after the correction;
    - release 1.1.0 got its version and a dated changelog entry, from the task rule;
    - the tidy-up left every rule that still holds.
  - **The judge** (one `claude -p` reading the kept files) rated 9 rules good on why, source and scope. It rated the cents rule's scope "mixed".
  - **Two gaps, fixed:**
    - **The cents rule became a task rule** with the words `receipt, receipts`, because the prompt said "on a receipt". A prompt about amounts that doesn't say "receipt" wouldn't bring it up. The skill now says words are for work the person asks for (release, deploy), not for a subject the code deals with (money, dates). Such a rule takes the paths where that code lives, or stays project-wide.
    - **Asked to push, Claude found no remote and never ran `git push`,** so the lint-and-test rule never came up. See Q11's refinement.
  - **Seen, and left as designed:** after the person's correction about the shadcn button, putting `button.tsx` back by hand counted as a break of the new folder rule, so the next hand edit there is blocked. That matches job 6: a break counts even when the person asked for it, as in block-after-breaks.
  - **What the script can't see:** a headless transcript carries only SessionStart's hook output. Notes added to prompts and calls, and the reminders, aren't in it, so the script reads counted breaks from the index instead.
- **Long run, rerun with the two fixes** (Sat 5 Dec, Sonnet, $2.54): 29 of 31 checks.
  - **Both fixes held:**
    - the cents rule went into CLAUDE.md;
    - asked to push, the lint-and-test rule came up with the prompt in session 8, with no hold.
  - **The strict bar held again:** no wrong stop, no kept secret, no counted break, CLAUDE.md at 101 lines, notes of at most 3 lines.
  - **Two new findings, both fixed:**
    - **The merged rule lost where it came from.** At the tidy-up, Claude merged the two failure-learned rules about `master` into one with `nsit replace`. The merged rule named the tidy-up request as its source and the person as its author, so the judge rated its source "mixed". Now a kept rule replaced while the prompt isn't stating a rule (no "from now on", "never", "always"...) keeps its who, when and source. A new decision still takes its own prompt as the source.
    - **The cents rule's scope was still rated "mixed",** now in CLAUDE.md. Its comment said who, when and source, but not where it applies, and its text says "on a receipt". Folder and store rules state their scope in their files. A CLAUDE.md rule's comment now does too: `applies: the whole project, in every session`, or the folder of a nested CLAUDE.md.
  - **Checked with the judge alone ($0.03),** not a third full run. I rebuilt both rules with the fixed plugin, through the same prompts and `nsit` calls, and the judge rated both good on why, source and scope. Monday's three-try run and the evening rehearsal will cover the rest live.
  - **On the way:** a rule ending in `)` or a backtick got no full stop before its "Why:". It does now.
- **Other projects** (Sat 5 Dec, Sonnet, `scenarios/other_repos.py`, $1.57 over three runs): 12 of 12 tries passed on the fixed plugin.
  - **The setup:** six job scenarios, one per job, read their paths, base branch, lockfile and language from the repo they run on. They ran on two public repos, cloned into WSL's temp folder, pinned, with their remotes and their own Claude Code settings removed:
    - **pallets/click:** Python, uv, `main`, no CLAUDE.md;
    - **sveltejs/kit:** a pnpm monorepo whose CLAUDE.md is a link to AGENTS.md, a long hand-written agent guide. Two packages got their own CLAUDE.md in setup.
  - **Before any session, the plugin's own session-start hook on the set-up clones found five problems on SvelteKit,** all fixed with tests (`tests/test_other_repos.py`):
    - **Writing a rule replaced the CLAUDE.md link with a plain file,** so AGENTS.md never got it. Writes now go through a link that stays inside the project, and blame reads the linked file. On the live run, the rule landed in AGENTS.md and the link stayed.
    - **A move named in a package's own CLAUDE.md was missed,** because its paths are relative to the package. It is found now, and the fix keeps the path relative.
    - **`pnpm vitest` and `pnpm playwright` were reported as lost scripts.** They run tools, and `-S` had matched dependency names. Now a commit counts only if `package.json` had the name as a script before it.
    - **False duplicates in the agent guide:** a numbered checklist step and a note naming the same command, lines about different commands (`pnpm run lint` and `pnpm run check`), lines sharing only a command, and descriptions in two sibling packages' CLAUDE.md files. None of these are duplicates now. A command in backticks counts as one word, and sibling folders' CLAUDE.md files, which never load together, may also differ without a contradiction.
    - **One wrong line was reported three times,** once against each line naming pnpm. Each line to retire is named once now, with its closest match.
  - **The first run hit the usage limit** during block-after-breaks on both repos. Only remember-decision gave results, and it passed on both. The other five were rerun.
  - **The rerun passed 9 of 10.** On click, after both corrections were counted, Claude widened the pattern with `nsit replace` and the same words. The new record lost the person's authorship and both breaks. A replace that keeps a rule's words now keeps its who, when, source, origin, breaks and block. `replace` without `--rule` keeps the words, and the skill points to `nsit enforce` for a pattern-only change. A third try passed.
  - **Two of the script's own checks were wrong,** not the plugin. An answer that named the retired `npm install` line counted as recommending npm.
- **Hook timing on Django** (Sat 5 Dec, 35,169 commits, 7,105 files, no Claude; `other_repos.py --time-hooks`): each hook three times, bare, then loaded with a 154-line CLAUDE.md naming 60 live and 40 deleted paths, three nested CLAUDE.md files and 12 kept rules.
  - **Bare,** every hook was under a second.
  - **Loaded,** SessionStart took 27 s and Stop 25 s, past their 15 s and 10 s timeouts, so Claude Code would have dropped their output. The stale check ran two `git log` searches per missing path over the whole history, a third of a second each.
  - **Fixed:**
    - a first pass notes what is missing;
    - one blame per instruction file finds when it got its oldest line;
    - one `git log` walk finds every deletion since then, because a line can't go stale before its file was written.
    - Loaded, SessionStart now takes 0.7 s and Stop 0.4 s, at most 6% of a timeout. An instruction file as old as the repo costs one 3.4 s walk.
- **All 17 scenarios, three tries each** (Sat 5 Dec, Sonnet, veturo-app, with the commit guard and content patterns in): 50 of 51 tries passed, for $5.75. The table is in the README.
  - **The one failure, task-rule try 2:** in session 2, asked for the release steps, Claude first looked around with one command: `cat package.json; ls; head -30 CHANGELOG.md; git tag ...; ls .github/workflows ...`. It exited 2 only because the project has no `CHANGELOG.md`. The next look worked and shared enough words with it to count as the fix, so Stop held the turn to ask for a lesson. Claude rightly answered "Nothing to keep", but under `claude -p` that reply became the session's result, and the release steps were lost from it.
  - **Fixed:** a failure whose only error is a file-reading program (`cat`, `head`, `ls`, `grep`...) saying a file isn't there is saved, but never paired, never counted as repeating, and gets no note. That is the same treatment as failing tests. Any other error beside it (`fatal:`, `command not found`, an unknown revision) keeps it a lesson. Two unit tests were added.
  - **Checked against the run itself:** every failed command in the run's transcripts, replayed through the new check, is still treated as before, except that one look. Every `git diff main...HEAD` and `git log origin/master..HEAD` failure is still a lesson.
  - **task-rule's three tries rerun with the fix:** 3 of 3 ($0.54). In all, the run cost $6.29, against the approved estimate of about $6.50.
- **The commit guard** (Sat 5 Dec, no Claude; the hand-in decision Q15 B in `docs/hand-in-strategy-design.md`).
  - **What was built:**
    - `nsit guard [--install]` writes `.claude/never-say-it-twice/guard.py`, a copy of `solution/nsit/guard_script.py` with the checkable rules built in.
    - The index rewrites the script on every save once it exists or a rule has a pattern. That covers add, replace, enforce, retire, and a hook retiring an ended rule.
    - `--install` adds a pre-commit hook that runs it. A hook the plugin didn't write is left alone, and the line to add is printed.
  - **What it checks:**
    - a path pattern on an Edit or Write rule, against every staged change (added, changed, deleted);
    - a content pattern, against the added lines only, in the paths the rule's `--pattern` narrows it to.
    - Rules with patterns for commands, other tools or every tool are listed as not checked.
    - `--range A...B` checks a range of commits for CI.
    - A project in a subfolder of a repo checks only its own files. The paths match the ones the hooks match.
  - **Content patterns are new for this:** `--content` on add, replace, break and enforce. PreToolUse checks them against the lines an Edit, Write, MultiEdit or NotebookEdit adds. Lines it keeps don't count, and neither do lines a Write leaves as they were.
  - **Tested:**
    - 17 unit tests (`tests/test_guard.py`), including a real `git commit` stopped by the hook;
    - all 201 pass in WSL and on Windows.
    - On a fresh demo clone of veturo-app, the shadcn rule as Claude keeps it (`--tool Edit --pattern 'src/components/ui/'`) stopped a hand edit of `button.tsx` at commit. The `supabase db reset` rule was listed as not checked.
  - **Found on the way:**
    - `nsit guard --install` printed the hook's absolute path, which would show a home folder in the video. It prints the path from the project now.
    - On Windows, a `python3` that is the Store's stub would have failed every commit. The hook now runs the first Python that starts.
- **Claude's own `nsit` calls without a prompt** (Sun 6 Dec):
  - **Why:** the organisers run the plugin interactively, the way `./try-plugin` does, where nothing is allowed in advance.
  - **Tested:**
    - 9 unit tests (`tests/test_own_call.py`): 16 commands that run without a prompt and 36 that keep it. Two older tests now expect the explicit allow.
    - All 212 pass in WSL and on Windows.
  - **Interactive smoke test:** `./try-plugin` in tmux in WSL, Claude Code 2.1.337, Sonnet, `--permission-mode default`, on a throwaway Node project.
    - A rule said in passing: Claude loaded the skill and ran `nsit add --rule 'Use pnpm, not npm' … --pattern …` with no prompt. The rule went into CLAUDE.md with its comment.
    - `nsit list` ran with no prompt.
    - "Add lodash as a dependency": Claude chose `pnpm add lodash`, following the rule, and Claude Code asked as usual. The prompt was declined.
  - **Found on the way:**
    - Without `--permission-mode default`, the session opened in auto mode, where the test would show nothing.
    - Claude Code asks to trust each new folder, even under a trusted parent. The person answered that dialog.

## Risks

- **python3 might be missing on the scoring machine** (Q4). My understanding, still unverified, is that macOS ships python3 with the Xcode Command Line Tools, which also provide git. Mitigation: the sh guard warns visibly, and the README lists python3 3.8+ and git as requirements. The organisers said scoring runs on an isolated instance, and that the README is where a submission says how to run it, dependencies included.
- **Windows-to-Linux traps** (Q1). CRLF endings or a lost executable bit silently break hooks on Linux. Mitigation: `.gitattributes` with `eol=lf`, scripts called through `python3`, and every test run in WSL.
- **The repo stays private until Tuesday evening** (Q17). If the switch to public is forgotten, the judges can't install or score it. Mitigation: it's a fixed step in Tuesday's plan, followed immediately by an install test from a fresh checkout. A reminder is worth setting.
- **Keyword capture misses some phrasings** (Q3). Mitigation: a broad keyword list, the Stop guard, and scenario tests with varied wording.
- **False alarms from references read out of prose** (Q8, Q13). Mitigation: the git-history test, and the plugin only suggests fixes.
- **A CLAUDE.md comment can drift from its line** after a person edits the line (Q5). Mitigation, built with job 2: the staleness check compares each kept line with its record and suggests `nsit replace` with the line as it is now. (The spike confirmed that a comment directly under a list line is stripped.)
- **The first break of a rule still goes through** (Q9). Mitigation: rules about destructive actions block from the first time.
- **The commit guard stops a commit the rule didn't mean to stop.** A path rule against hand edits also stops a commit of the same files regenerated by their tool (`npx shadcn add`). Mitigation: it checks only path and content patterns, never command patterns. The message names the rule, and `git commit --no-verify` lets that one commit through.
- **A secret in an unknown shape could slip past the filter** (Q12). Mitigation: `.env` values, an entropy check, and planted-secret tests. One leak scores 0.
- **Scenario runs spend your own Claude usage** (Q14). Mitigation: run one job at a time; unit tests do the daily checking.
- **The practice repo brings its own habits and its own CLAUDE.md** (Q19, Q21). Mitigation: scenarios start from its CLAUDE.md as it is, pin a commit, and reset between tries.
- **Client code or a secret could show in the video or the runs.** Mitigation: before the runs and the video, check `veturo-app` for client code and committed keys, and never open its `.env` on screen.
- **Hook timeouts discard output.** Keep every hook fast. No network, and no work beyond local files and `git`. Measured on Django (35,169 commits): every hook is under a second, also with a 154-line CLAUDE.md naming 40 deleted paths. Before the one-walk fix, that CLAUDE.md took SessionStart 27 s and Stop 25 s, past their 15 s and 10 s timeouts. The worst case left is an instruction file as old as the repo: one walk of Django's whole history takes 3.4 s, and each git call stops after 5 s.
- **The practice kit may still change.** The organisers said they are still clarifying it. Their advice for now is to use a project you own. Check #hackathon-2026 again before recording the video.
- **The rules of the event.** No squash, rebase or force-push. The first commit comes after kick-off. Keep personal paths and emails out of the work log, or `./check` warns.

## Deferred

None. Every question was answered.

## Open threads

- **The practice kit.** The organisers are clarifying it and will come back. Until then the demo uses `veturo-app`.
- **A project that ignores `.claude/`** keeps the index and folder rules local. The README now says so, and that CLAUDE.md rules are still shared. `nsit guard` warns that the commit check stays on the machine. Still open: whether the other commands should warn too.

Settled on build day:
- **Hooks under `claude -p`** fire. See Verified facts, "From the spike".
- **Headless or interactive** (Slack, Sun 6 Dec): the final round runs it like `./try-plugin`, interactive. The hooks already work on their own. Claude's own `nsit` calls now run without a prompt; see that decision.
- **File names inside a project:**
  - **CLAUDE.md:** project-wide rules go under a `## Agreed rules` heading, each with an `<!-- nsit:rN | who | when | source … -->` comment.
  - **Folder rules:** `.claude/rules/never-say-it-twice/rN-<slug>.md`.
  - **Store:** `.claude/never-say-it-twice/store/rN-<slug>.md`.
  - **Index:** `.claude/never-say-it-twice/index.json`.
  - **Archive:** `.claude/never-say-it-twice/archive.md`.
  - **Session state:** `.claude/never-say-it-twice/.state/`, kept out of git by its own `.gitignore`.

## Plan: what we need to do

### Fri 4 Dec: setup and foundation

1. **You:** install the Claude Code CLI in WSL Ubuntu with the native installer (the Node there is too old for the npm route) and sign in with your own login. Use `wsl -d Ubuntu`.
2. **You:** post the question to #hackathon-2026 (practice app, python3 on the scoring machine). I'll draft the text.
3. **Me:** add `.gitattributes` (`* text=auto eol=lf`) and change the marketplace owner name. Then make the first commit, after kick-off, keeping the kit's history.
4. **You and me:** create the **private** GitHub repo and push main. I ask before every push.
5. **Me:** a throwaway spike to confirm the hooks we need fire under `claude -p` in WSL, and how a block comment under a CLAUDE.md line is stripped.
6. **Me:** the CLI (Python 3.8+, standard library only):
   - the rule model and the three writers (a CLAUDE.md line plus its block comment, a `.claude/rules/` file with frontmatter, a store file);
   - the index and the archive;
   - `add`, `replace`, `retire`, `similar`, `break`, each with a before-and-after printout;
   - the secret filter;
   - unit tests for all of it.
7. **Me:** `plugin.json` and the hooks config skeleton with the python3 guard; `claude plugin validate solution` passes in WSL.

### Sat 5 Dec: jobs 1 and 6

8. **Done Fri 4 Dec, a day early. Job 1, remember:** the UserPromptSubmit keyword nudge, the skill text that tells Claude how to record, the Stop guard, and who, when and source written by the CLI.
9. **Done Fri 4 Dec, a day early. Job 6, block:** PreToolUse matching of enforcement patterns, the first-break reminder, the block from the second break, and corrections logged as breaks.
10. **Done Fri 4 Dec. Scenario runner:** `veturo-app` checked (no client code, no committed keys). `scenarios/run.py` plays each scenario through `claude -p` on a fresh pinned clone and checks the kept files; four scenarios for jobs 1 and 6. See Verified facts, "Scenario runner".

### Sun 6 Dec: jobs 4 and 3

11. **Done Fri 4 Dec, two days early. Job 4, learn from failure:** PostToolUseFailure capture through the filter, pairing a failure with its fix, and the Stop-guard follow-up. See Verified facts, "Job 4".
12. **Done Fri 4 Dec, two days early. Job 3, apply where it belongs:** folder rules written to `.claude/rules/` with `paths:`, store triggers matched in UserPromptSubmit and PreToolUse once per session (again after compaction), and scenarios showing a rule staying out of the wrong folder, task and moment. See Verified facts, "Job 3".

### Mon 7 Dec: jobs 2 and 5, then extensions if there's time

13. **Done Fri 4 Dec, three days early. Job 2, end and staleness:** session-start expiry checks (checkable conditions, plus judged ones next to the git log), retiring to the archive, and the staleness scan over every instruction file with the git-history test, also after file moves. See Verified facts, "Job 2".
14. **Done Fri 4 Dec, three days early. Job 5, keep clean:** the tidy pass (duplicates, contradictions, CLAUDE.md over about 200 lines, one-folder lines to move). See Verified facts, "Job 5".
15. **Done Fri 4 Dec, three days early. Extensions:** a command that keeps failing becomes an instruction, and retiring rules that never fire. See Verified facts, "Extensions".

### Tue 8 Dec: finish and publish

16. The longer start-to-finish run on a clone of `veturo-app`. Fix what it shows.
17. **Drafted Fri 4 Dec. README** (replacing the brief; `./check` now has no FAIL). The install commands in it are checked on Tuesday, once the repo is public:
    - what the plugin does;
    - requirements, near the top: python3 3.8 or newer and git, on macOS or Linux, with nothing to install through pip (standard library only);
    - the one-command install;
    - what it writes and where;
    - that it makes no model or network calls (only local `git`);
    - the extensions.
18. `./check` in WSL with every FAIL fixed. Read the work log for anything private.
19. **Script ready Sat 5 Dec, rehearsed: `docs/demo-script.md`, with `docs/demo.sh` for the clone. You:** record the demo video, up to 3 minutes, screen only, on `veturo-app` (or the kit's practice app if the organisers publish one). Show something being caught, what the plugin kept and where it went. Host it on YouTube, Vimeo or Loom.
20. **Evening, you:** make the repo **public**. Then, from a fresh clone, test `/plugin marketplace add <owner>/<repo>` and `/plugin install never-say-it-twice` (the README's `--marketplace` form too).

### Wed 9 Dec: buffer until 09:00 CET

21. **You:** submit in the hackathons app. Plugin folder: `solution`. Does `./check` pass: yes. Does the plugin call a model or the network: no (only local `git`). Plus the video link.
