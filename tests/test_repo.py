"""This repo's own guardrails: the pre-commit hook, and the rules it keeps about its own code."""

import ast
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import ROOT, git

HOOK = os.path.join(ROOT, ".githooks", "pre-commit")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class OwnCode(unittest.TestCase):
    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "Python 3.10 or newer lists its own modules")
    def test_the_plugin_imports_only_the_standard_library(self):
        for path in glob.glob(os.path.join(ROOT, "solution", "nsit", "*.py")):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
                for name in names:
                    top = name.split(".")[0]
                    self.assertTrue(top == "nsit" or top in sys.stdlib_module_names, "%s imports %s" % (path, name))

    def test_the_hook_looks_for_the_same_secrets_as_check(self):
        for name in ("secrets=", "names="):
            pattern = next(x for x in read(".githooks", "pre-commit").splitlines() if x.startswith(name + "'"))
            self.assertIn(pattern[len(name):], read("check"))

    def test_every_link_in_the_docs_leads_to_a_file(self):
        pages = ["README.md"] + ["docs/" + f for f in os.listdir(os.path.join(ROOT, "docs")) if f.endswith(".md")]
        for page in pages:
            for target in re.findall(r"\]\(([^)\s]+)\)|(?:src|href)=\"([^\"]+)\"", re.sub(r"`[^`\n]*`", "", read(*page.split("/")))):
                path = "".join(target).split("#")[0]
                if path and "://" not in path:
                    self.assertTrue(os.path.exists(os.path.join(ROOT, os.path.dirname(page), path)), "%s: %s" % (page, path))


@unittest.skipUnless(shutil.which("sh"), "needs sh")
class Check(unittest.TestCase):
    """./check in a small repo of its own."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="nsit-check-")
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        git(self.root, "init", "-q")
        shutil.copy(os.path.join(ROOT, "check"), self.root)

    def check(self, path, text):
        with open(os.path.join(self.root, path), "w", encoding="utf-8") as f:
            f.write(text)
        env = dict(os.environ, PATH=os.pathsep.join(os.path.dirname(shutil.which(x)) for x in ("sh", "git")) + os.pathsep + "/usr/bin:/bin")
        out = subprocess.run(["sh", "check"], cwd=self.root, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True)
        return out.returncode, out.stdout

    def test_a_clean_repo_passes(self):
        code, said = self.check("notes.md", "hello\n")
        self.assertEqual(code, 0, said)
        self.assertIn("no secrets", said)

    def test_a_secret_fails_and_is_not_printed(self):
        for secret in ("gh" + "p_" + "a1B2" * 9, "sk-" + "ant-" + "a1B2" * 6, "AK" + "IA" + "A1B2" * 4,
                       "postgres:" + "//app:hunter2" + "@db/x", "-----BEGIN " + "RSA PRIVATE KEY-----"):
            with self.subTest(secret[:4]):
                code, said = self.check("notes.md", "it is %s\n" % secret)
                self.assertEqual(code, 1, said)
                self.assertIn("notes.md", said)
                self.assertNotIn(secret, said)

    def test_a_secret_file_fails_by_its_name(self):
        code, said = self.check(".env", "PASSWORD=hello\n")
        self.assertEqual(code, 1, said)
        self.assertIn(".env", said)
        os.remove(os.path.join(self.root, ".env"))
        self.assertIn("no secrets", self.check(".env.example", "PASSWORD=\n")[1])


@unittest.skipUnless(shutil.which("sh"), "needs sh")
class PreCommit(unittest.TestCase):
    """The hook in a small repo that holds a copy of this repo's rules."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="nsit-hook-")
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        git(self.root, "init", "-q")
        for key, value in (("user.name", "Test Person"), ("user.email", "test@localhost"),
                           ("core.autocrlf", "false"), ("core.hooksPath", ".githooks")):
            git(self.root, "config", key, value)
        os.makedirs(os.path.join(self.root, ".githooks"))
        shutil.copy(HOOK, os.path.join(self.root, ".githooks", "pre-commit"))
        os.chmod(os.path.join(self.root, ".githooks", "pre-commit"), 0o755)
        kept = os.path.join(".claude", "never-say-it-twice")
        shutil.copytree(os.path.join(ROOT, kept), os.path.join(self.root, kept),
                        ignore=shutil.ignore_patterns(".state", "__pycache__"))

    def commit(self, path, text):
        full = os.path.join(self.root, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        git(self.root, "add", "-A")
        out = subprocess.run(["git", "commit", "-q", "-m", "x"], cwd=self.root, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True)
        return out.returncode, out.stdout

    def test_an_ordinary_commit_goes_through(self):
        code, said = self.commit("notes.md", "hello\n")
        self.assertEqual(code, 0, said)

    def test_a_secret_is_stopped_and_not_printed(self):
        secret = "gh" + "p_" + "a1B2" * 9
        code, said = self.commit("notes.md", "token %s\n" % secret)
        self.assertNotEqual(code, 0)
        self.assertIn("notes.md", said)
        self.assertNotIn(secret, said)

    def test_a_secret_file_is_stopped_by_its_name(self):
        code, said = self.commit(".env", "PASSWORD=hello\n")
        self.assertNotEqual(code, 0)
        self.assertIn(".env", said)
        self.assertNotIn("hello", said)
        os.remove(os.path.join(self.root, ".env"))
        code, said = self.commit("app/.env.example", "PASSWORD=\n")
        self.assertEqual(code, 0, said)

    def test_a_break_of_a_kept_rule_is_stopped(self):
        code, said = self.commit("solution/nsit/fetch.py", "import urllib.request\n")
        self.assertNotEqual(code, 0)
        self.assertIn("no network calls", said)

    def test_a_failing_quick_test_stops_a_code_change(self):
        # This small repo has no tests to run, so the quick tests fail, and only a code change asks for them.
        code, said = self.commit("solution/nsit/a.py", "import os\n")
        self.assertNotEqual(code, 0)
        self.assertIn("FAILED", said)


if __name__ == "__main__":
    unittest.main()
