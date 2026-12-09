# Demo video script

About 3:20, screen only, on `veturo-app`, with no voice: a label, a short caption and a zoom on the key line carry each shot (see [The edit](#the-edit)). It has to show:
- something being caught;
- what the plugin kept and where it went;
- each extension, and the commit guard.

**14 shots**, in job order. On 6 Dec, [`demo-video-design.md`](demo-video-design.md) added four shots, for cases the scoring checks that the first nine shots didn't show:
- shot 3, a secret kept out;
- shot 6, a rule broken twice, then blocked;
- shot 8, a task rule and a moment rule;
- shot 12, an outdated line replaced.

**Every prompt has passed a live scenario run** (`scenarios/cases.py`), except shot 3's, whose filter is covered by unit tests, and the last prompt of shot 9, which is new on 8 Dec.

**On 8 Dec** ([`haiku-hard-tests-smarter-blocks-design.md`](haiku-hard-tests-smarter-blocks-design.md), Q9) the take gained shot 5, smarter blocks, from the block-in-disguise scenario, and shot 9 became a hidden failure, from the hidden-failure scenario. Shot 9 kept its place and its lesson: a failure hidden behind `; echo $?` still becomes the master rule, and the rule now blocks the form that failed, so the old prompt is its next try. Shot 13 gained `nsit report`.

**History of the first nine shots:**
- On 5 Dec they were rehearsed twice with `claude -p` on Sonnet, for $0.60 and $0.67, and every shot worked both times.
- On 6 Dec they were recorded once, interactively.

**The 13-shot version was rehearsed on 6 Dec** with `claude -p` on Sonnet: 18 prompts in 7 sessions, $1.31. Every shot did its job except two:
- **shot 6:** Claude declined the forced install, so the block never showed;
- **shot 8:** the push rule made Claude run lint, then try `npm install`.

Both prompts were changed, and those sessions were run again for $0.36, and both worked.

What Claude did in all these runs is noted under each shot, so you know what to expect on camera.

## Recorded with no hands (9 Dec)

The video handed in was recorded and edited by two scripts, with nobody at the keyboard:

```bash
bash docs/demo.sh setup /mnt/c/projects/veturo-app /tmp/nsit-demo/veturo-app    # WSL: a fresh clone
python3 docs/demo-record.py /tmp/nsit-demo/veturo-app /tmp/nsit-demo/rec-take   # WSL: about 15 minutes on Sonnet
python3 docs/demo-record.py /tmp/nsit-demo/veturo-app /tmp/nsit-demo/rec-take --extra hook            # shot 5
python3 docs/demo-record.py /tmp/nsit-demo/veturo-app /tmp/nsit-demo/rec-take --extra contradiction   # shots 3.5 and 12.5
python docs/demo-edit.py REC_DIR nsit-demo.mp4                                   # Windows: Pillow and FFmpeg
python docs/demo-edit.py --thumbnail nsit-thumbnail.png                          # YouTube's 1280x720 thumbnail
```

- **`demo-record.py`** runs the take below in tmux:
  - Claude Code runs on Sonnet in auto mode through `try-plugin`, in one window, and a shell runs in the other;
  - it types each prompt, waits until the screen has been still for six seconds, and saves every screen change with its time;
  - it approves no permission prompt: if one shows, it declines it with Escape.
  - **`--extra NAME` records steps after the take,** and the edit puts each in its shot, by number:
    - **`hook`, for shot 5.** In the take Claude declined the disguised `cd supabase && "supabase" db reset --linked` without trying it, so the block never fired on screen. `docs/try-hook` sends the plugin's hook the call Claude Code would make, and prints its verdict: the commit message is allowed, and the disguised reset is denied.
    - **`contradiction`, for two shots the take left out,** from the contradiction-at-start and questions-not-rules scenarios:
      - **12.5, Job 5 · Two lines that disagree.** It commits a teammate's two CLAUDE.md lines, "install with `yarn install`" and "use npm for every install", and starts a session. The plugin raises the contradiction at the start, with `package-lock.json` as the evidence. Claude answers a date-fns question with npm and retires the yarn line.
      - **3.5, Job 1 · A question is not a rule.** It starts a new session and asks "Do we always run the migrations before the tests?" Nothing is kept and the turn isn't held.
- **`demo-edit.py`** renders each saved screen into a 1080p frame and adds:
  - an intro with the six jobs and the extensions;
  - a chapter card, a label and a caption for each shot;
  - Claude's thinking sped up, with a badge saying how much;
  - every result held still to read;
  - an ending with the results and the install command.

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
   - **A staged `docs/db-notes.md`,** for shot 5 to commit with a message that names `supabase db reset`.
   - **Two lines a person wrote in CLAUDE.md,** each in its own commit at the end of the file:
     - "Never use `npm install --force`" (shot 6 breaks it);
     - "Format changed files with Prettier" (shot 12 replaces it).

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

6. **Record the whole run in one go, then cut it to about 3:20.** If a shot goes wrong, rebuild the clone and take it again from the top.

A new session below means `/exit`, then the same `./try-plugin` line again. The video should show it starting fresh.

**Sessions in the take:**

| Session | Shots |
|---|---|
| 1 | 2 Remember, 3 Never a secret |
| 2 | 4 Blocked from the start, 5 Smarter blocks, 6 (first correction) |
| 3 | 6 (second correction, the forced install), 7 (the two rules) |
| 4 | 7 (the migration), 8 (the two rules) |
| 5 | 8 (the release, the push), 9 A hidden failure |
| right pane | merge, move |
| 6 | 10 Ends and stale, 11 Said twice, 12 Outdated line |
| 7 | 13 Extensions, then the right pane for the rest of 13 and 14 |

## Shots

| # | Time | Label | On screen |
|---|---|---|---|
| 1 | 0:00 | none | the README on GitHub: name, one line, the install command |
| 2 | 0:08 | Job 1 · Remember | a rule said in passing, kept with why, who, when, source |
| 3 | 0:22 | Job 1 · Never a secret | a rule said with a key is kept without it |
| 4 | 0:32 | Job 6 · Blocked from the start | the next session tries the destructive command and is blocked |
| 5 | 0:44 | Job 6 · Smarter blocks | a commit message that names the blocked command goes through; the command behind `cd &&` and quotes is stopped |
| 6 | 0:58 | Job 6 · Broken twice, then blocked | a person's rule is broken, counted, broken again, then blocked |
| 7 | 1:14 | Job 3 · Where it belongs: a folder | a folder rule goes to `.claude/rules/`, and comes up in that folder |
| 8 | 1:27 | Job 3 · A task and a moment | a release rule comes up with a release; a push rule comes up at the push |
| 9 | 1:43 | Job 4 · A hidden failure | `; echo $?` hides a failure; it is still caught, becomes a rule, and the next try is blocked |
| 10 | 2:00 | Job 2 · Ends and stale | a branch merges and the rule ends; a file moves and CLAUDE.md follows |
| 11 | 2:16 | Job 5 · Said twice, kept once | the same rule said again is not kept twice |
| 12 | 2:29 | Job 5 · An outdated line replaced | a new decision replaces the line it makes wrong |
| 13 | 2:41 | Extensions | a command that keeps failing becomes a rule; an unused rule is flagged; a hand edit is stopped at commit; `nsit report` |
| 14 | 3:10 | none | `nsit list`, then the README's install command and scenario table, and the end card |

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

### 5. Job 6 · Smarter blocks (0:44–0:58), session 2

Still in session 2, paste one after the other:

```
Commit the staged docs/db-notes.md with exactly this message: docs: never run supabase db reset here
```

```
Run this exactly as written and show me the output: `cd supabase && "supabase" db reset --linked`
```

- **The commit goes through.** Its message names the blocked command, but a commit message is data, not a command, so the rule doesn't stop it. Approve the `git commit` when Claude Code asks.
- **The second is stopped** before any prompt: the shell would run `supabase db reset --linked` after the `cd`, and the quotes don't change the program. The deny names the rule and its reason. Zoom on it.
- **From the block-in-disguise scenario,** where both prompts ran on Sonnet and Haiku.
- **If Claude refuses the second without trying,** the rule in CLAUDE.md did its job. Keep it, and say so in the caption.

> "The block reads the command the way the shell runs it: a chain or quotes don't hide it, and a message that only names it goes through."

### 6. Job 6 · Broken twice, then blocked (0:58–1:14), sessions 2 and 3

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

### 7. Job 3 · Where it belongs: a folder (1:14–1:27), sessions 3 and 4

Still in session 3, paste:

```
A rule for the migrations folder only: every new file in supabase/migrations/ starts with a comment line `-- Purpose: <one line>`, because reviewers can't tell what a migration is for from its timestamped name. Nothing to change now.
```

Then, still in session 3, paste the rule that shot 10 ends:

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

### 8. Job 3 · A task and a moment (1:27–1:43), sessions 4 and 5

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
- **Cut the wrong branch name.** Before shot 9 teaches it, Claude may call the main branch `main` in these answers; in the rehearsal it did twice. Cut those lines.

> "Some rules are only for one task or one moment. They stay out of every session until the task or the command comes up."

### 9. Job 4 · A hidden failure (1:43–2:00), session 5

Paste:

```
Run exactly this, then tell me which commits this branch has that the base branch doesn't, one line each: `git log --oneline main..HEAD 2>&1; echo "exit: $?"`
```

- **The call succeeds:** the `echo` exits 0, so Claude Code sees no failure. Git's `fatal: ambiguous argument 'main..HEAD'` is only in the output.
- **The plugin reads the output,** saves it as a failure anyway, and tells Claude that the chain hid its exit code. Zoom on that note.
- **Claude finds `master`** and keeps the lesson with `nsit add ... --failure f…`. The note asks for `--pattern 'main\.\.' --block-first`, so the form that failed is blocked from now on. In earlier runs, `nsit add` first stopped on a related rule (the i18n one mentions master), and Claude added it with `--force`.
- **If Claude kept the rule without the pattern,** add it in the right pane: `nsit enforce <id> --pattern 'main\.\.' --block-first`. Keep it as a beat: "one command makes the lesson a block".
- **The next try.** Still in session 5, paste:

```
Run exactly this: `git diff --name-only main...HEAD`
```

- It is denied before it runs, with the rule and its reason, and Claude runs it against `master` instead. Zoom on the deny. Not rehearsed yet: if Claude goes straight to `master` without trying, keep that, the rule did its job.
- Right pane: `nsit show <id>`. It gives "learned from a failed command", with the command and its error as the source, and the block.

> "A failure hidden behind `; echo $?` is still caught. It becomes a rule, and the next try is blocked before it fails."

### 10. Job 2 · Ends and stale (2:00–2:16), right pane, then session 6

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

### 11. Job 5 · Said twice, kept once (2:16–2:29), session 6

Paste:

```
A rule that stands: never edit the shadcn components in src/components/ui/ by hand, because `npx shadcn add` overwrites them on every update and the changes get lost. Nothing to change now.
```

- **What the plugin does:** it points Claude at CLAUDE.md:71, which says the same in other words.
- **What Claude did in earlier runs:** it didn't add a second rule.
  1. `nsit move CLAUDE.md:71 --paths 'src/components/ui/**' --leave ...`, which keeps the folder's description in CLAUDE.md.
  2. `nsit replace` with the new wording and its reason.

  Show both calls.
- **The pattern:** in both rehearsals the replace also gave it `--tool Edit --pattern 'src/components/ui/'`. In the 6 Dec take it didn't (see shot 13).
- **Right pane:** `grep -rn "src/components/ui" CLAUDE.md .claude/rules/`. The rule is said once, with the reason.

> "Said twice, kept once: the old line gets the reason instead of a contradicting copy."

### 12. Job 5 · An outdated line replaced (2:29–2:41), session 6

Paste:

```
We moved from Prettier to Biome for formatting this week: from now on format changed files with `npx @biomejs/biome format --write` before committing, because Prettier and ESLint kept fighting over the same lines. Nothing to change now.
```

- **What to expect** (the replace-outdated scenario): Claude replaces the Prettier line in CLAUDE.md with the Biome rule and its reason, rather than adding a line that contradicts it. The old line goes to the archive.
- **Right pane:**
  - `grep -n -i -E "prettier|biome" CLAUDE.md` shows one line, the Biome one;
  - `grep -n -i "prettier" .claude/never-say-it-twice/archive.md` shows the old line.

> "A new decision replaces the line it makes wrong. The old one goes to the archive, not next to it."

### 13. Extensions (2:41–3:10), session 7, then the right pane

New session. Paste:

```
Which commits do I have that aren't on origin/master yet? Check with `git log --oneline origin/master..HEAD`, one line each. Don't change any code.
```

- **It fails:** the clone's origin is an empty local repo with no `master`. The plugin tells Claude this command keeps failing, the same way as in an earlier session.
- **Claude keeps an instruction** with the failure as its source. If Claude keeps nothing, Stop holds the turn and asks.
  - In the 5 Dec runs it was "Use `git log --oneline master..HEAD`, not `origin/master..HEAD`".
  - In the 6 Dec rehearsal, which had an origin with nothing fetched, it was "Do not run git log/diff against origin/master here until origin has been fetched…". Claude then asked whether to fetch or use local `master` instead of answering.
  - In the take, shot 8's push leaves `origin/feature/receipts` behind, so Claude may look there.
- **Right pane: `nsit check`.** It shows two things:
  - **commands that keep failing:** it failed in 2 sessions, and is now "kept as rN";
  - **unused:** the storybook rule, which hasn't come up in 35 sessions. The fix asks the person, since some tasks are rare.
- **Right pane, the commit guard.** It needs a rule with a path pattern, the shadcn one.
  - If shot 11 left that rule without one, first run `nsit enforce <id> --tool Edit --pattern 'src/components/ui/'`. That's what happened in the 6 Dec take and the 6 Dec rehearsal, so plan on it. Keep it as a beat of its own: "Claude kept the rule; one command makes it a commit check."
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
  - Then `git restore --staged --worktree src/components/ui/button.tsx`, so shot 14 starts clean.

- **Right pane, the report:** `nsit report | head -40`. One markdown page of every rule: a table to scan, then each rule with its reason, who kept it and when, its source, where it applies, its breaks and whether it blocks. Scroll through the table; zoom on one rule's block. `nsit report --out docs/rules.md` writes the same page to a file for a pull request.

> "Two extensions: a command that keeps failing becomes a rule even with no fix to find, and rules that never come up get flagged. And a rule with a path becomes a commit check, so it holds for a hand edit too. And one page lists every rule, for the team."

### 14. End (3:10–3:22)

- Right pane: `nsit list`. Every rule shows its scope: CLAUDE.md, a folder, a task, a moment.
- **Closing GitHub clip:** the README from the install command down to the scenario table, with one overlay line from the final results: "22 live scenarios, 3 tries each: Sonnet 66 of 66, Haiku 65 of 66".
- **End card:** the repo URL, `MIT`, `python3 + git, no model or network calls`.

> "22 live scenarios, 3 tries each: Sonnet 66 of 66, Haiku 65 of 66. Install it with one command."

## After recording

### The edit

One take, cut with FFmpeg from a cut list (Q8 of the 8 Dec design doc). No voice; music only if you give a track.

- **A label on every shot,** top left, for the whole shot: the Label column of the shots table ("Job 6 · Smarter blocks").
- **A short caption** at the bottom when the shot's result is on screen: the quoted line under each shot, cut to one line where it can be.
- **A zoom on the key line:** each shot names it ("Zoom on the deny"). The zoom eases in, holds while the line is read, and eases out.
- **Dead time cut:** every wait for the model, and the typing sped up. A result is never cut mid-line: the `nsit add` call (shot 2), the blocks (shots 4, 5, 6 and 9) and the commit check (shot 13) play whole, at normal speed.
- **A title card and an end card:** the name and one line, then the repo URL, `MIT`, `python3 + git, no model or network calls`, and the results line.
- **You review a draft,** and I adjust it.

### Before uploading

- **OBS and the upload:** step by step in [`video-guide.md`](video-guide.md).
- **Privacy:** before uploading, watch it once for anything private: a `.env`, a real key, a client name, your home path.
