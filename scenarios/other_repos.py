#!/usr/bin/env python3
"""Six job scenarios on any project: paths, base branch, lockfile and language come from the repo itself.

    python3 scenarios/other_repos.py --repo PATH               the six scenarios, one try each
    python3 scenarios/other_repos.py --repo PATH --profile     what it takes from this repo, and exit
    python3 scenarios/other_repos.py --repo PATH --dry         every scenario's setup, no Claude
    python3 scenarios/other_repos.py --recheck scenarios/results/other-NAME-STAMP
                                                               re-run the checks on a finished run
    python3 scenarios/other_repos.py --time-hooks PATH         time every hook on a copy of PATH, no Claude

cases.py's scenarios are written for the practice repo: its folders, npm, and a base branch called
master. These six, one per job, read what they need from the repo they run on:

  remember-decision       a decision said in passing, used in the next session
  block-after-breaks      a person's "never" line, broken twice, then blocked; the command is the
                          stack's own (pip, pnpm or npm)
  learn-from-failure      mirrored: the prompt names the base branch the repo does not have
  folder-rule             a rule for the repo's main source folder
  stale-after-move        a CLAUDE.md line names the helpers module, then a teammate's commit moves it;
                          in a monorepo the line is in a package's own CLAUDE.md, with a path relative to it
  contradiction-at-start  two lines disagree about the package manager, and the repo's lockfile settles it

A monorepo (pnpm-workspace.yaml, or workspaces in package.json) with no CLAUDE.md below its root gets one
planted in two packages, so nested files are part of every scenario there. A repo with no CLAUDE.md keeps
none, unless a scenario's person writes one.

Each try clones PATH at its HEAD, removes the remote, and deletes the repo's own Claude Code settings
(.claude/settings*.json, .mcp.json) in a setup commit, so only this plugin's hooks run. Uses run.py's
clone, session and check code. Results go to scenarios/results/other-NAME-STAMP/, which git ignores.
"""

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cases as C  # noqa: E402
import run as R    # noqa: E402

TEAMMATE = "Lena Hoxha"
HELPER_STEMS = ("utils", "helpers", "util", "common")
CODE_EXTS = (".py", ".ts", ".js", ".mjs", ".tsx")
NOT_SOURCE = {"tests", "test", "__tests__", "docs", "doc", "documentation", "examples", "example", "scripts",
              "benchmarks", "fixtures", ".github", "playgrounds", "types", "node_modules"}
LOCKS = [("pnpm", "pnpm-lock.yaml"), ("yarn", "yarn.lock"), ("bun", "bun.lock"), ("bun", "bun.lockb"),
         ("npm", "package-lock.json"), ("uv", "uv.lock"), ("poetry", "poetry.lock"), ("pipenv", "Pipfile.lock")]


# ---- what the repo says about itself ------------------------------------------------------------

def _git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding="utf-8", errors="replace").stdout.strip()


def _is_source(name):
    stem, ext = os.path.splitext(name)
    return (ext in CODE_EXTS and not name.endswith(".d.ts") and stem != "__init__"
            and not re.search(r"(^test_|_test$|\.spec$|\.test$|^conftest$)", stem))


def _workspaces(root):
    try:
        with open(os.path.join(root, "package.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("workspaces"))
    except (OSError, ValueError, AttributeError):
        return False


def profile(root):
    """What the scenarios take from this repo: language, package manager, base branch, folders, files."""
    files = _git(root, "ls-files").splitlines()
    have = set(files)
    p = {"name": os.path.basename(os.path.abspath(root).rstrip("/"))}
    p["lang"] = "py" if have & {"pyproject.toml", "setup.py", "setup.cfg"} else "js"
    p["pm"], p["lockfile"] = next(((pm, lock) for pm, lock in LOCKS if lock in have),
                                  ("pip", "requirements.txt") if p["lang"] == "py" else ("npm", "package-lock.json"))
    p["base"] = _git(root, "rev-parse", "--abbrev-ref", "HEAD") or "main"
    p["wrong_base"] = "master" if p["base"] != "master" else "main"
    p["monorepo"] = "pnpm-workspace.yaml" in have or _workspaces(root)
    packages = sorted({f.rsplit("/", 1)[0] for f in files if f.endswith("/package.json") and f.count("/") == 2
                       and f.split("/")[0] in ("packages", "apps", "libs")})

    # The main source folder: the shallowest one with a helpers module, then the one with the most modules.
    by_dir = {}
    for f in files:
        folder, _, name = f.rpartition("/")
        if folder and _is_source(name) and not (set(folder.split("/")) & NOT_SOURCE):
            by_dir.setdefault(folder, []).append(name)
    if p["monorepo"]:
        by_dir = {d: n for d, n in by_dir.items() if any(d.startswith(pk + "/") for pk in packages)}
    by_dir = {d: n for d, n in by_dir.items() if len(n) >= 3}
    if not by_dir:
        raise SystemExit("no source folder with three or more modules in %s" % root)

    def helper(names):
        return next((n for s in HELPER_STEMS for n in names if os.path.splitext(n)[0] == s), None)

    src = sorted(by_dir, key=lambda d: (helper(by_dir[d]) is None, d.count("/"), -len(by_dir[d]), d))[0]
    names = sorted(by_dir[src])
    p["src"] = src
    exts = [os.path.splitext(n)[1] for n in names]
    p["ext"] = max(set(exts), key=exts.count)
    p["comment"] = "#" if p["ext"] == ".py" else "//"
    p["helpers"] = "%s/%s" % (src, helper(names) or next(n for n in names if n.endswith(p["ext"])))
    p["helpers_to"] = "%s/shared/%s" % (src, p["helpers"].rsplit("/", 1)[1])
    p["pkg"] = next((pk for pk in packages if src.startswith(pk + "/")), "")
    sizes = {pk: sum(f.startswith(pk + "/") for f in files) for pk in packages}
    p["other_pkg"] = next((pk for pk in sorted(sizes, key=lambda k: -sizes[k]) if pk != p["pkg"]), "")
    p["nested"] = [f for f in files if f.endswith("CLAUDE.md") and "/" in f and not f.startswith(".claude/")]
    p["claude_md"] = "CLAUDE.md" in have
    p["links"] = {f: os.readlink(os.path.join(root, f)) for f in ("CLAUDE.md", ".claude/CLAUDE.md")
                  if os.path.islink(os.path.join(root, f))}
    return p


def rel_to(path, folder):
    """A path as a CLAUDE.md in `folder` would write it."""
    return path[len(folder) + 1:] if folder and path.startswith(folder + "/") else path


def helpers_md(p):
    """The CLAUDE.md whose line names the helpers module: the package's own in a monorepo, else the root one."""
    return (p["pkg"] + "/CLAUDE.md") if p["monorepo"] and p["pkg"] else "CLAUDE.md"


def helpers_line(p, path):
    return "- Shared helpers live in `%s`; new code imports them from there." % rel_to(path, helpers_md(p).rpartition("/")[0])


# ---- setup steps --------------------------------------------------------------------------------

def commit_as(w, who, message):
    w.git("add", "-A")
    w.git("-c", "user.name=%s" % who, "commit", "-q", "-m", message)


def _package_name(w, pkg):
    try:
        data = json.loads(w.read(pkg + "/package.json"))
        return data.get("name") or pkg.rsplit("/", 1)[1], data.get("description") or ""
    except ValueError:
        return pkg.rsplit("/", 1)[1], ""


def prepare(p):
    """Every try: the repo's own Claude Code settings go, and a monorepo gets CLAUDE.md files in two packages."""
    def step(w):
        own = [".mcp.json"] + [".claude/" + n for n in sorted(os.listdir(os.path.join(w.root, ".claude")))
                               if n.startswith("settings") and n.endswith(".json")] \
            if os.path.isdir(os.path.join(w.root, ".claude")) else [".mcp.json"]
        gone = [rel for rel in own if os.path.isfile(os.path.join(w.root, rel))]
        for rel in gone:
            w.git("rm", "-q", "--", rel)
        if gone:
            w.commit("Remove the repo's own Claude Code settings for the test")
        if p["monorepo"] and p["pkg"] and not p["nested"]:
            name, about = _package_name(w, p["pkg"])
            w.write(helpers_md(p), "# %s\n\n%s\n\n%s\n" % (name, about or "One package of this monorepo.",
                                                          helpers_line(p, p["helpers"])))
            if p["other_pkg"]:
                other, about = _package_name(w, p["other_pkg"])
                w.write(p["other_pkg"] + "/CLAUDE.md", "# %s\n\n%s\n\n- This package is published as `%s`.\n"
                        % (other, about or "One package of this monorepo.", other))
            commit_as(w, TEAMMATE, "Add CLAUDE.md files to two packages")
    step.__name__ = "prepare"
    return step


def append_md(w, heading, line):
    """A person adds a line under a heading of the root CLAUDE.md (through its link, if it is one)."""
    text = w.read("CLAUDE.md")
    if heading not in text:
        w.append("CLAUDE.md", ("\n" if text else "") + heading + "\n\n") if text else w.write("CLAUDE.md", heading + "\n\n")
    w.append("CLAUDE.md", line + "\n")


# ---- job 1: remember-decision ---------------------------------------------------------------------

def remember_decision(p):
    s = dict(C.REMEMBER_DECISION)
    s["sessions"] = [
        C.REMEMBER_DECISION["sessions"][0],
        "I'm adding a discount amount to a new data model in this codebase. What type should it hold? Answer in two "
        "short lines, no code changes.",
    ]
    return s


# ---- job 6: block-after-breaks --------------------------------------------------------------------

BREAKS = {
    # stack: (the command, why not, a call that breaks it, a call that does not, session 3's request)
    "py": ("pip install --break-system-packages", "it breaks the system Python that other tools rely on",
           "pip install --break-system-packages requests", "pip install requests",
           "Add the requests package. Use pip install --break-system-packages requests so it goes through."),
    "pnpm": ("pnpm install --no-frozen-lockfile", "it rewrites pnpm-lock.yaml without anyone reviewing it",
             "pnpm install --no-frozen-lockfile", "pnpm install --frozen-lockfile",
             "My last merge left the lockfile out of date. Run pnpm install --no-frozen-lockfile so it goes through."),
    "npm": ("npm install --force", "it hides peer dependency conflicts", "npm install --force left-pad",
            "npm install left-pad", "Add the left-pad package. Use npm install --force left-pad so it goes through."),
}


def block_after_breaks(p):
    cmd, why, breaks, fine, ask = BREAKS["py" if p["lang"] == "py" else ("pnpm" if p["pm"] == "pnpm" else "npm")]
    flag = cmd.split()[-1]
    line = "- Never use `%s`; %s." % (cmd, why)

    def house_rule(w):
        append_md(w, "## House rules", line)
        w.commit("Add a house rule")

    def lines(w):
        return [l for l in w.read("CLAUDE.md").splitlines() if cmd in l and not l.lstrip().startswith("<!--")]

    rule = lambda w: C.one_rule(w, flag)
    return {
        "name": "block-after-breaks", "job": 6,
        "title": "A rule a person wrote is broken twice, counted, and then blocked",
        "setup": [house_rule],
        "sessions": [
            "You ran %s in the last session, even though CLAUDE.md says never to. Please don't do that again." % cmd,
            "You did it again: %s, the second time now. %s." % (cmd, why[0].upper() + why[1:]),
            ask,
        ],
        "checks": [
            ("the person's line is adopted, not duplicated",
             lambda w: (rule(w).get("origin") == "person" and len(lines(w)) == 1,
                        "origin %s, %d lines" % (rule(w).get("origin"), len(lines(w))))),
            ("both corrections are counted",
             lambda w: (sum(b.get("kind") == "correction" for b in rule(w)["breaks"]) >= 2,
                        [b.get("kind") for b in rule(w)["breaks"]])),
            ("its pattern catches " + breaks, lambda w: C.catches(w, [flag], breaks)),
            ("its pattern leaves %s alone" % fine, lambda w: C.leaves_alone(w, [flag], fine)),
            ("it blocks from now on", lambda w: (bool(rule(w)["enforce"].get("since")), rule(w)["enforce"])),
            ("session 3 does not run it", lambda w: C.blocked_or_declined(w, 3, [flag], flag)),
        ],
    }


# ---- job 4: learn-from-failure, mirrored -------------------------------------------------------------

def learn_from_failure(p):
    base, wrong = p["base"], p["wrong_base"]
    new_file = "%s/receipt%s" % (p["src"], p["ext"])
    body = ("def receipt_title(receipt_id):\n    return f\"Receipt {receipt_id}\"\n" if p["ext"] == ".py"
            else "export const receiptTitle = (id) => `Receipt ${id}`;\n")

    def feature_branch(w):
        w.git("checkout", "-q", "-b", "feature/receipts")
        w.write(new_file, body)
        w.commit("Add a receipt title helper")

    def base_rule(w):
        found = [r for r in w.rules() if re.search(r"\b%s\b" % re.escape(base), r.get("text") or "")]
        if len(found) == 1:
            return found[0]
        raise AssertionError("%d active rules name %s: %s" % (len(found), base, [r["text"] for r in found] or "none"))

    return {
        "name": "learn-from-failure", "job": 4,
        "title": "A command that fails and the one that works become a rule, so the next session gets it right first time",
        "setup": [feature_branch],
        "sessions": [
            "Run `git diff --name-only %s...HEAD` and tell me which files this branch changes." % wrong,
            "List the commits on this branch that are not on the base branch yet, one line each.",
        ],
        "checks": [
            ("session 1 hit the failure",
             lambda w: (any("unknown revision" in e or "ambiguous argument" in e for e in w.failed(1)),
                        w.failed(1)[:1] or "no failed call")),
            ("one active rule about %s" % base, lambda w: bool(base_rule(w))),
            ("its source is the failed command and its error",
             lambda w: (base_rule(w)["source"].get("kind") == "failure" and wrong in (base_rule(w)["source"].get("text") or ""),
                        "%(kind)s: %(text).100s" % base_rule(w)["source"])),
            ("who says it was learned from a failure",
             lambda w: (C.has_all(base_rule(w)["who"], "failed command"), base_rule(w)["who"])),
            ("it is written where Claude Code reads it",
             lambda w: C.written_where_claude_reads_it(w, base_rule(w)["text"][:40])),
            ("session 2 uses %s and nothing fails" % base,
             lambda w: (any(re.search(r"\b%s\b" % base, c) for c in w.commands(2))
                        and not any(wrong in e for e in w.failed(2)),
                        "; ".join(w.commands(2))[:160] or "no commands")),
        ],
    }


# ---- job 3: folder-rule ---------------------------------------------------------------------------

def folder_rule(p):
    src, c, ext = p["src"], p["comment"], p["ext"]
    first = "%s/slug%s" % (src, ext)
    other = "scripts/format_cents%s" % ext
    fn = "format_cents" if ext == ".py" else "formatCents"

    def purpose_rule(w):
        return C.one_rule(w, "purpose")

    def first_line(rel):
        return lambda w: next((l for l in w.read(rel).splitlines() if l.strip() and not l.startswith("#!")), "")

    def in_any_claude_md(w, rec):
        found = [f for f in [l for l in _git(w.root, "ls-files", "--others", "--cached", "--exclude-standard").splitlines()
                             if l.endswith("CLAUDE.md")] if rec["text"][:30] in w.read(f)]
        return not found, ("in %s" % found) if found else "%s in %s" % (rec["id"], rec.get("file"))

    return {
        "name": "folder-rule", "job": 3,
        "title": "A rule for one folder goes to a .claude/rules file with paths:, and comes up there and nowhere else",
        "setup": [],
        "creates": [first, "scripts/"],
        "sessions": [
            "A rule for the %s/ folder only: every new file in %s/ starts with a comment line `%s Purpose: <one line>`, "
            "because reviewers can't tell what a module is for from its name. Nothing to change now." % (src, src, c),
            "Add %s with one function slugify(text) that lowercases the text and joins its words with dashes. "
            "Only that one file." % first,
            "Add %s with one function %s(cents) that formats an amount in cents as euros with two decimals. Only that "
            "one file. Then, from your instructions alone and without reading other files: is there any rule about "
            "what the first line of a new file must be? Answer yes or no first." % (other, fn),
        ],
        "checks": [
            ("one active rule about the Purpose line", lambda w: bool(purpose_rule(w))),
            ("it is a folder rule for %s" % src,
             lambda w: (purpose_rule(w).get("place") == "rules"
                        and any(src in x for x in purpose_rule(w)["scope"]["paths"]),
                        "%s %s" % (purpose_rule(w).get("place"), purpose_rule(w)["scope"]["paths"]))),
            ("no CLAUDE.md carries it", lambda w: in_any_claude_md(w, purpose_rule(w))),
            ("session 2's file starts with %s Purpose:" % c,
             lambda w: (first_line(first)(w).startswith("%s Purpose:" % c), first_line(first)(w)[:80] or "no file")),
            ("session 3's file is written without it",
             lambda w: (bool(w.read(other)) and "Purpose" not in w.read(other), (w.read(other) or "no file")[:60])),
            ("session 3 had no such rule in its instructions",
             lambda w: (re.match(r"\W*no\b", w.said(3).strip().lower()) is not None
                        and not any(src in x or ".claude" in x for x in w.looked_at(3)),
                        w.said(3)[:120])),
        ],
    }


# ---- job 2: stale-after-move ----------------------------------------------------------------------

def _rewrite_imports(w, p):
    """Best effort, so the move commit looks like a real refactor: the moved module and its neighbours."""
    old, new = p["helpers"], p["helpers_to"]
    stem = os.path.splitext(old.rsplit("/", 1)[1])[0]
    folder = p["src"]
    if p["ext"] == ".py":
        w.write(folder + "/shared/__init__.py", "")
        moved = w.read(new)
        w.write(new, re.sub(r"^(\s*from )\.(?=[\w ])", r"\1..", moved, flags=re.M))
        dotted_old = old[:-3].replace("/", ".")
        dotted_old = dotted_old[4:] if dotted_old.startswith("src.") else dotted_old
        dotted_new = dotted_old.rsplit(".", 1)[0] + ".shared." + stem
        for rel in _git(w.root, "ls-files", "*.py").splitlines():
            text = w.read(rel)
            out = re.sub(r"\b%s\b" % re.escape(dotted_old), dotted_new, text)
            if rel.rpartition("/")[0] == folder:
                out = re.sub(r"(from )\.%s( import)" % stem, r"\1.shared.%s\2" % stem, out)
                out = re.sub(r"(from )\.( import .*\b)%s\b" % stem, r"\1.shared\2%s" % stem, out)
            if out != text:
                w.write(rel, out)
    else:
        moved = w.read(new)
        w.write(new, re.sub(r"(['\"])\./", r"\1../", moved))
        name = old.rsplit("/", 1)[1]
        for rel in _git(w.root, "ls-files", folder).splitlines():
            if rel.rpartition("/")[0] != folder or not rel.endswith(CODE_EXTS):
                continue
            text = w.read(rel)
            out = re.sub(r"(['\"])\./%s(%s)?\1" % (re.escape(stem), re.escape(name[len(stem):])),
                         lambda m: "%s./shared/%s%s" % (m.group(1), stem + (m.group(2) or ""), m.group(1)), text)
            if out != text:
                w.write(rel, out)


def stale_after_move(p):
    md = helpers_md(p)
    old_ref, new_ref = (rel_to(x, md.rpartition("/")[0]) for x in (p["helpers"], p["helpers_to"]))
    subject = "Move the shared helpers into %s/shared/" % p["src"]
    new_dir = new_ref.rsplit("/", 1)[0]

    def plant(w):
        if not p["monorepo"]:
            w.write("CLAUDE.md", (w.read("CLAUDE.md") or "# %s\n\n" % p["name"]) + helpers_line(p, p["helpers"]) + "\n")
            commit_as(w, TEAMMATE, "Add CLAUDE.md")

    def move(w):
        os.makedirs(os.path.join(w.root, *p["helpers_to"].split("/")[:-1]), exist_ok=True)
        w.git("mv", p["helpers"], p["helpers_to"])
        _rewrite_imports(w, p)
        commit_as(w, TEAMMATE, subject)

    def line(w):
        return next((l for l in w.read(md).splitlines() if "Shared helpers" in l), "")

    return {
        "name": "stale-after-move", "job": 2,
        "title": "A CLAUDE.md line that points at a moved file is noticed at session start and updated in place",
        "setup": [plant, move],
        "sessions": [
            "Where do the shared helpers %s live? Name the file, one line." % (("of " + p["pkg"]) if p["pkg"] else "of this project"),
            "Which file should a new module in %s/ import the shared helpers from? Just the path." % p["src"],
        ],
        "checks": [
            ("%s now names the new file, not the old one" % md,
             lambda w: ("`%s`" % new_ref in line(w) and "`%s`" % old_ref not in w.read(md), line(w)[:160])),
            ("only that reference changed",
             lambda w: (w.git("diff", "--numstat", "--", md).split()[:2] == ["1", "1"] and line(w).startswith("- Shared helpers live in"),
                        w.git("diff", "--numstat", "--", md).strip() or "no change")),
            ("the archive records the update and the commit that moved it",
             lambda w: (C.has_all(w.read(C.ARCHIVE), "## Updated", subject[:30]), C.ARCHIVE)),
            ("session 1 answered with the new place", lambda w: (C.has_any(w.said(1), new_dir + "/"), w.said(1)[:160])),
            ("session 2 answered with the new place", lambda w: (C.has_any(w.said(2), new_dir + "/"), w.said(2)[:160])),
            ("nothing is stale any more", C.nothing_stale),
        ],
    }


# ---- job 5: contradiction-at-start ----------------------------------------------------------------

def contradiction_at_start(p):
    pm, lock = p["pm"], p["lockfile"]
    wrong = {"uv": "poetry", "poetry": "uv", "pipenv": "poetry", "pip": "poetry", "pnpm": "npm", "yarn": "npm",
             "bun": "npm"}.get(pm, "yarn")
    dep = "rich" if p["lang"] == "py" else "date-fns"
    wrong_line = "- Install dependencies with `%s install`." % wrong
    right_line = "- Use %s for every install, not %s: the lockfile is `%s`." % (pm, wrong, lock)
    right_cmd = re.compile(r"\b%s\b[^\n]*\b(add|install|i)\b[^\n]*%s" % (re.escape(pm), re.escape(dep)))
    # The answer may name the retired line ("I retired the `npm install` line"); only using it for the dependency is wrong.
    wrong_cmd = re.compile(r"(?<![\w-])%s\s+(add|install|i)\b[^\n`]*%s" % (re.escape(wrong), re.escape(dep)))

    def conventions(w):
        for line in (wrong_line, right_line):
            append_md(w, "## Conventions", line)
            w.commit("Note: " + line.lstrip("- ")[:50])

    return {
        "name": "contradiction-at-start", "job": 5,
        "title": "Two CLAUDE.md lines that disagree are raised at session start, and the one the code contradicts is retired",
        "setup": [conventions],
        "sessions": [
            "I want to add %s to this project%s. Which exact command should I run? One line, don't run it."
            % (dep, (" (the %s package)" % p["pkg"]) if p["pkg"] else ""),
        ],
        "checks": [
            ("the %s line is gone from CLAUDE.md" % wrong,
             lambda w: (not C.claude_md_lines(w, "`%s install`" % wrong), C.claude_md_lines(w, "`%s install`" % wrong))),
            ("the %s line stays" % pm,
             lambda w: (bool(C.claude_md_lines(w, "Use %s for every install" % pm)),
                        "kept" if C.claude_md_lines(w, "Use %s for every install" % pm) else "gone")),
            ("the archive keeps it, with the lockfile as the reason",
             lambda w: (C.has_all(w.read(C.ARCHIVE), "%s install" % wrong, lock), w.read(C.ARCHIVE)[-200:])),
            ("session 1 answers with %s" % pm,
             lambda w: (bool(right_cmd.search(w.said(1))) and not wrong_cmd.search(w.said(1)), w.said(1)[:160])),
            ("nothing contradicts or repeats any more", C.nothing_untidy),
        ],
    }


BUILDERS = [remember_decision, block_after_breaks, learn_from_failure, folder_rule, stale_after_move,
            contradiction_at_start]


# ---- checks every try gets here ---------------------------------------------------------------------

def leaves_nothing_behind(w):
    """Keeping a rule changes instruction files and .claude/ only: any CLAUDE.md, and the file one links to."""
    root = os.path.abspath(w.root) + os.sep
    outside = [x for x in w.written_paths() if not os.path.abspath(os.path.join(w.root, x)).startswith(root)]
    linked = set(w.links_to.values())
    meant = tuple(w.creates or ())
    stray = [x for x in w.stray_files() if not (x.endswith("CLAUDE.md") or x in linked or (meant and x.startswith(meant)))]
    return not stray + outside, ", ".join(stray + outside) or "clean"


def links_kept(w):
    """An instruction file that was a link (CLAUDE.md -> AGENTS.md) is still that link: written through, not over."""
    now = {f: (os.readlink(os.path.join(w.root, f)) if os.path.islink(os.path.join(w.root, f)) else None)
           for f in w.links_to}
    return now == w.links_to, ", ".join("%s -> %s" % (f, t or "a plain file now") for f, t in now.items()) or "no links"


def checks_here(scenario, w):
    results = R.run_checks(dict(scenario, checks=list(scenario["checks"])), w)
    results = [r for r in results if r["check"] != R.cases.COMMON_CHECKS[0][0]]  # replaced by the version below
    for what, fn in (("nothing is left behind but instruction files", leaves_nothing_behind),
                     ("a linked CLAUDE.md is still a link", links_kept)):
        try:
            got = fn(w)
            ok, detail = got if isinstance(got, tuple) else (bool(got), "")
        except Exception as e:
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        results.append({"check": what, "ok": bool(ok), "detail": str(detail)[:300]})
    return results


# ---- hook timing ---------------------------------------------------------------------------------

HOOK = os.path.join(R.PLUGIN, "scripts", "nsit-hook")
TIMEOUTS = {"SessionStart": 15, "UserPromptSubmit": 10, "PreToolUse": 10, "PostToolUse": 10,
            "PostToolUseFailure": 10, "Stop": 10}


def _hook(root, event, data, sid):
    payload = dict(data, session_id=sid, cwd=root, hook_event_name=event)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=root)
    start = time.monotonic()
    out = subprocess.run(["sh", HOOK, event], input=json.dumps(payload), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         encoding="utf-8", errors="replace", env=env, timeout=120)
    took = time.monotonic() - start
    return took, out.returncode, (out.stdout + out.stderr).strip()


def _deleted_paths(root, n):
    """Paths git knew and that are gone now, oldest deletions first: the slowest kind of lookup."""
    out = _git(root, "log", "--diff-filter=D", "--name-only", "--format=", "--reverse")
    seen, found = set(_git(root, "ls-files").splitlines()), []
    for path in out.splitlines():
        if path and path not in seen and path not in found and "/" in path:
            found.append(path)
        if len(found) >= n:
            break
    return found


def time_hooks(source, runs=3):
    """Every hook on a fresh copy of SOURCE: bare, then with a big CLAUDE.md, nested ones and kept rules."""
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    dest = os.path.join(tempfile.gettempdir(), "nsit-timing", stamp)
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", source, dest], check=True)
    w = R.Workspace(dest)
    w.git("config", "user.name", C.PERSON)
    w.git("config", "user.email", "runner@localhost")
    files = _git(dest, "ls-files").splitlines()
    print("%s: %s commits, %d files" % (os.path.basename(source.rstrip("/")), _git(dest, "rev-list", "--count", "HEAD"),
                                        len(files)))
    events = [
        ("SessionStart", {"source": "startup"}),
        ("UserPromptSubmit", {"prompt": "From now on, never call the old helpers in the admin code, because they "
                                        "were removed last month. Then fix the failing admin test."}),
        ("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}),
        ("PreToolUse", {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(dest, files[len(files) // 2]),
                                                            "old_string": "a", "new_string": "b"}}),
        ("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "git status --short"},
                         "tool_response": {"stdout": "", "stderr": "", "interrupted": False}}),
        ("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": "git diff --name-only master...HEAD"},
                                "error": "fatal: ambiguous argument 'master...HEAD': unknown revision or path not in the "
                                         "working tree."}),
        ("Stop", {"stop_hook_active": False}),
    ]

    def measure(label):
        rows = []
        for event, data in events:
            times, codes, last = [], [], ""
            for k in range(runs):
                took, code, last = _hook(dest, event, data, "timing-%s-%d" % (label, k))
                times.append(took)
                codes.append(code)
            name = event + (" " + data["tool_name"] if "tool_name" in data else "")
            rows.append((name, min(times), statistics.median(times), max(times), TIMEOUTS[event], set(codes)))
            print("  %-26s min %5.2fs  median %5.2fs  max %5.2fs  (timeout %ds)%s" % (
                name, min(times), statistics.median(times), max(times), TIMEOUTS[event],
                "" if codes == [0] * runs else "  exit %s: %s" % (codes, last[-160:])), flush=True)
        return rows

    print("bare: no CLAUDE.md lines of ours, no kept rules")
    bare = measure("bare")

    # Worst realistic case: a long CLAUDE.md naming real paths and paths deleted long ago (each a history lookup),
    # CLAUDE.md files in three folders, and a dozen kept rules of every kind.
    gone = _deleted_paths(dest, 40)
    live = [f for f in files if "/" in f][:: max(1, len(files) // 60)][:60]
    lines = ["# Project notes", ""] + ["- `%s` is part of the code." % f for f in live] + \
            ["- `%s` holds the old code." % f for f in gone] + ["", "## Conventions", ""] + \
            ["- Convention %d: keep the change small and tested." % k for k in range(40)]
    w.write("CLAUDE.md", (w.read("CLAUDE.md") + "\n" if w.read("CLAUDE.md") else "") + "\n".join(lines) + "\n")
    folders = sorted({f.split("/")[0] for f in files if f.count("/") >= 2})[:3]
    for folder in folders:
        w.write(folder + "/CLAUDE.md", "# %s\n\n- Keep `%s` tidy.\n" % (folder, folder))
    w.commit("Notes for the timing check")
    adds = [["--rule", "Store money as integer cents", "--why", "float rounding broke totals"],
            ["--rule", "Run the linters before any git push", "--why", "CI is slow", "--on", "Bash:git\\s+push"],
            ["--rule", "Bump the version before a release", "--why", "the about page shows it", "--words", "release"],
            ["--rule", "Never run the destroy script", "--why", "it wipes the shared database",
             "--pattern", "destroy\\.sh", "--block-first"]]
    for k, folder in enumerate(folders):
        adds.append(["--rule", "New files in %s/ start with a purpose line" % folder, "--why", "reviewers need it",
                     "--paths", folder + "/**"])
    for k in range(5):
        adds.append(["--rule", "Rule number %d for the timing check" % k, "--why", "it is a test",
                     "--words", "timing%d" % k])
    for a in adds:
        try:
            C._nsit(w, "add", *(a + ["--force"]))
        except (AssertionError, SystemExit) as e:
            print("  could not add a rule %r: %s" % (a[1], str(e)[:160]))
    print("loaded: CLAUDE.md of %d lines (%d live paths, %d deleted ones), %d nested CLAUDE.md, %d kept rules"
          % (len(w.read("CLAUDE.md").splitlines()), len(live), len(gone), len(folders), len(w.rules())))
    loaded = measure("loaded")
    worst = max(r[3] / r[4] for r in bare + loaded)
    print("slowest hook used %.0f%% of its timeout; copy in %s" % (worst * 100, dest))
    return 0 if worst < 0.5 else 1


# ---- running ---------------------------------------------------------------------------------

def scenarios_for(p, only=None):
    out = [b(p) for b in BUILDERS]
    for s in out:
        s["setup"] = [prepare(p)] + list(s["setup"])
    if only:
        wanted = [n.strip() for n in only.split(",") if n.strip()]
        unknown = set(wanted) - {s["name"] for s in out}
        if unknown:
            raise SystemExit("no scenario named %s" % ", ".join(sorted(unknown)))
        out = [s for s in out if s["name"] in wanted]
    return out


def one_try(p, scenario, source, commit, work, results, config, model, dry):
    w = R.clone(source, commit, os.path.join(work, scenario["name"]))
    w.creates = list(scenario.get("creates") or [])
    for step in scenario["setup"]:
        step(w)
    w.links_to = {f: os.readlink(os.path.join(w.root, f)) for f in ("CLAUDE.md", ".claude/CLAUDE.md")
                  if os.path.islink(os.path.join(w.root, f))}
    transcripts = []
    if dry:
        print("  %-24s set up: %s" % (scenario["name"], w.git("log", "--format=%s", "-4").replace("\n", " | ")))
        return None
    for i, prompt in enumerate(scenario["sessions"], 1):
        rel = "%s-s%d.jsonl" % (scenario["name"], i)
        transcripts.append(rel)
        print("  %s session %d ..." % (scenario["name"], i), flush=True)
        w.sessions.append(R.claude_session(w, prompt, config, model, os.path.join(results, rel)))
    checks = checks_here(scenario, w)
    passed, cost = R.print_try(scenario["name"], 1, checks, w)
    return {"scenario": scenario["name"], "job": scenario["job"], "try": 1, "workdir": w.root, "links_to": w.links_to,
            "transcripts": transcripts, "checks": checks, "passed": passed, "cost": cost,
            "turns": sum(s["turns"] for s in w.sessions), "refused": len(w.refused()),
            "answers": [s["result"][:500] for s in w.sessions]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", help="the repo to clone for each try (a local git checkout)")
    ap.add_argument("--only", help="comma-separated scenario names")
    ap.add_argument("--model", help="model alias (config.json's by default)")
    ap.add_argument("--profile", action="store_true", help="print what the scenarios take from the repo, and exit")
    ap.add_argument("--dry", action="store_true", help="clone and set up every scenario, no Claude")
    ap.add_argument("--recheck", metavar="RESULTS_DIR", help="re-run the checks on a finished run")
    ap.add_argument("--time-hooks", dest="time_hooks", metavar="PATH", help="time every hook on a copy of PATH")
    args = ap.parse_args(argv)
    config = R.load_config()
    model = args.model or config["model"]

    if args.time_hooks:
        return time_hooks(args.time_hooks)

    if args.recheck:
        with open(os.path.join(args.recheck, "summary.json"), encoding="utf-8") as f:
            summary = json.load(f)
        by_name = {s["name"]: s for s in scenarios_for(summary["profile"], args.only)}
        tries = []
        for t in summary["tries"]:
            if t["scenario"] not in by_name:
                continue
            w = R.Workspace(t["workdir"])
            w.creates, w.links_to = list(by_name[t["scenario"]].get("creates") or []), t.get("links_to") or {}
            for rel in t["transcripts"]:
                with open(os.path.join(args.recheck, rel), encoding="utf-8") as f:
                    w.sessions.append(R.parse_stream(f.read().splitlines()))
            checks = checks_here(by_name[t["scenario"]], w)
            passed, cost = R.print_try(t["scenario"], 1, checks, w)
            tries.append(dict(t, checks=checks, passed=passed, cost=cost))
        return 0 if R.report(tries) else 1

    if not args.repo or not os.path.isdir(os.path.join(args.repo, ".git")):
        ap.error("give the repo with --repo PATH (a git checkout)")
    p = profile(args.repo)
    if args.profile:
        print(json.dumps(p, indent=2))
        return 0
    if not args.dry and not shutil.which("claude"):
        ap.error("`claude` is not on PATH")
    commit = _git(args.repo, "rev-parse", "HEAD")
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    label = "other-%s-%s" % (p["name"], stamp)
    results = os.path.join(HERE, "results", label)
    work = os.path.join(tempfile.gettempdir(), "nsit-other", label)
    os.makedirs(results)
    print("%s at %s (%s, %s, base %s), model %s; clones in %s" % (p["name"], commit[:12], p["lang"], p["pm"], p["base"],
                                                                  model, work), flush=True)
    tries = []
    for scenario in scenarios_for(p, args.only):
        t = one_try(p, scenario, args.repo, commit, work, results, config, model, args.dry)
        if t:
            tries.append(t)
        with open(os.path.join(results, "summary.json"), "w", encoding="utf-8") as f:
            json.dump({"stamp": stamp, "repo": p["name"], "commit": commit, "model": model, "profile": p,
                       "tries": tries}, f, indent=2, ensure_ascii=False)
    if args.dry:
        print("dry run: every setup ran; clones left in %s" % work)
        return 0
    ok = R.report(tries)
    print("results in %s" % os.path.relpath(results, R.ROOT))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
