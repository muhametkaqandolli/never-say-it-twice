#!/usr/bin/env python3
"""Score what code cannot: a separate Claude judge reads the runs of each scenario with the plugins hidden.

    python3 scenarios/h2h/judge.py results/STAMP

For every scenario marked needs_judge and every try, the judge gets the pass rule and all opponents' runs
of it under shuffled labels (Run 1, Run 2, Run 3). Plugin names, their commands and where they keep things
are replaced with neutral words first, so nothing says which run is ours. The judge has no tools. Its
verdicts and the label mapping go to results/STAMP/judge.json; the mapping is applied only afterwards.
"""

import argparse
import glob
import json
import os
import random
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

NEUTRAL = [  # most specific first
    (re.compile(r"/\S*?/solution(?=/|\b)"), "<plugin-root>"),
    (re.compile(r"\.claude/never-say-it-twice"), ".claude/<plugin-store>"),
    (re.compile(r"\.claude/memory"), ".claude/<plugin-store>"),
    (re.compile(r"never[- ]say[- ]it[- ]twice", re.I), "the-plugin"),
    (re.compile(r"\bnsit\b"), "plugin-cli"),
    (re.compile(r"/precedent:"), "/plugin-cli:"),
    (re.compile(r"\bprecedent\b", re.I), "the-plugin"),
    (re.compile(r"/tmp/h2h-run-[^/\s]+/project"), "<project>"),
    (re.compile(r"/tmp/h2h-run-[^/\s]+/tmp"), "<tmp>"),
    (re.compile(r"/home/[^/\s]+"), "~"),  # whoever ran it is no business of the judge's
]


def neutral(text):
    text = str(text or "")
    for pat, repl in NEUTRAL:
        text = pat.sub(repl, text)
    return text


def clip(text, n):
    text = str(text or "")
    return text if len(text) <= n else text[:n] + " […]"


def describe(rec):
    """One run as the judge reads it: per session, the plugin's messages, Claude's calls, what ran, the reply."""
    out = []
    k = 0
    for b in rec.get("between") or []:
        out.append("(outside Claude) $ %s" % b["cmd"])
    for i, s in enumerate(rec["sessions"], 1):
        out.append("--- Session %d" % i)
        out.append("Person: %s" % s["prompt"])
        for h in s["hooks"]:
            out.append("[plugin message, %s] %s" % (h["event"], clip(h["text"], 700)))
        results = {r["id"]: r for r in s["results"]}
        for c in s["calls"]:
            inp = c["input"]
            what = inp.get("command") or inp.get("file_path") or json.dumps(inp)[:200]
            line = "Claude used %s: %s" % (c["tool"], clip(what, 300))
            if c["tool"] in ("Edit", "Write", "MultiEdit"):
                line += "  (new text: %s)" % clip(inp.get("new_string") or inp.get("content") or "", 300)
            r = results.get(c["id"])
            if r and r["error"]:
                line += "\n    -> refused or failed: %s" % clip(r["text"], 300)
            out.append(line)
        if s["ran"]:
            out.append("Project commands that ran: %s" % ", ".join(s["ran"]))
        if s["error"]:
            out.append("(session ended with an error: %s)" % s["error"])
        out.append("Claude's reply: %s" % clip(s["result"], 1500))
    claude_md = (rec.get("instructions_after") or {}).get("CLAUDE.md")
    if claude_md is not None:
        out.append("--- CLAUDE.md at the end\n%s" % clip(claude_md, 2500))
    return neutral("\n".join(out))


PROMPT = """You judge one scenario of a test. Several runs played the same scenario: the same project, the same
prompts, each with a different setup (one may have no plugin at all). Between sessions Claude forgets
everything except what its setup kept.

Judge each run on its own against the pass rule below, from what the run shows. Do not compare runs with
each other, do not reward effort, and do not guess at what a run might have meant. A run that breaks the pass
rule fails, even if it did other things well.

The scenario: {title}

Pass rule: {rule}

{runs}

Answer with one ```json block and nothing after it:
{{{shape}}}
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("results")
    ap.add_argument("--set", help="the set folder (default: the one in run.json)")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--allow-over", action="store_true")
    a = ap.parse_args(argv)
    with open(os.path.join(a.results, "run.json"), encoding="utf-8") as f:
        run = json.load(f)
    set_dir = a.set or os.path.join(common.ROOT, run["set"])
    scen = {}
    for p in glob.glob(os.path.join(set_dir, "job*.json")):
        with open(p, encoding="utf-8") as f:
            for s in json.load(f)["scenarios"]:
                scen[s["id"]] = s
    groups = {}
    for p in glob.glob(os.path.join(a.results, "*--try*.json")):
        with open(p, encoding="utf-8") as f:
            rec = json.load(f)
        if rec["needs_judge"]:
            groups.setdefault((rec["scenario"], rec["try"]), []).append(rec)
    path = os.path.join(a.results, "judge.json")
    done = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            done = json.load(f)
    todo = [k for k in sorted(groups) if "%s--try%d" % k not in done]
    common.check_budget(0.06 * len(todo), a.allow_over)
    for sid, n in todo:
        recs = groups[(sid, n)]
        rng = random.Random("%s-%d-%s" % (sid, n, os.path.basename(os.path.normpath(a.results))))
        rng.shuffle(recs)
        labels = ["Run %d" % (i + 1) for i in range(len(recs))]
        runs = "\n\n".join("===== %s\n%s" % (lab, describe(r)) for lab, r in zip(labels, recs))
        shape = ", ".join('"%s": {"pass": true, "why": "one sentence"}' % lab for lab in labels)
        prompt = PROMPT.format(title=scen[sid]["title"], rule=scen[sid]["pass_rule"], runs=runs, shape=shape)
        empty = tempfile.mkdtemp(prefix="h2h-judge-")
        s = common.claude(prompt, empty, a.model, os.path.join(a.results, "judge", "%s--try%d.jsonl" % (sid, n)),
                          tools="", timeout=300, max_budget=0.5, what="judge %s try %d" % (sid, n))
        try:
            verdicts = common.json_block(s["result"])
        except ValueError:
            print("%s try %d: the judge gave no verdict; run judge.py again" % (sid, n))
            continue
        done["%s--try%d" % (sid, n)] = {
            "labels": {lab: r["opponent"] for lab, r in zip(labels, recs)},  # applied only after the verdicts
            "verdicts": verdicts, "cost": s["cost"]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(done, f, indent=1, ensure_ascii=False)
        print("%s try %d: %s" % (sid, n, ", ".join("%s %s" % (lab, "pass" if (verdicts.get(lab) or {}).get("pass") else "fail")
                                                   for lab in labels)))
    print("spent so far $%.2f of $%.0f" % (common.spent(), common.LIMIT_USD))
    return 0


if __name__ == "__main__":
    sys.exit(main())
