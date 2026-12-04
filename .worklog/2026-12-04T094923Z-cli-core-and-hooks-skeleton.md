**Their words:**

> Yes, start

**What I did:**

- I started Friday's foundation from the design doc.
- I added `.gitattributes` so every text file stays LF, and a `.gitignore` for Python caches.
- I set the marketplace owner to their GitHub handle (`gh` says it is `muhametkaqandolli`) and gave both manifests a real description.
- I re-checked out the kit's own unchanged files so they have LF endings. Before that, `./check` could not run in Linux.
- I drafted the question for the organisers (where the practice app is, and whether the scoring machine has python3). They post it; I sent nothing.
- I wrote the rule CLI in `solution/nsit/` (Python 3.8+, standard library only). It has:
  - `add`, `replace`, `retire`, `similar`, `break`, `enforce`, `adopt`, `list`, `show`, and `--dry-run`;
  - three places a rule can go: a CLAUDE.md line with a block comment holding who, when and source; a `.claude/rules/never-say-it-twice/` file with `paths:`; a store file with trigger words and tool patterns;
  - the index and the archive under `.claude/never-say-it-twice/`;
  - a secret filter on every write: token shapes, secret-named values, `.env` values, random-looking strings;
  - a similar-rule check that stops an `add` until Claude replaces the old rule or forces it;
  - a before-and-after printout.
- `replace FILE:LINE` swaps a line a person wrote in place. With `--paths` it moves the line into a folder rule instead.
- `break` on a person's line first gives it an id, taking who and when from git blame. The second break turns blocking on.
- I added the hooks skeleton: `hooks/hooks.json` in exec form calling `bin/nsit-hook`. That script warns once, at session start, when python3 is missing, and never blocks. Every handler is a safe no-op for now.
- I wrote 43 unit tests. Planted secrets are built at runtime, so `./check` finds none in the test files.
- All 43 tests pass in WSL Ubuntu with Python 3.10. On Windows Python, 40 pass and 3 Linux-only tests are skipped. The code also parses as Python 3.8.
- `./check` in WSL first flagged a code comment in the filter as a secret. I reworded the comment; the secrets check now passes.
- Still left in `./check`:
  - README is still the brief (that's Tuesday's job);
  - the plugin can't be validated until the Claude Code CLI is installed in WSL;
  - nothing is committed yet;
  - a WARN on my first log entry, which quotes the clone URL `git@github.com:…`. It reads as an email to the check, and I may not edit earlier entries.

**Files changed:** `.gitattributes`, `.gitignore`, `.claude-plugin/marketplace.json`, `solution/.claude-plugin/plugin.json`, `solution/nsit/` (`__init__.py`, `__main__.py`, `cli.py`, `hooks.py`, `places.py`, `redact.py`, `rules.py`, `similar.py`, `util.py`), `solution/hooks/hooks.json`, `solution/bin/nsit`, `solution/bin/nsit-hook`, `tests/` (`__init__.py`, `helpers.py`, `test_cli.py`, `test_hooks.py`, `test_redact.py`, `test_similar.py`); line endings only on the kit's `CLAUDE.md`, `README.md`, `check`, `try-plugin`, `.claude/settings.json` and `.worklog/README.md`; this log entry.

**Where it stands:** the CLI core and hooks skeleton are done and tested, and nothing is committed. Waiting for them on three things:
- whether to commit and create the private GitHub repo;
- installing the Claude Code CLI in WSL, which the plugin check and the `claude -p` spike need;
- posting the organiser question.
