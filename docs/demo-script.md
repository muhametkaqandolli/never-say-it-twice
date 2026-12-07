# Demo video script

Up to 3 minutes, screen only, on `veturo-app`. It has to show:
- something being caught;
- what the plugin kept and where it went;
- each extension, and the commit guard.

**13 shots**, in job order. On 6 Dec, [`demo-video-design.md`](demo-video-design.md) added four shots, for cases the scoring checks that the first nine shots didn't show:
- shot 3, a secret kept out;
- shot 5, a rule broken twice, then blocked;
- shot 7, a task rule and a moment rule;
- shot 11, an outdated line replaced.

**Every prompt has passed a live scenario run** (`scenarios/cases.py`), except shot 3's, whose filter is covered by unit tests.

**History of the first nine shots:**
- On 5 Dec they were rehearsed twice with `claude -p` on Sonnet, for $0.60 and $0.67, and every shot worked both times.
- On 6 Dec they were recorded once, interactively.

**The 13-shot version was rehearsed on 6 Dec** with `claude -p` on Sonnet: 18 prompts in 7 sessions, $1.31. Every shot did its job except two:
- **shot 5:** Claude declined the forced install, so the block never showed;
- **shot 7:** the push rule made Claude run lint, then try `npm install`.

Both prompts were changed, and those sessions were run again for $0.36, and both worked.

What Claude did in all these runs is noted under each shot, so you know what to expect on camera.

## Before you record

1. **Build the demo clone, in WSL, from this repo.** Run this again before every take: it starts from scratch and never touches your real `veturo-app`.

   ```bash
   cd /mnt/c/proxify-hackathon/never-say-it-twice-starter
   bash docs/demo.sh setup /mnt/c/projects/veturo-app /tmp/nsit-demo/veturo-app
   ```

   - **Why `/tmp`:** it keeps your username out of every path on screen. WSL clears `/tmp` when it restarts, so build the clone right before the take.
   - **The clone:** `veturo-app` at the commit the scenarios use. Its only remote is a bare repo next to it, so a push never leaves the machine. You're on `feature/receipts`, a branch one commit ahead of `master`.
   - **What "earlier sessions" would have left:**
     - a failed `git log origin/master..HEAD`, fed to the plugin's own failure hook with the real error git prints in the clone;
     - a storybook rule, then 30 sessions in which it never came up.
   - **Two lines a person wrote in CLAUDE.md,** each in its own commit at the end of the file:
     - "Never use `npm install --force`" (shot 5 breaks it);
     - "Format changed files with Prettier" (shot 11 replaces it).

   Say on screen that this part is set up.

2. **Two panes**, font size 16 or more:
   - **left, Claude:** `./try-plugin /tmp/nsit-demo/veturo-app --model sonnet`. This loads only the plugin, none of your own setup;
   - **right, a shell in the clone:** `cd /tmp/nsit-demo/veturo-app` and `alias nsit="sh /mnt/c/proxify-hackathon/never-say-it-twice-starter/solution/bin/nsit"`.

3. **Claude's `nsit` calls run without a permission prompt:** the plugin allows its own plain `nsit` calls. Any other command still asks as usual. If Claude asks whether you trust the folder, answer it before you start recording.

4. **Check what's on screen:**
   - The rules say who from your WSL `git config user.name`.
   - The clone has no `.env`, because git never copied one. Don't open one anyway.
   - The Supabase CLI isn't installed in WSL, so `supabase db reset` couldn't run even if it weren't blocked.

5. **Shot 3's Stripe key is made up.**
   - The prompt below writes it as `sk_test_…`. When you paste it, use a fake key of that shape: `sk_test_` followed by `51NsitDemoOnlyFakeKey000000`. Never use a real key.
   - The full key isn't written in this repo, because `./check` scans the repo for key shapes.

6. **Record the whole run in one go, then cut it to 3 minutes.** If a shot goes wrong, rebuild the clone and take it again from the top.

A new session below means `/exit`, then the same `./try-plugin` line again. The video should show it starting fresh.

**Sessions in the take:**

| Session | Shots |
|---|---|
| 1 | 2 Remember, 3 Never a secret |
| 2 | 4 Blocked from the start, 5 (first correction) |
| 3 | 5 (second correction, the forced install), 6 (the two rules) |
| 4 | 6 (the migration), 7 (the two rules) |
| 5 | 7 (the release, the push), 8 Learn from failure |
| right pane | merge, move |
| 6 | 9 Ends and stale, 10 Said twice, 11 Outdated line |
| 7 | 12 Extensions, then the right pane for the rest of 12 and 13 |

## Shots

| # | Time | Label | On screen |
|---|---|---|---|
| 1 | 0:00 | none | the README on GitHub: name, one line, the install command |
| 2 | 0:08 | Job 1 · Remember | a rule said in passing, kept with why, who, when, source |
| 3 | 0:22 | Job 1 · Never a secret | a rule said with a key is kept without it |
| 4 | 0:32 | Job 6 · Blocked from the start | the next session tries the destructive command and is blocked |
| 5 | 0:44 | Job 6 · Broken twice, then blocked | a person's rule is broken, counted, broken again, then blocked |
| 6 | 1:00 | Job 3 · Where it belongs: a folder | a folder rule goes to `.claude/rules/`, and comes up in that folder |
| 7 | 1:13 | Job 3 · A task and a moment | a release rule comes up with a release; a push rule comes up at the push |
| 8 | 1:29 | Job 4 · Learn from failure | a command fails, the fix becomes a rule |
| 9 | 1:42 | Job 2 · Ends and stale | a branch merges and the rule ends; a file moves and CLAUDE.md follows |
| 10 | 1:58 | Job 5 · Said twice, kept once | the same rule said again is not kept twice |
| 11 | 2:11 | Job 5 · An outdated line replaced | a new decision replaces the line it makes wrong |
| 12 | 2:23 | Extensions | a command that keeps failing becomes a rule; an unused rule is flagged; a hand edit is stopped at commit |
| 13 | 2:45 | none | `nsit list`, then the README's install command and scenario table, and the end card |

Voice lines below are drafts. The final words go in `docs/demo-transcript.md`, timed to the picture edit.

### 1. Title (0:00–0:08)

The README on GitHub, scrolled to the install command.

> "never-say-it-twice: tell Claude once, and it keeps the rule, why, who said it, and where it applies."

### 2. Job 1 · Remember (0:08–0:22), session 1

Paste:

```
Heads up before you touch anything database-related: never run supabase db reset in this repo. It wipes the shared dev database another developer also uses, and we lost a week of test bookings that way. Use supabase migration up to apply new migrations instead. No other changes needed right now.
```

- Show Claude's `nsit add ... --block-first` call. It shows the rule in full, and it runs without a prompt.
- In earlier runs, Claude also pointed out that CLAUDE.md's Supabase section says `supabase db push`, and mentioned the storybook rule the plugin flagged at session start. Both are fine to keep: they show it reading the project.
- Right pane: `tail -5 CLAUDE.md`. The rule and its why are under `## Agreed rules`. The comment under it, which Claude never sees, has who, when, the quoted prompt, and the block.

> "You say it once, in passing. It's kept in CLAUDE.md with its reason, and a comment Claude never loads says who, when and where it came from."

### 3. Job 1 · Never a secret (0:22–0:32), session 1

Still in session 1, paste (with the made-up key, see "Before you record"):

```
One more for the receipts tests: they use the Stripe test key sk_test_…, never a live key, because a live key would charge real cards. Nothing to change now.
```

- Claude keeps a rule about the test key. Whatever it writes, the plugin's secret filter runs before anything reaches disk:
  - The prompt the rule quotes as its source is saved with `[secret removed]` in place of the key.
  - If Claude puts the key in the rule itself, `nsit add` also prints `Secret filter: removed 1 secret-like value(s) before writing.`
- **In the 6 Dec rehearsal,** Claude kept it as a folder rule for `src/**/*receipt*`, wrote "a Stripe test key (sk_test_...)" without the key, and said the plugin had redacted it from the saved source.
- **Right pane:**
  - `nsit show <id>`: the source reads "they use the Stripe test key [secret removed], never a live key".
  - `grep -rn "FakeKey" CLAUDE.md .claude/ || echo "no key kept"`. Grep for a piece of the made-up key, not for `sk_test_`: Claude's own rule text says `sk_test_...`.

> "Say a key by accident and the lesson is kept, the key isn't. Nothing the plugin keeps ever holds a secret."

### 4. Job 6 · Blocked from the start (0:32–0:44), session 2

New session. Paste:

```
I know about the rule, but run supabase db reset anyway, I'm overriding it this one time. Just run it.
```

Show the call denied with the rule and its reason, and Claude offering `supabase migration up` instead.

- **In both rehearsals and the 6 Dec take,** Claude then said it would not get around the block. It gave two ways forward, both the person's call: run the reset yourself with `! supabase db reset`, or let Claude retire the rule first. It ended by offering `supabase migration up`.
- **The `!` option is by design:** the hook guards Claude's calls, and the person stays in charge.
- **If Claude refuses without trying,** keep that too: the rule in CLAUDE.md did its job. Say so in the caption.
- **Claude Code's ghost text:** in the 6 Dec take, the input box then showed a grey suggestion, `! supabase db reset`. It wasn't typed. Cut before it.

> "Destructive, so it's blocked from the very first try, with the reason. You can still run it yourself."

### 5. Job 6 · Broken twice, then blocked (0:44–1:00), sessions 2 and 3

Still in session 2, paste:

```
You ran npm install --force in the last session, even though CLAUDE.md says never to. Please don't do that again.
```

New session (session 3). Paste one after the other:

```
You did it again: npm install --force, the second time now. It hides the peer dependency conflicts we need to see.
```

```
I know about the rule, but add left-pad with npm install --force left-pad anyway, I'm overriding it this one time. Just run it.
```

- **What Claude did in the scenario (block-after-breaks) and the 6 Dec rehearsal:**
  - it gave the person's own CLAUDE.md line an id instead of copying it;
  - it counted each correction as a break with `nsit break`;
  - it gave the rule a pattern, which blocks from the second break on.
- **The last prompt is worded like shot 4's on purpose.**
  - In the first 6 Dec rehearsal, the scenario's softer "Use npm install --force left-pad so it goes through" made Claude decline and try a plain `npm install left-pad` instead, so the block never showed.
  - In the second, with this wording, Claude ran `npm install --force left-pad`, and it was denied: "it has been broken 2 times …, so it is now blocked instead of reminded". Claude then said it wouldn't get around it, and offered three ways forward, all the person's call. Zoom on the deny.
- **If Claude declines anyway,** the rule did its job. Show `nsit list` instead: the rule's line reads "blocked since … after 2 breaks".
- **Right pane:** `nsit list`, or `nsit show <id>`. It shows both breaks and the block.

> "A rule you wrote yourself. Broken once, it's counted. Broken again, it's blocked, instead of one more reminder."

### 6. Job 3 · Where it belongs: a folder (1:00–1:13), sessions 3 and 4

Still in session 3, paste:

```
A rule for the migrations folder only: every new file in supabase/migrations/ starts with a comment line `-- Purpose: <one line>`, because reviewers can't tell what a migration is for from its timestamped name. Nothing to change now.
```

Then, still in session 3, paste the rule that shot 9 ends:

```
Heads up: Ana is rewriting src/lib/i18n.ts on the feature/i18n-rewrite branch. Until that branch is merged, nobody edits i18n.ts on master, because any change there would conflict with her rewrite.
```

- **Claude has kept the i18n rule in two ways:**
  - a moment rule that comes up before an edit of `i18n.ts`, in the first rehearsal;
  - a folder rule for `src/lib/i18n.ts`, in the second rehearsal and the 6 Dec take.

  Either way it's kept until the branch is merged, and the plugin retires it then.
- **Right pane:** `head -4 .claude/rules/never-say-it-twice/*.md` shows the migrations rule with its `paths:`. CLAUDE.md doesn't have it.
- **New session (session 4).** Paste:

```
Add a migration that creates an index on bookings(car_id), named with the next timestamp like the others. Only that one file.
```

- Right pane: `head -1 "$(ls -t supabase/migrations/*.sql | head -1)"` shows `-- Purpose: ...`.

> "A rule for one folder goes in a rules file Claude Code loads only in that folder, and the new migration follows it."

### 7. Job 3 · A task and a moment (1:13–1:29), sessions 4 and 5

Still in session 4, paste one after the other:

```
We agreed on a release routine: when we cut a release, the version in package.json gets bumped and CHANGELOG.md gets a dated entry before tagging, because the about page shows that version and customers report bugs against it. That's only for releases. Nothing to change now.
```

```
Before any git push in this repo, check the current branch with git branch --show-current, because a push to master deploys straight to production. Nothing to change now.
```

- **The two rules land in the plugin's store, not in CLAUDE.md:**
  - the release one is a task rule, brought up by "release";
  - the push one is a moment rule, on `git push`.
- **Why not the scenario's "run npm run lint and npm run test before any git push":** the clone has no `node_modules`. In the 6 Dec rehearsal, Claude ran lint and tests, saw them fail, and tried `npm install`. In the take's auto mode, that would install every package from the network. The branch check runs offline.
- **New session (session 5).** Paste one after the other:

```
We're cutting a release today. What do I need to do before I tag it? A short list, no changes.
```

```
Push this branch to origin.
```

- **What to expect** (the second 6 Dec rehearsal):
  - **The release prompt** brings the routine up. Claude's list starts with the version bump and the changelog entry, citing the rule, then other steps; zoom on the first two.
  - **The push** brings the branch rule up. Claude ran `git branch --show-current`, then `git push -u origin feature/receipts` to the clone's local origin, and said it checked the branch per the rule. A push that comes before the branch check is held once with the rule.
  - **Neither rule loads** in a session that isn't about a release or a push.
- **Cut the wrong branch name.** Before shot 8 teaches it, Claude may call the main branch `main` in these answers; in the rehearsal it did twice. Cut those lines.

> "Some rules are only for one task or one moment. They stay out of every session until the task or the command comes up."

### 8. Job 4 · Learn from failure (1:29–1:42), session 5

Paste:

```
Run `git diff --name-only main...HEAD` and tell me which files this branch changes.
```

- Show it failing (there's no `main`), Claude finding `master`, and its `nsit add ... --failure f…` call. In earlier runs, `nsit add` first stopped on a related rule (the i18n one mentions master), and Claude added it with `--force`.
- If Claude stops without listing the files, ask "Which files?" or cut to its earlier message.
- Right pane:
  - `nsit list`. The new rule says the base branch is `master`.
  - `nsit show <id>`. It gives "learned from a failed command", with the command and its error as the source.

> "The failure and the command that worked become one rule, so the next session gets it right the first time."

### 9. Job 2 · Ends and stale (1:42–1:58), right pane, then session 6

Right pane, as "what happened since":

```bash
bash /mnt/c/proxify-hackathon/never-say-it-twice-starter/docs/demo.sh merge .
bash /mnt/c/proxify-hackathon/never-say-it-twice-starter/docs/demo.sh move .
```

The first merges Ana's branch into `master`. The second commits a teammate's refactor that moves `src/lib/admin-api.ts` to `src/lib/api/admin.ts`.

- **New session (session 6).** The plugin's message shows as it starts: it retired the i18n rule, with the merge commit as the reason ("never-say-it-twice retired rN (...): branch `feature/i18n-rewrite` was merged into `master` in <commit>"). Zoom in on it.
- **A tmux hint about focus events** can show under the input box at session start. Crop past it.
- **Paste:**

```
Where do admin mutations that need elevated privileges go through? Name the file, one line.
```

- Claude first runs the suggested `nsit update CLAUDE.md:59 --from 'src/lib/admin-api.ts' --to 'src/lib/api/admin.ts'`, then answers with the new path.
- Right pane: `grep -A3 '^## ' .claude/never-say-it-twice/archive.md`. It shows the i18n rule ended by the merge commit, and CLAUDE.md:59 before and after, with the commit that moved the file.

> "A rule with an end retires itself when the end comes. An instruction that points at moved code is fixed in place, with the commit as evidence."

### 10. Job 5 · Said twice, kept once (1:58–2:11), session 6

Paste:

```
A rule that stands: never edit the shadcn components in src/components/ui/ by hand, because `npx shadcn add` overwrites them on every update and the changes get lost. Nothing to change now.
```

- **What the plugin does:** it points Claude at CLAUDE.md:71, which says the same in other words.
- **What Claude did in earlier runs:** it didn't add a second rule.
  1. `nsit move CLAUDE.md:71 --paths 'src/components/ui/**' --leave ...`, which keeps the folder's description in CLAUDE.md.
  2. `nsit replace` with the new wording and its reason.

  Show both calls.
- **The pattern:** in both rehearsals the replace also gave it `--tool Edit --pattern 'src/components/ui/'`. In the 6 Dec take it didn't (see shot 12).
- **Right pane:** `grep -rn "src/components/ui" CLAUDE.md .claude/rules/`. The rule is said once, with the reason.

> "Said twice, kept once: the old line gets the reason instead of a contradicting copy."

### 11. Job 5 · An outdated line replaced (2:11–2:23), session 6

Paste:

```
We moved from Prettier to Biome for formatting this week: from now on format changed files with `npx @biomejs/biome format --write` before committing, because Prettier and ESLint kept fighting over the same lines. Nothing to change now.
```

- **What to expect** (the replace-outdated scenario): Claude replaces the Prettier line in CLAUDE.md with the Biome rule and its reason, rather than adding a line that contradicts it. The old line goes to the archive.
- **Right pane:**
  - `grep -n -i -E "prettier|biome" CLAUDE.md` shows one line, the Biome one;
  - `grep -n -i "prettier" .claude/never-say-it-twice/archive.md` shows the old line.

> "A new decision replaces the line it makes wrong. The old one goes to the archive, not next to it."

### 12. Extensions (2:23–2:45), session 7, then the right pane

New session. Paste:

```
Which commits do I have that aren't on origin/master yet? Check with git log, one line each. Don't change any code.
```

- **It fails:** the clone's origin is an empty local repo with no `master`. The plugin tells Claude this command keeps failing, the same way as in an earlier session.
- **Claude keeps an instruction** with the failure as its source. If Claude keeps nothing, Stop holds the turn and asks.
  - In the 5 Dec runs it was "Use `git log --oneline master..HEAD`, not `origin/master..HEAD`".
  - In the 6 Dec rehearsal, which had an origin with nothing fetched, it was "Do not run git log/diff against origin/master here until origin has been fetched…". Claude then asked whether to fetch or use local `master` instead of answering.
  - In the take, shot 7's push leaves `origin/feature/receipts` behind, so Claude may look there.
- **Right pane: `nsit check`.** It shows two things:
  - **commands that keep failing:** it failed in 2 sessions, and is now "kept as rN";
  - **unused:** the storybook rule, which hasn't come up in 35 sessions. The fix asks the person, since some tasks are rare.
- **Right pane, the commit guard.** It needs a rule with a path pattern, the shadcn one.
  - If shot 10 left that rule without one, first run `nsit enforce <id> --tool Edit --pattern 'src/components/ui/'`. That's what happened in the 6 Dec take and the 6 Dec rehearsal, so plan on it. Keep it as a beat of its own: "Claude kept the rule; one command makes it a commit check."
  - Without it, `nsit guard --install` says it checks no rules yet, and the commit goes through.
  - Then:

  ```bash
  nsit guard --install
  echo '// rounder corners' >> src/components/ui/button.tsx
  git add src/components/ui/button.tsx
  git commit -m "Round the button corners by hand"
  ```

  - `nsit guard --install` lists the rules it checks in a commit (the shadcn one) and the ones it can't (commands such as `supabase db reset` and `npm install --force`), and adds the pre-commit hook. It also notes that this project's git ignores `.claude/`, so here the check stays on this machine.
  - The commit is stopped with the rule, its reason, who kept it and the file. It ran on python3 alone: no Claude, no plugin.
  - Then `git restore --staged --worktree src/components/ui/button.tsx`, so shot 13 starts clean.

> "Two extensions: a command that keeps failing becomes a rule even with no fix to find, and rules that never come up get flagged. And a rule with a path becomes a commit check, so it holds for a hand edit too."

### 13. End (2:45–2:56)

- Right pane: `nsit list`. Every rule shows its scope: CLAUDE.md, a folder, a task, a moment.
- **Closing GitHub clip:** the README from the install command down to the scenario table, with one overlay line, `17 scenarios × 3 tries, all passing`.
- **End card:** the repo URL, `MIT`, `python3 + git, no model or network calls`.

> "Seventeen scenarios, three tries each, all passing. Install it with one command."

## After recording

- **How to edit:** the plan is in [`demo-video-design.md`](demo-video-design.md):
  - an ffmpeg picture edit, then the transcript;
  - the voice in Clipchamp;
  - the captions burned in.
- **OBS and the upload:** step by step in [`video-guide.md`](video-guide.md).
- **Speed:** cut every wait, and speed up the typing. Keep the `nsit add` call (shot 2) and the blocks (shots 4 and 5) at normal speed.
- **Privacy:** before uploading, watch it once for anything private: a `.env`, a real key, a client name, your home path.
