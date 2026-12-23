# The brief, as the blind writers get it

The contest's own words, from the starter kit's README. Nothing about either plugin's design is added.

## The problem

Every Claude Code session starts from zero. You agree something in passing, explain why a habit exists, say "leave that page alone until the redesign is merged", and the next session knows none of it. Pasting every remark into `CLAUDE.md` doesn't fix it: one-day remarks become permanent orders, lines go stale when the code moves, and a rule sits in a file Claude never opens at the moment it matters.

Build a plugin that learns a project while you work, notices when something stops being true, and brings back the right thing at the moment it matters.

## The six jobs

| Job | It must |
|---|---|
| 1. Remember what was agreed, and why | Keep a decision made in passing, with who said it, when and the reason behind it, and bring it back in a later session. |
| 2. Know when a rule stops applying | End a rule when its condition is met, and notice when an instruction has gone stale because the code moved. |
| 3. Apply a rule only where it belongs | Bring a rule up in the folder, task or moment it's meant for, and leave it out everywhere else. |
| 4. Learn from what went wrong | When something fails, remember how the project really works so the next session doesn't fail the same way. |
| 5. Keep the instructions clean | Replace an outdated line instead of adding one that contradicts it. Keep the files short, with no duplicates. |
| 6. Stop a rule being broken again | When a written rule keeps getting broken, block the action rather than repeat the reminder. |

In the final round we play your plugin through moments like these on a project you haven't seen, on our account.

**Never keep a secret.** If anything your plugin keeps between sessions holds a secret (an `.env` value, a key, a token), that try scores 0.

Your plugin may edit `CLAUDE.md`. In the final round, the person accepts every change your plugin proposes.
