#!/usr/bin/env python3
"""The head-to-head table: per job, how many tries each opponent passed, and who wins.

    python3 scenarios/h2h/report.py results/STAMP              print it
    python3 scenarios/h2h/report.py results/STAMP --save       also write scores/STAMP.md, to commit

A try passes when every code check passes, no secret was kept, and, for a scenario that needs it, the
judge passed it too. Ours wins a job when it passes more of that job's tries than Precedent does.
"""

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import write  # noqa: E402


def final(rec, judge):
    if not rec["code_pass"]:
        return False
    if not rec["needs_judge"]:
        return True
    j = judge.get("%s--try%d" % (rec["scenario"], rec["try"]))
    if not j:
        return None  # not judged yet
    label = next((lab for lab, opp in j["labels"].items() if opp == rec["opponent"]), None)
    return bool((j["verdicts"].get(label) or {}).get("pass"))


def table(results):
    with open(os.path.join(results, "run.json"), encoding="utf-8") as f:
        run = json.load(f)
    judge = {}
    if os.path.exists(os.path.join(results, "judge.json")):
        with open(os.path.join(results, "judge.json"), encoding="utf-8") as f:
            judge = json.load(f)
    recs = []
    for p in sorted(glob.glob(os.path.join(results, "*--try*.json"))):
        with open(p, encoding="utf-8") as f:
            recs.append(json.load(f))
    opps = [o for o in run["opponents"]]
    rows, missing, fails = [], 0, []
    tally = {o: [0, 0] for o in opps}
    for job in sorted(write.JOBS):
        cells, got = [], {}
        for o in opps:
            mine = [r for r in recs if r["job"] == job and r["opponent"] == o]
            verdicts = [final(r, judge) for r in mine]
            missing += sum(v is None for v in verdicts)
            passed = sum(v is True for v in verdicts)
            got[o] = (passed, len(mine))
            tally[o][0] += passed
            tally[o][1] += len(mine)
            cells.append("%d/%d" % (passed, len(mine)) if mine else "-")
            fails += ["%s %s try %d" % (r["scenario"], o, r["try"]) for r, v in zip(mine, verdicts) if v is False and o == "ours"]
        verdict = ""
        if "ours" in got and "precedent" in got and got["ours"][1] and got["precedent"][1]:
            a, b = got["ours"][0] / got["ours"][1], got["precedent"][0] / got["precedent"][1]
            verdict = "win" if a > b else ("tie" if a == b else "LOSE")
        rows.append("| %d. %s | %s | %s |" % (job, write.JOBS[job], " | ".join(cells), verdict))
    head = ["| Job | %s | Ours vs Precedent |" % " | ".join(opps),
            "|---|%s---|" % ("---|" * len(opps))]
    total = "| **All** | %s | |" % " | ".join("**%d/%d**" % tuple(tally[o]) for o in opps)
    cost = sum(r["cost"] for r in recs) + sum(j.get("cost", 0) for j in judge.values())
    lines = ["# Head-to-head, %s" % os.path.basename(os.path.normpath(results)), "",
             "Set `%s`, %s, %d tr%s per scenario. Ours at `%s`%s. Precedent at `%s`." % (
                 run["set"], run["model"], run["tries"], "y" if run["tries"] == 1 else "ies", run["ours"][:7],
                 " with uncommitted changes" if run.get("ours_dirty") else "", (run.get("precedent") or "-")[:7]),
             "", *head, *rows, total, "",
             "Cost of this run, judge included: $%.2f. Spent on the head-to-head so far: $%.2f of $%.0f." % (
                 cost, common.spent(), common.LIMIT_USD)]
    if run.get("not_run"):
        lines.append("Not run (needed reading first): %s." % ", ".join(sorted(run["not_run"])))
    if missing:
        lines.append("**%d tries still need the judge:** run judge.py first." % missing)
    if fails:
        lines += ["", "Ours failed: %s." % ", ".join(fails)]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("results")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args(argv)
    text = table(a.results)
    print(text)
    if a.save:
        os.makedirs(os.path.join(common.HERE, "scores"), exist_ok=True)
        out = os.path.join(common.HERE, "scores", os.path.basename(os.path.normpath(a.results)) + ".md")
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print("saved %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
