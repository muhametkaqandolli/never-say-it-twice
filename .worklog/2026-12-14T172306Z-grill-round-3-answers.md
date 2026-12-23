**Their words:**

No typed message. On the question page they answered round 3:

- run the winner's plugin in Ubuntu, on throwaway copies, after I have read every file that runs (my pick);
- go further with Windows support, one file per rule and a shorter README. I had suggested other languages instead of one file per rule; they left languages out;
- the hand-in check works only in projects that have a limits file (my pick).

**What I did:**

- I read how our rules are stored and numbered, and found that two branches adding a rule would get the same number.
- I found that our hooks don't look at the PowerShell tool at all.
- I ran the unit tests on Windows: 342 run, 3 fail, 4 skipped. The three failures are the known ones about paths with backslashes.
- I published round 4: how to name rules, how far Windows support goes, and how much usage the comparison may cost.
- I changed no plugin code.

**Files changed:** only this entry.

**Where it stands:** waiting for their answers to the three questions of round 4.
