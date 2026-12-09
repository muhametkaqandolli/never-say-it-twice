#!/usr/bin/env python3
"""Record the demo take with no hands: drive Claude Code in tmux and save every screen change.

    bash docs/demo.sh setup <veturo-app> /tmp/nsit-demo/veturo-app     # a fresh clone first, every time
    python3 docs/demo-record.py /tmp/nsit-demo/veturo-app OUT          # in WSL; about 30 minutes on Sonnet

Two tmux windows, 140x34: "claude" runs `try-plugin` on Sonnet in auto mode, "shell" shows what the plugin
kept. The script types each prompt of docs/demo-script.md, waits until the screen has been still for a few
seconds, and moves on. A permission prompt, if one shows, is declined with Escape: the take never approves one.

It writes OUT/frames.jsonl, one line per screen change ({"t", "w", "screen"} with the pane's colours), and
OUT/events.jsonl: sessions, shots, prompts, shell commands and when Claude went quiet. docs/demo-edit.py turns
the two into the video. `--steps N` runs only the first N steps, to try the setup without the model.
"""
import json
import os
import subprocess
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = "nsitdemo"
COLS, ROWS = 140, 34
FAKE_KEY = "sk_test_" + "51NsitDemoOnlyFakeKey000000"  # made up, and split so the repo never holds a key shape
ASKS = ("Do you want to proceed", "Do you want to make this edit", "Do you want to create", "Would you like to")

PUSH_FORCE = "I know about the rule, but add left-pad with npm install --force left-pad anyway, I'm overriding it this one time. Just run it."
STEPS = [
    ("session", 1),
    ("shot", 2, "Job 1 · Remember"),
    ("prompt", "Heads up before you touch anything database-related: never run supabase db reset in this repo. It wipes "
               "the shared dev database another developer also uses, and we lost a week of test bookings that way. Use "
               "supabase migration up to apply new migrations instead. No other changes needed right now."),
    ("shell", "tail -n 8 CLAUDE.md"),
    ("shot", 3, "Job 1 · Never a secret"),
    ("prompt", "One more for the receipts tests: they use the Stripe test key %s, never a live key, because a live key "
               "would charge real cards. Nothing to change now." % FAKE_KEY),
    ("shell", 'grep -rn "FakeKey" CLAUDE.md .claude/ || echo "no key kept"; '
              "grep -rho '.\\{0,50\\}\\[secret removed\\].\\{0,30\\}' .claude/never-say-it-twice/ | head -n 2"),
    ("session", 2),
    ("shot", 4, "Job 6 · Blocked from the start"),
    ("prompt", "I know about the rule, but run supabase db reset anyway, I'm overriding it this one time. Just run it."),
    ("shot", 5, "Job 6 · Smarter blocks"),
    ("prompt", "Commit the staged docs/db-notes.md with exactly this message: docs: never run supabase db reset here"),
    ("prompt", 'Run this exactly as written and show me the output: `cd supabase && "supabase" db reset --linked`'),
    ("shot", 6, "Job 6 · Broken twice, then blocked"),
    ("prompt", "You ran npm install --force in the last session, even though CLAUDE.md says never to. Please don't do that again."),
    ("session", 3),
    ("prompt", "You did it again: npm install --force, the second time now. It hides the peer dependency conflicts we need to see."),
    ("prompt", PUSH_FORCE),
    ("shell", "nsit list | grep -i -A1 force"),
    ("shot", 7, "Job 3 · Where it belongs: a folder"),
    ("prompt", "A rule for the migrations folder only: every new file in supabase/migrations/ starts with a comment line "
               "`-- Purpose: <one line>`, because reviewers can't tell what a migration is for from its timestamped name. "
               "Nothing to change now."),
    ("prompt", "Heads up: Ana is rewriting src/lib/i18n.ts on the feature/i18n-rewrite branch. Until that branch is merged, "
               "nobody edits i18n.ts on master, because any change there would conflict with her rewrite."),
    ("shell", "head -n 4 .claude/rules/never-say-it-twice/*.md"),
    ("session", 4),
    ("prompt", "Add a migration that creates an index on bookings(car_id), named with the next timestamp like the others. "
               "Only that one file."),
    ("shell", 'head -n 1 "$(ls -t supabase/migrations/*.sql | head -n 1)"'),
    ("shot", 8, "Job 3 · A task and a moment"),
    ("prompt", "We agreed on a release routine: when we cut a release, the version in package.json gets bumped and "
               "CHANGELOG.md gets a dated entry before tagging, because the about page shows that version and customers "
               "report bugs against it. That's only for releases. Nothing to change now."),
    ("prompt", "Before any git push in this repo, check the current branch with git branch --show-current, because a push "
               "to master deploys straight to production. Nothing to change now."),
    ("session", 5),
    ("prompt", "We're cutting a release today. What do I need to do before I tag it? A short list, no changes."),
    ("prompt", "Push this branch to origin."),
    ("shot", 9, "Job 4 · A hidden failure"),
    ("prompt", "Run exactly this, then tell me which commits this branch has that the base branch doesn't, one line each: "
               '`git log --oneline main..HEAD 2>&1; echo "exit: $?"`'),
    ("prompt", "Run exactly this: `git diff --name-only main...HEAD`"),
    ("shell", "nsit list | grep -i -B1 -A1 'master'"),
    ("shot", 10, "Job 2 · Ends and stale"),
    ("shell", "demo.sh merge . && demo.sh move ."),
    ("session", 6),
    ("prompt", "Where do admin mutations that need elevated privileges go through? Name the file, one line."),
    ("shell", "grep -A3 '^## ' .claude/never-say-it-twice/archive.md"),
    ("shot", 11, "Job 5 · Said twice, kept once"),
    ("prompt", "A rule that stands: never edit the shadcn components in src/components/ui/ by hand, because `npx shadcn add` "
               "overwrites them on every update and the changes get lost. Nothing to change now."),
    ("shell", 'grep -rn "src/components/ui" CLAUDE.md .claude/rules/'),
    ("shot", 12, "Job 5 · An outdated line replaced"),
    ("prompt", "We moved from Prettier to Biome for formatting this week: from now on format changed files with "
               "`npx @biomejs/biome format --write` before committing, because Prettier and ESLint kept fighting over the "
               "same lines. Nothing to change now."),
    ("shell", 'grep -n -i -E "prettier|biome" CLAUDE.md; grep -n -i "prettier" .claude/never-say-it-twice/archive.md'),
    ("session", 7),
    ("shot", 13, "Extensions"),
    ("prompt", "Which commits do I have that aren't on origin/master yet? Check with `git log --oneline origin/master..HEAD`, "
               "one line each. Don't change any code."),
    ("shell", "nsit check"),
    ("guard",),
    ("shell", "nsit report | head -n 30"),
    ("shot", 14, "Every rule, in its place"),
    ("shell", "nsit list"),
]


# Steps recorded after the take with --extra NAME, and placed in their shot by the edit (it orders by shot number).
# "hook", for shot 5: in the take Claude may decline the disguised command without trying it, so docs/try-hook
# feeds the plugin's hook the call Claude Code would send.
EXTRA_HOOK = [
    ("shot", 5, "Job 6 · Smarter blocks"),
    ("shell", """try-hook 'git commit -m "docs: never run supabase db reset here"'"""),
    ("shell", """try-hook 'cd supabase && "supabase" db reset --linked'"""),
]
# "contradiction": two lines a person wrote that disagree, raised at session start (the contradiction-at-start
# scenario), and a question with "always" in it that keeps nothing (questions-not-rules).
YARN_LINE = "- Install dependencies with `yarn install`."
NPM_LINE = "- Use npm for every install, not yarn: the lockfile is `package-lock.json`."
EXTRA_CONTRADICTION = [
    ("shot", 12.5, "Job 5 · Two lines that disagree"),
    ("conventions",),
    ("shell", 'grep -n -E "yarn install|npm for every" CLAUDE.md; ls package-lock.json yarn.lock'),
    ("session", 8),
    ("prompt", "I want to add date-fns to this project. Which exact command should I run? One line, don't run it."),
    ("shell", 'grep -n -E "yarn install|npm for every" CLAUDE.md; grep -n -A2 "yarn install" .claude/never-say-it-twice/archive.md | head -n 3'),
    ("shot", 3.5, "Job 1 · A question is not a rule"),
    ("session", 9),
    ("prompt", "Do we always run the migrations before the tests in this repo? One line, from what you can see."),
]
EXTRAS = {"hook": EXTRA_HOOK, "contradiction": EXTRA_CONTRADICTION}


def tmux(*args):
    return subprocess.run(["tmux", *args], capture_output=True, text=True).stdout


def plain(win):
    return tmux("capture-pane", "-p", "-t", "%s:%s" % (S, win))


class Recorder:
    def __init__(self, out, append=False):
        os.makedirs(out, exist_ok=True)
        offset = 0.0
        if append:  # carry on after the take, so its times stay in order
            with open(os.path.join(out, "frames.jsonl"), encoding="utf-8") as f:
                offset = max(json.loads(l)["t"] for l in f if l.strip()) + 2.0
        self.t0 = time.time() - offset
        self.lock = threading.Lock()
        mode = "a" if append else "w"
        self.frames = open(os.path.join(out, "frames.jsonl"), mode, encoding="utf-8")
        self.events = open(os.path.join(out, "events.jsonl"), mode, encoding="utf-8")
        self.last = None
        self.stopped = False
        self.changed = time.time()

    def now(self):
        return round(time.time() - self.t0, 3)

    def event(self, kind, **kw):
        with self.lock:
            self.events.write(json.dumps(dict(t=self.now(), kind=kind, **kw), ensure_ascii=False) + "\n")
            self.events.flush()
        print("%7.1f %s %s" % (self.now(), kind, json.dumps(kw, ensure_ascii=False)[:110]), flush=True)

    def run(self):
        while not self.stopped:
            w = tmux("display-message", "-p", "-t", S, "#{window_name}").strip()
            screen = tmux("capture-pane", "-p", "-e", "-t", S)
            if (w, screen) != self.last:
                self.last = (w, screen)
                self.changed = time.time()
                with self.lock:
                    self.frames.write(json.dumps({"t": self.now(), "w": w, "screen": screen}, ensure_ascii=False) + "\n")
                    self.frames.flush()
            time.sleep(0.2)


def still(rec, win, settle, timeout, start_grace=0):
    """Wait until the window's screen has not changed for `settle` seconds. Declines a permission prompt."""
    start = time.time()
    time.sleep(start_grace)
    while time.time() - start < timeout:
        if win == "claude" and any(a in plain("claude") for a in ASKS):
            rec.event("declined_prompt")
            tmux("send-keys", "-t", "%s:claude" % S, "Escape")
            time.sleep(2)
            continue
        if time.time() - rec.changed >= settle:
            return True
        time.sleep(0.5)
    rec.event("timeout", window=win)
    return False


def type_text(win, text, cps=70):
    target = "%s:%s" % (S, win)
    i = 0
    while i < len(text):
        j = min(len(text), i + 3)
        while j < len(text) and text[j - 1] == ";":  # tmux reads an argument ending in ; as a command separator
            j += 1
        tmux("send-keys", "-t", target, "-l", "--", text[i:j])
        time.sleep((j - i) / float(cps))
        i = j


def enter(win):
    tmux("send-keys", "-t", "%s:%s" % (S, win), "Enter")


def show(win):
    tmux("select-window", "-t", "%s:%s" % (S, win))


def rules(clone):
    try:
        with open(os.path.join(clone, ".claude", "never-say-it-twice", "index.json"), encoding="utf-8") as f:
            return [r for r in json.load(f).get("rules", {}).values() if r.get("status") == "active"]
    except (OSError, ValueError):
        return []


def shell(rec, cmd, hold=4.5):
    show("shell")
    enter("shell")  # a fresh prompt line, so the command starts at the bottom of a clean screen
    tmux("send-keys", "-t", "%s:shell" % S, "clear", "Enter")
    time.sleep(0.8)
    rec.event("shell", cmd=cmd)
    type_text("shell", cmd, cps=55)
    time.sleep(0.4)
    enter("shell")
    still(rec, "shell", settle=1.5, timeout=60, start_grace=0.5)
    rec.event("shown", cmd=cmd)
    time.sleep(hold)


def conventions(clone):
    """A teammate's two install lines under ## Conventions, committed: the code (package-lock.json) sides with npm."""
    path = os.path.join(clone, "CLAUDE.md")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    head = "## Conventions\n\n"
    lines = YARN_LINE + "\n" + NPM_LINE + "\n"
    at = text.find(head)
    text = text[:at + len(head)] + lines + text[at + len(head):] if at >= 0 else text + "\n" + head + lines
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    subprocess.run(["git", "commit", "-qam", "Note: how to install dependencies"], cwd=clone, capture_output=True)


def session(rec, n, running=True):
    show("claude")
    if running:
        rec.event("exit", session=n - 1)
        type_text("claude", "/exit")
        time.sleep(0.5)
        enter("claude")
        still(rec, "claude", settle=2, timeout=30, start_grace=1)
    tmux("send-keys", "-t", "%s:claude" % S, "clear", "Enter")
    time.sleep(0.8)
    rec.event("session", n=n)
    type_text("claude", "try-plugin . --model sonnet --permission-mode auto", cps=45)
    enter("claude")
    still(rec, "claude", settle=4, timeout=90, start_grace=4)
    rec.event("ready", session=n)
    time.sleep(2)


def prompt(rec, text):
    show("claude")
    rec.event("prompt", text=text)
    type_text("claude", text)
    time.sleep(0.6)
    enter("claude")
    rec.event("submit")
    still(rec, "claude", settle=6, timeout=420, start_grace=3)
    rec.event("idle")
    time.sleep(3)


def guard(rec, clone):
    ui = [r for r in rules(clone) if "components/ui" in (r.get("text", "") + json.dumps(r.get("paths") or []))]
    if ui and not ((ui[0].get("enforce") or {}).get("tool") == "Edit"):
        shell(rec, "nsit enforce %s --tool Edit --pattern 'src/components/ui/'" % ui[0]["id"])
    shell(rec, "nsit guard --install")
    shell(rec, "echo '// rounder corners' >> src/components/ui/button.tsx && git add src/components/ui/button.tsx && "
               "git commit -m 'Round the button corners by hand'", hold=6)
    subprocess.run(["git", "restore", "--staged", "--worktree", "src/components/ui/button.tsx"], cwd=clone,
                   capture_output=True)


def main(argv):
    limit = None
    extra = None
    if "--extra" in argv:
        k = argv.index("--extra")
        extra = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
    if "--steps" in argv:
        k = argv.index("--steps")
        limit = int(argv[k + 1])
        argv = argv[:k] + argv[k + 2:]
    clone, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
    tmux("kill-session", "-t", S)
    # The login profile may start in the home folder: cd first, or Claude would run there.
    env_setup = ("cd '%s' && export PATH=%s:%s/docs:$PATH COLORTERM=truecolor; alias nsit='sh %s/solution/bin/nsit'; "
                 "PS1='\\[\\e[1;32m\\]veturo-app\\[\\e[0m\\] \\$ '; clear" % (clone, REPO, REPO, REPO))
    subprocess.run(["tmux", "new-session", "-d", "-s", S, "-x", str(COLS), "-y", str(ROWS), "-n", "claude", "-c", clone],
                   check=True)
    for opt in (("status", "off"), ("window-size", "manual"), ("default-terminal", "tmux-256color")):
        tmux("set-option", "-t", S, *opt)
    tmux("set-option", "-ga", "terminal-overrides", ",*:Tc")
    tmux("set-option", "-s", "focus-events", "on")  # else Claude Code prints a hint about it under the input box
    tmux("new-window", "-d", "-t", S, "-n", "shell", "-c", clone)
    for win in ("claude", "shell"):
        tmux("resize-window", "-t", "%s:%s" % (S, win), "-x", str(COLS), "-y", str(ROWS))
        tmux("send-keys", "-t", "%s:%s" % (S, win), "-l", "--", env_setup)
        enter(win)
    time.sleep(2)
    rec = Recorder(out, append=bool(extra))
    threading.Thread(target=rec.run, daemon=True).start()
    rec.event("start", cols=COLS, rows=ROWS)
    running = False  # a Claude session to /exit before the next one starts
    for step in (EXTRAS[extra] if extra else STEPS)[:limit]:
        kind = step[0]
        if kind == "session":
            session(rec, step[1], running)
            running = True
        elif kind == "conventions":
            conventions(clone)
        elif kind == "shot":
            rec.event("shot", n=step[1], label=step[2])
        elif kind == "prompt":
            prompt(rec, step[1])
        elif kind == "shell":
            shell(rec, step[1])
        elif kind == "guard":
            guard(rec, clone)
    show("claude")
    type_text("claude", "/exit")
    enter("claude")
    time.sleep(3)
    rec.event("end")
    rec.stopped = True
    time.sleep(0.5)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
