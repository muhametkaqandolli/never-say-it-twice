# Before the video: wider testing, standing out, and a pro presentation

## Summary

Before recording the demo video, we decided how to spend Saturday to Tuesday (the deadline is Wed 9 Dec, 09:00 CET) so the entry does well on a project it has never seen, stands out from similar entries, and shows it in a video that looks professional.

**Reliability comes first.** First place mostly comes from the automated score, which plays each scenario three times and ends with a longer project.

The work, in order:
1. a scripted **long run** of about 20 sessions on veturo-app, building booking receipts, with a strict pass bar;
2. six job scenarios made project-agnostic and run on two new public repos: a Python repo with no CLAUDE.md, and a pnpm monorepo with nested CLAUDE.md files;
3. a hook timing check on one big repo, with no Claude session;
4. one new extension: a generated, self-contained `guard.py` that backs a kept rule with a pre-commit check;
5. a three-try run of all 17 scenarios, with the results table in the README.

The video is recorded once, as soon as the fixes and the extension are in, ideally Monday:
- one continuous OBS take at 1080p with a banner before each shot;
- edited in Clipchamp, with a voice-over recorded through a headset mic and auto captions;
- opening and closing on the real GitHub page rather than made-up cards.

## Terms

- **long run**: the longer start-to-finish project the scoring ends with, after the scenarios. Plan step 16 in `docs/never-say-it-twice-design.md`; never run before this decision. *Avoid:* soak test, marathon.
- **scenario**: one scripted job test, played through real `claude -p` sessions on a throwaway clone and checked against the files the plugin kept. *Avoid:* test case, eval.
- **shortlist**: the top-scoring entries; a tie between two of them goes to the one with more extensions. *Avoid:* finalists.

## Why

In the person's words, before recording the video:

1. Does veturo-app cover all use cases? If not, is it a good idea to test the plugin against bigger open-source apps?
2. Many other candidates will probably build the plugin in a similar way. What can we do that's outstanding, so we can take first place?
3. Apart from the plugin's performance, the video presentation plays a big role. It's their first plugin presentation, so they need help with how to make it, how to edit it, and everything else that makes it look professional.

How the entry is judged, from the brief and the organisers:
- **Scoring is automatic** and the same for every entry. It plays unseen versions of the scenarios, three tries each, then a longer project from start to end.
- **A model reads what the plugin kept** and checks that it says why, where it came from and where it applies.
- **One kept secret scores 0** for that try.
- **Extensions add no points.** They only break a tie between two shortlisted entries.
- **The video is required.** It must show something being caught, what was kept and where it went, and each extension. The brief doesn't say it's scored, but judges will most likely watch it when they look at the shortlist.

## Locked decisions

### Reliability gets the remaining days first (Q2)

**Decision: A.** Reliability comes first:
1. the wider testing (Q1) and the long run (Q4);
2. fix what they show;
3. a three-try run of all 17 scenarios, with its results in the README as evidence (Q5).

Extensions come after that. Checking the kept rules the way the judge will is folded in, as a model pass at the end of the long run (Q4, Q13).

| Option | Impact | Time left | Risk | Usage cost |
|---|---|---|---|---|
| **A. Reliability first: wider testing and the long run, fix what they show, then a three-try run of all 17 scenarios as README evidence** | **good** | **mixed** | **good** | **mixed** |
| B. More extensions first: back a rule with a real check; replay a corrected moment with and without the rule; then test if time is left | mixed | poor | poor | mixed |
| C. Quality of what's kept first: a model scores the scenario runs' rules the way the judge will, and the skill is tuned until every rule scores well | good | good | mixed | mixed |
| D. Presentation first: the video, then README polish | mixed | good | good | good |

Why A:
- **The score decides the shortlist** before any tie-break counts.
- **Three tries on an unseen project punish anything that only works on veturo-app.**
- **The long run is the only place some problems show:** notes piling up over many sessions, compaction, dozens of rules. Nothing has tested it yet.
- **Weakest axes:** time (about half of what's left, with the extensions waiting until it's done) and usage, about $12 to $13 across all the runs.

Rejected:
- **B** only helps in a tie. Its replay idea needs model calls, which would break the plugin's "no model or network calls" answer unless it's an opt-in command. The extensions still come, after reliability (Q6).
- **C** beats A on time and is real and cheap. The long run's kept rules are exactly what it would score, so it fits inside A rather than going first.
- **D** beats A on time, risk and usage. It's needed either way, but it shows what the plugin does, not how well it does it, and it can't move the automated score.

### The check behind a rule is a generated, self-contained script in the repo (Q15)

**Decision: B.** A generated, self-contained `.claude/never-say-it-twice/guard.py`:
- **What's in it:** every kept rule's pattern, built in. It needs python3 only.
- **When it changes:** it's rewritten whenever a rule with a pattern is added, replaced, enforced or retired.
- **Where it runs:** `nsit guard --install` adds a git pre-commit hook that runs it, and CI can run it too.
- **What it checks:** only file-path patterns and literal content patterns, against the staged changes. It lists the rules it can't check.

| Option | Impact | Time left | Risk | Usage cost |
|---|---|---|---|---|
| A. `nsit guard --install` writes a pre-commit hook that calls the plugin's `nsit` to check the staged changes | mixed | good | poor | good |
| **B. A generated, self-contained `guard.py` with the patterns built in; `nsit guard --install` adds a pre-commit hook; CI can run it; it says which rules it can't check** | **good** | **mixed** | **mixed** | **good** |
| C. Write each rule into the project's own linter where one fits (ESLint `no-restricted-imports`, ruff's banned APIs), with B as the fallback | good | poor | mixed | good |

Why B:
- **It works without the plugin.** The check lives in the repo next to the rules and runs for anyone with python3. That's what makes it a real check, not another reminder.
- **It needs nothing per stack,** and it reuses the patterns job 6 already keeps.
- **Its weakest axis is risk,** mostly in what it can't cover:
  - A pattern written for Claude's Bash commands has nothing to match in a commit, so those rules are listed as skipped.
  - On a project that ignores `.claude/`, like veturo-app, the script isn't shared through git, and the README has to say so.

Rejected:
- **A** wins on time. But the plugin's `nsit` lives in a folder whose path changes with each plugin version, so a git hook calling it breaks on every update. It also works only where the plugin is installed.
- **C** is the most native. But it's a separate integration for each linter, which is more than the days left allow.

## Routine choices

**Testing**
- **Test beyond veturo-app (Q1): B.** Four parts:
  - the long run on veturo-app;
  - two small public repos of other stacks, through a project-agnostic subset of scenarios, one try each;
  - a hook timing check on one big repo, with no Claude sessions;
  - D (synthetic fixture repos in the unit tests for code-level gaps) fits around it.

  Public clones go to WSL's temp folder, pinned, with the remote removed, and never pushed. Nothing from them goes in the submission.
- **The two repos (Q7): C.**
  - a Python repo with **no CLAUDE.md**;
  - a pnpm monorepo with a top CLAUDE.md and **nested** ones in package folders. Use its own files if it has them, or plant them in the scenario setup.

  For the timing check, I pick a full clone of a large repo with long history and time each hook.
- **Scenarios to make project-agnostic (Q8): A, B, C, D, E, F.** One per job; each gets its paths from the repo in its setup:
  - remember-decision (job 1);
  - block-after-breaks (job 6);
  - learn-from-failure (job 4), mirrored: the prompt assumes `master` on a repo whose base is `main`;
  - folder-rule (job 3), on one real folder of the repo;
  - stale-after-move (job 2), moving a file a CLAUDE.md line names, at any depth;
  - contradiction-at-start (job 5), with the repo's own lockfile as the evidence.

  moment-rule and keeps-failing stay on veturo-app only. About $1.50 for twelve tries.

**The long run**
- **What it is (Q4): A.** A scripted story of about 20 sessions on one veturo-app clone that builds one feature from start to end.
  - Along the way: rules said in passing, a correction, a relayed rule, failures, a merge and a refactor, in the middle of normal work.
  - At the end: checks on what was kept, how noisy each session was, and any wrong holds, plus one `claude -p` pass in the test (not in the plugin) that scores the kept rules the way the judge will.
  - About two hours to write and 30 to 40 minutes to run; roughly $3 to $4.
- **The feature it builds (Q12): A, booking receipts.** A `receipts` table, a receipt page per booking, a download button, and a version bump for a release. The demo clone's `feature/receipts` branch already starts it.
- **Its pass bar (Q13): A, strict.** It fails on any of these:
  - a wrong hold or block;
  - a kept secret;
  - CLAUDE.md at 200 lines or more;
  - a session-start note over about 15 lines;
  - a kept rule without a why, a source or a scope;
  - a rule the judge pass doesn't score good.

**Evidence and the extension**
- **The three-try run (Q5): A.** All 17 scenarios, three tries each: 51 tries, about $6.50 and 25 minutes in parallel. It runs after the fixes from Q1 and the long run. The person approved this spend in the grill.
- **A failed try (Q14): A.** Fix the cause, rerun all three tries of that scenario, and show the final run in the table. The README links to the design doc, which records every earlier failure and its fix.
- **Next extension, if time is left after reliability (Q6): A.** Back a rule with a check (see Q15). It must get a shot in the video: a `git commit` that the check stops, inside shot 8.

**The video**
- **Tools (Q3): Clipchamp for the edit,** with OBS Studio to record (Q10). The person asked for a guide to what to record exactly, and how to edit it in Clipchamp. That's `docs/video-guide.md`, next to `docs/demo-script.md`; the person clicks through the edit themselves.
- **Voice and text (Q9): C, both.** A voice-over reading each shot's line, plus Clipchamp's auto captions from it, burned in.
- **Recording (Q10): A.** OBS Studio, one continuous recording of the whole take at 1920x1080 and 30 fps. Before each shot, the right pane runs a banner (`echo === SHOT 4 ===`) that's cut out in the edit.
- **Title and end (Q11): B, real screens.**
  - **Shot 1** opens on the GitHub repo page.
  - **Shot 9** ends on the README's install section, with a short text overlay.
- **Microphone (Q16): A.** A headset or USB mic, recorded in Clipchamp's voice-over recorder, in a small room with soft things around.
- **When to record (Q17): once.** The person's words: "Whenever we are done with the fixes and new extensions. If we can do it before Tuesday then it's fine."
  - Rehearse with `claude -p` the evening before, as on 5 Dec.
  - Shots 1 and 9 show only the GitHub page, so they can be recorded on their own after the repo turns public on Tuesday evening, and dropped into the edit.
  - There's no practice take, so the video guide starts with a five-minute OBS and Clipchamp dry run on a throwaway clip.

## Verified facts

**What veturo-app covers, and what it doesn't**
- **Covers:** one React and Supabase app, npm, an 83-line CLAUDE.md, base branch `master`, and `.claude/` ignored by git.
- **Doesn't cover:**
  - a project with no CLAUDE.md;
  - nested CLAUDE.md files;
  - other stacks;
  - a `main` base branch with a remote;
  - a big repo;
  - the long run.

**What the plugin's checks know about**
- **The stale check** reads only `package.json` scripts and `Makefile` targets. A Python `pyproject.toml` script, a `justfile` recipe or a Cargo alias that disappears goes unnoticed (`solution/nsit/stale.py`).
- **The contradiction check's lockfile evidence** covers `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock` and `uv.lock` (`solution/nsit/tidy.py`).
- **Main-branch detection** knows `main` and `master` (`solution/nsit/ending.py`).
- **Hook timeouts:** each hook has 10 seconds, or 15 for SessionStart, in `solution/hooks/hooks.json`. Claude Code drops a timed-out hook's output.

**Earlier runs and their cost**
- **Cost per try:** the earlier three-try run of eight scenarios cost $3.00 for 24 tries, about $0.125 a try.
- **Those eight passed 24 of 24 on older code.** Since then, jobs 2 and 5 and both extensions changed SessionStart, PostToolUse, PostToolUseFailure and Stop. The other nine scenarios have had one try each.
- **The demo rehearsal** on 5 Dec ran all nine shots of `docs/demo-script.md` in order for $0.60.

## Risks

- **Time.** The work runs from Saturday to Monday: the long run, two new repos, fixes, `guard.py`, a three-try run and a video. A strict long run (Q13) may turn up fixes that eat Monday. If it does, the extension (Q6) is the first thing to drop, since it only matters in a tie.
- **Usage.** About $12 to $13 in all:

  | Run | Cost |
  |---|---|
  | long run | $3 to $4 |
  | new repos | about $1.50 |
  | three-try run | about $6.50 |
  | rehearsal before recording | $0.60 |
  | the take itself | about $0.60 |

  Each fix that needs a rerun adds about $0.40 per scenario.
- **The public repos bring their own surprises:** a huge install step, odd layouts, or their own Claude settings. They're read only through `claude -p` with the runner's allowlist, and nothing is installed or pushed.
- **`guard.py` false alarms.** A pattern written for Bash commands can match ordinary code in a diff, so only path and literal content patterns are checked, and the rest are listed as skipped. On a project that ignores `.claude/`, the script stays local.
- **First-time video tools.** OBS and Clipchamp are new to the person. The guide's dry run comes first.
- **Shots 1 and 9 depend on the repo being public.** Recorded while signed in to a private repo, they could show private details. That's why they're recorded after Tuesday's switch.
- **What Claude says on camera can change after any fix.** That's why there's a rehearsal the evening before recording.

## Deferred

None. Every question was answered.

## Open threads

- **The replay extension** (Q6, option B) was rejected for now, not deferred. It returns only if `guard.py` is done and the testing found nothing to fix. It would need to be opt-in, and the README would have to explain its model calls.
- **Whether `nsit` should warn on a project that ignores `.claude/`** is still open from the design doc. It matters more now, since `guard.py` lives there.
- **The organisers' practice kit** may still change. Check #hackathon-2026 before recording.

## Order of work

1. **Saturday:** write and run the long run (Q4, Q12, Q13), and fix what it shows.
2. **Sunday:**
   - make the six scenarios project-agnostic and run them on the two new repos (Q7, Q8);
   - the big-repo timing check;
   - fix what they show.
3. **Monday:**
   - `guard.py` and `nsit guard --install` (Q15), with its shot added to the demo script;
   - the three-try run of all 17 (Q5, Q14) and the README table;
   - in the evening, the `claude -p` rehearsal, then the recording (Q17).
4. **Tuesday:**
   - edit in Clipchamp and record the voice-over;
   - make the repo public in the evening;
   - record shots 1 and 9 and drop them in;
   - upload, and test the install from a fresh clone.
5. **Wednesday before 09:00 CET:** submit.
