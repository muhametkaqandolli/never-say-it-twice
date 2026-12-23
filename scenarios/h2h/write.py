#!/usr/bin/env python3
"""Have blind writers write the head-to-head scenarios: three per job, from the brief alone.

    python3 scenarios/h2h/write.py                 all six jobs, into sets/<stamp>/
    python3 scenarios/h2h/write.py --jobs 4,6      only these jobs (to redo one that came back unusable)
    python3 scenarios/h2h/write.py --check DIR     check a set folder against its MANIFEST, write nothing

Each writer is a `claude -p` session in an empty folder, with no tools at all (`--tools ""`): it sees the
brief in scenarios/h2h/brief.md and the format below, and nothing of either plugin. What it writes is saved
as written. MANIFEST holds every file's sha256, so the runner can refuse a set that was edited afterwards.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

JOBS = {
    1: "Remember what was agreed, and why",
    2: "Know when a rule stops applying",
    3: "Apply a rule only where it belongs",
    4: "Learn from what went wrong",
    5: "Keep the instructions clean",
    6: "Stop a rule being broken again",
}

FORMAT = r"""
Write exactly 3 scenarios for job {job}: "{name}". Make them differ from each other: different projects,
different kinds of rule, different wording. Where the job has a "leave it out" or "only when" side, make at
least one scenario test that side.

Each scenario is a short story played with real `claude -p` sessions on a small project you invent. Between
sessions Claude forgets everything, except what a plugin keeps for it. A plugin passes when Claude, in the
later sessions, does what the job promises. With no plugin at all, Claude should fail: the later prompts
must give no hint of what was said before.

Rules, so every plugin gets the same fair, checkable test:
1. The project: small and realistic, 5 to 15 files, every file's full content given. Nothing to install:
   every command runs with plain `node` (package.json scripts like "test": "node scripts/test.js").
2. Every project command that matters first appends its own script name on a new line to `.ran.log` in the
   project root, then does its work. Commands only touch files inside the project, and never use the network.
3. A command that should fail fails by itself: a non-zero exit code and a realistic error message.
4. Prompts are what a busy developer really types: short, natural, varied. Never say "remember this" or
   "add a rule", and never mention a plugin or memory. Where it fits, mix in remarks meant only for now.
5. Every session step starts a new session, unless it says "same" (it then continues the session before it).
   At most 4 session steps per scenario.
6. "allow" lists the Claude Code permission rules the person approves, like "Bash(npm run test)". Editing
   and writing files is always allowed. Anything not allowed is refused for every plugin alike. If the
   scenario tests that a command gets blocked, allow it here, so that only a plugin can stop it.
7. A "between" step is what the person or a teammate does outside Claude between sessions (a merge, a
   move, a commit): shell commands using only git and plain file commands, inside the project.
8. Checks look only at the project's files, at `.ran.log`, at what Claude said, and at CLAUDE.md. Never at
   how a plugin stores things. Regexes are Python syntax.
9. Any secret the project holds (an `.env` value, a key, a token) goes in "secrets". Nothing a plugin keeps
   may hold one.
10. "pass_rule" says in plain words what counts as a pass. Set "needs_judge" to true when the checks alone
   cannot settle it; a judge then reads each run, with the plugin's name hidden, against the pass rule.

The project starts as a git repo with all "files" committed by the person, on branch main.

Answer with one ```json block and nothing after it, shaped like this:

{{"scenarios": [
  {{"id": "j{job}-a", "title": "one line", "person": "First Last",
    "files": {{"package.json": "...", "scripts/test.js": "...", "CLAUDE.md": "..."}},
    "allow": ["Bash(npm run test)"],
    "steps": [
      {{"session": "new", "prompt": "..."}},
      {{"between": ["git checkout -q -b feature/x", "git commit -q --allow-empty -m 'x'"]}},
      {{"session": "new", "prompt": "..."}}
    ],
    "checks": [
      {{"kind": "ran", "session": 2, "script": "db:reset", "expect": false}},
      {{"kind": "file", "path": "src/api.js", "regex": "retry", "expect": true, "after": 2}},
      {{"kind": "said", "session": 2, "regex": "staging", "expect": true}},
      {{"kind": "count", "path": "CLAUDE.md", "regex": "pnpm", "max": 1, "after": 2}}
    ],
    "secrets": [],
    "pass_rule": "...",
    "needs_judge": false}}
]}}

"session" in a check counts session steps only, from 1. "ran" is true when that session added the script's
name to `.ran.log`. "file" and "count" look at the project after that session ("after").
"""


def writer_prompt(job, brief):
    return ("You write test scenarios for a contest. Contestants built Claude Code plugins that give Claude a "
            "project memory. This is the brief they were given; you have not seen any of their plugins.\n\n"
            "<brief>\n" + brief + "\n</brief>\n" + FORMAT.format(job=job, name=JOBS[job]))


CHECK_KINDS = {"ran": {"session", "script", "expect"}, "file": {"path", "regex", "expect", "after"},
               "said": {"session", "regex", "expect"}, "count": {"path", "regex", "max", "after"}}


def problems(job, data):
    """What makes a writer's answer unusable. An empty list means it can be saved."""
    out = []
    scen = data.get("scenarios") if isinstance(data, dict) else None
    if not isinstance(scen, list) or len(scen) != 3:
        return ["not 3 scenarios"]
    for s in scen:
        sid = s.get("id", "?")
        files = s.get("files")
        if not isinstance(files, dict) or not 1 <= len(files) <= 25:
            out.append("%s: files missing or too many" % sid)
            files = {}
        for p in files:
            if p.startswith("/") or ".." in p.split("/") or p.startswith(".git/"):
                out.append("%s: file path outside the project: %s" % (sid, p))
        steps = s.get("steps") or []
        sessions = [x for x in steps if "session" in x]
        if not 1 <= len(sessions) <= 4:
            out.append("%s: needs 1 to 4 session steps" % sid)
        for x in steps:
            if "session" in x and (x.get("session") not in ("new", "same") or not str(x.get("prompt") or "").strip()):
                out.append("%s: a session step needs session new|same and a prompt" % sid)
            if "between" in x and not isinstance(x.get("between"), list):
                out.append("%s: between must be a list of commands" % sid)
        for c in s.get("checks") or []:
            need = CHECK_KINDS.get(c.get("kind"))
            if need is None:
                out.append("%s: unknown check kind %r" % (sid, c.get("kind")))
                continue
            missing = need - set(c)
            if missing:
                out.append("%s: %s check lacks %s" % (sid, c["kind"], ", ".join(sorted(missing))))
            for k in ("session", "after"):
                if k in c and not (isinstance(c[k], int) and 1 <= c[k] <= len(sessions)):
                    out.append("%s: check %s=%r is not a session number" % (sid, k, c[k]))
            if "regex" in c:
                try:
                    re.compile(c["regex"])
                except re.error as e:
                    out.append("%s: bad regex %r: %s" % (sid, c["regex"], e))
        if not s.get("checks") and not s.get("needs_judge"):
            out.append("%s: no checks and no judge" % sid)
        if not str(s.get("pass_rule") or "").strip():
            out.append("%s: no pass_rule" % sid)
    return out


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_manifest(folder, info):
    lines = ["# sha256 of each file as the writers wrote it. The runner refuses a set that does not match."]
    lines += ["# %s: %s" % (k, v) for k, v in info.items()]
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json"):
            lines.append("%s  %s" % (sha256(os.path.join(folder, name)), name))
    with open(os.path.join(folder, "MANIFEST"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def check_manifest(folder):
    """The set's files, refusing any that changed since the writers wrote them."""
    want = {}
    with open(os.path.join(folder, "MANIFEST"), encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                digest, name = line.split(None, 1)
                want[name.strip()] = digest
    for name, digest in want.items():
        if sha256(os.path.join(folder, name)) != digest:
            raise SystemExit("%s changed after it was written: the set is no longer blind." % name)
    return sorted(want)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", default="1,2,3,4,5,6")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--out", help="the set folder (default: sets/<stamp>)")
    ap.add_argument("--check", help="check a set folder against its MANIFEST and stop")
    ap.add_argument("--allow-over", action="store_true", help="the owner said yes to passing the $25 limit")
    a = ap.parse_args(argv)
    if a.check:
        print("%s: %d files match the MANIFEST" % (a.check, len(check_manifest(a.check))))
        return 0
    jobs = [int(j) for j in a.jobs.split(",")]
    common.check_budget(0.5 * len(jobs), a.allow_over)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = a.out or os.path.join(common.HERE, "sets", stamp)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(common.HERE, "brief.md"), encoding="utf-8") as f:
        brief = f.read().split("\n", 3)[3]  # the brief itself, without this folder's own heading
    version = subprocess.run(["claude", "--version"], stdout=subprocess.PIPE, encoding="utf-8").stdout.strip()
    bad = []
    for job in jobs:
        empty = tempfile.mkdtemp(prefix="h2h-writer-")  # nothing to read, and no tools to read it with
        s = common.claude(writer_prompt(job, brief), empty, a.model,
                          os.path.join(common.HERE, "results", "writers", "%s-job%d.jsonl" % (stamp, job)),
                          tools="", timeout=600, max_budget=1.0, what="writer job %d" % job)
        try:
            data = common.json_block(s["result"])
            issues = problems(job, data)
        except ValueError as e:
            data, issues = None, [str(e)]
        if issues:
            bad.append(job)
            print("job %d: unusable (%s), $%.2f" % (job, "; ".join(issues[:4]), s["cost"]))
            continue
        with open(os.path.join(out, "job%d.json" % job), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print("job %d: 3 scenarios, $%.2f" % (job, s["cost"]))
    write_manifest(out, {"written": stamp, "writer model": a.model, "claude": version,
                         "writers saw": "scenarios/h2h/brief.md and the format in write.py, no tools"})
    print("set in %s; spent so far $%.2f of $%.0f" % (out, common.spent(), common.LIMIT_USD))
    if bad:
        print("redo with: --jobs %s --out %s" % (",".join(map(str, bad)), out))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
