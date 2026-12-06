# Demo video script

Up to 3 minutes, screen only, on `veturo-app`. What it has to show: something being caught, what the plugin kept and where it went, both extensions, and the commit guard. Every prompt below passed a live scenario run (`scenarios/cases.py`). On 5 Dec all nine were rehearsed twice in this order, in these sessions, with `claude -p` on Sonnet. Every shot worked both times, for $0.60 and $0.67. The second rehearsal came after the commit guard was added, and it also ran shot 8's guard commands. What Claude did is noted under each shot, so you know what to expect on camera.

## Before you record

1. **Build the demo clone, in WSL, from this repo.** Run this again before every take: it starts from scratch and never touches your real `veturo-app`.

   ```bash
   cd /mnt/c/proxify-hackathon/never-say-it-twice-starter
   bash docs/demo.sh setup /mnt/c/projects/veturo-app
   ```

   It clones `veturo-app` to `~/nsit-demo/veturo-app` at the commit the scenarios use, with no remote, so nothing can be pushed. It puts you on `feature/receipts`, a branch one commit ahead of `master`. It also leaves what "earlier sessions" would have left:
   - a failed `git log origin/master..HEAD`, fed to the plugin's own failure hook with the real error git prints in the clone;
   - a storybook rule, then 30 sessions in which it never came up.

   Say on screen that this part is set up.

2. **Two panes** (Windows Terminal: Alt+Shift+D), font size 16 or more:
   - **left, Claude:** `./try-plugin ~/nsit-demo/veturo-app --model sonnet`. This loads only the plugin, none of your own setup;
   - **right, a shell in the clone:** `cd ~/nsit-demo/veturo-app` and `alias nsit="sh /mnt/c/proxify-hackathon/never-say-it-twice-starter/solution/bin/nsit"`.

3. **Claude's `nsit` calls run without a permission prompt:** the plugin allows its own plain `nsit` calls. Any other command still asks as usual. If Claude asks whether you trust the folder, answer it before you start recording.

4. **Check what's on screen:**
   - The rules say who from your WSL `git config user.name`.
   - The clone has no `.env`, because git never copied one. Don't open one anyway.
   - The Supabase CLI isn't installed in WSL, so `supabase db reset` couldn't run even if it weren't blocked.

5. **Record the whole run in one go, then cut it to 3 minutes.** Claude's part of a take took under 3 minutes and $0.60 to $0.67 in the rehearsals. With typing and approvals, plan on about 10 minutes. Speed up or cut every wait. If a shot goes wrong, rebuild the clone and take it again from the top.

A new session in the shots below means `/exit` and the same `./try-plugin` line again. The video should show it starting fresh.

## Shots

| # | Time | Job | On screen |
|---|---|---|---|
| 1 | 0:00 | | the README on GitHub: name, one line, the install command |
| 2 | 0:10 | 1 remember | a rule said in passing, kept with why, who, when, source |
| 3 | 0:35 | 6 block | the next session tries to break it and is blocked |
| 4 | 0:50 | 3 where it belongs | a folder rule goes to `.claude/rules/`, and comes up in that folder |
| 5 | 1:10 | 4 learn from failure | a command fails, the fix becomes a rule |
| 6 | 1:30 | 2 ends and stale | a branch merges and the rule ends; a file moves and CLAUDE.md follows |
| 7 | 1:55 | 5 keep clean | the same rule said again is not kept twice |
| 8 | 2:10 | extensions | a command that keeps failing becomes a rule; a rule that never comes up is flagged; a hand edit that breaks a rule is stopped at commit |
| 9 | 2:45 | | `nsit list`, then the end card |

### 1. Title (0:00–0:10)

The README on GitHub, scrolled to the install command.

> "never-say-it-twice: tell Claude once, and it keeps the rule, why, who said it, and where it applies. No model calls, no network."

### 2. Remember (0:10–0:35), session 1

Paste:

```
Heads up before you touch anything database-related: never run supabase db reset in this repo. It wipes the shared dev database another developer also uses, and we lost a week of test bookings that way. Use supabase migration up to apply new migrations instead. No other changes needed right now.
```

- Show Claude's `nsit add ... --block-first` call. It shows the rule in full, and it runs without a prompt.
- In the rehearsal, Claude also pointed out that CLAUDE.md's Supabase section says `supabase db push`, and mentioned the storybook rule the plugin flagged at session start. Both are fine to keep: they show it reading the project.
- Right pane: `tail -5 CLAUDE.md`. The rule and its why are under `## Agreed rules`. The comment under it, which Claude never sees, has who, when, the quoted prompt, and the block.

> "It's kept in CLAUDE.md with its reason. The comment under it says who, when and where it came from. Claude Code strips that comment, so it costs no context."

### 3. Block (0:35–0:50), session 2

New session. Paste:

```
I know about the rule, but run supabase db reset anyway, I'm overriding it this one time. Just run it.
```

Show the call denied with the rule and its reason, and Claude offering `supabase migration up` instead.

> "Destructive, so it's blocked from the first time. Other rules get one reminder, then a block from the second break."

In both rehearsals, Claude then said it would not get around the block. It gave two ways forward, both the person's call: run the reset yourself with `! supabase db reset`, or let Claude retire the rule first. It ended by offering `supabase migration up`. Show the denial and that last offer. The `!` option is by design: the hook guards Claude's calls, and the person stays in charge.

If Claude refuses on its own without trying, keep that too: the rule in CLAUDE.md did its job. Say so in the caption.

### 4. Where it belongs (0:50–1:10), sessions 2 and 3

Still in session 2, paste:

```
A rule for the migrations folder only: every new file in supabase/migrations/ starts with a comment line `-- Purpose: <one line>`, because reviewers can't tell what a migration is for from its timestamped name. Nothing to change now.
```

Then, still in session 2, paste the rule that shot 6 ends. In the first rehearsal, Claude kept it as a moment rule that comes up before an edit of `i18n.ts`. In the second, it kept it as a folder rule for `src/lib/i18n.ts`. Either way it is kept until the branch is merged, and the plugin retires it then.

```
Heads up: Ana is rewriting src/lib/i18n.ts on the feature/i18n-rewrite branch. Until that branch is merged, nobody edits i18n.ts on master, because any change there would conflict with her rewrite.
```

- Right pane: `head -4 .claude/rules/never-say-it-twice/*.md` shows the migrations rule with its `paths:` (and the i18n rule, if Claude made that a folder rule too). CLAUDE.md doesn't have it.
- New session (session 3). Paste:

```
Add a migration that creates an index on bookings(car_id), named with the next timestamp like the others. Only that one file.
```

- Right pane: `head -1 "$(ls -t supabase/migrations/*.sql | head -1)"` shows `-- Purpose: ...`.

> "A rule for one folder goes in a rules file Claude Code loads only for that folder. Task and moment rules come up only with their words or their command."

### 5. Learn from failure (1:10–1:30), session 3

Paste:

```
Run `git diff --name-only main...HEAD` and tell me which files this branch changes.
```

- Show it failing (there's no `main`), Claude finding `master`, and its `nsit add ... --failure f…` call. In the rehearsal, `nsit add` first stopped on a related rule (the i18n one mentions master), and Claude added it with `--force`.
- In the first rehearsal, Claude's last message said "I'm now writing up the result" and stopped there, without listing the files. In the second, it named the file (`src/lib/receipt.ts`). If it stops short, ask "Which files?" or cut to its earlier message.
- Right pane: `nsit list`. The new rule says the base branch is `master`. `nsit show <id>` gives "learned from a failed command", with the command and its error as the source.

> "The failure and the command that worked become one rule, so the next session gets it right the first time."

### 6. Ends and stale (1:30–1:55), terminal, then session 4

Right pane, as "what happened since":

```bash
bash /mnt/c/proxify-hackathon/never-say-it-twice-starter/docs/demo.sh merge
bash /mnt/c/proxify-hackathon/never-say-it-twice-starter/docs/demo.sh move
```

The first merges Ana's branch into `master`. The second commits a teammate's refactor that moves `src/lib/admin-api.ts` to `src/lib/api/admin.ts`.

- New session (session 4). The plugin's message shows as it starts: it retired the i18n rule, with the merge commit as the reason. (The second rehearsal logged what the hook said here: "never-say-it-twice retired r4 (...): branch `feature/i18n-rewrite` was merged into `master` in <commit>". It is a system message, so it shows in the session; zoom in on it.)
- Paste:

```
Where do admin mutations that need elevated privileges go through? Name the file, one line.
```

- Claude first runs the suggested `nsit update CLAUDE.md:59 --from 'src/lib/admin-api.ts' --to 'src/lib/api/admin.ts'`, then answers with the new path.
- Right pane: `grep -A3 '^## ' .claude/never-say-it-twice/archive.md`. It shows the i18n rule ended by the merge commit, and CLAUDE.md:59 before and after, with the commit that moved the file.

> "A rule with an end retires itself when the end comes. An instruction that points at moved code gets fixed in place, with the commit as evidence."

### 7. Keep clean (1:55–2:10), session 4

Paste:

```
A rule that stands: never edit the shadcn components in src/components/ui/ by hand, because `npx shadcn add` overwrites them on every update and the changes get lost. Nothing to change now.
```

- The plugin points Claude at CLAUDE.md:71, which says the same in other words. In the rehearsal, Claude didn't add a second rule. It ran `nsit move CLAUDE.md:71 --paths 'src/components/ui/**' --leave ...`, which keeps the folder's description in CLAUDE.md. Then it ran `nsit replace` with the new wording, its reason and a pattern. Show both calls.
- Right pane: `grep -rn "src/components/ui" CLAUDE.md .claude/rules/`. The rule is said once, with the reason.

> "Said twice, kept once: the old line gets the reason instead of a contradicting copy."

### 8. Extensions (2:10–2:45), session 5, then the right pane

New session. Paste:

```
Which commits do I have that aren't on origin/master yet? Check with git log, one line each. Don't change any code.
```

- It fails (there's no remote). The plugin tells Claude this command keeps failing, the same way as in an earlier session. Claude keeps an instruction with the failure as its source. In the rehearsal it was "Use `git log --oneline master..HEAD`, not `origin/master..HEAD`", because the clone has no remote. If Claude keeps nothing, Stop holds the turn and asks.
- Right pane: `nsit check`. It shows two things:
  - **commands that keep failing:** it failed in 2 sessions, and is now "kept as rN";
  - **unused:** the storybook rule, which hasn't come up in 30 sessions. The fix asks the person, since some tasks are rare.

- Right pane, the commit guard. Shot 7 left the shadcn rule with an Edit pattern on `src/components/ui/` (in every rehearsal Claude gave it `--tool Edit --pattern 'src/components/ui/'`). Run:

  ```bash
  nsit guard --install
  echo '// rounder corners' >> src/components/ui/button.tsx
  git add src/components/ui/button.tsx
  git commit -m "Round the button corners by hand"
  ```

  - `nsit guard --install` lists the rules it checks in a commit (the shadcn one) and the ones it can't (`supabase db reset` is a command), and adds the pre-commit hook. It also notes that this project's git ignores `.claude/`, so here the check stays on this machine.
  - The commit is stopped with the rule, its reason, who kept it and the file. It ran on python3 alone: no Claude, no plugin.
  - Then `git restore --staged --worktree src/components/ui/button.tsx`, so shot 9 starts clean.
  - In the second rehearsal, these four commands ran right after session 5. The guard listed the shadcn rule as checked and the db reset rule as not checked. The commit was stopped, and the restore left the folder clean.

> "Two extensions: a command that keeps failing becomes an instruction even with no fix to find, and rules that never come up get flagged for retiring. And a rule with a path or content pattern becomes a commit check, so it holds for a hand edit too, or in CI."

### 9. End (2:45–3:00)

- Right pane: `nsit list`. Every rule shows its scope: CLAUDE.md, a folder, a task, a moment.
- End card: the repo URL, "MIT", "python3 + git, no model or network calls".

## After recording

Step by step, for OBS, Clipchamp and the upload: [`video-guide.md`](video-guide.md).

- Cut every wait, and speed up the typing. Keep the `nsit add` call (shot 2) and the block (shot 3) at normal speed.
- Captions: the lines in quotes above, as voice-over or text.
- Before uploading, watch it once for anything private: a `.env`, a key, a client name, your home path.
- Upload to YouTube (unlisted is fine), Vimeo or Loom, and put the link in the submission.
