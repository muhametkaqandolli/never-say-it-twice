**Their words:**

> This is the draft:
> Hi! Two questions about Never say it twice:
>
> 1. The hackathon page says the demo video should be on "the kit's practice app", but the starter kit has no practice app, and its README says "a project of your own". Which should I use, and if there is a practice app, where can I find it?
> 2. Does the scoring machine have `python3` (3.8 or newer) on PATH? My plugin's hooks are written in the Python standard library.
>
> Thanks!
> ----
> About the scoring machine python3, I think it doesn't matter as long as we put it in README file what is needed?
> Answering this after I saw this response:
> ####
> [pasted: an organiser's reply, 5 lines: the scoring run is on an isolated instance, and the starter's Submission section asks the README to say what the plugin does, how to install it and what it writes where, so they know how to run it, dependencies included]
> ####

**What I did:**

- I agreed with them: the organisers read requirements from the README, so the python3 question can come out of the Slack post. Only the practice-app question is left.
- I gave them a shorter draft with just that question. I posted nothing.
- I updated the design doc:
  - the python3 risk now names the README as the mitigation, citing the organisers' answer;
  - the open thread keeps only the practice-app question;
  - Tuesday's README plan now starts with the requirements: python3 3.8 or newer and git, on macOS or Linux, with nothing to install through pip.

**Files changed:** `docs/never-say-it-twice-design.md`, plus this log entry. Neither is committed.

**Where it stands:** done. Waiting for them to post the practice-app question. The design-doc change and the last two log entries go in the next commit.
