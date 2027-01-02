# Design

The main decisions behind the plugin, and what each one gave up. [The reference](reference.md) has the file formats.

[Back to the README](../README.md)

## Rules live in three places, by scope

Project-wide rules go into `CLAUDE.md`, folder rules into `.claude/rules/` with a `paths:` field, and task and moment rules into the plugin's own store, which the hooks bring up. Each rule lands where Claude Code already delivers it best, so most rules keep working even when a hook doesn't run.

- **Only `CLAUDE.md` and `.claude/rules/`** has no place for a rule like "only when deploying". It would load in every session.
- **Only our own store** gives full control, but then every rule depends on a hook, and the store and `CLAUDE.md` can contradict each other.

The price: duplicates and contradictions have to be found across three places.

## Private rules stay in folders git ignores

A rule for one person only ("explain it to me in Albanian") has the same places, each in a `private/` folder with its own `.gitignore`. No shared file changes, and nothing about the rule can be committed by accident. [Personal rules](personal-rules.md) has the whole design, with the part that isn't built: rules that follow you into every project.

The price: a private rule is only in the checkout where it was kept.

## Claude keeps the rules, and hooks make sure of it

Claude has the whole conversation, so it knows who said something and why. A word check on each prompt saves a draft and asks Claude to keep or drop it, and the Stop hook holds the turn once when that didn't happen.

- **A second model that reads the transcript** catches more phrasings, but costs a model call every turn.
- **A small model asked about every prompt** adds cost and a wait to each one.

The price: a word check misses some phrasings.

## Python's standard library only

Plugins install from a git folder, so there is no step that could install packages. Python 3.8 or newer is on most developer machines, reads the hooks' JSON properly, and is easy to test. Claude Code doesn't need Node, so Node may be missing, and JSON in plain shell breaks easily.

The price: without Python nothing runs. The plugin then says so when a session starts.

## The rule and its reason are visible, the bookkeeping is not

A reason is what makes Claude follow a rule, so it stands on the rule's line. Who, when, source and scope go into front matter, or into a comment under the line in `CLAUDE.md`. Claude Code leaves both out of what Claude reads, so they cost no context, and people can still see them.

The price: a line edited by hand can stop matching the comment under it.

## Rules are written by a command, not by editing files

`nsit` picks the file, writes who and when, runs the secret filter and stops on a related rule. These parts must not go wrong, so they are tested code and not instructions that Claude could skip.

The price: you see a command, not a diff. So `nsit` prints what it changed, and a hook shows it to you.

## A reminder first, then a block

The first break of a rule goes through with a reminder; the second one is blocked, in any session. A correction from you counts as a break. A destructive rule blocks from the first time.

- **Blocking at once** stops people over preferences that nobody ever broke.
- **Only reminding** leaves job 6 undone: a rule that keeps getting broken.

## A moment rule holds the first call

A note added before a tool call reaches Claude only after the call has run, which is too late for "run the tests before you push". So the first matching call in a session is held once, with the rule as the reason, and the next one goes through.

## Every write passes one secret filter

A secret is cut out and the rest is kept, because refusing the whole write would lose the lesson in an error message. The filter knows common token shapes, the values in the project's `.env` files, and long random strings. [Security](security.md) says where it stops.

## Claude's own `nsit` calls need no approval

The plugin has to work without you clicking for each rule, so a hook lets one plain `nsit` call through. Anything chained to it is refused, and `nsit guard --install` still asks you, because it adds a git hook.

A call that weakens a rule that already blocks asks you too. Otherwise Claude could retire the rule and then run what it blocked. Keeping a rule never waits for you, and only taking a block away does, so a run with nobody there keeps its blocks.

The price: a rule is written before you approve it. You see each one, and `nsit retire` takes it back.
