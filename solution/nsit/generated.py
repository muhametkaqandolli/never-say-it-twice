"""Job 4 with no failure: a file that a project command rewrites is generated, so later sessions change its source.

In round one's j4-c, Sonnet saw that `npm run gen:config` writes config/settings.json from settings.base.json and did
it right. Nothing failed, so nothing was kept, and the next session edited both files by hand and never ran the
generator. Here the hooks notice it from what happened, not from anyone's words: a tracked file that changed while a
project script ran, and that the command does not write by name itself, is probably that script's output. Someone may
also have saved it by hand meanwhile, so the hook only offers the rule, and Claude keeps it or not.
"""

import json
import os
import re
import time

from . import shell
from .state import _path, _safe
from .util import atomic_write, below, ensure_gitignore, git, read_text, today

MAX_RUNS = 20   # script calls remembered per session, waiting for their result
MOST = 3        # a command that rewrote more tracked files than this is a formatter or a migration, not a generator

# Package managers run a project script by name: `npm run gen:config`, `pnpm gen`, `yarn build`.
PACKAGE = {"npm", "pnpm", "yarn", "bun"}
# Their own subcommands, which change dependencies or the package, not project files.
NOT_SCRIPTS = {"install", "i", "ci", "add", "remove", "rm", "uninstall", "un", "update", "up", "upgrade", "audit",
               "outdated", "ls", "list", "view", "info", "init", "create", "publish", "pack", "link", "unlink",
               "login", "logout", "whoami", "config", "cache", "prune", "dedupe", "rebuild", "version", "help"}
TARGETS = {"make", "just", "task", "rake"}
INTERPRETERS = {"node", "python", "python3", "deno", "ruby", "perl", "php", "sh", "bash", "zsh", "tsx", "ts-node"}
TOOLS = {"npx", "pnpx", "bunx"}
SCRIPT_FILE = re.compile(r"\.(?:sh|py|js|mjs|cjs|ts|rb|pl|ps1)$")
# Scripts that rewrite files on purpose without being their source: a formatter's output is still a person's file.
FORMATS = re.compile(r"format|fmt|lint|prettier|eslint|stylelint|biome|dprint|black|ruff|isort|autopep|"
                     r"rustfmt|gofmt|clang-format|\bfix\b", re.I)
# Among several scripts in one command, the one that names making something.
MAKES = re.compile(r"gen|build|compil|render|sync|emit|bundl|export|refresh|derive|scaffold|update", re.I)
LOCKS = {"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock",
         "Cargo.lock", "poetry.lock", "uv.lock", "Pipfile.lock", "Gemfile.lock", "composer.lock", "go.sum",
         "flake.lock", "mix.lock", "pubspec.lock", "Podfile.lock"}


def script_runs(command, tool="Bash"):
    """The simple commands in `command` that run one of the project's own scripts, in order."""
    out = []
    for one in shell.commands_of(command or "", tool) or []:
        words = one.split()
        program, args = words[0], words[1:]
        plain = [a for a in args if not a.startswith("-")]
        if program in PACKAGE:
            name = plain[1] if plain[:1] in (["run"], ["run-script"]) and len(plain) > 1 else (plain[:1] or [""])[0]
            if name in ("exec", "dlx", "x"):
                name = (plain[1:2] or [""])[0]
            runs = name not in NOT_SCRIPTS | {"", "run", "run-script"} and not FORMATS.search(name)
        elif program in TARGETS:
            runs = not FORMATS.search(" ".join(plain))
        elif program in TOOLS:
            runs = bool(plain) and not FORMATS.search(plain[0])
        elif program in INTERPRETERS:
            runs = bool(plain) and not ({"-c", "-e", "-m", "--eval"} & set(args)) and bool(SCRIPT_FILE.search(plain[0]))
        elif program == "go":
            runs = plain[:1] == ["generate"]
        else:
            runs = bool(SCRIPT_FILE.search(program)) and not FORMATS.search(program)
        if runs:
            out.append(one)
    return out


def generator(command, tool="Bash"):
    """The part of `command` to name as the generator: its one script run, or the one that names making something."""
    runs = script_runs(command, tool)
    if len(runs) > 1:
        making = [r for r in runs if MAKES.search(r)]
        runs = making if len(making) == 1 else runs
    return " && ".join(runs)


def _runs_path(root, sid):
    return _path(root, "sessions", _safe(sid) + "-runs.json")


def started(root, data):
    """PreToolUse: when a project script is about to run, note the time, so its result can show what it wrote."""
    tool_input = data.get("tool_input") or {}
    tool = data.get("tool_name")
    command = tool_input.get("command") if tool in shell.SHELL_TOOLS and isinstance(tool_input, dict) else ""
    call = data.get("tool_use_id")
    if not (command and call and script_runs(command, tool) and os.path.exists(os.path.join(root, ".git"))):
        return
    path = _runs_path(root, data.get("session_id"))
    try:
        runs = json.loads(read_text(path) or "{}")
    except ValueError:
        runs = {}
    runs[str(call)[-24:]] = time.time()
    ensure_gitignore(root)
    atomic_write(path, json.dumps(dict(sorted(runs.items(), key=lambda kv: kv[1])[-MAX_RUNS:])) + "\n")


def _start_of(root, data):
    path = _runs_path(root, data.get("session_id"))
    try:
        runs = json.loads(read_text(path) or "{}")
    except ValueError:
        return None
    when = runs.pop(str(data.get("tool_use_id") or "")[-24:], None)
    if when is not None:
        atomic_write(path, json.dumps(runs) + "\n")
    return when


def _plugin_or_lock(path):
    name = path.rsplit("/", 1)[-1]
    return name in LOCKS or name == "CLAUDE.md" or path.startswith(".claude/") or name == ".gitignore"


def written(root, data):
    """PostToolUse: (the generator, [(file it rewrote, its likely source or None)]), or None.

    A file counts when git tracks it, it changed while the command ran, and the command does not write it by name
    (`sed -i`, `>`, `cp`): then the script wrote it. More than MOST such files is a formatter or a migration."""
    since = _start_of(root, data)
    command = str((data.get("tool_input") or {}).get("command") or "")
    if since is None or not command:
        return None
    listed = git(["diff", "--name-only", "--relative", "-z", "HEAD"], root)
    if not listed:
        return None
    tool = data.get("tool_name") or "Bash"
    # project-relative and normalised; cwd may be the folder before the command or the one it moved to
    named = {p for base in {"", below(root, data.get("cwd"))} for p, _ in shell.writes(command, tool, base)}
    changed, earlier = [], []
    for rel in [p for p in listed.split("\0") if p]:
        try:
            mtime = os.stat(os.path.join(root, *rel.split("/"))).st_mtime
        except OSError:
            continue  # deleted
        if _plugin_or_lock(rel):
            continue
        (changed if mtime >= since and rel not in named else earlier).append(rel)
    if not changed or len(changed) > MOST:
        return None
    return generator(command, tool), [(rel, source_of(rel, earlier)) for rel in changed]


def source_of(rel, earlier):
    """The file it is likely made from: the one changed earlier in its folder with the same first name
    (settings.base.json for settings.json), when there is exactly one."""
    folder, _, name = rel.rpartition("/")
    stem = name.split(".")[0]
    same = [p for p in earlier if p.rpartition("/")[0] == folder and p != rel
            and p.rpartition("/")[2].split(".")[0] == stem]
    return same[0] if len(same) == 1 else None


def rule_args(made, source, command):
    """The `nsit add` arguments of the rule to offer for one generated file."""
    # Worded so it is no freeze (frozen.py): the source must stay editable, and a script may also rightly update a
    # file people edit (a README section, a manifest). It comes up when Claude looks at either file and holds the
    # first write of a session there.
    if source:
        text = ("`%s` is generated from `%s` by `%s`: to change it, change `%s` and run `%s`."
                % (made, source, command, source, command))
    else:
        text = ("`%s` is generated by `%s`: to change it, change what it is made from and run `%s`."
                % (made, command, command))
    why = "the command rewrites the file, so a hand edit to it is lost the next time it runs or drifts from its source"
    seen = "%s changed while `%s` ran on %s, and the command does not name it" % (made, command, today())
    return ["add", "--rule", text, "--why", why, "--paths", ",".join([made] + ([source] if source else [])),
            "--source-kind", "command", "--source", seen]


def covered(index, made):
    """A kept rule already scoped to this file says how it is made."""
    from . import rules as R  # here, as every Bash call loads this module
    return any(R.of_command(rec) and made in R.scope_paths(rec) for rec in index.active())


def says(index, command):
    """True when a rule kept for a generated file already tells sessions to run this command."""
    from . import rules as R
    return any(R.of_command(rec) and "`%s`" % command in str(rec.get("text"))
               for rec in index.active())


def note(command, files, tool="Bash"):
    """What Claude is told: [(the file that changed, its likely source)], with the command that keeps each rule."""
    quote = "''" if tool == "PowerShell" else "'\\''"
    lines = ["never-say-it-twice: `%s` ran and %s changed, which the command does not name. If the command generates it, keep "
             "that for later sessions, which then change the source and rerun the command. Look first if you are not sure. "
             "If someone changed it by hand meanwhile, or it is not generated, add nothing."
             % (command, ", ".join("`%s`" % made for made, _ in files))]
    for made, source in files:
        args = rule_args(made, source, command)
        lines.append("  `nsit %s`" % " ".join(a if re.fullmatch(r"[\w-]+", a) else "'%s'" % a.replace("'", quote) for a in args))
    return "\n".join(lines)
