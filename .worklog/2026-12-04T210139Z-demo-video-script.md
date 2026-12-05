# Demo video script

## Their words

> Draft the script

## What I did

- I wrote `docs/demo-script.md`, a shot-by-shot script for the 3-minute video on `veturo-app`:
  - nine shots with times, covering all six jobs and both extensions;
  - prompts ready to paste, all taken from scenarios that already passed live runs;
  - what to show in a second pane, a caption line per shot, and what to do if Claude refuses the overridden command on its own.
- I wrote `docs/demo.sh` to build a fresh throwaway clone for each take, on the scenarios' pinned commit with no remote:
  - It adds Ana's unmerged i18n branch, and a feature branch to work on.
  - It leaves what earlier sessions would have: a real `git log origin/master..HEAD` failure, fed to the plugin's own failure hook, and a storybook rule followed by 30 sessions in which it never came up. The script tells the viewer to say on screen that this part is set up.
  - `merge` and `move` make the two changes shot 6 needs between sessions.
- I tested it in WSL on a throwaway clone, through the real hooks and CLI, with no Claude session:
  - the setup takes about 14 seconds and leaves `git status` clean;
  - a second failure gets the "keeps failing" note, and Stop holds;
  - the merge retires an "until merged" rule at session start, with a message;
  - the move flags CLAUDE.md:59 with the `nsit update` fix;
  - `nsit add` for the shadcn rule stops on CLAUDE.md:71;
  - `nsit check` lists the unused storybook rule.
  Then I deleted the test clone.
- I added the demo script to the README's list of what's in `docs/`.

## Files changed

- docs/demo-script.md (new)
- docs/demo.sh (new)
- README.md

## Where it stands

The script is drafted and not committed. No Claude session has played the shots in this order yet; the first full take will. Recording, editing and uploading the video is up to them.
