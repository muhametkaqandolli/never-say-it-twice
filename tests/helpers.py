"""Shared test helpers: a throwaway git project and an in-process CLI runner.

Planted secrets are assembled at runtime, so no file in this repo holds a secret-shaped string
(the kit's ./check greps every file for them).
"""

import contextlib
import io
import json
import os
import random
import shutil
import string
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import cli  # noqa: E402


def git(cwd, *args):
    subprocess.run(["git"] + list(args), cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Project:
    """A temporary git repository with an optional CLAUDE.md."""

    def __init__(self, claude_md=None, files=None):
        self.root = tempfile.mkdtemp(prefix="nsit-test-")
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

    def write(self, rel, text):
        p = self.path(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as f:
            return f.read()

    def exists(self, rel):
        return os.path.exists(self.path(rel))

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
        return "\n".join(chunks)

    def run(self, *argv, stdin=None):
        """Run the CLI in-process. Returns (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        old_stdin = sys.stdin
        if stdin is not None:
            sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = cli.main(["--project", self.root] + list(argv))
                except SystemExit as e:  # argparse on --help or a bad flag, as the real command exits
                    code = e.code if isinstance(e.code, int) else 1
        finally:
            sys.stdin = old_stdin
        return code, out.getvalue(), err.getvalue()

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
            code = hooks.main([event], stdin=io.StringIO(json.dumps(payload)), stdout=out)
        finally:
            if old is None:
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
            else:
                os.environ["CLAUDE_PROJECT_DIR"] = old
        assert code == 0
        text = out.getvalue().strip()
        return json.loads(text) if text else None

    def index(self):
        return json.loads(self.read(".claude/never-say-it-twice/index.json"))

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
