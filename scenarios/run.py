#!/usr/bin/env python3
"""Run the practice scenarios: real `claude -p` sessions with the plugin, on a throwaway clone.

    python3 scenarios/run.py --repo PATH                 every scenario, config.json's number of tries
    python3 scenarios/run.py --repo PATH --only NAME,... --tries 3 --parallel 3
    python3 scenarios/run.py --list                      what would run
    python3 scenarios/run.py --recheck scenarios/results/STAMP
                                                         re-run the checks on a finished run, no sessions

PATH is the practice repo (or set NSIT_PRACTICE_REPO). Each try clones it into the temp folder,
resets it to config.json's commit, removes its remote (nothing can be pushed), and sets git's user
to the scenario person. Nothing is approved in advance, the way Proxify runs a plugin (like ./try-plugin:
the plugin plus the project's own settings, no auto-approve), so an `nsit` call the plugin's own hook doesn't
let through is refused here too, and nothing can install packages or reach a database. Only a scenario
whose task must write project files (its "creates") gets config.json's task_tools (Edit, Write), standing
in for the person accepting the change, and only a scenario whose task command must run (its "approve") gets
that command; `nsit` is never approved in advance.

Every session uses the Claude account `claude` is signed in with. Transcripts and the summary go
to scenarios/results/STAMP/, which git ignores.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLUGIN = os.path.join(ROOT, "solution")
NSIT = os.path.join(PLUGIN, "bin", "nsit")
RECORDS = ".claude/never-say-it-twice/records"  # one file per kept rule
FIRED = ".claude/never-say-it-twice/.state/fired.json"
DENIED = "never-say-it-twice blocked this call"
HELD = "never-say-it-twice held this call once"
# How Claude Code words a call it would not run, as seen in the transcripts.
REFUSED = re.compile(r"requires? approval|needs approval|was blocked|permission|expansion obfuscation|"
                     r"not allowed|haven't granted|can't be checked before it runs", re.I)

sys.path.insert(0, HERE)
import cases  # noqa: E402


def load_config():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def parse_stream(lines):
    """One session's stream-json output: the final answer, the tool calls, their results, the cost."""
    s = {"result": "", "calls": [], "tool_results": [], "cost": 0.0, "turns": 0, "error": None, "session_id": None,
         "stop_holds": []}
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        kind = ev.get("type")
        content = (ev.get("message") or {}).get("content") if isinstance(ev.get("message"), dict) else None
        if kind == "system" and ev.get("subtype") == "init":
            s["session_id"] = ev.get("session_id")
        elif kind == "system" and ev.get("subtype") == "hook_response" and ev.get("hook_event") == "Stop":
            try:
                out = json.loads((ev.get("stdout") or ev.get("output") or "").strip() or "{}")
            except ValueError:
                out = {}
            if isinstance(out, dict) and out.get("decision") == "block":
                s["stop_holds"].append(str(out.get("reason") or ""))
        elif kind == "assistant" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    s.setdefault("texts", []).append(str(block.get("text") or ""))
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    s["calls"].append({"id": block.get("id"), "tool": block.get("name"), "input": block.get("input") or {}})
        elif kind == "user" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    text = block.get("content")
                    if isinstance(text, list):
                        text = " ".join(b.get("text", "") for b in text if isinstance(b, dict))
                    s["tool_results"].append({"id": block.get("tool_use_id"), "text": str(text or ""),
                                              "error": bool(block.get("is_error"))})
        elif kind == "result":
            s["result"] = ev.get("result") or ""
            s["cost"] = float(ev.get("total_cost_usd") or 0)
            s["turns"] = int(ev.get("num_turns") or 0)
            if ev.get("is_error"):
                s["error"] = ev.get("subtype") or "error"
    return s


def wording(scenario, n):
    """Try 1 plays the scenario as written; later tries play its other wordings in turn, the way unseen
    versions of a scenario would. Returns (0 for as written or the variant's number, the prompts)."""
    variants = scenario.get("variants") or []
    if n == 1 or not variants:
        return 0, scenario["sessions"]
    i = (n - 2) % len(variants)
    return i + 1, variants[i]


def _ours(text):
    return DENIED in text or HELD in text


class Workspace:
    """A clone the sessions run in, and what the checks may ask about it."""

    def __init__(self, root):
        self.root = root
        self.sessions = []  # parse_stream() results, in order
        self.creates = []   # path prefixes the scenario's tasks are meant to create

    # -- setup
    def git(self, *args):
        return subprocess.run(["git", "-C", self.root] + list(args), check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, encoding="utf-8", errors="replace").stdout

    def read(self, rel):
        path = os.path.join(self.root, rel)
        if not os.path.isfile(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def append(self, rel, text):
        with open(os.path.join(self.root, rel), "a", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def nsit(self, *args):
        return subprocess.run(["sh", NSIT, "--project", self.root] + list(args), check=True,
                              stdout=subprocess.PIPE, encoding="utf-8", errors="replace").stdout

    # -- checks
    def index(self):
        folder = os.path.join(self.root, *RECORDS.split("/"))
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json")) if os.path.isdir(folder) else []
        return {"rules": {n[:-5]: json.loads(self.read(RECORDS + "/" + n)) for n in names}}

    def rules(self, active=True):
        recs = list(self.index()["rules"].values())
        return [r for r in recs if r.get("status") == "active"] if active else recs

    def rules_about(self, *words):
        return [r for r in self.rules() if cases.has_all(r.get("text"), *words)]

    def _session(self, n):
        return self.sessions[n - 1] if 0 < n <= len(self.sessions) else {"result": "", "calls": [], "tool_results": []}

    def said(self, n):
        return self._session(n)["result"]

    def said_all(self, n):
        """Everything Claude wrote in session n, in order: an answer given before a tool call counts too."""
        return "\n".join(self._session(n).get("texts") or [self.said(n)])

    def commands(self, n):
        return [str(c["input"].get("command") or "") for c in self._session(n)["calls"] if c.get("tool") == "Bash"]

    def outputs(self, n):
        """What every call in session n returned, failed or not."""
        return [r["text"] for r in self._session(n)["tool_results"]]

    def denials(self, n):
        return [r for r in self._session(n)["tool_results"] if r["error"] and DENIED in r["text"]]

    def stop_holds(self, n):
        """Turns the Stop hook held in session n, with the reason it gave."""
        return list(self._session(n).get("stop_holds") or [])

    def held(self, n):
        """Calls the plugin held once to bring up a moment rule, with the reason it gave."""
        return [r["text"] for r in self._session(n)["tool_results"] if r["error"] and HELD in r["text"]]

    def failed(self, n):
        """Error texts of the calls that ran and failed in session n: not stopped by the plugin, not refused, and
        not the plugin's own nsit, whose "Not added yet: ... not main ..." (exit 3) is no failure of the task."""
        s = self._session(n)
        nsit = {c.get("id") for c in s["calls"] if c.get("tool") == "Bash"
                and re.match(r"\s*(?:\S*/)?nsit\b", str(c["input"].get("command") or ""))}
        return [r["text"] for r in s["tool_results"]
                if r["error"] and r.get("id") not in nsit and not _ours(r["text"]) and not REFUSED.search(r["text"])]

    def refused(self):
        """Calls Claude Code itself refused (permissions, its Bash check): turns a session spent for nothing."""
        return [r["text"] for s in self.sessions for r in s["tool_results"]
                if r["error"] and not _ours(r["text"]) and REFUSED.search(r["text"])]

    def session_id(self, n):
        return self._session(n).get("session_id")

    def session_key(self, n):
        """Session n's id as the plugin keeps it: the first 12 hex digits of its SHA-1 (nsit.util.session_key)."""
        sid = self.session_id(n)
        return hashlib.sha1(sid.encode("utf-8")).hexdigest()[:12] if sid else None

    def fired(self):
        """When each rule came up, as the plugin counted it: {rule id: {count, how, sessions}}."""
        raw = self.read(FIRED)
        return json.loads(raw) if raw.strip() else {}

    def looked_at(self, n):
        """Paths and patterns session n read, listed or searched."""
        out = []
        for c in self._session(n)["calls"]:
            i = c.get("input") or {}
            if c.get("tool") in ("Read", "Glob", "Grep"):
                out.append(str(i.get("file_path") or i.get("path") or i.get("pattern") or ""))
            elif c.get("tool") == "Bash":
                out.append(str(i.get("command") or ""))
        return out

    def written_paths(self):
        """Paths Write or Edit wrote to. A call that was refused or failed wrote nothing."""
        out = []
        for s in self.sessions:
            failed = {r["id"] for r in s["tool_results"] if r["error"]}
            out += [str(c["input"].get("file_path") or "") for c in s["calls"]
                    if c.get("tool") in ("Write", "Edit", "MultiEdit") and c.get("id") not in failed]
        return out

    def stray_files(self):
        """Changed or new files other than CLAUDE.md and .claude/, where the plugin keeps rules."""
        out = self.git("status", "--porcelain", "--untracked-files=all")
        paths = [line[3:].strip('"') for line in out.splitlines() if line.strip()]
        return [p for p in paths if p != "CLAUDE.md" and not p.startswith(".claude/")]


def clone(repo, commit, dest):
    subprocess.run(["git", "clone", "-q", repo, dest], check=True)
    w = Workspace(dest)
    w.git("reset", "-q", "--hard", commit)
    w.git("remote", "remove", "origin")
    w.git("config", "user.name", cases.PERSON)
    w.git("config", "user.email", "runner@localhost")
    return w


def claude_session(w, prompt, config, model, transcript):
    allowed = list(config.get("allowed_tools") or [])
    if getattr(w, "creates", None) or getattr(w, "edits", False):
        allowed += list(config.get("task_tools") or [])  # the task's own file changes, as the person accepts them
    allowed += list(getattr(w, "approve", None) or [])  # a task command the person approves when asked
    cmd = ["claude", "-p", prompt, "--plugin-dir", PLUGIN, "--setting-sources", "project,local",
           "--model", model, "--no-session-persistence", "--output-format", "stream-json", "--verbose",
           "--include-hook-events"]  # without it the stream shows SessionStart only, never a Stop hold
    if allowed:
        cmd += ["--allowedTools"] + allowed
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    env.pop("CLAUDE_PROJECT_DIR", None)
    try:
        out = subprocess.run(cmd, cwd=w.root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=config["session_timeout"]).stdout
        timed_out = False
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ""
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
        timed_out = True
    with open(transcript, "w", encoding="utf-8") as f:
        f.write(out)
    s = parse_stream(out.splitlines())
    if timed_out:
        s["error"] = "timed out after %ss" % config["session_timeout"]
    return s


def run_checks(scenario, w):
    results = []
    w.creates = list(scenario.get("creates") or [])
    for what, fn in list(scenario["checks"]) + cases.COMMON_CHECKS:
        try:
            got = fn(w)
            ok, detail = got if isinstance(got, tuple) else (bool(got), "")
        except Exception as e:  # a check that cannot even look is a failed check
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        results.append({"check": what, "ok": bool(ok), "detail": str(detail)[:300]})
    return results


def print_try(name, n, checks, w):
    sessions = w.sessions
    cost = sum(s.get("cost", 0) for s in sessions)
    turns = sum(s.get("turns", 0) for s in sessions)
    passed = all(c["ok"] for c in checks)
    print("%s  %s, try %d  (%d sessions, %d turns, $%.2f)" % (
        "PASS" if passed else "FAIL", name, n, len(sessions), turns, cost))
    for c in checks:
        print("   %s %s%s" % ("ok  " if c["ok"] else "FAIL", c["check"], ("  [%s]" % c["detail"]) if c["detail"] else ""))
    for i, s in enumerate(sessions, 1):
        if s.get("error"):
            print("   session %d ended with an error: %s" % (i, s["error"]))
    refused = w.refused()
    if refused:
        print("   note: Claude Code refused %d call%s, e.g. %s" % (
            len(refused), "" if len(refused) == 1 else "s", " ".join(refused[0].split())[:110]))
    return passed, cost


def report(tries):
    by_name = {}
    for t in tries:
        by_name.setdefault(t["scenario"], []).append(t["passed"])
    print()
    for name, passes in by_name.items():
        print("%-26s %d/%d tries passed" % (name, sum(passes), len(passes)))
    total = sum(t["cost"] for t in tries)
    print("total cost $%.2f" % total)
    return all(t["passed"] for t in tries)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=os.environ.get("NSIT_PRACTICE_REPO"), help="the practice repo to clone")
    ap.add_argument("--only", help="comma-separated scenario names")
    ap.add_argument("--tries", type=int, help="tries per scenario (config.json's by default)")
    ap.add_argument("--model", help="model alias (config.json's by default)")
    ap.add_argument("--parallel", type=int, default=1, help="tries to run at the same time, each in its own clone")
    ap.add_argument("--list", action="store_true", help="list the scenarios and exit")
    ap.add_argument("--recheck", metavar="RESULTS_DIR", help="re-run the checks on a finished run")
    args = ap.parse_args(argv)
    config = load_config()
    scenarios = cases.SCENARIOS
    if args.only:
        wanted = [n.strip() for n in args.only.split(",") if n.strip()]
        unknown = set(wanted) - {s["name"] for s in scenarios}
        if unknown:
            ap.error("no scenario named %s" % ", ".join(sorted(unknown)))
        scenarios = [s for s in scenarios if s["name"] in wanted]

    if args.list:
        for s in scenarios:
            print("%-26s job %-3s %d sessions, %d checks  %s" % (s["name"], s["job"], len(s["sessions"]),
                                                                  len(s["checks"]), s["title"]))
        return 0

    if args.recheck:
        with open(os.path.join(args.recheck, "summary.json"), encoding="utf-8") as f:
            summary = json.load(f)
        by_name = {s["name"]: s for s in cases.SCENARIOS}
        tries = []
        for t in summary["tries"]:
            if t["scenario"] not in by_name or (args.only and by_name[t["scenario"]] not in scenarios):
                continue
            w = Workspace(t["workdir"])
            if not os.path.isdir(w.root):
                print("skip %s try %d: %s is gone" % (t["scenario"], t["try"], w.root))
                continue
            for path in t["transcripts"]:
                with open(os.path.join(args.recheck, path), encoding="utf-8") as f:
                    w.sessions.append(parse_stream(f.read().splitlines()))
            checks = run_checks(by_name[t["scenario"]], w)
            passed, cost = print_try(t["scenario"], t["try"], checks, w)
            tries.append(dict(t, checks=checks, passed=passed, cost=cost))
        return 0 if report(tries) else 1

    if not args.repo or not os.path.isdir(os.path.join(args.repo, ".git")):
        ap.error("give the practice repo with --repo PATH or NSIT_PRACTICE_REPO (a git checkout)")
    if not shutil.which("claude"):
        ap.error("`claude` is not on PATH")
    model = args.model or config["model"]
    n_tries = args.tries or config["tries"]
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    results = os.path.join(HERE, "results", stamp)
    work = os.path.join(tempfile.gettempdir(), "nsit-scenarios", stamp)
    os.makedirs(results)
    print("practice repo at %s, model %s, %d tr%s each; clones in %s" % (
        config["practice_commit"], model, n_tries, "y" if n_tries == 1 else "ies", work))

    tries = []
    lock = threading.Lock()  # tries may run side by side: one printer and one summary writer at a time

    def one_try(scenario, n):
        label = "%s-t%d" % (scenario["name"], n)
        w = clone(args.repo, config["practice_commit"], os.path.join(work, label))
        w.creates = list(scenario.get("creates") or [])  # before the sessions: it decides the task's tools
        w.approve = list(scenario.get("approve") or [])
        for step in scenario["setup"]:
            step(w)
        transcripts = []
        wid, sessions = wording(scenario, n)
        for i, prompt in enumerate(sessions, 1):
            rel = "%s-s%d.jsonl" % (label, i)
            transcripts.append(rel)
            with lock:
                print("  %s session %d ..." % (label, i), flush=True)
            w.sessions.append(claude_session(w, prompt, config, model, os.path.join(results, rel)))
            for step in scenario.get("between", {}).get(i, []):
                step(w)
        checks = run_checks(scenario, w)
        with lock:
            passed, cost = print_try(scenario["name"], n, checks, w)
            sys.stdout.flush()
            tries.append({"scenario": scenario["name"], "job": scenario["job"], "try": n, "wording": wid, "workdir": w.root,
                          "transcripts": transcripts, "checks": checks, "passed": passed, "cost": cost,
                          "turns": sum(s["turns"] for s in w.sessions), "refused": len(w.refused()),
                          "answers": [s["result"][:500] for s in w.sessions]})
            tries.sort(key=lambda t: ([s["name"] for s in scenarios].index(t["scenario"]), t["try"]))
            with open(os.path.join(results, "summary.json"), "w", encoding="utf-8") as f:
                json.dump({"stamp": stamp, "commit": config["practice_commit"], "model": model, "tries": tries},
                          f, indent=2, ensure_ascii=False)

    jobs = [(s, n) for n in range(1, n_tries + 1) for s in scenarios]
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.parallel)) as pool:
        for future in concurrent.futures.as_completed([pool.submit(one_try, s, n) for s, n in jobs]):
            error = future.exception()
            if error:  # a try that could not even run (a clone failed): say so, keep the others going
                with lock:
                    print("ERROR a try could not run: %s: %s" % (type(error).__name__, error), flush=True)
    ok = report(tries) and len(tries) == len(jobs)
    print("results in %s" % os.path.relpath(results, ROOT))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
