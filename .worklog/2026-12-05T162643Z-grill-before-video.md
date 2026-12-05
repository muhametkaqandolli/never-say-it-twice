# Grill before the video: wider testing, standing out, the video

## Their words

> /grill-with-ui Before recording the video I am curious and hence are the questions:
>
> 1. Does this veturo-app cover all use cases? If not, then is it a good idea to test this plugin against bigger open-source apps?
> 2. I would like to assume that many other candidates will do the plugin similar way like us. So, what can we do something outstanding that will make the difference, so we can take the first place?
> 3. Also I am assuming that except plugin performance, the video presentation plays a big role. Since it is my first time making a plugin presentation. I need your help telling me how to make it, then edit it and all the other stuff that make it look like a pro.

Then, sent from the grill page, in this order:

1. Q2: accepted A
2. Q1: accepted B
3. Q3: "Can you guide me what to record exactly? And then edit (use Clipchamp) for me to edit the video?"
4. Q4: accepted A
5. Q5: accepted A
6. Q6: accepted A
7. Q8: accepted A, B, C, D, E, F
8. Q7: accepted C
9. Q9: accepted C; Q10: accepted A; Q11: accepted B
10. Q13: accepted A; Q12: accepted A
11. Q14: accepted A
12. Q15: accepted B
13. Q16: accepted A
14. Q17: "Whenever we are done with the fixes and new extensions. If we can do it before Tuesday then it's fine."
15. Finish

## What I did

- **I ran the grill on a local browser page:** 17 questions over the page. Each had options rated on impact, time, risk and usage cost, plus my recommendation. I answered the threads, and they answered every question there.
- **Before asking, I read the plugin's code** to see what veturo-app doesn't test:
  - the stale check reads only package.json scripts and Makefile targets;
  - the lockfile evidence covers five lockfiles;
  - main-branch detection knows `main` and `master`;
  - the hook timeouts.
- **I wrote the decisions to `docs/hand-in-strategy-design.md`.** What they decided:
  - reliability first: a scripted long run of about 20 sessions on veturo-app, with a strict pass bar and a judge-style check of the kept rules;
  - six scenarios made project-agnostic, run on a Python repo with no CLAUDE.md and a pnpm monorepo with nested CLAUDE.md files;
  - a hook timing check on one big repo;
  - one new extension, a generated `guard.py` pre-commit check;
  - a three-try run of all 17 scenarios, with its table in the README;
  - the video recorded once in OBS, edited in Clipchamp with a voice-over and captions, opening and closing on the real GitHub page.
- **I wrote `docs/video-guide.md`,** the recording and Clipchamp guide they asked for in Q3:
  - the OBS settings;
  - the terminal setup;
  - a five-minute dry run;
  - how to do the take;
  - each edit step in Clipchamp;
  - a cut list per shot;
  - a privacy check and the upload.
- **I checked the Clipchamp and OBS features the guide uses** with web searches against Microsoft's and OBS's help pages: speed up to 16x, voice recorder, noise suppression, auto captions, keyboard shortcuts, Hybrid MP4. Clipchamp has no animated zoom, so the guide uses jump zooms.
- **I linked the guide from `docs/demo-script.md`.**
- **I closed the grill:** marked it finished, stopped the page's listener, and stopped its local server.
- **No usage was spent on Claude runs, and nothing is committed.**

## Files changed

- docs/hand-in-strategy-design.md (new)
- docs/video-guide.md (new)
- docs/demo-script.md

## Where it stands

The grill is done and the plan is written down; nothing is committed. Waiting for them:
- the go-ahead to start Saturday's long run;
- approval to commit these docs.
