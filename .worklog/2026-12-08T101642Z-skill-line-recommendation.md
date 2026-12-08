# Whether to add the skill line against injected rules

## Their words

> What is the best option: "push as is" or "add it"?

## What I did

- I recommended pushing as is, and leaving the skill line until after the deadline. The reasons I gave:
  - Proxify's scoring covers the six jobs and secrets, not rules that text Claude reads asks for, so the line adds no points.
  - The line would have to exempt the plugin's own notes and lessons from failed commands. Both reach Claude as hook or tool output, just like injected text. Haiku already sometimes asks before acting on a plugin note, as in contradiction-at-start, and a "keep it only if they agree" line could make that worse in scored scenarios.
  - Sonnet's 54 of 54 and Haiku's 52 of 54 hold exactly for the code as it is. After the change, both runs would need repeating (about $6), a day before the deadline.
  - The README already says plainly that this isn't prevented, and how the person sees and undoes such a rule.
- I changed no code.

## Files changed

- .worklog/2026-12-08T101642Z-skill-line-recommendation.md

## Where it stands

Waiting for them: whether to push the two commits not yet pushed (973996c and ef20035) and this entry.
