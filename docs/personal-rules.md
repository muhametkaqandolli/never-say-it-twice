# Personal rules

Some rules are yours and not the team's: "explain things to me in Albanian", "my test database is on port 5433". This page is the design for keeping those. The first part is built, the second is not.

[Back to the design](design.md)

## Private rules in one project (built)

`nsit add --private --rule '...'` keeps a rule for you, in this project, on this machine.

**Where it lives.** In a `private/` folder inside each of the plugin's two folders:

- `.claude/rules/never-say-it-twice/private/`: the rules Claude Code loads, project-wide ones and folder rules;
- `.claude/never-say-it-twice/private/`: the records, the task and moment rules, and an archive of their own.

Each of the two has its own `.gitignore` that ignores everything in it, itself included. So no shared file has to change, not even the project's `.gitignore`, and `git add -A` takes nothing from them.

Why not `CLAUDE.local.md` by default: creating one makes Claude Code stop reading the project's `AGENTS.md` for you. A file in `.claude/rules/` doesn't. If you have a `CLAUDE.local.md`, `--file CLAUDE.local.md` puts the rule there, and its record is private too. So is everything else `nsit` writes about a line in that file. The plugin doesn't make git ignore `CLAUDE.local.md`; it tells you when git doesn't.

**What never happens:**

- A private rule's words don't reach a shared file: not the archive, not the commit check, not `nsit report`.
- A private rule doesn't replace or end a shared one. `nsit replace <shared rule> --private` is refused.
- A rule doesn't change sides by itself. What replaces a private rule is private. To share one, retire it and add it again without `--private`.

**Which rule wins.** Claude reads both. When they say the same, the plugin suggests retiring the private one. When they contradict each other, it never suggests changing the team's rule because of yours. A block holds whichever side it is on.

**What it gives up.** A private rule is only in the checkout where it was kept: another clone or git worktree doesn't have it, and `git clean -fdx` deletes it. The commit check doesn't know it.

## Rules that follow you into every project (not built)

The same idea, one level up: `nsit add --everywhere --rule '...'`.

**Where the store lives.** In your Claude Code folder, `~/.claude` or `$CLAUDE_CONFIG_DIR`: the rules in `rules/never-say-it-twice/`, which Claude Code loads in every project, and the records, store and archive in `never-say-it-twice/`. Nothing goes into a project.

**Which rule wins.** The closer one: the project's rule, then your private one for that project, then the one that follows you. Claude Code loads your own rules before the project's but lets neither override the other, so the plugin has to say it: when a rule of yours contradicts the project's, the session starts with a note that the project's holds here. Blocks add up, since a block that quietly stops in some projects is no block.

**Never a personal rule in a team's repository:**

- `--everywhere` refuses `--file`, and every write is checked to be inside the personal store, after links are followed, as project writes are today.
- No hook chooses this place. Words like "in all my projects" make Claude suggest it, and the draft stays a draft until then.
- The project's archive, commit check and report never read the personal store.

**What only makes sense in a project stays there.** Ends that look at a repository (a merged branch, a tag, a path) and `FILE:LINE` are refused. A date or an end in words works.

**To decide before building it:**

- It would be the first time the plugin writes outside the project. Should each such call ask you first? We would say yes: it is rare, and a wrong one is in the way everywhere.
- Two sessions in two projects may write at once, so the store needs its own lock.
- Removing the plugin leaves the files in `~/.claude/rules/`, and they keep loading. That is right for the rules, but the README has to say it.
