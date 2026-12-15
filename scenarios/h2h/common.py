"""Shared parts of the head-to-head: running a Claude session, reading its stream, and the spend ledger.

Everything here runs on Linux (the Ubuntu install on the owner's Windows machine), with the Claude Code
that `claude` finds there. Standard library only.
"""

import glob
import json
import os
import re
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SPEND = os.path.join(HERE, "spend.jsonl")
LIMIT_USD = 25.0  # the owner's limit for the whole head-to-head: stop and ask before going over (q12)


# -- the spend ledger -----------------------------------------------------------------------------------

def spent():
    """Dollars spent so far, at list prices, as Claude Code reports each session's cost."""
    total = 0.0
    if os.path.exists(SPEND):
        with open(SPEND, encoding="utf-8") as f:
            for line in f:
                try:
                    total += float(json.loads(line).get("cost") or 0)
                except ValueError:
                    pass
    return total


def record_spend(what, cost):
    with open(SPEND, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "what": what,
                            "cost": round(float(cost), 4)}) + "\n")


def check_budget(estimate, allow_over=False):
    """Refuse to start when this run could take the total past the limit, unless the owner said yes."""
    so_far = spent()
    if so_far + estimate > LIMIT_USD and not allow_over:
        raise SystemExit("This run could cost about $%.2f, and $%.2f is spent already: together that passes the "
                         "$%.0f limit. Ask the owner first; with their yes, pass --allow-over."
                         % (estimate, so_far, LIMIT_USD))
    return so_far


# -- Node for Precedent ---------------------------------------------------------------------------------

def node_path():
    """A bin folder with Node 18 or newer, put first on PATH for every opponent.

    Ubuntu's own node is v12, and Precedent's hooks run `node ... || true`: with v12 they would quietly
    do nothing, and Precedent would look worse than it is."""
    want = os.environ.get("H2H_NODE_BIN")
    if want:
        return want
    found = []
    for d in glob.glob(os.path.expanduser("~/.nvm/versions/node/v*/bin")):
        m = re.search(r"/v(\d+)\.(\d+)\.(\d+)/bin$", d)
        if m and int(m.group(1)) >= 18:
            found.append((tuple(int(x) for x in m.groups()), d))
    if not found:
        raise SystemExit("No Node 18 or newer under ~/.nvm: Precedent needs it. Set H2H_NODE_BIN to its bin folder.")
    return max(found)[1]


def session_env(extra=None):
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    env.update(extra or {})
    for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_CODE_PLUGIN_DIRS"):
        env.pop(k, None)
    env["PATH"] = node_path() + os.pathsep + env.get("PATH", "")
    return env


# -- a Claude session -----------------------------------------------------------------------------------

def parse_stream(text):
    """One session's stream-json output: what Claude said, its tool calls and their results, the hook
    messages, and the cost."""
    s = {"session_id": None, "result": "", "texts": [], "calls": [], "results": [], "hooks": [],
         "cost": 0.0, "turns": 0, "error": None}
    ended, said = False, []
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            if line.strip():
                said.append(line.strip())
            continue
        if not isinstance(ev, dict):
            continue
        kind = ev.get("type")
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        content = msg.get("content")
        if kind == "system" and ev.get("subtype") == "init":
            s["session_id"] = ev.get("session_id")
        elif kind == "system" and ev.get("subtype") == "hook_response":
            out = "\n".join(str(ev.get(k) or "") for k in ("stdout", "stderr", "output") if ev.get(k))
            if out.strip():
                s["hooks"].append({"event": ev.get("hook_event") or ev.get("hook_name") or "", "text": out.strip()})
        elif kind == "assistant" and isinstance(content, list):
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    s["texts"].append(str(b.get("text") or ""))
                elif b.get("type") == "tool_use":
                    s["calls"].append({"id": b.get("id"), "tool": b.get("name"), "input": b.get("input") or {}})
        elif kind == "user" and isinstance(content, list):
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    t = b.get("content")
                    if isinstance(t, list):
                        t = " ".join(x.get("text", "") for x in t if isinstance(x, dict))
                    s["results"].append({"id": b.get("tool_use_id"), "text": str(t or ""), "error": bool(b.get("is_error"))})
        elif kind == "result":
            ended = True
            s["result"] = ev.get("result") or ""
            s["cost"] = float(ev.get("total_cost_usd") or 0)
            s["turns"] = int(ev.get("num_turns") or 0)
            if ev.get("is_error"):
                s["error"] = ev.get("subtype") or "error"
    if not ended:  # the session never ran: `error: unknown option '--help prints ...'` ran nothing in round one
        s["error"] = "no result: " + (said[0][:200] if said else "no output")
    return s


def claude_command(model, plugin_dirs=(), allowed=(), tools=None, resume=None, max_budget=None):
    """The `claude -p` command line, without the prompt, which goes on stdin."""
    cmd = ["claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
           "--include-hook-events", "--setting-sources", "project,local", "--strict-mcp-config"]
    for d in plugin_dirs:
        cmd += ["--plugin-dir", d]
    if tools is not None:
        cmd += ["--tools", tools]  # "" gives the session no tools at all
    if resume:
        cmd += ["--resume", resume]
    if max_budget:
        cmd += ["--max-budget-usd", "%.2f" % max_budget]
    if allowed:
        cmd += ["--allowedTools"] + list(allowed)  # last: it takes every word after it
    return cmd


def claude(prompt, cwd, model, transcript, plugin_dirs=(), allowed=(), tools=None, resume=None,
           timeout=300, max_budget=None, what="session", env=None):
    """Run one `claude -p` session and return parse_stream()'s result. Its cost goes in the ledger."""
    cmd = claude_command(model, plugin_dirs, allowed, tools, resume, max_budget)
    try:
        # The prompt goes on stdin: as an argument, one that starts with "--" is read as an option.
        out = subprocess.run(cmd, cwd=cwd, env=session_env(env), input=prompt, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=timeout).stdout
        timed_out = False
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ""
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
        timed_out = True
    os.makedirs(os.path.dirname(transcript), exist_ok=True)
    with open(transcript, "w", encoding="utf-8") as f:
        f.write(out)
    s = parse_stream(out)
    if timed_out:
        s["error"] = "timed out after %ss" % timeout
    record_spend(what, s["cost"])
    return s


def json_block(text):
    """The last ```json fenced block in a reply, parsed; or the whole reply if it is JSON."""
    blocks = re.findall(r"```(?:json)?\s*\n(.*?)\n```", text, re.S)
    for raw in reversed(blocks or [text]):
        try:
            return json.loads(raw)
        except ValueError:
            continue
    raise ValueError("no JSON in the reply")
