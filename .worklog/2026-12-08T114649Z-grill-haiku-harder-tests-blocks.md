# Grill started: Haiku at 100%, harder tests, smarter blocks, new video

## Their words

> /grill-with-ui 1. You are saying Sonnet passed 54 of 54 and Haiku 52 of 54. I want Haiku to be perfect too when using my plugin.
> 2. Also I want the long run to be perfect 100% when using weaker models (not opus).
>    1. Of course we do not know their test cases, but I want us to cover not only simple ones. If you have harder scenarios to test the plugin to, I think it would be better.
> 3. If we can implement smarter blocks now, then plan and implement it so we have better chances.
>    1. Also for chained commands, I think if we fix this Haiku will perform better.
>    2. After we fix all the feature or add another extension, we will make another video that covers all shots with those points that make it look more professional like:
>       1.
>
> a label on every shot (job and name), already planned;
>       2. a short caption that says what just happened;
>       3. a zoom on the key line in each shot;
>       4. dead time cut down, with results kept whole;
>       5. a clean title card and end card;

## What I did

- I read how blocks work now (`solution/nsit/enforce.py`): a rule's pattern is a regex searched across the raw command. A chain doesn't escape it, but text that is only data (a commit message, an echo, a grep pattern) can cause a wrong stop, and quoting tricks or a `^` anchor can miss.
- I read Haiku's two failed tries in the 08:24Z run:
  - In learn-from-failure session 2, Haiku chained `git log main..HEAD` after the master one, and it failed.
  - In contradiction-at-start, Haiku waited for a go-ahead before retiring the `yarn` line.
- I started a grill-with-ui interview in the browser. Round 1 has three questions:
  - when the code freezes and what's cut if a change isn't ready;
  - what smarter blocks should mean;
  - how to handle a failure hidden by a chained `; echo`.
- The design doc will be `docs/haiku-hard-tests-smarter-blocks-design.md`.
- I changed no plugin code.

## Files changed

- .worklog/2026-12-08T114649Z-grill-haiku-harder-tests-blocks.md

## Where it stands

Waiting for them to answer round 1 on the grill page.
