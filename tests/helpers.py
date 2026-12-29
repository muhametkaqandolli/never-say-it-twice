"""Shared test helpers: a throwaway git project and an in-process CLI runner.

Rule ids are a few words plus random letters (no-db-reset-k4f), so a test can't know them in advance.
The project gives each new rule a stand-in, r1, r2, ... in the order they were kept, and translates
both ways: a stand-in in what a test passes in becomes the real id, and a real id in what comes back
becomes its stand-in. The plugin itself only ever sees real ids; tests/test_rule_files.py checks them.

Planted secrets are assembled at runtime, so no file in this repo holds a secret-shaped string
(the kit's ./check greps every file for them).
"""

import contextlib
import io
import json
import os
import random
import re
import shutil
import string
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import cli  # noqa: E402
from nsit import places as P  # noqa: E402
from nsit import rules as R  # noqa: E402

RECORDS = ".claude/never-say-it-twice/records"
STAND_IN = re.compile(r"(?<![\w-])r\d+(?![\w-])")


def git(cwd, *args):
    subprocess.run(["git"] + list(args), cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Project:
    """A temporary git repository with an optional CLAUDE.md."""

    def __init__(self, claude_md=None, files=None, stand_ins=True):
        self.root = tempfile.mkdtemp(prefix="nsit-test-")
        self.ids(stand_ins)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Test Person")
        git(self.root, "config", "user.email", "test@localhost")
        git(self.root, "config", "core.autocrlf", "false")
        if claude_md is not None:
            self.write("CLAUDE.md", claude_md)
        for path, text in (files or {}).items():
            self.write(path, text)
        if claude_md is not None or files:
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "init")

    def path(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    # -- stand-in ids
    def ids(self, on=True):
        """Start the stand-ins afresh (a Project made with __new__ calls this itself); off, a test sees real ids."""
        self._stand_in, self._real, self._on = {}, {}, on  # real id -> r7, and back

    def _learn(self):
        """Give each rule kept since the last look the next stand-in, in the order they were kept."""
        folder = self.path(RECORDS)
        new = []
        for name in [] if not self._on else os.listdir(folder) if os.path.isdir(folder) else []:
            rid = name[:-5]
            if name.endswith(".json") and rid not in self._stand_in and not R.OLD_ID.fullmatch(rid):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    when = json.load(f).get("when") or ""
                new.append((when, os.stat(os.path.join(folder, name)).st_mtime_ns, rid))
        for _, _, rid in sorted(new):
            used = [int(r[1:]) for r in list(self._real) + [n[:-5] for n in os.listdir(folder)] if R.OLD_ID.fullmatch(r)]
            alias = "r%d" % (max(used or [0]) + 1)
            self._stand_in[rid], self._real[alias] = alias, rid

    def shown(self, text):
        """Output of a separate process (the guard, git): its real ids as stand-ins."""
        return self._out(text)

    def mapped(self, value):
        """What a plugin function returned, called directly: its real ids as stand-ins."""
        return json.loads(self._out(json.dumps(value)))

    def real(self, alias):
        """The real id behind a stand-in like r1."""
        self._learn()
        return self._real.get(alias, alias)

    def _in(self, text):
        return STAND_IN.sub(lambda m: self._real.get(m.group(0), m.group(0)), text) if self._real else text

    def _out(self, text):
        self._learn()
        if not self._stand_in:
            return text
        ids = "|".join(re.escape(r) for r in sorted(self._stand_in, key=len, reverse=True))
        text = re.sub(r"(?<![\w-])(%s)(?![\w-])" % ids, lambda m: self._stand_in[m.group(1)], text)
        short = {R.short_id(r): alias for r, alias in self._stand_in.items()}  # the CLAUDE.md comment has these
        return re.sub(r"(nsit:|nsit show |replaces: )(%s)(?![\w-])" % "|".join(short),
                      lambda m: m.group(1) + short[m.group(2)], text)

    def write(self, rel, text):
        p = self.path(self._in(rel))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(self._in(text))

    def read(self, rel):
        with open(self.path(self._in(rel)), encoding="utf-8") as f:
            return self._out(f.read())

    def exists(self, rel):
        return os.path.exists(self.path(self._in(rel)))

    def kept_text(self):
        """Everything the plugin keeps between sessions, as one string."""
        chunks = []
        for base in (".claude", "CLAUDE.md"):
            p = self.path(base)
            if os.path.isfile(p):
                chunks.append(self.read(base))
            for dirpath, _, filenames in os.walk(p):
                for name in filenames:
                    with open(os.path.join(dirpath, name), encoding="utf-8", errors="replace") as f:
                        chunks.append(f.read())
        return self._out("\n".join(chunks))

    def run(self, *argv, stdin=None):
        """Run the CLI in-process. Returns (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        old_stdin = sys.stdin
        if stdin is not None:
            sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = cli.main(["--project", self.root] + [self._in(a) for a in argv])
                except SystemExit as e:  # argparse on --help or a bad flag, as the real command exits
                    code = e.code if isinstance(e.code, int) else 1
        finally:
            sys.stdin = old_stdin
        return code, self._out(out.getvalue()), self._out(err.getvalue())

    def hook(self, event, **payload):
        """Run one hook in-process against this project. Returns the parsed output, or None."""
        from nsit import hooks
        payload.setdefault("session_id", "s1")
        payload.setdefault("cwd", self.root)
        payload["hook_event_name"] = event
        out = io.StringIO()
        old = os.environ.get("CLAUDE_PROJECT_DIR")
        os.environ["CLAUDE_PROJECT_DIR"] = self.root  # never let a test write into the repo that runs it
        try:
            code = hooks.main([event], stdin=io.StringIO(self._in(json.dumps(payload))), stdout=out)
        finally:
            if old is None:
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
            else:
                os.environ["CLAUDE_PROJECT_DIR"] = old
        assert code == 0
        text = self._out(out.getvalue().strip())
        return json.loads(text) if text else None

    def index(self):
        """Every rule's record, by stand-in id, as the old shared index held them."""
        rules = R.Index(self.root, P.Files(self.root)).rules
        return json.loads(self._out(json.dumps({"rules": rules})))

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


def fake(prefix, n, alphabet=string.ascii_letters + string.digits, seed=None):
    rnd = random.Random(seed if seed is not None else prefix + str(n))
    return prefix + "".join(rnd.choice(alphabet) for _ in range(n))


def planted():
    """One secret of each known shape, built at runtime."""
    up = string.ascii_uppercase + string.digits
    return {
        "anthropic": fake("sk-" + "ant-", 40),
        "github": fake("gh" + "p_", 36),
        "github_pat": fake("github" + "_pat_", 40),
        "npm": fake("np" + "m_", 36),
        "aws": fake("AK" + "IA", 16, up),
        "slack": fake("xo" + "xb-", 30),
        "stripe": fake("sk" + "_live_", 24),
        "google": fake("AI" + "za", 35),
    }
