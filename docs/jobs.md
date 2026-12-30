# The six jobs, in detail

What the plugin does for each of the contest's six jobs, and the extensions beyond them. The README has the short version.

[Back to the README](../README.md)

## 1. Remember what was agreed, and why

- **A word check on each prompt saves a draft.** Phrases like "always", "never", "from now on", "we use", "until", "instead of", and corrections ("I told you", "you did it again") are looked for. The hook saves the rule-like words at once as a draft (`d1`), with who and when, so the rule doesn't depend on Claude noticing it. Claude then completes it (`nsit keep d1 --why '...'`), or drops it when it was about this turn only (`nsit drop d1`). There's no model call.
- **A convention said plainly counts too**, with no cue word: "forms validate on blur", "each new page gets a loading state". The hook looks for a general subject and a verb in the present. One thing at hand ("the export button"), a fault ("is printed twice") or a moment ("since the last deploy") makes it an ordinary prompt.
- **A draft nobody confirmed** stays only if its words leave no doubt ("never", "always", "from now on", "until …"): at the next session start it is kept as a rule, and you get a message. Any other draft is brought up once more in the next session, and dropped if it is left open again.
- **Not every "never" is a rule.** A question about the project ("Do we always run migrations first?") and an instruction for this turn only ("don't run it yet", "don't change any code") are taken out before the cues are looked for, so they add no note and never hold the turn.
- **A Stop guard.** If a prompt that clearly states a rule went unkept, Stop holds the turn once and asks Claude to keep it, or to say why it's a one-off.
- **What every rule carries:** the rule and its reason, in plain words Claude reads. Who said it comes from `git config user.name`, or the name of the person who said it when someone relays it ("Ana says…"); the rule's own text then ends with "Asked by Ana.", so Claude can say whose it is. Then when, and the source: the quoted prompt, the correction, the failed command or the commit.
- **A later session gets it back,** with the reason, which is what makes Claude follow it.

## 2. Know when a rule stops applying

- **A checkable end retires the rule by itself:** `--until branch-merged:feature/x`, `tag:v2.0`, `path-exists:P`, `path-gone:P` or `date:YYYY-MM-DD`.
  - The hooks check every end at session start, and again after a merge, pull, tag, move or write.
  - A rule whose end came moves to the archive with the evidence: the merge commit, the tag, or the commit that deleted the path. You get a message when that happens, since the plugin changed your files.
  - A path that only comes or goes with a branch you check out ends no rule: the main branch must have it (or have lost it) too. Until then the rule never blocks or comes up on that branch, and `nsit check` says why it stays.
  - Until a hook retires it, an ended rule never blocks a call or comes up.
- **An end in words** (`--until-text`, or a line someone wrote with "for now", "temporarily" or "until" some event) comes up at session start next to the commits made since. Claude judges whether it ended and retires it with `nsit retire`.
- **The staleness scan** runs at session start, after a command that can move files (a move, a delete, a merge, a pull), and in `nsit check`. It reads every instruction file: `CLAUDE.md` at any depth (or `AGENTS.md`, where Claude Code reads that instead), the markdown files in the project that it imports (`@AGENTS.md`), your own `.claude/rules/`, and every kept rule. A nested `CLAUDE.md` names paths from its own folder, and is read that way. It reports three things:
  - a path the text names that git history knew but is gone now, with the commit that deleted it and the new place when it was a rename. History is read once per scan, back only to when the instruction file was written, so a scan of Django's 35,000 commits takes under a second;
  - a package script or make target that disappeared, with the closest one left. `pnpm vitest` runs a tool, so only a name `package.json` had as a script counts;
  - a kept line someone edited by hand, so the record no longer matches it.
- **The fix is one command.** `nsit update CLAUDE.md:59 --from 'src/lib/old.ts' --to 'src/lib/new.ts'` swaps only that text, keeps the rest of the line as the person wrote it, and records the change in the archive. The plugin never edits a stale line by itself. If a reported line is left as it was, Stop holds the turn once.
- **The first use of the old place is held once.** When a call edits, writes, reads or runs a path or script the scan reported, it is held with the new place and the commit: "`src/lib/old.ts` moved to `src/lib/new.ts` in a1b2c3d". The same call then goes through, in case you want the old file back. Looking for it (`ls`, `grep`, `git log`) is not held.

## 3. Apply a rule only where it belongs

- **Folder rules** go in `.claude/rules/` with `paths:`, so Claude Code loads them only for matching files. Claude often looks with `ls` or `grep` instead of reading a file. So looking at the folder brings the rule up as a note, and a write there before Claude has seen the rule is held once. A rule that leaves the folder alone is stricter: it blocks every change there (see [job 6](#6-stop-a-rule-being-broken-again)).
- **Task rules** come up with a prompt that uses one of their words, matched on the stem ("release" also finds "releasing"). They come up once per session, and again after a compaction.
- **Moment rules** hold the first matching call in a session once, with the rule and its reason, then let it through. A note sent before a call reaches Claude only after the call has run, so a reminder alone would be too late for "run the tests before you push". A prompt that asks for the command ("push this branch") brings the rule up with the prompt instead, because Claude may answer without running it.
- Everywhere else, the rule stays out of the context.

## 4. Learn from what went wrong

- **The failure is saved.** When a Bash command fails, the hook saves the command and its error, after the secret filter, as `fN`, and tells Claude to keep what works once it finds it.
- **The fix is matched to it.** A later command that is different but alike counts as the fix: the same program, shared words, or a word the error named. Stop then asks once to keep "Use X, not Y", unless Claude already did.
- **A failure a chain hides is still a failure.** `git log main..HEAD 2>&1; echo "exit: $?"` exits 0, so Claude Code calls it a success. The hook reads the output: an error line (`fatal:`, `error:`, `command not found`, a traceback) or a non-zero exit printed by a command that chains with `;`, `||` or a pipe is saved as a failure like any other, and Claude is told to run a command on its own when it needs to know whether it worked. A command that only reads (`grep`, `cat`, `ls`) is never read this way: an error word in a file is not a failure.
- **The failure becomes the source.** `nsit add ... --failure f1` records the command and its error, and who reads "learned from a failed command".
- **A file a project script writes is kept as generated, with no failure needed.** When `npm run gen:config` rewrites `config/settings.json`, a tracked file the command doesn't name, the hook keeps a rule on that file and its likely source (`settings.base.json`, changed just before): "to change it, change the source and run `npm run gen:config`". A later session gets it when it looks at either file, and its first write there is held once. Formatters, installs, lockfiles and a command that rewrote more than three files are left out. The person sees the rule when it is kept; `nsit retire` takes it back.
- **Failing tests, type errors and lint errors are saved but never paired.** Fixing the code teaches nothing about how the project works. Nor does a look around that named a file the project doesn't have (`head CHANGELOG.md` with no changelog), so that is saved the same way.

## 5. Keep the instructions clean

- **`nsit add` stops on a related rule** and lists it: nearly the same words, the same kind of tool under another name (npm and pnpm), or another rule about the same path. Claude then adds nothing, replaces the old rule in place with `nsit replace <id>` or `nsit replace CLAUDE.md:12`, or adds with `--force` when the two really differ. It never leaves both.
- **A change names the old line.** When a prompt says something is different from now on, the hook lists up to three of the closest lines, even with one word in common, and `nsit add` and `nsit keep` stop until Claude replaces one or adds `--force`. "From now on, dates are saved in UTC" finds "Store dates in local time". If no line shares a word, the note only asks Claude to look for one.
- **A tidy pass** reads every line a person wrote and every kept rule, at session start and in `nsit check`:
  - **contradictions**, such as "install with `yarn install`" next to "use npm, not yarn". When the code shows which side holds (a lockfile, `package.json`), the evidence says so;
  - **duplicates**: the fix retires the weaker copy, and a rule with a reason outranks a bare line. A step of a numbered list, a line about a different command, and a line in a sibling folder's `CLAUDE.md` are not duplicates;
  - a sentence or list item **wrapped over several lines** is read as one. Every `nsit` command that takes `FILE:LINE` changes the whole item, whichever of its lines you name, and refuses wrapped text that is not a list item, since it can't tell where the rule ends. As a wrapped text often says more than what is wrong, the tidy fix asks the person and edits it instead;
  - **a CLAUDE.md over 200 lines**;
  - **a rule for one folder** sitting in the top CLAUDE.md. `nsit move CLAUDE.md:71 --paths 'src/components/ui/**'` turns it into a folder rule, with who and when from `git blame`.
- **Contradictions and duplicates are fixed now:** Stop holds the turn once if they're left. Length and one-folder lines are suggestions.
- **Retired and replaced rules go to the archive** with the date and the reason, so the live files stay short.

## 6. Stop a rule being broken again

- **A rule that a command or path can break gets a pattern** (`--pattern`, a regex checked against Bash commands, or against file paths with `--tool Edit`). **A rule the code itself can break** ("never use `console.log` in `src/`") gets a content pattern (`--content`), checked against the lines an edit adds. Lines the edit only keeps don't count.
- **The first break goes through, with a reminder.** Claude gets the rule and its reason, the call goes through Claude Code's normal permission flow, and the break is counted.
- **From the second break, in any session, the call is blocked,** with the rule and its reason. The rule then records "blocked since <date> after 2 breaks".
- **Destructive actions block from the first time** (`--block-first`): a force-push, a database reset, dropping a table. When you ban one outright in a prompt ("never run supabase db reset in this repo, it wipes the shared database"), the note about the draft already carries the pattern and the flag. The pattern matches the command with its flags in any place, and for `git` and `rm` also their other spelling (`-f` for `--force`, `-fr` for `-rf`). A ban with a condition, before it, after it or in the next sentence ("on `main`, never …", "without asking me", "Ask me first."), gets no ready pattern: Claude decides.
- **A rule that leaves files alone blocks every change to them**, from the first time and until the rule ends: "leave `src/billing` alone until the redesign is merged". It needs no pattern: the plugin reads the ban in the rule's words and takes the files from `--paths`, or from the words when the rule has no scope.
  - Edits, new files and shell commands that write there are stopped (`rm`, `mv`, `sed -i`, `git checkout -- <path>`, `curl -o`, `tar -x -C`, `patch`, a `>` redirect, also after a `cd` or with `git -C`). Reading, testing and merging the branch go through.
  - A rule that allows some changes is not read as a full ban: "never change it without a test", "don't change the tax rounding in …", "never edit an applied migration; add a new one". Those are brought up once per session, and `nsit add` says when it did read a full ban, so a wrong reading can be corrected.
- **A pattern sees each command the shell runs, not the raw text.** The command is split the way the shell splits it, so a blocked command is still caught in a chain (`cd supabase && supabase db reset`), behind quotes (`"supabase" db reset`), through `sudo`, `env`, `timeout 60`, `bash -lc` or `eval`, inside `$(...)`, an `if` or a loop, on a line wrapped with a backslash, and in a heredoc that a shell reads (`bash <<EOF`). `git -C app push` counts as `git push`. Text that is only data is left out: a commit message, an `echo`, a `grep` pattern or any other heredoc that names the command is never a break.
- **A lesson from a failure can block the form that failed.** When the failure was a missing branch (`main...HEAD` where the repo has only `master`), the note asks for the rule with `--pattern 'main\.\.' --block-first`, so the next try at `main` is stopped before it runs. `nsit add` and `nsit enforce` say so when a pattern doesn't match the command the rule was learned from.
- **A correction counts as a break.** "I told you not to use npm" makes Claude count a break with `nsit break`, with the reason the person gave (`--why`). That's also how a line someone wrote before the plugin existed gets a pattern, and `nsit why` gives it a reason.

## Extensions

- **A command that keeps failing becomes an instruction.** A Bash command can fail the same way it did in an earlier session: the same command, or the same program and subcommand with a closely matching error. Claude is then told it "keeps failing", with the earlier failures and their dates. It's asked to keep an instruction even if no fix turns up: what works, or else what not to do here and why. Stop holds the turn once if nothing was kept. If a kept rule already came from that failure, the note points at it instead. `nsit check` and `nsit failures --repeated` list these commands.
- **Rules that never come up are flagged for retiring.** Each session is counted once at session start. A folder, task or moment rule that hasn't come up in 30 sessions becomes a suggestion: ask the person whether it still matters (some tasks are rare, like a release), and if not, `nsit retire`. It also says when the rule's paths match no file in the repo. Project-wide rules, rules with an end and rules with a pattern are never flagged.
- **A report of the rules, for people.** `nsit report` prints every rule as one markdown page: a table to scan, then each rule with its reason, who kept it and when, the words it came from, where it applies, how often it came up on this machine, its breaks, and whether the hooks block it. Paste it into a pull request that adds rules, or keep it as a page for the team: `nsit report --out docs/rules.md` writes it to a markdown file in the project and rewrites it on the next run. It never writes an instruction file, anything under `.claude/` or `.git/`, or a file it didn't write. `--all` adds retired and replaced rules with when and why they ended. The page passes the secret filter like everything else.
- **A commit check built from the rules.** `nsit guard --install` writes `.claude/never-say-it-twice/guard.py` and a git pre-commit hook that runs it. The script reads the kept rules from `records/` beside it each time it runs, and needs only python3 and git, not Claude or the plugin. So a rule also holds for a hand edit, a teammate's commit, or CI (`python3 .claude/never-say-it-twice/guard.py --range origin/main...HEAD`).
  - **It checks what a commit can show:** a path pattern on an Edit rule (no change may touch a matching file), and a content pattern (no added line may match, outside the files that say the rules, such as CLAUDE.md).
  - **It lists the rest as not checked:** a pattern for Bash commands has nothing to match in a commit.
  - **A stopped commit gets the rule,** its reason, who kept it, and the file and line.
  - **The script is written once a rule has a pattern.** It is the same file whatever the rules are, so two branches that each enforce a rule don't both change it. The hook is added only when asked. It leaves a pre-commit hook it didn't write alone, and prints the line to add to it.
