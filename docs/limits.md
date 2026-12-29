# Limits

What the plugin does not do, or does only partly. The README lists the main ones.

[Back to the README](../README.md)

- The word check misses some phrasings. On 50 plainly said conventions written by an agent that never saw our code, and not read by us, it caught 42. It also drafted 5 of 50 ordinary prompts there. Claude then drops the draft, at the cost of one extra step.
- An old line that shares no word with what replaces it ("Put styles in CSS modules" and "from now on we use Tailwind") is not named. The note then only asks Claude to look for one.
- The first break of a non-destructive rule still goes through, with a reminder.
- A moved file is held only when an instruction names it and the scan found the move. A path built inside a script (`python build.py`) is not seen.
- Claude keeps a rule without asking you first. Each one is in the transcript, and `nsit retire` removes one you don't want.
- nsit writes only UTF-8. A CLAUDE.md saved in another encoding (Latin-1, UTF-16) is left as it is: `nsit` says so, exits with 2 and changes nothing until the file is saved as UTF-8. The hooks still count and block breaks of a rule in it, but a rule in it whose end has come stays there until then.
- The commit check is shared only if `.claude/` is committed. On a project whose git ignores `.claude/`, the script stays on the machine that wrote it, and `nsit guard` says so.
- The commit check skips rules whose pattern is for commands. A path rule stops every commit touching its files, including a legitimate regeneration (`npx shadcn add`). `git commit --no-verify` lets that one through.
- A content pattern isn't looked for in the files that say the rules, neither before an edit nor in a commit: `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude/rules/`, and the plugin's own files. The commit check skips the page `nsit report --out` writes too. Another text that names the words, such as a README, still counts as a break unless the rule has a path pattern.
- A secret that isn't in an `.env` file can still slip past the filter when it is said in an unusual way.
  - We measured this on prompts written by someone else, the hackathon winner's test sets. On 80 planted secrets whose text we hadn't read, the filter missed 67 before we widened it and 25 after. We then improved it with three of those four sets. On the fourth, still unread, it missed 5 of 20.
  - A password made only of ordinary words, with no quotes and no digit, is not recognised ("the password is correct horse").
- A block on a folder covers edits and the shell commands that plainly write there. A script that writes there (`python build.py`, `make`) isn't seen until the commit check, if it's installed.
- A task described in words the rule didn't pick slips past a task trigger. A moment trigger on the tool call catches most of those.
- A block is only as good as its pattern. A chain, quotes, an `if` or a loop, a wrapped line, `sudo`, `timeout` or `bash -c` don't hide a command, and neither do PowerShell's aliases and cmdlets (`ri -r` is `rm -r`), `&`, backticks, `iex`, `-EncodedCommand`, `cmd /c` or `wsl`. But a script file, a shell alias, a command built or read at run time or another client isn't caught. A command the shell parser can't read (an unclosed quote) is matched as raw text.
- Each rule has its own file and an id with random letters (`no-db-reset-k4f`), so rules kept, changed or retired on two branches merge without a conflict. Two things still can clash: lines two people add at the same spot in CLAUDE.md, and two edits to the same rule. A rule file left with conflict markers is named in the error; until it is fixed, `nsit` refuses to write, the hooks do nothing, and the commit check stops every commit. Projects from before keep their `r1`, `r2` ids, and their old `index.json` is converted, with a copy kept, the first time the plugin runs there.
- Who kept a rule, when and the source sit in the comment under it, and Claude Code strips that comment before Claude reads CLAUDE.md, so Claude sees them only when it runs `nsit show`. When someone else asked for the rule, its text now ends with their name ("Asked by Dana, finance."). That was missing in the final head-to-head and lost job 1 ([How it was tested](testing.md)); it hasn't been rerun since. A rule kept before this change gets the name when it is next replaced.
- The comment in CLAUDE.md names the rule by the last letters of its id only (`xe3` for `indent-spaces-js-files-xe3`), so a word search finds the rule once. A comment written before this change keeps the whole id until the rule next changes. Everyone on a project needs a version of the plugin that knows short ids: an older one doesn't find the line under them.
