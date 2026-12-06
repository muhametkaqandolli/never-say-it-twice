# Interactive, not headless: what it changes

## Their words

> ok, let's postpone the video for a bit.
> It was a question in slack:
> Qestion: In “Never say it twice” should we design for headless mode? Or will this only be used in interactive mode (within Claude Code)?
> Answer: We run it the same way ./try-plugin does, in a normal Claude Code session, hence interactive. But good to use hooks and blocks that work on their own.
>
> Do we need to make any changes?

## What I did

- I read `./try-plugin`. It starts a normal interactive session in the default permission mode, with no tools allowed in advance.
- I compared that with how the plugin was tested. Every scenario, long run, other-projects run and rehearsal ran under `claude -p` with `Bash(nsit:*)` allowed in advance.
- I read Claude Code's hooks documentation: a PreToolUse hook can return `allow`, `deny`, `ask` or `defer`.
- I checked the paths that only an interactive session has:
  - compaction: rules come up again after it;
  - the session-start system message;
  - the Stop hold.
  All are handled.
- **What I found:**
  - The blocks, the retire on an end, the triggers, the failure capture, the stale and tidy checks, the Stop hold and the commit guard all work from hooks on their own.
  - The one gap: every rule the plugin keeps is written by Claude running `nsit`. In `./try-plugin`'s setup, each of those calls waits at a permission prompt.
- **My proposal:** the PreToolUse hook allows the plugin's own `nsit` calls when the command is one plain `nsit` call. Then an interactive smoke test through tmux, about $0.20. I changed nothing yet.

## Files changed

- none

## Where it stands

Waiting for them to decide whether the plugin should allow its own `nsit` calls without a prompt. That is a trade-off: the person would no longer approve each rule before it's written.
