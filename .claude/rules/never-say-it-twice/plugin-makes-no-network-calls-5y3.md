---
paths:
  - "solution/nsit/**"
nsit-id: "plugin-makes-no-network-calls-5y3"
who: "muhametkaqandolli"
when: "2026-12-23T15:07Z"
source: "file: README.md, how it works"
enforced: "Edit adding a line matching /^\\s*(?:import|from)\\s+(?:socket|ssl|ftplib|smtplib|http|urllib\\.request|xmlrpc|requests|httpx|aiohttp|urllib3|anthropic|openai)\\b|^\\s*from\\s+urllib\\s+import\\s+.*\\brequest\\b/ in paths matching /^solution/nsit/.*\\.py$/: reminds on a break (0 so far); blocks from the second"
status: "active"
---

The plugin makes no network calls and no model calls.

Why: the README promises it, and a hook has to be quick and private.
