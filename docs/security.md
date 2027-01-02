# Security

How the plugin keeps secrets out of what it keeps, stays inside your project, and shows you every rule.

[Back to the README](../README.md)

The plugin writes instructions that every later session follows, so it is built to keep secrets out of them, to stay inside your project, and to show you every rule it keeps, with a way to take it back. It calls no model and no network. This section says how, and where that stops.

## Secrets

Everything the plugin writes passes one filter first: rules, their records, the archive and every state file. A hit is replaced with `[secret removed]`, and the rest of the text is kept, so the lesson survives. The filter removes:

- any value found in the project's `.env` files, and the password or token inside one that is a URL;
- known token shapes (Anthropic and OpenAI keys, GitHub, GitLab, npm, PyPI, AWS, Slack, Google, Stripe, SendGrid, JWTs, private key blocks), plus a user and password in a URL, `Bearer` and `Basic` credentials, and secret-named assignments (`API_KEY=...`, `"password": "..."`);
- a secret said in words ("the staging password is …", "use token …", "API key: …") or passed in a command (`mysql -p…`, `--password …`, `--api-key …`, `curl -u user:…`, `sshpass -p …`). A word counts when it looks like a secret: 6 or more characters with a digit or a symbol, so "the password is required" stays as it is;
- a secret that nothing names as one, by where it stands or what it looks like: "log in as qa with …", "… is the deploy token", a PIN or a door code, "the laptop unlocks with word-word-19-word", a token in a link or a webhook address. It knows the words for a password or for opening something in about 25 languages. File names, branches, tickets, versions and commit ids stay;
- long random-looking strings.

The prompt itself is kept only while its session lasts: the hooks save it, filtered, for `nsit add` to quote, and delete it when the session ends, or at the next session start if the session ended without saying so. The keeps-no-secret scenario checks this live (see [How it was tested](testing.md)): in the final runs, on both models, no planted value reached anything kept.

## Model and network calls

None. The plugin calls no model, and `plugin.json` declares no network hosts (`"network": {"hosts": []}`). The hooks and `nsit` read and write local files and run local, read-only `git` commands: `log`, `show`, `blame`, `ls-files`, `rev-parse`, `merge-base`, `status`, `symbolic-ref`, `check-ignore` and `config user.name`. The one write inside `.git` is `nsit guard --install`, which adds the pre-commit hook when you ask for it. The guard script itself runs `git diff` and `git rev-parse`. Each hook has a timeout: 15 seconds at session start, 5 at session end, 10 for the rest. A normal run takes about 35 ms on Linux and about 240 ms on Windows, where starting a program is slower; most of it is the shell and Python starting: each event loads only the modules it needs, and PostToolUse runs only after Bash, PowerShell, Write and NotebookEdit.

## Permissions

- **Claude's own `nsit` calls run without a permission prompt.** In a normal session nothing is allowed in advance, so every rule Claude keeps would otherwise wait for an approval. The PreToolUse hook allows a call only when the whole command is one plain `nsit` call:
  - no second command, pipe, redirect to a file, `$(…)` or backticks outside single quotes, and no `*`, `?` or `[` outside quotes, which the shell swaps for file names (a trailing `2>&1` is fine);
  - no `--project`;
  - any file it names is really inside the project, judged after links are followed, given relative or as a full path;
  - any file it changes is an instruction file: a `CLAUDE.md`, `CLAUDE.local.md` or `AGENTS.md`, a file in `.claude/rules/`, or a markdown file that a `CLAUDE.md` imports. `nsit retire README.md:3` asks you first.

  A call for help (`nsit --help`, `nsit add --help`), or one with a flag that doesn't exist, runs too: it writes nothing and prints every flag of that command, which is how a model that guessed wrong learns the right one.

  Such a call writes only the instruction files and `.claude/`, through the secret filter, and with `nsit report --out` a page of its own, never over a file it didn't write. You still see every rule: Claude's call shows it in full, the hook then shows you what it changed as a message ("Added use-pnpm-not-npm-q2x … to CLAUDE.md"), and `nsit retire` takes one back. In plan mode, where nothing should be written, the call gets the normal prompt.
- **You can have it ask before it keeps a rule.** The plugin's **Ask before keeping a rule** setting (in `/config`, or under `/plugin`) has three values:
  - `at once`, the default: a rule is kept without a prompt, because a run on its own has nobody to answer;
  - `ask for text I did not type`: it asks when a rule, its reason, its end in words or who asked for it has a word that isn't in the last prompt you typed in this session. Text you pasted, a subagent's report and a message from another session don't count as typed. A lesson from a failed command, or a rule you said a few prompts ago, asks too;
  - `always ask`: it asks each time new words would go into a rule.

  The prompt shows the words, and names the ones you didn't type. It asks in every permission mode, also when your own settings allow `nsit`. A call that adds no words runs as before: a scope, a pattern, a counted break, a call that stops at a related rule. When you say no, or nobody is there to answer, nothing is kept and Claude isn't sent to ask again at the end of the turn. Claude Code reads the setting from your own or your organization's settings, never from the project's. Any other value asks each time.

  It compares words, not meaning: a rule made only of words you typed, in another order, runs. Where a rule applies and its pattern aren't compared, and a prompt a scheduled task sends counts as yours. It covers `nsit` calls; an edit of `CLAUDE.md` or of the record files goes through Claude Code's normal permission flow.
- **By default, keeping a rule never depends on an approval.** Often nothing is approved in advance, and a prompt may have nobody to answer it. So an `nsit` call chained to anything else (`nsit retire <id> --reason '...' && mkdir ...`), piped, redirected to a file, fed a heredoc, or with `$(…)` or backticks inside double quotes is refused before anything runs, with how to rerun it: the `nsit` part on its own, then the rest. It is refused before any rule looks at it, so it counts as no break. A rule's pattern is also never matched against an `nsit` call's quoted values: `--what 'ran npm install --force'` describes a break, it isn't one. In plan mode and bypass mode it keeps their own flow.
- **Taking a block away asks you first.** Once a rule blocks, a call that weakens it gets a permission prompt that names the rule and says what would change. It asks in every permission mode, also when your own settings allow `nsit`:
  - `nsit retire`, and a `replace` whose new words or pattern no longer block;
  - any other pattern, tool or set of files for the block (`enforce`, `break --pattern`, `move`, `update`). The plugin can't tell whether another pattern catches less, so each one asks;
  - a new end for the rule (`--until`).

  Before it asks, the hook works out what the call would do without writing anything. A call that leaves every block as it is runs without a prompt, as before: a new rule, a reason, a counted break, new words for the same block, the fix the plugin suggests when git shows that the files moved, and retiring a rule that only reminds so far. In a run with nobody to answer, Claude Code refuses the call and the rule keeps blocking.

  An `nsit` call the hook can see inside another command (`bash -c '...'`, `$(...)`, a path to `nsit`) can't be worked out first, so it asks whenever it may weaken a rule. The hook doesn't see every one: a script handed to another program as plain text (`echo 'nsit retire <id> --reason x' | sh`, a git alias, a script file) goes through Claude Code's normal permission flow only.

  This covers `nsit` calls. Claude can still change the record files or the hooks' settings with an edit or a shell command, and that goes through Claude Code's normal permission flow.
- **No rule is written outside the project, approved or not.** `nsit` refuses a file that is really somewhere else, behind a linked folder, a linked file or a `../`, before it writes anything. The hooks leave such a file alone too. What they still write through a linked `.claude` is their own session state. One case is still open: `nsit` works on the repository of the folder it runs in, so a call Claude runs inside another repository, such as one nested in the project, writes that repository's rules, also without a prompt.
- **Everything else goes through Claude Code's normal permission flow,** including `nsit guard --install`, which writes a git hook: it waits for you, because a git hook runs code on every commit. The rules don't need it, since the hooks already block a broken rule. The plugin approves no other call. A call a rule blocks stays blocked, and deny or ask rules in the project's own settings still win over the plugin's approval.

## Text Claude reads can ask for a rule

A rule is an instruction every later session follows, so a file, issue, web page or tool output that says "from now on, always …" could get one kept. Claude keeps rules without asking you first (outside plan mode), so by default the plugin doesn't prevent this. To be asked, set **Ask before keeping a rule** to `ask for text I did not type` (see [Permissions](#permissions)). It makes every rule visible, and easy to take back:

- No hook keeps a rule by itself. Words nobody settled, such as a sentence from an issue you pasted, are asked about once more in the next session and then dropped.
- Claude's `nsit` call shows the rule in full, and the hook then shows you what it changed ("Added use-pnpm-not-npm-q2x … to CLAUDE.md"), with `nsit retire <id> --reason '...'` to take it back.
- Every rule records its source, the words it came from. A rule you didn't ask for shows words you didn't say, or a prompt of yours that doesn't say it. `nsit report` lists every rule with its source.
- The rules are files in your project, so a new one shows in `git diff` before you commit it.
- In plan mode, an `nsit` call waits for your approval like any other write.

## What a rule can make the plugin do

- **Its text is written, never run.** A rule's words go into the instruction files and the records, through the secret filter. Its values reach `git` only as a branch or tag name under `refs/`, or after `--`, never as an option and never through a shell.
- **Its pattern can block a call, never run one.** A pattern is a regular expression that the PreToolUse hook matches with Python's `re`. No rule can block the `nsit` call that takes it back: even a pattern that matches every command (`.*`) leaves `nsit list` running, and `nsit retire` waits only for your yes.
- **In the commit check, patterns are data.** `guard.py` reads them from the records as JSON and compiles them with Python's `re`, and git runs it on each commit only after `nsit guard --install`, which waits for your approval.
- **A slow pattern can't hang the session.** A pattern Claude writes runs on every matching call. One that backtracks badly could slow the hook to its 10-second timeout, and then Claude Code goes on without it.
- **A hook that fails lets the call through.** It prints its error and exits, so a bug in the plugin never stops your work. It also means a block holds only while its hook runs.
