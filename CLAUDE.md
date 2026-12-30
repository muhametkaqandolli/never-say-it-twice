# This repo

never-say-it-twice, a Claude Code plugin. The plugin is in `solution/`, its tests in `tests/`. `./try-plugin <folder>` tries it on another project, `./check` looks for secrets and validates the plugin, and `python3 -m unittest discover -s tests -t .` runs the tests.

## Agreed rules

<!-- Kept by the never-say-it-twice plugin. Each rule gives its reason; the comment under it says who said it, when, and where it came from. Change these through the plugin so the record stays true. -->

- Before a pull request is merged, review it with `/code-review <number> --comment`, so the findings are written on it. Why: a second look at each change before it reaches main, where others can read it.
<!-- nsit:before-pull-request-merged-code-b4v | who: muhametkaqandolli | when: 2026-12-23T15:07Z | source: the conversation (nsit show before-pull-request-merged-code-b4v) | applies: the whole project, in every session -->
