**Their words:**

> The response to our question is this:
>
> I am currently clarifying the practice kit and will get back to you with more details on it.
>
> Supposedly, you build a plugin on an actual repo you own so it can produce useful features in your setup. However, there must be no client code in the submission and demo video :slightly_smiling_face:
>
> So if you have a project you maintain and comfortable to showcase plugin on it, best to use it.

> [answer to my question on which of their repos the demo should use: "veturo-app works, what about kp-legal?"]
> [answer to my question on whether the practice runs should use the same project: "Yes, same project (Recommended)"]

**What I did:**

- I read the organisers' answer as a change to Q19. They had chosen a cloned public repo; the organisers prefer a project they own, with no client code in the submission or the video.
- I listed their local repos and checked the ones on their own GitHub that have real history: `veturo-app`, `learn-python-app` and `learn-italian-app`. For each I looked at the folders, package scripts, tests and whether it has a CLAUDE.md.
- I asked which to use and recommended `veturo-app`. It is React and Supabase, has a migrations folder, package scripts, and its own 83-line CLAUDE.md, which lets the demo show work on lines a person wrote.
- Their steer:
  - they confirmed `veturo-app` works and asked about `kp-legal` instead;
  - they chose to use the same project for the practice runs too (my recommendation).
- I answered that `kp-legal` is client work, so the organisers' rule keeps it out of the submission, the video and this log. They can still use the plugin on it privately.
- I updated the design doc:
  - Q19 and Q21 now say `veturo-app` for both the runs and the video;
  - the runner uses a throwaway clone, so their real checkout is never touched;
  - client projects stay out;
  - a new step checks `veturo-app` for client code and committed keys before any run or recording;
  - the practice-kit risk now says the organisers are still clarifying it.
- I left the client's name out of the doc.

**Files changed:** `docs/never-say-it-twice-design.md`, plus this log entry. Neither is committed.

**Where it stands:** done, unless they own `kp-legal` outright and it holds no client code. Then it's their call to reopen. Saturday starts with the `veturo-app` check, then jobs 1 and 6.
