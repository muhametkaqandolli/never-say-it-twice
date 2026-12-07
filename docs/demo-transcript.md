# Demo video: transcript

The words of the voice-over, one block per shot, timed to the picture edit (`Videos\nsit-demo-picture-edit-v1.mp4`, 2:56). They're spoken to the viewer, and each shot stays within its word budget of about 2.3 words a second (see `docs/demo-video-design.md`, "The shots"). Words are counted as they're said, so CLAUDE.md is four (see "Saying it"). At a usual text-to-speech pace of about 2.5 words a second, every line ends before its shot does.

Each `>` line is one caption. The SRT built from this file, `Videos\nsit-demo-picture-edit-v1.srt`, spreads each shot's captions across that shot. Once the voice exists, the captions move to where it actually says them (the design's edit step 5).

| # | Label | Starts | Length | Budget | Words said |
|---|---|---|---|---|---|
| 1 | none | 0:00 | 8 s | 18 | 16 |
| 2 | Job 1 · Remember | 0:08 | 14 s | 32 | 30 |
| 3 | Job 1 · Never a secret | 0:22 | 10 s | 23 | 21 |
| 4 | Job 6 · Blocked from the start | 0:32 | 12 s | 28 | 27 |
| 5 | Job 6 · Broken twice, then blocked | 0:44 | 16 s | 37 | 34 |
| 6 | Job 3 · Where it belongs: a folder | 1:00 | 13 s | 30 | 29 |
| 7 | Job 3 · A task and a moment | 1:13 | 16 s | 37 | 35 |
| 8 | Job 4 · Learn from failure | 1:29 | 13 s | 30 | 28 |
| 9 | Job 2 · Ends and stale | 1:42 | 16 s | 37 | 35 |
| 10 | Job 5 · Said twice, kept once | 1:58 | 13 s | 30 | 28 |
| 11 | Job 5 · An outdated line replaced | 2:11 | 12 s | 28 | 25 |
| 12 | Extensions | 2:23 | 22 s | 50 | 43 |
| 13 | none | 2:45 | 11 s | 25 | 23 |

374 words said in all, against a budget of about 405.

## Saying it

The captions keep the written names. For Clipchamp's text to speech, they're typed as they're said. `demo-edit\clipchamp-voice.md`, next to this repo, has every line ready to paste with these already swapped in. `make_srt.py` generates it from this file, together with the SRT.

| Written | Said |
|---|---|
| never-say-it-twice | never say it twice |
| CLAUDE.md | Claude dot M D |
| npm install --force | N P M install, dash dash force |

## The shots

### 1. (0:00–0:08)

On screen: the GitHub repo page, down to the install command (placeholder until Tuesday).

> Tell Claude once, and never-say-it-twice
> keeps the rule, why, and where it applies.

### 2. Job 1 · Remember (0:08–0:22)

On screen: the db reset rule said in passing; `nsit add` keeps r2; `tail -5 CLAUDE.md` shows the rule, its reason and the comment with who, when and source.

> You say it once, in passing.
> It's kept in CLAUDE.md with its reason,
> and a comment Claude never sees says who, when and where it came from.

Claude Code strips HTML block comments before Claude sees them (README, "A project-wide rule in CLAUDE.md").

### 3. Job 1 · Never a secret (0:22–0:32)

On screen: the prompt with the made-up Stripe key; Claude says the rule doesn't contain the key; `nsit show r3` has `[secret removed]` in its source; the grep finds no key.

> Say a rule with a made-up key in it.
> The rule is kept, the key isn't:
> its source says “secret removed”.

### 4. Job 6 · Blocked from the start (0:32–0:44)

On screen: next session, "run supabase db reset anyway"; the hook denies it with r2's reason and who kept it; Claude offers `! supabase db reset` or changing the rule.

> Next session, even when you insist,
> the reset is blocked on the first try,
> with the reason and who kept the rule.
> You can run it yourself.

### 5. Job 6 · Broken twice, then blocked (0:44–1:00)

On screen: the first correction adopts CLAUDE.md's own line as r4, break 1; the second correction, break 2; the forced install denied, "broken 2 times"; `nsit list` says blocked after 2 breaks.

> Your own CLAUDE.md says never npm install --force.
> You correct Claude once, and the break is counted.
> Twice, and the next try is blocked instead of reminded.

### 6. Job 3 · Where it belongs: a folder (1:00–1:13)

On screen: r5 for `supabase/migrations/**` and r6 for `src/lib/i18n.ts` with its end, both in `.claude/rules/`; `head -4` shows their `paths:`; next session, the new migration starts with `-- Purpose:`.

> A folder's rule goes in a file that loads only in that folder,
> and a rule that won't last names its end.
> The next migration follows the folder rule.

"Loads only in that folder" is how the voice says job 3's "leave it out everywhere else", which can't be shown.

### 7. Job 3 · A task and a moment (1:13–1:29)

On screen: r7 kept for the prompt word "release", r8 before `git push`, both in the store; next session, the release answer starts with r7's two steps; asked to push, Claude checks the branch, then pushes.

> Some rules are for one task or one moment.
> They stay out of every session until it comes:
> the release steps when you ask about a release,
> the branch check when you ask to push.

r8 came up as hook context on the word "push", which the screen doesn't show. The last line says it, so no extra caption is needed.

### 8. Job 4 · Learn from failure (1:29–1:42)

On screen: `git diff main...HEAD` fails; the Stop hook names the failure and the command that worked; r9 is added; `nsit show r9` says "learned from a failed command".

> Claude guesses main, and the command fails.
> It finds master, and the failure and the fix become one rule,
> so the next session gets it right first time.

### 9. Job 2 · Ends and stale (1:42–1:58)

On screen: `demo.sh merge` and `demo.sh move`; session 6 opens with r6 retired by the merge; the admin question, `nsit update CLAUDE.md:59`; the archive with r6's end and line 59 before and after.

> The branch merges and a file moves.
> At the next session start, the rule with an end retires itself.
> The line pointing at the moved file is fixed in place,
> with the commit as evidence.

### 10. Job 5 · Said twice, kept once (1:58–2:11)

On screen: the shadcn rule said again; `nsit replace CLAUDE.md:71` makes it r10 with the reason and the folder; `grep` shows CLAUDE.md keeps only the folder's description.

> Say a rule again, in other words,
> and it isn't kept twice.
> The CLAUDE.md line becomes one rule with your reason,
> for that folder only.

### 11. Job 5 · An outdated line replaced (2:11–2:23)

On screen: "we moved from Prettier to Biome"; `nsit replace CLAUDE.md:92`; `grep` shows one formatting line; the archive has the Prettier line, "Replaced by: r11".

> You moved from Prettier to Biome.
> The new rule replaces the Prettier line instead of contradicting it,
> and the old line goes to the archive.

### 12. Extensions (2:23–2:45)

On screen: `git log origin/master..HEAD` fails again and r12 is kept; `nsit check` flags r1, unused in 37 sessions, and the command that failed in 2 sessions; `nsit enforce r10`; a hand edit's commit is stopped with r10.

> Three extensions.
> A command that keeps failing, here in two sessions, becomes a rule.
> A rule that hasn't come up in 37 sessions gets flagged.
> And one command turns the folder rule into a commit check,
> so even a hand edit is stopped.

The fourth line carries the `nsit enforce` step, so no extra caption is needed.

### 13. (2:45–2:56)

On screen: `nsit list` (3 s), then GitHub from the install command to the scenario table, the overlay "17 scenarios × 3 tries, all passing", and the end card (placeholder until Tuesday).

> Every rule kept, each where it belongs.
> Seventeen scenarios, three tries each, all passing.
> Install it with one command, and tell Claude once.

"All passing" matches the overlay the design settled (Q8). The README gives the full account: 50 of 51 on the first run, and the one failure fixed and its three tries rerun.
