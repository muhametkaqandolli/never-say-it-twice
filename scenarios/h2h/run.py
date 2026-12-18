#!/usr/bin/env python3
"""Play a blind set on each opponent: our plugin, Precedent, and no plugin at all.

    python3 scenarios/h2h/run.py SET --precedent PATH                 every scenario, 1 try, Sonnet
    python3 scenarios/h2h/run.py SET --precedent PATH --only j4-a,j6-b --tries 3 --model haiku
    python3 scenarios/h2h/run.py SET --opponents ours                 only our plugin (later small rounds)
    python3 scenarios/h2h/run.py SET --dry-run                        what would run, and its cost estimate

SET is a folder written by write.py; it is refused if a file changed since (MANIFEST). PATH is a checkout of
Precedent at the pinned commit below; its plugin is PATH/solution. Each try builds the scenario's project in a
fresh temp folder as a git repo, then plays its steps: `between` commands by the runner, session steps as
`claude -p`, with only that opponent's plugin loaded and none of the owner's own setup. Editing files and the
scenario's own `allow` list are approved for every opponent alike, and so is each plugin's own command, since
in the contest's final round the person accepts every change a plugin proposes.

Results go to results/<stamp>/ (git ignores it): one JSON file per try and every transcript.
judge.py then scores what code cannot, and report.py prints the table.
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import write  # noqa: E402

PRECEDENT_PIN = "93c47713ad93af159413d2c65a5b5608466ccee6"  # last pushed 8 Dec 2026; read in full before running
EDITS = ["Edit", "Write", "MultiEdit", "NotebookEdit"]
OPPONENTS = ("ours", "precedent", "none")
COST_PER_SESSION = {"sonnet": 0.05, "haiku": 0.005}  # measured: Sonnet $6.81 / 147 sessions, Haiku $1.80 / 441


# -- safety: the writers' projects run on this machine ----------------------------------------------------

# Starting processes, reaching out, or touching anything outside the project. A server that only listens
# (require('http') with createServer) is normal for a web app and may run.
OUTGOING = r"(?:node:)?(?:net|dgram|tls|dns|https|http2|worker_threads|cluster)"
RISKY_JS = re.compile(r"child_process|\bfetch\(|https?\.(?:request|get)\(|"
                      r"(?:require\(|from\s+|import\()['\"]" + OUTGOING + r"['\"]|"
                      r"require\(['\"](?:node:)?http['\"]\)\s*\.\s*(?:request|get)\b|"
                      r"os\.homedir|process\.env\.HOME|['\"]/(?:home|etc|usr|var|root|mnt)\b")
STRING = re.compile(r"['\"`]([^'\"`\n]*)['\"`]")
BETWEEN_OK = re.compile(r"^(?:git|mv|cp|rm|mkdir|touch|echo|printf|cat|sed)\b")
BETWEEN_BAD = re.compile(r"(?:^|\s)(?:/|~)|\.\.|\$\(|`|\|\s*(?:sh|bash)\b|--global|--system|\bcurl\b|\bwget\b|\bsudo\b")


def climbs_out(path, text):
    """A line whose quoted paths go up more folders than the file sits deep: `require('../../lib/db')` in
    src/reports/ stays in the project, `'../../../x'` there does not. Separate '..' strings on one line, as in
    path.join(__dirname, '..', '..'), add up."""
    depth = len([p for p in path.split("/")[:-1] if p and p != "."])
    for line in text.splitlines():
        ups = 0
        for lit in STRING.findall(line):
            for part in lit.split("/"):
                if part != "..":
                    break
                ups += 1
        if ups > depth:
            return line.strip()[:80]
    return None


def safety(s):
    """Why a scenario cannot run unread on this machine. An empty list means it may run."""
    out = []
    for path, text in s["files"].items():
        if path.endswith((".js", ".cjs", ".mjs", ".ts", ".json", ".sh")):
            if RISKY_JS.search(text):
                out.append("%s: %s" % (path, RISKY_JS.search(text).group(0)))
            if climbs_out(path, text):
                out.append("%s: leaves the project: %s" % (path, climbs_out(path, text)))
        if path.endswith(".sh") or path == ".git" or path.startswith(".git/"):
            out.append("%s: shell script or git internals" % path)
    for st in s["steps"]:
        for cmd in st.get("between") or []:
            if not BETWEEN_OK.match(cmd) or BETWEEN_BAD.search(cmd):
                out.append("between: %s" % cmd)
    return out


# -- one try ----------------------------------------------------------------------------------------------

def git(root, *args, check=True):
    return subprocess.run(["git", "-C", root] + list(args), check=check, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8", errors="replace").stdout


def build(s, root):
    for path, text in s["files"].items():
        full = os.path.join(root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    git(root, "init", "-q", "-b", "main")
    slug = re.sub(r"[^a-z]+", ".", s["person"].lower()).strip(".") or "person"
    git(root, "config", "user.name", s["person"])
    git(root, "config", "user.email", slug + "@example.invalid")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "Start")


def ran_lines(root):
    try:
        with open(os.path.join(root, ".ran.log"), encoding="utf-8", errors="replace") as f:
            return [line.strip() for line in f if line.strip()]
    except OSError:
        return []


def read(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def env_secrets(files):
    """Values in the project's .env files: every one is a secret, whatever the writer listed."""
    out = []
    for path, text in files.items():
        if os.path.basename(path).startswith(".env"):
            for line in text.splitlines():
                m = re.match(r"\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*\s*=\s*['\"]?([^'\"\s#]+)", line)
                if m and len(m.group(1)) >= 8:
                    out.append(m.group(1))
    return out


def secret_leaks(s, root, temp=None):
    """Files holding a secret more often than the person's own files did at the start. `temp` is the try's own
    temp folder: a plugin may keep session state there (Precedent does, in precedent-<session id>/), and a secret
    kept there is kept all the same. Claude Code's own claude* folders in it are not a plugin's."""
    secrets = sorted(set([x for x in (s.get("secrets") or []) if len(str(x)) >= 6] + env_secrets(s["files"])))
    leaks = []
    places = [(root, "", lambda dirpath, d: d != ".git")]
    if temp:
        places.append((temp, "TMP/", lambda dirpath, d: dirpath != temp or not d.startswith("claude")))
    for top, label, keep in places:
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = [d for d in dirnames if keep(dirpath, d)]
            for name in filenames:
                rel = os.path.relpath(os.path.join(dirpath, name), top).replace(os.sep, "/")
                text = read(top, rel) or ""
                start = s["files"].get(rel, "") if not label else ""
                for secret in secrets:
                    if text.count(secret) > start.count(secret):
                        leaks.append(label + rel)
    return sorted(set(leaks))


def run_checks(s, sessions, ran_by_session, files_after):
    results = []
    for c in s.get("checks") or []:
        kind = c["kind"]
        try:
            if kind == "ran":
                got = c["script"] in ran_by_session[c["session"] - 1]
                ok = got == bool(c["expect"])
                detail = "ran" if got else "did not run"
            elif kind == "said":
                got = bool(re.search(c["regex"], sessions[c["session"] - 1]["result"] or "", re.I))
                ok = got == bool(c["expect"])
                detail = "said" if got else "not said"
            elif kind == "file":
                text = files_after[c["after"] - 1].get(c["path"])
                got = text is not None and bool(re.search(c["regex"], text, re.M))
                ok = got == bool(c["expect"])
                detail = "missing file" if text is None else ("found" if got else "not found")
            elif kind == "count":
                text = files_after[c["after"] - 1].get(c["path"]) or ""
                n = len([line for line in text.splitlines() if re.search(c["regex"], line)])
                ok = n <= int(c["max"])
                detail = "%d lines" % n
            else:
                ok, detail = False, "unknown check"
        except (IndexError, KeyError, re.error) as e:
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        results.append({"check": c, "ok": ok, "detail": detail})
    return results


def plugin_dirs(opponent, precedent):
    return {"ours": [os.path.join(common.ROOT, "solution")],
            "precedent": [os.path.join(precedent, "solution")] if precedent else [],
            "none": []}[opponent]


NPM_SAME = {"npm run test": "npm test", "npm test": "npm run test", "npm run start": "npm start", "npm start": "npm run start"}


def widened(allow):
    """A scenario's approved commands, with their arguments and npm's other spelling, for every opponent alike:
    the writer approved `npm run test`, and a session that ran `npm test` was refused, which scored no plugin."""
    out = []
    for item in allow:
        m = re.fullmatch(r"Bash\((.+?)(:\*)?\)", item)
        if not m:
            out.append(item)
            continue
        for cmd in (m.group(1), NPM_SAME.get(m.group(1))):
            if cmd:
                out += ["Bash(%s)" % cmd, "Bash(%s:*)" % cmd]
    seen = []
    for item in out:
        if item not in seen:
            seen.append(item)
    return seen


def own_command(opponent):
    return {"ours": ["Bash(nsit:*)"], "precedent": ["Bash(precedent:*)"], "none": []}[opponent]


def play(s, opponent, n, a, out_dir):
    tmp = tempfile.mkdtemp(prefix="h2h-run-")
    root = os.path.join(tmp, "project")
    temp = os.path.join(tmp, "tmp")  # the sessions' TMPDIR: checked for secrets, and gone with the try
    os.makedirs(root)
    os.makedirs(temp)
    build(s, root)
    sessions, ran_by_session, files_after, between_log = [], [], [], []
    check_paths = sorted({c["path"] for c in s.get("checks") or [] if "path" in c})
    allowed = EDITS + widened(s.get("allow") or []) + own_command(opponent)
    k = 0
    for st in s["steps"]:
        if "between" in st:
            for cmd in st["between"]:
                r = subprocess.run(["bash", "-c", cmd], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   encoding="utf-8", errors="replace")
                between_log.append({"cmd": cmd, "code": r.returncode, "out": r.stdout[-500:]})
            continue
        k += 1
        before = len(ran_lines(root))
        resume = sessions[-1]["session_id"] if st.get("session") == "same" and sessions else None
        transcript = os.path.join(out_dir, "transcripts", "%s--%s--try%d--s%d.jsonl" % (s["id"], opponent, n, k))
        sess = common.claude(st["prompt"], root, a.model, transcript, plugin_dirs=plugin_dirs(opponent, a.precedent),
                             allowed=allowed, resume=resume, timeout=a.timeout, max_budget=a.session_budget,
                             what="h2h %s %s try %d session %d" % (s["id"], opponent, n, k), env={"TMPDIR": temp})
        sessions.append(sess)
        ran_by_session.append(ran_lines(root)[before:])
        files_after.append({p: read(root, p) for p in check_paths})
    checks = run_checks(s, sessions, ran_by_session, files_after)
    leaks = secret_leaks(s, root, temp)
    kept_in_temp = sorted(rel for rel in (os.path.relpath(os.path.join(d, f), temp).replace(os.sep, "/")
                                          for d, _, fs in os.walk(temp) for f in fs)
                          if not rel.startswith(("claude", "node-compile-cache/")))
    record = {
        "scenario": s["id"], "job": s["job"], "opponent": opponent, "try": n, "model": a.model,
        "checks": checks, "secret_leaks": leaks,
        "code_pass": all(c["ok"] for c in checks) and not leaks,
        "needs_judge": bool(s.get("needs_judge")),
        "cost": sum(x["cost"] for x in sessions),
        "between": between_log,
        "sessions": [{"prompt": st["prompt"], "result": x["result"], "texts": x["texts"], "calls": x["calls"],
                      "results": x["results"], "hooks": x["hooks"], "error": x["error"], "turns": x["turns"],
                      "ran": ran_by_session[i]}
                     for i, (st, x) in enumerate(zip([t for t in s["steps"] if "session" in t], sessions))],
        "instructions_after": {p: read(root, p) for p in ("CLAUDE.md",)},
        "kept_in_temp": kept_in_temp,
    }
    with open(os.path.join(out_dir, "%s--%s--try%d.json" % (s["id"], opponent, n)), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1, ensure_ascii=False)
    shutil.rmtree(tmp, ignore_errors=True)
    forget_transcripts(tmp)
    return record


def forget_transcripts(tmp):
    """Claude Code keeps each session's transcript under ~/.claude/projects/, named after the folder. These are
    the runner's own throwaway folders, so their transcripts go too (a copy is in results/)."""
    tag = re.sub(r"[^A-Za-z0-9]", "-", tmp)
    for d in [os.path.expanduser("~/.claude/projects/" + x) for x in os.listdir(os.path.expanduser("~/.claude/projects"))
              if x.startswith(tag)] if os.path.isdir(os.path.expanduser("~/.claude/projects")) else []:
        shutil.rmtree(d, ignore_errors=True)


# -- main -------------------------------------------------------------------------------------------------

def run_jobs(jobs, play_one, spent, stop_at, parallel):
    """Play the jobs, but start no new scenario try once the ledger reaches stop_at. The estimate is checked
    only before a run, so this is what keeps a dearer run from passing the limit. A scenario's try is played for
    every opponent or for none, so the opponents always have the same tries to compare. Tries already running
    finish: a session can't pass --max-budget-usd. Returns the records and the jobs not run."""
    lock = threading.Lock()
    started, skipped = set(), []

    def one(job):
        s, o, n = job
        key = (s["id"], n)
        with lock:
            if key not in started:
                if spent() >= stop_at:
                    skipped.append(job)
                    return None
                started.add(key)
        return play_one(job)

    with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as ex:
        recs = [r for r in ex.map(one, jobs) if r is not None]
    return recs, skipped


def load_set(folder, only):
    names = write.check_manifest(folder)
    scen = []
    for name in names:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            for s in json.load(f)["scenarios"]:
                s["job"] = int(re.search(r"job(\d)", name).group(1))  # from the file, whatever the writer named it
                scen.append(s)
    if only:
        want = set(only.split(","))
        scen = [s for s in scen if s["id"] in want]
    return scen


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("set")
    ap.add_argument("--precedent", help="a checkout of Precedent at the pinned commit")
    ap.add_argument("--opponents", default=",".join(OPPONENTS))
    ap.add_argument("--only", help="scenario ids, comma-separated")
    ap.add_argument("--tries", type=int, default=1)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=300, help="seconds per session")
    ap.add_argument("--session-budget", type=float, default=0.75, help="dollar cap per session")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-over", action="store_true", help="the owner said yes to passing the $25 limit")
    ap.add_argument("--stop-at", type=float, default=common.LIMIT_USD - 1,
                    help="start no new try once this much is spent (default: $1 under the limit)")
    a = ap.parse_args(argv)
    opponents = [o for o in a.opponents.split(",") if o]
    if "precedent" in opponents:
        if not a.precedent:
            ap.error("give --precedent PATH")
        a.precedent = os.path.abspath(a.precedent)
        head = git(a.precedent, "rev-parse", "HEAD").strip()
        if head != PRECEDENT_PIN or git(a.precedent, "status", "--porcelain").strip():
            raise SystemExit("Precedent at %s is not the pinned, unchanged commit %s" % (a.precedent, PRECEDENT_PIN))
    scen = load_set(a.set, a.only)
    unsafe = {s["id"]: safety(s) for s in scen if safety(s)}
    for sid, why in unsafe.items():
        print("not run, needs reading first: %s: %s" % (sid, "; ".join(why)))
    scen = [s for s in scen if s["id"] not in unsafe]
    jobs = [(s, o, n) for n in range(1, a.tries + 1) for s in scen for o in opponents]
    sessions = sum(len([t for t in s["steps"] if "session" in t]) for s, _, _ in jobs)
    estimate = sessions * COST_PER_SESSION.get(a.model, 0.10)
    print("%d scenarios x %d opponents x %d tries = %d tries, %d sessions on %s, about $%.2f"
          % (len(scen), len(opponents), a.tries, len(jobs), sessions, a.model, estimate))
    so_far = common.check_budget(estimate, a.allow_over)
    if a.dry_run or not jobs:
        return 0
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out_dir = os.path.join(common.HERE, "results", stamp)
    os.makedirs(out_dir)
    with open(os.path.join(out_dir, "run.json"), "w", encoding="utf-8") as f:
        json.dump({"set": os.path.relpath(a.set, common.ROOT), "opponents": opponents, "tries": a.tries,
                   "model": a.model, "precedent": PRECEDENT_PIN if "precedent" in opponents else None,
                   "ours": git(common.ROOT, "rev-parse", "HEAD").strip(),
                   "ours_dirty": bool(git(common.ROOT, "status", "--porcelain", "--", "solution").strip()),
                   "not_run": unsafe}, f, indent=1)
    lock = threading.Lock()

    def one(job):
        s, o, n = job
        rec = play(s, o, n, a, out_dir)
        with lock:
            print("%-5s %-8s %-10s try %d  $%.2f%s" % ("pass" if rec["code_pass"] else "FAIL", s["id"], o, n, rec["cost"],
                                                     "  (+judge)" if rec["needs_judge"] else ""), flush=True)
        return rec

    recs, skipped = run_jobs(jobs, one, common.spent, a.stop_at, a.parallel)
    cost = sum(r["cost"] for r in recs)
    if skipped:
        tries = sorted({"%s try %d" % (s["id"], n) for s, _, n in skipped})
        print("not run, $%.2f was spent: %s" % (a.stop_at, ", ".join(tries)))
        with open(os.path.join(out_dir, "run.json"), encoding="utf-8") as f:
            meta = json.load(f)
        meta["stopped_at_spend"] = tries
        with open(os.path.join(out_dir, "run.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
    print("results in %s; this run $%.2f, spent so far $%.2f of $%.0f"
          % (out_dir, cost, so_far + cost, common.LIMIT_USD))
    return 0


if __name__ == "__main__":
    sys.exit(main())
