---
name: keep-rules
description: Keep a project rule, decision or hard-won lesson with the never-say-it-twice plugin's `nsit` command, with its reason, who said it and where it applies, so the person never has to say it twice. Use when the person states how things are done here (always, never, from now on, we use, until...), corrects something you did, or a never-say-it-twice note says a prompt reads like a rule.
---

# Keeping project rules with `nsit`

`nsit` is on PATH while this plugin is on. If it is not, run `sh "${CLAUDE_PLUGIN_ROOT}/bin/nsit"` instead.
It writes the rule where Claude Code loads it, adds who, when and the source, keeps an index, and removes anything that looks like a secret.

## 1. Is it a lasting rule?

A rule changes how future work is done here ("we use pnpm", "never edit generated files", "freeze the API until v2 ships"). A one-off request ("don't change this test in this PR") needs nothing kept.

## 2. Write it

- **rule:** one plain sentence in the project's words. Say what to do; add what not to do when that is the point ("Use pnpm, not npm").
- **why:** the reason as the person gave it. Never invent one. If they gave none and the context doesn't show it, leave `why` out.
- **who:** leave it out when the person typing said it. If they relay someone else ("Ana says..."), pass `"who": "Ana"`.
- **source:** leave it out; the prompt is saved for you. For a correction add `--correction`. For a lesson from a failure use `"source_kind": "failure"` and quote the error.
- **where it applies**, one of:
  - project-wide: give no scope; the rule goes into CLAUDE.md;
  - files or folders: `"paths": ["supabase/migrations/**"]` (a `.claude/rules/` file Claude Code loads only for matching files);
  - a kind of task: `"words": ["release", "deploy"]`, the words the person uses for it;
  - a moment before a command or edit: `"on": ["Bash:git push"]` or `"on": ["Edit:migrations/"]` (a regex).
- **until**, when the rule has an end: `"until": "branch-merged:feature/x"`, `"tag:v2.0"`, `"path-exists:src/new-api"`, `"path-gone:legacy/"`, `"date:2026-12-31"`, or in words with `"until_text"`.
- **pattern**, when a break would show in a command or a path: a regex in `"pattern"`, with `"tool": "Bash"` (the default) or `"Edit"` for file paths. The first break is reminded; from the second, the call is blocked. Use `"block_first": true` for destructive actions: force-pushing, deleting data, dropping tables.

Pass the fields as JSON on stdin, which avoids shell quoting:

```sh
nsit add --json - <<'EOF'
{"rule": "Use pnpm, not npm", "why": "the lockfile is pnpm-lock.yaml and npm installs drift", "pattern": "\\bnpm (install|i|ci|add)\\b"}
EOF
```

## 3. Replace instead of adding

`nsit add` first lists rules that look related, and stops with exit code 3. Then do one of these:

- if one says the same thing or is now wrong, replace it in place: `nsit replace r3 --json - ...` for a kept rule, or `nsit replace CLAUDE.md:12 --json - ...` for a line a person wrote;
- if the new rule is truly different, run the same add with `--force`.

## 4. Other commands

- `nsit break <id or FILE:LINE> --correction --what "used npm install"`: the person corrected something done against a rule. Add `--pattern` so the hooks catch it next time. A line a person wrote gets an id first.
- `nsit retire <id or FILE:LINE> --reason "branch v2 was merged"`: the rule ended. It moves to the archive with the date and reason.
- `nsit similar "<text>"`, `nsit list`, `nsit show r3`.

Lines followed by an `<!-- nsit:rN ... -->` comment are kept by the plugin. Change them through `nsit`, not by hand, so the record stays true.
