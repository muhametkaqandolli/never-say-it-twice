---
name: keep-rules
description: Keep a project rule, decision or hard-won lesson with the never-say-it-twice plugin's `nsit` command, with its reason, who said it and where it applies, so the person never has to say it twice. Use when the person states how things are done here (always, never, from now on, we use, until...), corrects something you did, or a never-say-it-twice note says a prompt reads like a rule.
---

# Keeping project rules with `nsit`

`nsit` is on PATH while this plugin is on. If it is not, run `sh "${CLAUDE_PLUGIN_ROOT}/bin/nsit"` instead.
It writes the rule where Claude Code loads it, adds who, when and the source, keeps an index, and removes anything that looks like a secret.

Run each `nsit` command on its own, with its text in single quotes. One plain `nsit` call runs without a permission prompt. Chained with `&&` or `;`, piped, redirected to a file, through a heredoc, or with `$(…)` or backticks inside double quotes, it would need an approval nobody may be there to give, so the plugin refuses it before anything runs: run the `nsit` part on its own, then the rest. One thing waits for the person: a call that weakens a rule that already blocks (retire it, change its pattern or files, give it an end). Run it when they want that. When it is refused, the block holds: don't look for another way, and tell them what it held back.

## 1. Is it a lasting rule?

A rule changes how future work is done here ("we use pnpm", "never edit generated files", "freeze the API until v2 ships"). A one-off request ("don't change this test in this PR") needs nothing kept.

When a note says the person's words were **saved as a draft** (`d1`), the hook already wrote the sentence down with who said it and when. Settle each draft before the turn ends: `nsit keep d1 --rule '<one plain sentence>'` with the flags of section 2 (the note fills in its first guesses at the reason, place and end; correct them), or `nsit drop d1` when it was about this turn only. When the note says the draft makes a line out of date, run the `nsit replace FILE:LINE --draft d1 --rule '...'` it gives instead, so the old line goes. A draft left open is asked about once more at the next session start, then dropped; no hook keeps it for you. Words from a text the person pasted are not their rule: ask them first. `nsit drafts` lists the open ones.

A failed command teaches one too, when a different way works and would work next time: the base branch is `master`, not `main`; the tests run with `npx vitest run`, not `npm test`. Keep it as "Use X, not Y" with what fails as the why. A failing test fixed by changing the code is not one. Run a command on its own when you need to know whether it worked: `; echo $?`, `|| true` or a pipe into `head` hide its exit code.

When a note says a file **changed while a command ran** and offers a rule for it, run that `nsit add` if the command generates the file. If someone edited it by hand meanwhile, add nothing.

When a note says a command **keeps failing** (it failed the same way in an earlier session), keep an instruction even if you find no fix: what works if you find it, or else what not to do here and why ("This repo has no `origin` remote; compare with the local `master`"). Then the next session doesn't run it a third time.

## 2. Write it

- **rule** (`--rule`): one plain sentence in the project's words. Say what to do; add what not to do when that is the point ("Use pnpm, not npm").
- **why** (`--why`): the reason as the person gave it. Never invent one. If they gave none and the context doesn't show it, leave it out.
- **who** (`--who`): leave it out when the person typing said it. If they relay someone else ("Ana from design says..."), pass `--who 'Ana, design'`: the rule then ends with "Asked by Ana, design.", which later sessions can read.
- **source:** leave it out; the prompt is saved for you. For a correction add `--correction`. For a lesson from a failed command add `--failure fN`, the id the hook gave when it failed (`nsit failures` lists them): the command and its error become the source.
- **where it applies**, the narrowest one that is true. CLAUDE.md is read in every session, so a rule for one folder, task or moment kept there is in the way everywhere else.
  - project-wide: give no scope; the rule goes into CLAUDE.md (in a project with only an AGENTS.md, into a `.claude/rules/` file that every session loads: don't create a CLAUDE.md there, it would switch the AGENTS.md off);
  - files or folders: `--paths 'supabase/migrations/**'` (a `.claude/rules/` file Claude Code loads only when you work with a matching file). "Leave this folder alone" needs only its `--paths` and its end: the hooks then block every change there, so keep the person's own limits in the rule ("without a test", "except fixes") when they gave any;
  - a kind of task: `--words release,deploy`, the words the person uses for it. The rule comes up with a prompt that uses one, so pick words that name only this task ("release", not "tag" or "version", which other work uses too). Words are for work the person asks for (a release, a deploy), not for a subject the code deals with (money, dates, receipts): a prompt about that code may not use the word. A rule about how something is stored or written applies wherever that code is, so give it the `--paths` where that code lives, or keep it project-wide;
  - a moment before a command or edit: `--on 'Bash:git push'` or `--on 'Edit:supabase/migrations/'` (a regex). The first matching call in a session is held once with the rule, then goes through;
  - "only when X" or "when we X" is a task or a moment, not project-wide.
- **private** (`--private`), when the rule is for this person only and not for the project: "just for me", "on my machine", "don't commit this", how they want things explained to them. It works with each of the places above, and git never sees the rule. Don't use it for a rule about the code: the team needs that one. When a private rule goes against one the project has, keep both (`--force`) and tell the person; never replace or retire the project's rule for it;
- **until**, when the rule has an end: `--until branch-merged:feature/x`, `tag:v2.0`, `path-exists:src/new-api`, `path-gone:legacy/`, `date:2026-12-31`, or in words with `--until-text`. Prefer a checkable end: the hooks retire the rule themselves when it comes. `nsit add` refuses an end that has already come.
- **pattern** (`--pattern`), when the rule says something must not happen and a break would show in a command or a path: a regex, checked against Bash commands, or against file paths with `--tool Edit`. When the break shows in the code written instead ("never use console.log in src/"), use `--content` for the line an edit adds, with `--pattern` for the paths if it holds in some folders only. The first break is reminded; from the second, the call is blocked. Add `--block-first` for destructive actions: force-pushing, deleting data, dropping tables. A step to do before something ("run the tests before pushing") is a moment (`--on`), not a pattern.

One command, each value in single quotes:

```sh
nsit add --rule 'Use pnpm, not npm' --why 'the lockfile is pnpm-lock.yaml and npm installs drift' \
  --pattern '\bnpm (install|i|ci|add)\b'
```

Claude Code's Bash check refuses commands where braces sit next to quotes, so JSON through a heredoc fails, and a temp file is left behind in the person's project. Use the flags. Write patterns without `{n}` counts where you can (`\d\d\d\d`, not `\d{4}`).

Run each `nsit` command on its own. It prints what it did, including when it stopped on similar rules, so there is no need for `echo $?` or a chained `git status`; a chained command is refused.

## 3. Replace instead of adding

`nsit add` first lists rules that look related, and stops with exit code 3. Then do one of these:

- if one already says the same and still holds, add nothing, and tell the person it was already kept. If the person corrected a break of it, count the break on it (`nsit break CLAUDE.md:12 --correction ...`); to give it a pattern, `nsit enforce`. The output prints both commands ready to run. Replace it only to give it a reason or a scope it lacks;
- if one is now wrong (the person changed their mind, or the code moved on), replace it in place, with the same flags: `nsit replace <id> --rule '...' --why '...'` for a kept rule (its id from `nsit list`, like `use-pnpm-k4f`), or `nsit replace CLAUDE.md:12 --rule '...'` for a line a person wrote. Never leave both: two lines that disagree are worse than one;
- if the new rule is truly different, run the same add with `--force`.

When the person changes how something is done ("from now on, dates are saved in UTC"), `nsit add` and `nsit keep` also stop on lines that share only a word with it ("Store dates in local time"). Replace the one it changes. If you can't tell which one that is, ask the person.

## 4. When a rule ends, or an instruction goes stale

The hooks check at session start, and again after a merge, a tag or a move. Their notes say what to do:

- **"retired a rule, because its end came":** the hooks already moved it to the archive. Don't follow it any more.
- **A rule with an end in words, next to the commits since it was kept:** if the commits show it ended, run `nsit retire <id or FILE:LINE> --reason '<what in the log ended it>'`. If it still applies, leave it.
- **An instruction that points at something that moved:** run each suggested fix on its own, in the order given, before the task. `nsit update CLAUDE.md:59 --from 'src/lib/old.ts' --to 'src/lib/new.ts'` changes only that text, keeps the rest of the line as the person wrote it, and records why in the archive. It works on a rule id too, and updates the rule's paths and patterns; when it says a pattern may still name the old place, check that pattern and change it. For something deleted with no new place, `nsit retire FILE:LINE --reason '...'`. Don't edit these lines by hand.
- **"held this call once, because what it uses is not there any more":** use the new place it names, and run the fix for the instruction. Run the same call again only if the person wants the old file or script back.

- **A rule that hasn't come up in many sessions:** a folder, task or moment rule whose folder, words or command never came up. It may be dead weight, or for something rare like a release. Ask the person, or retire it when they asked you to tidy up; never retire one with an end or a pattern, since the plugin doesn't flag those.
- **Duplicates or contradictions:** run the suggested fix. For a duplicate, retire the weaker copy. For a contradiction, the note says which line the code agrees with (a lockfile, package.json, the branches); retire or replace the other. When nothing shows which one holds, ask the person.

`nsit check` runs the same pass whenever you want it. When the person asks to tidy up or shorten the instructions, run it first, then work through what it lists. For a rule that applies to one folder only, `nsit move CLAUDE.md:71 --paths 'src/components/ui/**'` moves it into a folder rule, keeping the person's words, who and when. Keep descriptions of the project where every session reads them; move only rules. When one line does both ("`src/components/ui/`: shadcn primitives; do not modify these"), add `--leave` with the description part (`--leave '`src/components/ui/`: shadcn primitives'`), so it stays in its place.

## 5. Other commands

- `nsit break <id or FILE:LINE> --correction --what "used npm install" --why "<the reason they gave>"`: the person corrected something done against a rule. A rule without a reason takes it from `--why`. `nsit why <id or FILE:LINE> '<reason>'` gives one to a rule kept without it. When the break shows in a command or a path, add `--tool` and `--pattern` in the same call, without asking first, so the hooks block the next one. A line a person wrote gets an id first; point at the rule's own line (`grep -n` finds it), never a heading.
- `nsit enforce <id> --pattern '...'`: change only what a rule's pattern catches. It keeps the rule, its breaks and its block. Use `replace` only when the rule itself says something new.
- `nsit guard --install`: only when the person asks for a commit or CI check. It writes `.claude/never-say-it-twice/guard.py` from the rules' path and content patterns, and a git pre-commit hook that runs it. The plugin keeps the script up to date as rules change.
- `nsit retire <id or FILE:LINE> --reason "branch v2 was merged"`: the rule ended. It moves to the archive with the date and reason.
- `nsit restore <id>`: a rule was retired by mistake, or applies again. It comes back with its id, breaks, who and when, so don't add it anew. `nsit list --all` shows the retired ones. It is refused while the rule's end is still met.
- `nsit similar "<text>"`, `nsit list`, `nsit show <id>`.
- `nsit report`: when the person asks which rules are kept and why, or for a page to put in a pull request or share with the team. `--out docs/rules.md` writes it to a markdown file in the project (never CLAUDE.md or AGENTS.md); `--all` adds the ended rules.

Lines followed by an `<!-- nsit:<id> ... -->` comment are kept by the plugin. Change them through `nsit`, not by hand, so the record stays true.
