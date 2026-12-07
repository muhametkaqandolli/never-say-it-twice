**Their words:**

> I got the answer: "May actually be haiku to sonnet, depending on the task complexity"

**What I did:**

- I checked whether the plugin was ever tested on Haiku. No scenario run was: every saved run used Sonnet. Only an early hook spike on 4 Dec ran on Haiku. The keep-rules skill Claude reads is about 1,700 words.
- I told them what the answer changes. The hooks behave the same on any model: blocking, ending rules, bringing rules up and the secret filter. What depends on the model is the judgement: noticing a rule said in passing, filling in why, scope and end, answering the Stop hook's hold, judging an end in words, and keeping a lesson from a failure. A smaller model is likelier to miss those. So the planned Opus tries (Q14) no longer matter, and Haiku tries do.
- I recommended running all 17 scenarios once on Haiku now, which is cheap, to learn whether Tuesday needs Haiku hardening (a shorter skill, hook notes that give the exact command).

**Files changed:** none besides this log entry (not committed yet).

**Where it stands:** waiting for them: whether to run the 17 scenarios on Haiku now.
