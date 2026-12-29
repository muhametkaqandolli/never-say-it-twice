# Review of the project for bugs

**Their words:**

- `/reload-plugins`
- Sent by the robots plugin's Review button: "I pressed Review in the Robots pane: review this project (never-say-it-twice) for "bugs". Use the skill robots:review-project with the argument bugs. If this session doesn't have it, read [removed]/skills/review-project/SKILL.md and follow it. It only adds up to 10 to-dos to the board and changes no code."

**What I did:**

- I read the board and most of the plugin's code, and tried the suspected bugs in throwaway projects outside the repo.
- I added the ten I could reproduce to the board as #244 to #253. I changed no code.
- I did not run the test suite. The CI run on main after pull request 19 had passed.
- I did not review redact.py, spoken.py, general.py, pwsh.py or the second half of draft.py.

**Files changed:** none, apart from this entry.

**Where it stands:** the review is done. The ten to-dos wait for them to pick.
