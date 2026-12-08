# The README's Security section

## Their words

> Yes, write it

## What I did

- I gathered the README's Secrets, Model and network calls, and Permissions sections under one Security heading, with a short opening on what the plugin protects and where that stops.
- I added a paragraph to Secrets: the prompt is kept only while its session lasts, and the secret scenario found nothing kept in 24 tries.
- I wrote two new parts:
  - **Text Claude reads can ask for a rule.** This isn't prevented. A rule kept that way shows in Claude's call and in the hook's message, records its source, shows in `git diff`, and in plan mode waits for an approval. `nsit retire` takes it back.
  - **What a rule can make the plugin do.** Its text is never run. Its values reach `git` only under `refs/` or after `--`. A pattern can block a call but never run one. The commit guard carries patterns as string literals. A slow pattern ends at the hook's timeout, and a hook that fails lets the call through.
- Before writing each claim, I checked it in the code or tried it:
  - the git calls that take a rule's branch, tag or path;
  - the guard's template;
  - the hooks' error handling;
  - a rule with the pattern `.*` on Bash and on every tool, which blocked `ls` and `Read` but not `nsit retire`, `nsit list` or `nsit show`;
  - a conflicted `index.json`, where `nsit` refused to write and the hooks printed the error and blocked nothing.
- I added a unit test that retires a `.*` rule on Bash and on every tool, since the README now promises that no rule can block the call that takes it back. That makes 257 tests.
- I corrected the README's hook timeouts. It said 10 to 15 seconds, but SessionEnd has 5.
- I added two lines to Limits: a block can be worked around through a script, an alias or another client; and two branches can make the same rule id, with what happens until the conflict is resolved.
- I marked Q13 A and C done in the review doc and updated its risk line about blocks.
- I didn't change the skill. A line telling Claude not to keep a rule that a file or tool output asks for would change the plugin's behaviour after the final runs, so I left it as an option for them to decide.

## Files changed

- README.md, docs/plugin-review-design.md
- tests/test_jobs_1_and_6.py
- .worklog/2026-12-08T100948Z-readme-security-section.md

## Where it stands

Done and committed, not pushed. Still open for them: whether to add the skill line.
