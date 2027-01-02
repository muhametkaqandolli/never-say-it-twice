# never-say-it-twice

[![tests](https://github.com/muhametkaqandolli/never-say-it-twice/actions/workflows/tests.yml/badge.svg)](https://github.com/muhametkaqandolli/never-say-it-twice/actions/workflows/tests.yml)

A Claude Code plugin that learns your project while you work, so you never have to say a rule twice.

**Demo video (3 min):** [youtu.be/TMcpqMkV5S0](https://youtu.be/TMcpqMkV5S0). The sessions in it are real Claude Code recordings; the presenter and the voice are AI.

<a href="https://youtu.be/TMcpqMkV5S0"><img src="docs/demo-thumbnail.png" alt="Watch the demo video" width="480"></a>

Say it once in passing ("never run `supabase db reset`, it wipes the shared database") and the plugin keeps it as a **rule**: the rule, why, who said it, when, the words it came from, and where it applies. Then it:

1. brings the rule back in later sessions, with its reason;
2. ends the rule when its condition is met, and notices an instruction that went stale because the code moved;
3. brings a rule up only in the folder, task or moment it's meant for;
4. turns a failed command into "use X, not Y" once Claude finds what works;
5. replaces an outdated line instead of adding one that contradicts it, and flags duplicates;
6. blocks the action when a rule keeps getting broken, instead of reminding again.

It makes **no model calls and no network calls**: plain Python (standard library only) and local, read-only `git`.

## Install

You need Claude Code 2.1.271 or newer, **Python 3.8 or newer** (`python3`, `python` or `py -3`) and **git**, on macOS, Linux or Windows. On Windows a rule holds in both the Bash and the PowerShell tool. There's nothing to install with pip. Without Python, the plugin says so when a session starts and blocks nothing.

In Claude Code:

```
/plugin install never-say-it-twice --marketplace muhametkaqandolli/never-say-it-twice
```

Then start a new session; there's nothing you have to set up. One setting is yours to change, in `/config`: whether the plugin keeps a rule **at once** (the default), **asks for text you didn't type**, or **always asks**. In a run with nobody to answer, a rule that asks isn't kept.

**To get updates,** turn on auto-update for `never-say-it-twice` once, under `/plugin`, **Marketplaces**: Claude Code leaves it off for most marketplaces. Or update by hand in a terminal, and then start a new session:

```
claude plugin update never-say-it-twice@never-say-it-twice
```

To try it from a clone of this repo without installing it, run `./try-plugin ~/some-project`.

## How it works

Claude keeps the rules itself, because it has the whole conversation. It uses a small command, `nsit`, that the plugin puts on Claude's PATH.

- **A word check on each prompt** looks for "always", "never", "from now on", "I told you" and the like, and for conventions said plainly ("forms validate on blur"). It saves the words as a draft at once, so the rule doesn't depend on Claude noticing it. Claude then completes the draft or drops it. There's no model call.
- **`nsit` does the bookkeeping that must not go wrong.** It picks the file from the scope, writes who, when and the source, and removes anything that looks like a secret. It also stops on a related rule, so Claude replaces the old one instead of adding a second.
- **The hooks** bring a rule up where it belongs, end it and block it, and hold the turn once when something should have been kept.

Each rule goes where Claude Code delivers it best:

| Scope | Where it goes | When Claude sees it |
|---|---|---|
| Project-wide | `CLAUDE.md`, under `## Agreed rules` (with only an `AGENTS.md`: a file in `.claude/rules/`) | every session |
| A folder (`--paths`) | `.claude/rules/never-say-it-twice/<id>.md` | when it works with a matching file |
| A task (`--words release`) | the plugin's store | with a prompt that uses one of the words |
| A moment (`--on 'Bash:git push'`) | the plugin's store | right before a matching tool call |

## What you'll see

A project-wide rule in `CLAUDE.md`. Claude Code strips the comment before Claude reads the file, so the bookkeeping costs no context:

```markdown
## Agreed rules

- Never run supabase db reset. Why: it wipes the shared dev database.
<!-- nsit:k4f | who: Sam | when: 2026-12-04T20:45Z | source: the person's words (nsit show k4f) | applies: the whole project, in every session | enforced: Bash matching /supabase\s+db\s+reset/: blocked since 2026-12-04T20:45Z (blocks from the first time) -->
```

When Claude keeps a rule, a message tells you what changed. When Claude tries to break a rule again, the call is blocked with the rule and its reason.

## What it writes, and where

Everything stays inside your project:

- `CLAUDE.md`: project-wide rules.
- `.claude/rules/never-say-it-twice/`: folder rules, one file each.
- `.claude/never-say-it-twice/`: one record per rule (`records/<id>.json`), task and moment rules (`store/`), ended rules with when and why (`archive.md`), and the commit check (`guard.py`). Commit it with your code.
- `.claude/never-say-it-twice/.state/`: this machine's session state. Its own `.gitignore` keeps it out of git.

Each rule has its own file and an id like `no-db-reset-k4f`, so two people can keep rules on their own branches and merge without a conflict. [The reference](docs/reference.md) shows every file's format.

## Commands you might run

Claude runs `nsit`, and you can too, from anywhere in the project:

| Command | What it does |
|---|---|
| `nsit list`, `nsit show <id>` | the rules, or one rule in full |
| `nsit retire <id> --reason '...'` | end a rule; it moves to the archive |
| `nsit restore <id>` | bring a retired rule back as it was |
| `nsit check` | what session start checks: ended rules, stale lines, contradictions, duplicates |
| `nsit report --out docs/rules.md` | every rule as one page, for the team |
| `nsit guard --install` | a pre-commit check that holds the rules without Claude, in CI too |

[The reference](docs/reference.md#the-nsit-command) has every command.

## Safety

- **Secrets stay out.** Everything the plugin writes passes a filter first. Values from `.env`, known token shapes, a password said in words or passed in a command, and long random-looking strings become `[secret removed]`.
- **It stays in your project.** It calls no model and no network.
- **You see every rule.** By default Claude keeps rules without asking you first, so its plain `nsit` calls run without a permission prompt. Each call shows the rule in full, the hook then tells you what changed, and `nsit retire` takes the rule back. Once a rule blocks, a call that weakens it asks you first. An `nsit` call chained to another command is refused.
- **A failing hook never stops your work.** It lets the call through.

[Security](docs/security.md) has the details, and where they stop.

## Limits

- The word check misses some phrasings. Holding the turn at the end softens that, but doesn't remove it.
- The first break of a rule that isn't destructive goes through, with a reminder. Blocking starts at the second.
- Text Claude reads (a file, an issue, a web page) can get a rule kept. Every rule shows the words it came from, and `nsit retire` takes it back. The `ask for text I did not type` setting asks you first.
- A secret said in an unusual way can still slip past the filter.
- A block is only as good as its pattern. A command inside a script file, or built while it runs, isn't caught.

[All limits](docs/limits.md).

## How it was tested

- **Unit tests** run in CI on Linux, macOS and Windows for every change.
- **22 live scenarios** play each job through real `claude -p` sessions on a clone of a real React and Supabase app. In the last full run (9 December 2026), Sonnet passed 66 of 66 tries and Haiku 65 of 66.
- **A blind comparison** with Precedent, a plugin for the same jobs, and with no plugin. Agents that never saw our code wrote the scenarios. On Haiku, ours passed **18 of 32** tries, Precedent 13 and no plugin 7. Ours won four jobs, tied one and lost one.

[How it was tested](docs/testing.md) has every score and what each miss was. [The six jobs in detail](docs/jobs.md) has what each job does, and [Design](docs/design.md) why it works this way.

## In this repo

```
solution/          the plugin: hooks, the nsit command (Python), the keep-rules skill
.claude-plugin/    the marketplace entry that installs solution/
tests/             unit tests
scenarios/         live scenarios run through claude -p
docs/              the details: jobs, reference, security, limits, tests, design
try-plugin         tries the plugin on another project
check              looks for secrets and validates the plugin
.claude/           the rules this repo keeps about its own code, with this plugin
.githooks/         the pre-commit hook
```

**To change the code here,** turn the pre-commit hook on once: `git config core.hooksPath .githooks`. Each commit then gets a secret scan, a check against this repo's own rules and, for a code change, the quick tests (about 10 seconds). CI runs the full suite on each pull request. Before a pull request is merged, `/code-review <number> --comment` in Claude Code writes its review on it.

## License

MIT: see [LICENSE](LICENSE). It doesn't cover `scenarios/h2h/brief.md`, which quotes the brief of the contest this plugin was first built for.
