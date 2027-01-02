# Reference: files, hooks and the `nsit` command

Everything the plugin writes, what each hook does, and every `nsit` command.

[Back to the README](../README.md)

## What it writes, and where

Everything the plugin keeps is inside your project.

| Path | What it holds | Commit it? |
|---|---|---|
| `CLAUDE.md` (or the file given with `--file`) | project-wide rules, under `## Agreed rules`, each with a comment under it. A `CLAUDE.md` that is a link to a file in the project (often `AGENTS.md`) is written through, and stays a link. One that links to a file outside the project is left alone, and the rule goes to `.claude/rules/never-say-it-twice/`. A `CLAUDE.md` that `--file` creates next to an `AGENTS.md` starts by importing it | yes |
| `.claude/rules/never-say-it-twice/<id>.md` | folder rules, with `paths:`. In a project that has an `AGENTS.md` and no `CLAUDE.md`, project-wide rules too, without `paths:`, so every session loads them: a new `CLAUDE.md` would stop Claude Code reading the `AGENTS.md` | yes |
| `.claude/never-say-it-twice/store/<id>.md` | task and moment rules | yes |
| `.claude/never-say-it-twice/records/<id>.json` | one file per rule: all its fields, where it lives and its breaks (how often it came up is per machine, in `.state/`). There is no shared index, so rules kept on two branches merge without a conflict | yes |
| `.claude/never-say-it-twice/archive.md` | retired, replaced, moved and updated rules, with when and why. Its `.gitattributes` gives it git's built-in union merge, so two branches' entries are both kept | yes |
| `.claude/never-say-it-twice/guard.py` | the commit check; it reads the records when it runs, so it is the same file whatever the rules are. Written once a rule has a pattern | yes, so the team and CI run it |
| `.claude/never-say-it-twice/.state/` | this machine's session state (below) | no: its own `.gitignore` keeps it out |

**A project-wide rule in CLAUDE.md.** Claude Code strips HTML block comments before Claude sees them, so the bookkeeping costs no context. The source's own words are in the rule's record (`nsit show no-db-reset-k4f`, `nsit report`), so CLAUDE.md says each rule once. A rule passed on from someone else also ends with who asked ("Asked by Dana, finance."), in words Claude reads:

```markdown
## Agreed rules

- Never run supabase db reset. Why: it wipes the shared dev database.
<!-- nsit:k4f | who: Sam | when: 2026-12-04T20:45Z | source: the person's words (nsit show k4f) | applies: the whole project, in every session | enforced: Bash matching /supabase\s+db\s+reset/: blocked since 2026-12-04T20:45Z (blocks from the first time) -->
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

- `drafts.json`: rule-like words the hook saved from prompts, until Claude keeps or drops them;
- `failures.json`: failed commands and their errors, newest 300;
- `fired.json`: how often each rule came up, when last and in which sessions;
- `seen.json`: one line per session, newest 500;
- `stale.json`, `tidy.json` and `judged.json`: which findings were already reported, so none comes up in every session;
- `sessions/<id>.json`: per session, the rules already shown, open failures, and whether Stop already held;
- `last-prompt.json`: the latest prompt (up to 1,000 characters: long pastes are cut to their start, and if what you typed is still longer, its middle is left out), used as the source of the next rule. It never outlives its session: it's deleted when the session ends, or when the next one starts;
- `announce.json`: what the last `nsit` call changed, until the hook has shown it to you;
- `lock`: a lock file, so two hooks never write at once.

Session ids are stored as a short hash, never as given.

If your project's `.gitignore` ignores `.claude/`, folder rules, store rules and the records stay on your machine. Rules in `CLAUDE.md` are still shared. In a project with only an `AGENTS.md`, `nsit add` says when git ignores a project-wide rule, and `--file AGENTS.md` shares it.

## Hooks

| Event | What it does |
|---|---|
| SessionStart | converts a project kept with the old shared index; asks again about drafts an earlier session left open, and drops those that a session with at least one turn left open again; retires rules whose end came; shows ends in words next to new commits; shows stale lines, contradictions, duplicates and other tidy findings; counts the session; deletes an earlier session's prompt |
| SessionEnd | deletes the session's last prompt |
| UserPromptSubmit | saves a rule-like prompt as a draft and asks Claude to keep or drop it; when the prompt changes how something is done, the old lines it may replace; task rules whose words the prompt uses, and moment rules whose command it asks for |
| PreToolUse | holds the first use of a path or script that an instruction names and that moved or was deleted; lets the plugin's own plain `nsit` call run without a prompt, refuses one chained to other commands, and asks you before one that weakens a rule that blocks; blocks a rule's repeat break (or a first break of a destructive rule); reminds on a first break; brings up moment rules for the call and folder rules for the paths it looks at; holds the first call of a moment rule, or a write to a folder before its rule was shown |
| PostToolUse | after an `nsit` call, shows you what it changed; saves a failure a chain hid behind exit code 0; remembers commands that worked after a failure; offers a rule for a file a project script rewrote; after a merge, pull, tag, move or write, retires rules whose end came; after a move, delete, merge or pull, re-runs the staleness scan |
| PostToolUseFailure | saves a failed Bash command; notes when it keeps failing across sessions |
| Stop | holds the turn once when something should have been kept or fixed: a rule-like prompt, a failure that found its fix, a command that keeps failing, a stale line, a contradiction or duplicate |

Stop holds at most once per turn: on the second Stop, Claude Code tells the hook it's already holding, and the turn ends.

## The `nsit` command

Claude runs these. You can too, from anywhere in the project. `nsit --dry-run <command> ...` shows a change without writing it.

The project is the git repository around the folder you are in, for `nsit` and the hooks alike: a session started in `packages/api` uses the rules at the top of the repository. In a subfolder, `--paths 'src/**'` means the files there when only that folder has a `src/`. When the top has one too, `nsit` asks which: `./src/**` is the one in this folder. Outside git, the project is the folder itself. `--project <folder>` names another one.

A plain folder that holds several repositories works too. When all the files a new rule is for lie in one of them (`--paths 'api/src/**'`, or "don't touch `api/legacy/`"), `nsit add` and `nsit keep` put the rule into that repository, with its paths as they read there. It stays in the outer folder when it is about more than one repository, when you give `--file` or `--project`, and when it has a pattern on paths (`--tool Edit --pattern`, `--on Edit:...`), which is written for the paths from where you are. A rule that blocks a folder by its name ("don't touch the api folder") stays there too, as the block would be lost inside `api`. A session started in the outer folder is held to the rules of each repository inside it that a call touches: the file it opens or changes, the folder a command runs in, or a path the command names.

An end that only git can tell (`--until branch-merged:...`, `tag:...`) is never checked outside git. `nsit` keeps the rule, says so, and names the repository that has the branch or tag.

| Command | What it does |
|---|---|
| `nsit add --rule '...' --why '...' [scope] [--until ...] [--pattern ...]` | keep a new rule; stops on related rules |
| `nsit replace <id or FILE:LINE> --rule '...'` | put a new rule in place of an old one. A rule reworded during a tidy-up keeps its who, when and source; a new decision takes its own prompt as the source |
| `nsit retire <id or FILE:LINE> --reason '...'` | end a rule and archive it |
| `nsit restore <id> [--reason '...']` | bring a retired rule back with its id, breaks, who, when and source. A `CLAUDE.md` rule goes back to its file, under the plugin's heading. Refused while its end is still met, and for a rule that was replaced |
| `nsit update <id or FILE:LINE> --from X --to Y` | swap a reference that moved, in the rule's paths and patterns too |
| `nsit move <id or FILE:LINE> --paths ... / --words ... / --on ...` | give a rule a narrower place |
| `nsit break <id or FILE:LINE> --what '...' [--why '...']` | count a break, with the reason the person gave |
| `nsit why <id or FILE:LINE> '...'` | give a rule its reason, in the person's words. It goes on the rule's line in `CLAUDE.md`, where Claude reads it; a line a person wrote keeps its words, and the reason goes in the comment under it |
| `nsit enforce <id> --pattern '...' [--content '...']` | give a rule a pattern the hooks check: a command or path, or a line an edit adds |
| `nsit guard [--install]` | write the commit check and list what it checks; `--install` adds the pre-commit hook |
| `nsit adopt FILE:LINE` | give a line a person wrote an id |
| `nsit list [--all]`, `nsit show <id>`, `nsit similar '...'` | look things up |
| `nsit report [--all] [--out FILE.md]` | every rule as one markdown page, for a pull request or the team |
| `nsit check` | the session-start checks on demand: ended rules, stale lines, tidy findings, commands that keep failing |
| `nsit failures [--repeated] [--all]` | the failed commands the hooks saved |
| `nsit keep <draft> [--why '...'] [scope]` | make a draft the hook saved from your words a rule |
| `nsit drop <draft> [--reason '...']` | drop a draft that was about one turn only |
| `nsit drafts` | the drafts nobody kept or dropped yet |
