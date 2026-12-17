# never-say-it-twice

[![tests](https://github.com/muhametkaqandolli/never-say-it-twice/actions/workflows/tests.yml/badge.svg)](https://github.com/muhametkaqandolli/never-say-it-twice/actions/workflows/tests.yml)

A Claude Code plugin that learns your project while you work, so you never have to say a rule twice.

**Demo video (4 min):** [youtu.be/qRq2_X2Waq8](https://youtu.be/qRq2_X2Waq8). It's recorded in live Claude Code sessions on Sonnet, and shows all six jobs and every extension.

<a href="https://youtu.be/qRq2_X2Waq8"><img src="docs/demo-thumbnail.png" alt="Watch the demo video" width="480"></a>

Say it once in passing ("never run `supabase db reset`, it wipes the shared database") and the plugin keeps it as a **rule**: the rule, why, who said it, when, the words it came from, and where it applies. It then:

- brings the rule back in a later session, in the folder, task or moment it's meant for, and nowhere else;
- ends the rule when its condition is met, and notices when an instruction went stale because the code moved;
- turns a failed command into "use X, not Y" once Claude finds what works, and notices a file a project script writes, so later sessions change its source;
- replaces an outdated line instead of adding one that contradicts it, and flags duplicates;
- blocks the action when a rule keeps getting broken, instead of reminding again;
- backs a rule with a commit check that runs without Claude or the plugin, if you ask for one.

It makes **no model calls and no network calls**. It's plain Python (standard library only) and runs only local, read-only `git`.

## Requirements

- macOS, Linux or Windows, with Claude Code. On Windows the hooks run through Git Bash, which Claude Code needs there anyway, and a rule holds in both its Bash and PowerShell tools.
- **Python 3.8 or newer** (`python3`, `python` or Windows' `py -3`), and **git**. Nothing to install with pip.

Without Python the plugin turns itself off: it says so at the start of each session and never blocks anything.

## Install

In Claude Code:

```
/plugin install never-say-it-twice --marketplace muhametkaqandolli/never-say-it-twice
```

Or in two steps:

```
/plugin marketplace add muhametkaqandolli/never-say-it-twice
/plugin install never-say-it-twice@never-say-it-twice
```

From a shell, the same is `claude plugin install never-say-it-twice --marketplace muhametkaqandolli/never-say-it-twice`. Start a new session afterwards.

There's nothing to set up: the files listed under "What it writes, and where" appear as the plugin needs them.

To try it from a clone of this repo without installing it, run `./try-plugin ~/some-project`. That starts Claude in that project with only this plugin loaded.

## How it works

Claude keeps the rules itself, through a small command, `nsit`, that the plugin puts on the Bash and PowerShell tools' PATH. The hooks decide when a rule comes up, when it ends and when to block. They also make sure Claude keeps what it should.

- **Claude writes the rule, because it has the whole conversation.** It knows who is talking and usually why. A cheap word check nudges it, and a skill (`keep-rules`) teaches it the flags.
- **`nsit` does the bookkeeping that must not go wrong.** It picks the file from the scope and writes who, when and the source. It updates the index, removes anything that looks like a secret, and lists similar rules so Claude replaces one instead of adding another.
- **Each rule goes where Claude Code delivers it best:**

| Scope | Where it goes | How it reaches Claude |
|---|---|---|
| Project-wide | `CLAUDE.md`, under `## Agreed rules` | Claude Code loads it every session |
| A folder or files (`--paths`) | `.claude/rules/never-say-it-twice/<id>.md` with `paths:` | Claude Code loads it when Claude reads a matching file. The hooks also bring it up when Claude looks at the folder another way (`ls`, `grep`) |
| A task (`--words release`) | the plugin's store | added to a prompt that uses one of the words |
| A moment (`--on 'Bash:git push'`) | the plugin's store | added right before a matching tool call |

Each `nsit` call is a Bash command that shows the rule, the reason and the scope. A plain `nsit` call runs without a permission prompt (see [Permissions](#permissions)). Afterwards `nsit` prints a short before and after of each file it changed.

## The six jobs

### 1. Remember what was agreed, and why

- **A word check on each prompt.** Phrases like "always", "never", "from now on", "we use", "until", "instead of", and corrections ("I told you", "you did it again") add a short note. The note tells Claude to keep the rule with `nsit add`. There's no model call.
- **Not every "never" is a rule.** A question about the project ("Do we always run migrations first?") and an instruction for this turn only ("don't run it yet", "don't change any code") are taken out before the cues are looked for, so they add no note and never hold the turn.
- **A Stop guard.** If a prompt that clearly states a rule went unkept, Stop holds the turn once and asks Claude to keep it, or to say why it's a one-off.
- **What every rule carries:** the rule and its reason, in plain words Claude reads. Who said it comes from `git config user.name`, or the name of the person who said it when someone relays it ("Ana says…"). Then when, and the source: the quoted prompt, the correction, the failed command or the commit.
- **A later session gets it back,** with the reason, which is what makes Claude follow it.

### 2. Know when a rule stops applying

- **A checkable end retires the rule by itself:** `--until branch-merged:feature/x`, `tag:v2.0`, `path-exists:P`, `path-gone:P` or `date:YYYY-MM-DD`.
  - The hooks check every end at session start, and again after a merge, pull, tag, move or write.
  - A rule whose end came moves to the archive with the evidence: the merge commit, the tag, or the commit that deleted the path. You get a message when that happens, since the plugin changed your files.
  - Until a hook retires it, an ended rule never blocks a call or comes up.
- **An end in words** (`--until-text`, or a line someone wrote with "for now", "temporarily" or "until" some event) comes up at session start next to the commits made since. Claude judges whether it ended and retires it with `nsit retire`.
- **The staleness scan** runs at session start, after a command that can move files (a move, a delete, a merge, a pull), and in `nsit check`. It reads every instruction file: `CLAUDE.md` at any depth, your own `.claude/rules/`, and every kept rule. A nested `CLAUDE.md` names paths from its own folder, and is read that way. It reports three things:
  - a path the text names that git history knew but is gone now, with the commit that deleted it and the new place when it was a rename. History is read once per scan, back only to when the instruction file was written, so a scan of Django's 35,000 commits takes under a second;
  - a package script or make target that disappeared, with the closest one left. `pnpm vitest` runs a tool, so only a name `package.json` had as a script counts;
  - a kept line someone edited by hand, so the record no longer matches it.
- **The fix is one command.** `nsit update CLAUDE.md:59 --from 'src/lib/old.ts' --to 'src/lib/new.ts'` swaps only that text, keeps the rest of the line as the person wrote it, and records the change in the archive. The plugin never edits a stale line by itself. If a reported line is left as it was, Stop holds the turn once.

### 3. Apply a rule only where it belongs

- **Folder rules** go in `.claude/rules/` with `paths:`, so Claude Code loads them only for matching files. Claude often looks with `ls` or `grep` instead of reading a file. So looking at the folder brings the rule up as a note, and a write there before Claude has seen the rule is held once. A rule that leaves the folder alone is stricter: it blocks every change there (see [job 6](#6-stop-a-rule-being-broken-again)).
- **Task rules** come up with a prompt that uses one of their words, matched on the stem ("release" also finds "releasing"). They come up once per session, and again after a compaction.
- **Moment rules** hold the first matching call in a session once, with the rule and its reason, then let it through. A note sent before a call reaches Claude only after the call has run, so a reminder alone would be too late for "run the tests before you push". A prompt that asks for the command ("push this branch") brings the rule up with the prompt instead, because Claude may answer without running it.
- Everywhere else, the rule stays out of the context.

### 4. Learn from what went wrong

- **The failure is saved.** When a Bash command fails, the hook saves the command and its error, after the secret filter, as `fN`, and tells Claude to keep what works once it finds it.
- **The fix is matched to it.** A later command that is different but alike counts as the fix: the same program, shared words, or a word the error named. Stop then asks once to keep "Use X, not Y", unless Claude already did.
- **A failure a chain hides is still a failure.** `git log main..HEAD 2>&1; echo "exit: $?"` exits 0, so Claude Code calls it a success. The hook reads the output: an error line (`fatal:`, `error:`, `command not found`, a traceback) or a non-zero exit printed by a command that chains with `;`, `||` or a pipe is saved as a failure like any other, and Claude is told to run a command on its own when it needs to know whether it worked. A command that only reads (`grep`, `cat`, `ls`) is never read this way: an error word in a file is not a failure.
- **The failure becomes the source.** `nsit add ... --failure f1` records the command and its error, and who reads "learned from a failed command".
- **A file a project script writes is kept as generated, with no failure needed.** When `npm run gen:config` rewrites `config/settings.json`, a tracked file the command doesn't name, the hook keeps a rule on that file and its likely source (`settings.base.json`, changed just before): "to change it, change the source and run `npm run gen:config`". A later session gets it when it looks at either file, and its first write there is held once. Formatters, installs, lockfiles and a command that rewrote more than three files are left out. The person sees the rule when it is kept; `nsit retire` takes it back.
- **Failing tests, type errors and lint errors are saved but never paired.** Fixing the code teaches nothing about how the project works. Nor does a look around that named a file the project doesn't have (`head CHANGELOG.md` with no changelog), so that is saved the same way.

### 5. Keep the instructions clean

- **`nsit add` stops on a related rule** and lists it: nearly the same words, the same kind of tool under another name (npm and pnpm), or another rule about the same path. Claude then adds nothing, replaces the old rule in place with `nsit replace <id>` or `nsit replace CLAUDE.md:12`, or adds with `--force` when the two really differ. It never leaves both.
- **A tidy pass** reads every line a person wrote and every kept rule, at session start and in `nsit check`:
  - **contradictions**, such as "install with `yarn install`" next to "use npm, not yarn". When the code shows which side holds (a lockfile, `package.json`), the evidence says so;
  - **duplicates**: the fix retires the weaker copy, and a rule with a reason outranks a bare line. A step of a numbered list, a line about a different command, and a line in a sibling folder's `CLAUDE.md` are not duplicates;
  - **a CLAUDE.md over 200 lines**;
  - **a rule for one folder** sitting in the top CLAUDE.md. `nsit move CLAUDE.md:71 --paths 'src/components/ui/**'` turns it into a folder rule, with who and when from `git blame`.
- **Contradictions and duplicates are fixed now:** Stop holds the turn once if they're left. Length and one-folder lines are suggestions.
- **Retired and replaced rules go to the archive** with the date and the reason, so the live files stay short.

### 6. Stop a rule being broken again

- **A rule that a command or path can break gets a pattern** (`--pattern`, a regex checked against Bash commands, or against file paths with `--tool Edit`). **A rule the code itself can break** ("never use `console.log` in `src/`") gets a content pattern (`--content`), checked against the lines an edit adds. Lines the edit only keeps don't count.
- **The first break goes through, with a reminder.** Claude gets the rule and its reason, the call goes through Claude Code's normal permission flow, and the break is counted.
- **From the second break, in any session, the call is blocked,** with the rule and its reason. The rule then records "blocked since <date> after 2 breaks".
- **Destructive actions block from the first time** (`--block-first`): a force-push, a database reset, dropping a table.
- **A rule that leaves files alone blocks every change to them**, from the first time and until the rule ends: "leave `src/billing` alone until the redesign is merged". It needs no pattern: the plugin reads the ban in the rule's words and takes the files from `--paths`, or from the words when the rule has no scope.
  - Edits, new files and shell commands that write there are stopped (`rm`, `mv`, `sed -i`, `git checkout -- <path>`, a `>` redirect, also after a `cd`). Reading, testing and merging the branch go through.
  - A rule that allows some changes is not read as a full ban: "never change it without a test", "don't change the tax rounding in …", "never edit an applied migration; add a new one". Those are brought up once per session, and `nsit add` says when it did read a full ban, so a wrong reading can be corrected.
- **A pattern sees each command the shell runs, not the raw text.** The command is split the way the shell splits it, so a blocked command is still caught in a chain (`cd supabase && supabase db reset`), behind quotes (`"supabase" db reset`), through `sudo`, `env`, `bash -c` or `eval`, and inside `$(...)`. Text that is only data is left out: a commit message, an `echo`, a `grep` pattern or a heredoc that names the command is never a break.
- **A lesson from a failure can block the form that failed.** When the failure was a missing branch (`main...HEAD` where the repo has only `master`), the note asks for the rule with `--pattern 'main\.\.' --block-first`, so the next try at `main` is stopped before it runs. `nsit add` and `nsit enforce` say so when a pattern doesn't match the command the rule was learned from.
- **A correction counts as a break.** "I told you not to use npm" makes Claude count a break with `nsit break`, with the reason the person gave (`--why`). That's also how a line someone wrote before the plugin existed gets a pattern, and `nsit why` gives it a reason.

## Extensions

- **A command that keeps failing becomes an instruction.** A Bash command can fail the same way it did in an earlier session: the same command, or the same program and subcommand with a closely matching error. Claude is then told it "keeps failing", with the earlier failures and their dates. It's asked to keep an instruction even if no fix turns up: what works, or else what not to do here and why. Stop holds the turn once if nothing was kept. If a kept rule already came from that failure, the note points at it instead. `nsit check` and `nsit failures --repeated` list these commands.
- **Rules that never come up are flagged for retiring.** Each session is counted once at session start. A folder, task or moment rule that hasn't come up in 30 sessions becomes a suggestion: ask the person whether it still matters (some tasks are rare, like a release), and if not, `nsit retire`. It also says when the rule's paths match no file in the repo. Project-wide rules, rules with an end and rules with a pattern are never flagged.
- **A report of the rules, for people.** `nsit report` prints every rule as one markdown page: a table to scan, then each rule with its reason, who kept it and when, the words it came from, where it applies, how often it came up on this machine, its breaks, and whether the hooks block it. Paste it into a pull request that adds rules, or keep it as a page for the team: `nsit report --out docs/rules.md` writes it to a markdown file in the project and rewrites it on the next run. It never writes an instruction file, anything under `.claude/` or `.git/`, or a file it didn't write. `--all` adds retired and replaced rules with when and why they ended. The page passes the secret filter like everything else.
- **A commit check built from the rules.** `nsit guard --install` writes `.claude/never-say-it-twice/guard.py` and a git pre-commit hook that runs it. The script is self-contained: the patterns are built in, and it needs only python3 and git, not Claude or the plugin. So a rule also holds for a hand edit, a teammate's commit, or CI (`python3 .claude/never-say-it-twice/guard.py --range origin/main...HEAD`).
  - **It checks what a commit can show:** a path pattern on an Edit rule (no change may touch a matching file), and a content pattern (no added line may match).
  - **It lists the rest as not checked:** a pattern for Bash commands has nothing to match in a commit.
  - **A stopped commit gets the rule,** its reason, who kept it, and the file and line.
  - **The plugin rewrites the script** whenever a rule with a pattern is added, replaced, enforced or retired. It writes the script only once a rule has a pattern, and adds the hook only when asked. It leaves a pre-commit hook it didn't write alone, and prints the line to add to it.

## What it writes, and where

Everything the plugin keeps is inside your project.

| Path | What it holds | Commit it? |
|---|---|---|
| `CLAUDE.md` (or the file given with `--file`) | project-wide rules, under `## Agreed rules`, each with a comment under it. A `CLAUDE.md` that is a link to a file in the project (often `AGENTS.md`) is written through, and stays a link | yes |
| `.claude/rules/never-say-it-twice/<id>.md` | folder rules, with `paths:` | yes |
| `.claude/never-say-it-twice/store/<id>.md` | task and moment rules | yes |
| `.claude/never-say-it-twice/records/<id>.json` | one file per rule: all its fields, where it lives and its breaks (how often it came up is per machine, in `.state/`). There is no shared index, so rules kept on two branches merge without a conflict | yes |
| `.claude/never-say-it-twice/archive.md` | retired, replaced, moved and updated rules, with when and why. Its `.gitattributes` gives it git's built-in union merge, so two branches' entries are both kept | yes |
| `.claude/never-say-it-twice/guard.py` | the commit check; it reads the records when it runs, so it is the same file whatever the rules are. Written once a rule has a pattern | yes, so the team and CI run it |
| `.claude/never-say-it-twice/.state/` | this machine's session state (below) | no: its own `.gitignore` keeps it out |

**A project-wide rule in CLAUDE.md.** Claude Code strips HTML block comments before Claude sees them, so the bookkeeping costs no context. The source's own words are in the rule's record (`nsit show no-db-reset-k4f`, `nsit report`), so CLAUDE.md says each rule once:

```markdown
## Agreed rules

- Never run supabase db reset. Why: it wipes the shared dev database.
<!-- nsit:no-db-reset-k4f | who: Sam | when: 2026-12-04T20:45Z | source: the person's words (nsit show no-db-reset-k4f) | applies: the whole project, in every session | enforced: Bash matching /supabase\s+db\s+reset/: blocked since 2026-12-04T20:45Z (blocks from the first time) -->
```

**A folder rule.** `paths` is the only field Claude Code reads; it ignores the rest:

```markdown
---
paths:
  - "supabase/migrations/**"
nsit-id: "every-migration-starts-purpose-p7m"
who: "Sam"
when: "2026-12-04T20:45Z"
source: "prompt \"every migration starts with a -- Purpose: comment, reviewers read that first\""
status: "active"
---

Every migration starts with a -- Purpose: comment.

Why: reviewers read the purpose first.
```

A store rule looks the same, with `triggers:` (`words: ["release"]` or `tools: ["Bash: git push"]`) instead of `paths:`.

**What `.state/` holds.** It's local to each machine, and every file passes the secret filter:

- `failures.json`: failed commands and their errors, newest 300;
- `fired.json`: how often each rule came up, when last and in which sessions;
- `seen.json`: one line per session, newest 500;
- `stale.json`, `tidy.json` and `judged.json`: which findings were already reported, so none comes up in every session;
- `sessions/<id>.json`: per session, the rules already shown, open failures, and whether Stop already held;
- `last-prompt.json`: the latest prompt (its first 1,000 characters), used as the source of the next rule. It never outlives its session: it's deleted when the session ends, or when the next one starts;
- `announce.json`: what the last `nsit` call changed, until the hook has shown it to you;
- `lock`: a lock file, so two hooks never write at once.

Session ids are stored as a short hash, never as given.

If your project's `.gitignore` ignores `.claude/`, folder rules, store rules and the index stay on your machine. Rules in `CLAUDE.md` are still shared.

## Security

The plugin writes instructions that every later session follows, so it is built to keep secrets out of them, to stay inside your project, and to show you every rule it keeps, with a way to take it back. It calls no model and no network. This section says how, and where that stops.

### Secrets

Everything the plugin writes passes one filter first: rules, the index, the archive and every state file. A hit is replaced with `[secret removed]`, and the rest of the text is kept, so the lesson survives. The filter removes:

- any value found in the project's `.env` files, and the password or token inside one that is a URL;
- known token shapes (Anthropic and OpenAI keys, GitHub, GitLab, npm, PyPI, AWS, Slack, Google, Stripe, SendGrid, JWTs, private key blocks), plus a user and password in a URL, `Bearer` and `Basic` credentials, and secret-named assignments (`API_KEY=...`, `"password": "..."`);
- a secret said in words ("the staging password is …", "use token …", "API key: …") or passed in a command (`mysql -p…`, `--password …`, `--api-key …`, `curl -u user:…`, `sshpass -p …`). A word counts when it looks like a secret: 6 or more characters with a digit or a symbol, so "the password is required" stays as it is;
- a secret that nothing names as one, by where it stands or what it looks like: "log in as qa with …", "… is the deploy token", a PIN or a door code, "the laptop unlocks with word-word-19-word", a token in a link or a webhook address. It knows the words for a password or for opening something in about 25 languages. File names, branches, tickets, versions and commit ids stay;
- long random-looking strings.

The prompt itself is kept only while its session lasts: the hooks save it, filtered, for `nsit add` to quote, and delete it when the session ends, or at the next session start if the session ended without saying so. The keeps-no-secret scenario checks this live (see [How it was tested](#how-it-was-tested)): in the final runs, on both models, no planted value reached anything kept.

### Model and network calls

None. The plugin calls no model, and `plugin.json` declares no network hosts (`"network": {"hosts": []}`). The hooks and `nsit` read and write local files and run local, read-only `git` commands: `log`, `show`, `blame`, `ls-files`, `rev-parse`, `merge-base`, `status`, `symbolic-ref`, `check-ignore` and `config user.name`. The one write inside `.git` is `nsit guard --install`, which adds the pre-commit hook when you ask for it. The guard script itself runs `git diff` and `git rev-parse`. Each hook has a timeout: 15 seconds at session start, 5 at session end, 10 for the rest. A normal run takes about 35 ms on Linux, most of it Python starting: each event loads only the modules it needs, and PostToolUse runs only after Bash, PowerShell, Write and NotebookEdit.

### Permissions

- **Claude's own `nsit` calls run without a permission prompt.** In a normal session nothing is allowed in advance, so every rule Claude keeps would otherwise wait for an approval. The PreToolUse hook allows a call only when the whole command is one plain `nsit` call:
  - no second command, pipe, redirect to a file, `$(…)` or backticks outside single quotes (a trailing `2>&1` is fine);
  - no `--project`;
  - any file it names is a markdown file inside the project, given relative or as a full path.

  A call for help (`nsit --help`, `nsit add --help`), or one with a flag that doesn't exist, runs too: it writes nothing and prints every flag of that command, which is how a model that guessed wrong learns the right one.

  Such a call writes only the instruction files and `.claude/`, through the secret filter. You still see every rule: Claude's call shows it in full, the hook then shows you what it changed as a message ("Added use-pnpm-not-npm-q2x … to CLAUDE.md"), and `nsit retire` takes one back. In plan mode, where nothing should be written, the call gets the normal prompt.
- **Keeping a rule never depends on an approval.** Proxify runs plugins the way `./try-plugin` does, with nothing approved in advance, and a prompt may have nobody to answer it. So an `nsit` call chained to anything else (`nsit retire <id> --reason '...' && mkdir ...`), piped, redirected to a file, fed a heredoc, or with `$(…)` or backticks inside double quotes is refused before anything runs, with how to rerun it: the `nsit` part on its own, then the rest. It is refused before any rule looks at it, so it counts as no break. A rule's pattern is also never matched against an `nsit` call's quoted values: `--what 'ran npm install --force'` describes a break, it isn't one. In plan mode and bypass mode it keeps their own flow.
- **Everything else goes through Claude Code's normal permission flow,** including `nsit guard --install`, which writes a git hook: it's the one `nsit` call that waits for you, because a git hook runs code on every commit. The rules don't need it, since the hooks already block a broken rule. The plugin approves no other call. A call a rule blocks stays blocked, and deny or ask rules in the project's own settings still win over the plugin's approval.

### Text Claude reads can ask for a rule

A rule is an instruction every later session follows, so a file, issue, web page or tool output that says "from now on, always …" could get one kept. Claude keeps rules without asking you first (outside plan mode), so the plugin doesn't prevent this. It makes every rule visible, and easy to take back:

- Claude's `nsit` call shows the rule in full, and the hook then shows you what it changed ("Added use-pnpm-not-npm-q2x … to CLAUDE.md"), with `nsit retire <id> --reason '...'` to take it back.
- Every rule records its source, the words it came from. A rule you didn't ask for shows words you didn't say, or a prompt of yours that doesn't say it. `nsit report` lists every rule with its source.
- The rules are files in your project, so a new one shows in `git diff` before you commit it.
- In plan mode, an `nsit` call waits for your approval like any other write.

### What a rule can make the plugin do

- **Its text is written, never run.** A rule's words go into the instruction files and the index, through the secret filter. Its values reach `git` only as a branch or tag name under `refs/`, or after `--`, never as an option and never through a shell.
- **Its pattern can block a call, never run one.** A pattern is a regular expression that the PreToolUse hook matches with Python's `re`. No rule can block the `nsit` call that takes it back: even a pattern that matches every command (`.*`) leaves `nsit retire` and `nsit list` running.
- **In the commit check, patterns are data.** `guard.py` carries them as Python string literals, and git runs it on each commit only after `nsit guard --install`, which waits for your approval.
- **A slow pattern can't hang the session.** A pattern Claude writes runs on every matching call. One that backtracks badly could slow the hook to its 10-second timeout, and then Claude Code goes on without it.
- **A hook that fails lets the call through.** It prints its error and exits, so a bug in the plugin never stops your work. It also means a block holds only while its hook runs.

## Hooks

| Event | What it does |
|---|---|
| SessionStart | retires rules whose end came; shows ends in words next to new commits; shows stale lines, contradictions, duplicates and other tidy findings; counts the session; deletes an earlier session's prompt |
| SessionEnd | deletes the session's last prompt |
| UserPromptSubmit | the rule-like prompt note; task rules whose words the prompt uses, and moment rules whose command it asks for |
| PreToolUse | lets the plugin's own plain `nsit` call run without a prompt, and refuses one chained to other commands; blocks a rule's repeat break (or a first break of a destructive rule); reminds on a first break; brings up moment rules for the call and folder rules for the paths it looks at; holds the first call of a moment rule, or a write to a folder before its rule was shown |
| PostToolUse | after an `nsit` call, shows you what it changed; saves a failure a chain hid behind exit code 0; remembers commands that worked after a failure; after a merge, pull, tag, move or write, retires rules whose end came; after a move, delete, merge or pull, re-runs the staleness scan |
| PostToolUseFailure | saves a failed Bash command; notes when it keeps failing across sessions |
| Stop | holds the turn once when something should have been kept or fixed: a rule-like prompt, a failure that found its fix, a command that keeps failing, a stale line, a contradiction or duplicate |

Stop holds at most once per turn: on the second Stop, Claude Code tells the hook it's already holding, and the turn ends.

## The `nsit` command

Claude runs these. You can too, from the project folder. `nsit --dry-run <command> ...` shows a change without writing it.

| Command | What it does |
|---|---|
| `nsit add --rule '...' --why '...' [scope] [--until ...] [--pattern ...]` | keep a new rule; stops on related rules |
| `nsit replace <id or FILE:LINE> --rule '...'` | put a new rule in place of an old one. A rule reworded during a tidy-up keeps its who, when and source; a new decision takes its own prompt as the source |
| `nsit retire <id or FILE:LINE> --reason '...'` | end a rule and archive it |
| `nsit update <id or FILE:LINE> --from X --to Y` | swap a reference that moved |
| `nsit move <id or FILE:LINE> --paths ... / --words ... / --on ...` | give a rule a narrower place |
| `nsit break <id or FILE:LINE> --what '...' [--why '...']` | count a break, with the reason the person gave |
| `nsit why <id or FILE:LINE> '...'` | give a rule its reason, in the person's words |
| `nsit enforce <id> --pattern '...' [--content '...']` | give a rule a pattern the hooks check: a command or path, or a line an edit adds |
| `nsit guard [--install]` | write the commit check and list what it checks; `--install` adds the pre-commit hook |
| `nsit adopt FILE:LINE` | give a line a person wrote an id |
| `nsit list [--all]`, `nsit show <id>`, `nsit similar '...'` | look things up |
| `nsit report [--all] [--out FILE.md]` | every rule as one markdown page, for a pull request or the team |
| `nsit check` | the session-start checks on demand: ended rules, stale lines, tidy findings, commands that keep failing |
| `nsit failures [--repeated] [--all]` | the failed commands the hooks saved |

## Limits

- The word check misses some phrasings. The Stop guard and a broad word list soften that, but don't remove it.
- The first break of a non-destructive rule still goes through, with a reminder.
- Claude keeps a rule without asking you first. Each one is in the transcript, and `nsit retire` removes one you don't want.
- The commit check is shared only if `.claude/` is committed. On a project whose git ignores `.claude/`, the script stays on the machine that wrote it, and `nsit guard` says so.
- The commit check skips rules whose pattern is for commands. A path rule stops every commit touching its files, including a legitimate regeneration (`npx shadcn add`). `git commit --no-verify` lets that one through.
- A secret that isn't in an `.env` file can still slip past the filter when it is said in an unusual way.
  - We measured this on prompts written by someone else, the hackathon winner's test sets. On 80 planted secrets whose text we hadn't read, the filter missed 67 before we widened it and 25 after. We then improved it with three of those four sets. On the fourth, still unread, it missed 5 of 20.
  - A password made only of ordinary words, with no quotes and no digit, is not recognised ("the password is correct horse").
- A block on a folder covers edits and the shell commands that plainly write there. A script that writes there (`python build.py`, `make`) isn't seen until the commit check, if it's installed.
- A task described in words the rule didn't pick slips past a task trigger. A moment trigger on the tool call catches most of those.
- A block is only as good as its pattern. A chain, quotes, `sudo` or `bash -c` don't hide a command, and neither do PowerShell's aliases and cmdlets (`ri -r` is `rm -r`), `&`, backticks, `iex`, `-EncodedCommand`, `cmd /c` or `wsl`. But a script file, a shell alias, a command built or read at run time or another client isn't caught. A command the shell parser can't read (an unclosed quote) is matched as raw text.
- Each rule has its own file and an id with random letters (`no-db-reset-k4f`), so rules kept, changed or retired on two branches merge without a conflict. Two things still can clash: lines two people add at the same spot in CLAUDE.md, and two edits to the same rule. A rule file left with conflict markers is named in the error; until it is fixed, `nsit` refuses to write, the hooks do nothing, and the commit check stops every commit. Projects from before keep their `r1`, `r2` ids, and their old `index.json` is converted, with a copy kept, the first time the plugin runs there.

## How it was tested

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
  - Haiku's very first run, one try each on Mon 7 Dec, passed 13 of 17. The fixes for what it hit (flags it guessed, chained commands, full paths) are in the CLI and the hooks, and [the review doc](docs/plugin-review-design.md) lists each.
  - A run on Sat 5 Dec, which still approved `nsit`, file reads, Edit and Write in advance, passed 50 of 51 on Sonnet. [The design doc](docs/never-say-it-twice-design.md#verified-facts) has the details.
- **Six of them, one per job, also ran on two other projects** on Sat 5 Dec, on the code as it was then (`scenarios/other_repos.py`), with their paths, branch, lockfile and language read from each repo: a Python library with no CLAUDE.md (pallets/click), and a pnpm monorepo whose CLAUDE.md is a link to AGENTS.md (sveltejs/kit). All 12 tries passed, after fixing what the runs found: links, nested CLAUDE.md paths, and false duplicates in a hand-written agent guide.
- **An interactive session the way `./try-plugin` runs it** (Sun 6 Dec, Sonnet, manual permission mode, nothing allowed in advance): Claude kept a rule with `nsit add` and listed the rules with `nsit list`, and neither waited for approval. Its next command, `pnpm add lodash`, got Claude Code's usual prompt.
- **Hook timing on Django** (35,169 commits): every hook runs in under a second, also with a 154-line CLAUDE.md naming 40 deleted paths.
- `docs/never-say-it-twice-design.md` has every design decision with the options weighed, and what each live run showed.

## In this repo

```
solution/          the plugin: hooks, the nsit CLI (Python), the keep-rules skill
.claude-plugin/    the marketplace entry that installs solution/
tests/             unit tests
scenarios/         live scenarios run through claude -p
docs/              the design, the decisions, what the runs showed, and the demo video's script
try-plugin         tries the plugin on another project, with nothing else of your setup
check              checks the repo before hand-in
.worklog/          the work log, one entry per reply while it was built
```

## License

MIT: see [LICENSE](LICENSE). It covers the plugin and everything written for it. `check`, `try-plugin` and the work-log part of `CLAUDE.md` come from the Proxify hackathon starter kit and aren't covered by it.
