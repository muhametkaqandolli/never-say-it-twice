**Their words:**

> [grill page send #12: pressed Finish grill]

**What I did:**

- I wrote the design doc to `docs/never-say-it-twice-design.md`. It holds:
  - a summary and the terms;
  - why, from the brief and their goal;
  - the eight locked decisions, each with a ratings table and why the other options lost: storage split by scope, in-session capture, Python 3, the rule format, the plugin CLI, escalating blocks, triggers, and the secret filter;
  - the thirteen routine choices;
  - the facts I verified on this machine and in the docs;
  - risks, open threads, and a day-by-day plan from today to Wed 9 Dec, 09:00 CET, saying who does each step.
- The doc follows their two picks against my recommendation: the repo stays private until Tuesday evening, and we test and demo on a cloned public repo. Both carry the risks and steps they need.
- I checked the doc for emails and personal paths (none), marked the grill finished, and stopped the page server.

**Files changed:** `docs/never-say-it-twice-design.md` (new), plus this log entry.

**Where it stands:** the plan is done; nothing is built or committed yet. Next is Friday's setup: they install the Claude Code CLI in WSL Ubuntu and post the organiser question, and I add `.gitattributes` and start the CLI.
