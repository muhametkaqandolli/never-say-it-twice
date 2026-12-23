"""The first use of a path or script the stale scan reported is held once, with where it went (the judges' idea).

Session start already tells Claude that `src/lib/old.ts` moved, but an edit, a write or a script run on the old path
still went through with no word said. A write there even brings the old file back beside the new one.
"""

import subprocess
import unittest

from tests.helpers import Project, git

MD = ("# Demo\n\n- Date helpers live in `src/lib/old.ts`\n- Run `./scripts/seed.sh` before the tests\n"
      "- Shared types are in `src/types/`\n- Notes are in `docs/plan.md`\n- Check with `npm run test:unit`\n")
FILES = {
    "src/lib/old.ts": "export const a = 1\n" * 20,
    "scripts/seed.sh": "echo seed\n" * 9,
    "src/types/user.ts": "export type User = { id: string }\n" * 9,
    "docs/plan.md": "a plan\n",
    "package.json": '{"scripts": {"test:unit": "node a.js", "lint": "node b.js"}}\n',
}


class Moved(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=MD, files=FILES)
        self.addCleanup(self.p.cleanup)
        git(self.p.root, "mv", "src/lib/old.ts", "src/lib/new.ts")
        git(self.p.root, "mv", "scripts/seed.sh", "scripts/db-seed.sh")
        git(self.p.root, "mv", "src/types", "src/models")
        git(self.p.root, "rm", "-q", "docs/plan.md")
        self.p.write("package.json", '{"scripts": {"unit": "node a.js", "lint": "node b.js"}}\n')
        git(self.p.root, "add", "-A")
        git(self.p.root, "commit", "-q", "-m", "tidy the folders")

    def start(self, **more):
        return self.p.hook("SessionStart", source="startup", **more)

    def call(self, tool, **more):
        """The reason the call is held, or None when it goes through."""
        session = more.pop("session_id", "s1")
        out = self.p.hook("PreToolUse", tool_name=tool, tool_input=more, session_id=session) or {}
        spec = out.get("hookSpecificOutput") or {}
        return spec.get("permissionDecisionReason") if spec.get("permissionDecision") == "deny" else None

    def edit(self, path, **more):
        return self.call("Edit", file_path=self.p.path(path), old_string="a", new_string="b", **more)

    def test_an_edit_is_held_once_with_the_new_place_and_the_commit(self):
        self.start()
        said = self.edit("src/lib/old.ts")
        self.assertIn("src/lib/new.ts", said)
        self.assertIn("tidy the folders", said)
        self.assertIsNone(self.edit("src/lib/old.ts"))

    def test_a_write_is_held_once_so_it_can_still_be_made_on_purpose(self):
        self.start()
        self.assertIn("src/lib/new.ts", self.call("Write", file_path=self.p.path("src/lib/old.ts"), content="x"))
        self.assertIsNone(self.call("Write", file_path=self.p.path("src/lib/old.ts"), content="x"))

    def test_a_script_run_in_any_shape(self):
        for i, command in enumerate(("./scripts/seed.sh", "bash scripts/seed.sh --all", "cd scripts && ./seed.sh",
                                     "npm run lint && sh ./scripts/seed.sh", "FOO=1 ./scripts/seed.sh | tail -3",
                                     "bash -c './scripts/seed.sh'")):
            with self.subTest(command):
                self.start(session_id="run%d" % i)
                self.assertIn("scripts/db-seed.sh", self.call("Bash", command=command, session_id="run%d" % i) or "")
                self.assertIsNone(self.call("Bash", command=command, session_id="run%d" % i))

    def test_a_write_by_a_command_that_only_prints(self):
        for i, command in enumerate(("echo x > src/lib/old.ts", "git show HEAD~1:src/lib/old.ts > src/lib/old.ts",
                                     "cat <<'EOF' > src/lib/old.ts\nx\nEOF", "cat > src/lib/old.ts <<'EOF'\nx\nEOF",
                                     "cd src && printf x >> lib/old.ts")):
            with self.subTest(command):
                self.start(session_id="out%d" % i)
                self.assertIn("src/lib/new.ts", self.call("Bash", command=command, session_id="out%d" % i) or "")

    def test_a_script_and_a_make_target_of_one_name_are_held_each(self):
        p = Project(claude_md="# Demo\n\n- Run `npm run build`, then `make build`\n",
                    files={"package.json": '{"scripts": {"build": "x"}}\n', "Makefile": "build:\n\techo\n"})
        self.addCleanup(p.cleanup)
        p.write("package.json", '{"scripts": {}}\n')
        p.write("Makefile", "other:\n\techo\n")
        git(p.root, "commit", "-aqm", "drop the builds")
        p.hook("SessionStart", source="startup")
        for command in ("npm run build", "make build"):
            with self.subTest(command):
                out = p.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}) or {}
                self.assertEqual((out.get("hookSpecificOutput") or {}).get("permissionDecision"), "deny")

    def test_powershell(self):
        self.start()
        self.assertIn("src/lib/new.ts", self.call("PowerShell", command="Set-Content src\\lib\\old.ts 'x'") or "")

    def test_a_file_in_a_moved_folder(self):
        self.start()
        self.assertIn("src/models/", self.edit("src/types/user.ts"))

    def test_a_deleted_file(self):
        self.start()
        self.assertIn("deleted", self.call("Write", file_path=self.p.path("docs/plan.md"), content="x"))

    def test_a_package_script_that_is_gone(self):
        self.start()
        self.assertIn("test:unit", self.call("Bash", command="npm run test:unit") or "")
        self.assertIsNone(self.call("Bash", command="npm run lint"))

    def test_each_path_is_held_on_its_own_and_again_in_a_new_session(self):
        self.start()
        self.assertTrue(self.edit("src/lib/old.ts"))
        self.assertTrue(self.call("Bash", command="./scripts/seed.sh"))
        self.start(session_id="s2")
        self.assertTrue(self.edit("src/lib/old.ts", session_id="s2"))

    def test_what_is_not_a_use_goes_through(self):
        self.start()
        for command in ("nsit update CLAUDE.md:3 --from 'src/lib/old.ts' --to 'src/lib/new.ts'",
                        "git log -- src/lib/old.ts", "git commit -m 'drop src/lib/old.ts'", "ls src/lib/old.ts",
                        "grep -rn src/lib/old.ts .", "test -f scripts/seed.sh", "echo src/lib/old.ts",
                        "node src/lib/new.ts", "node other/src/lib/old.ts"):
            with self.subTest(command):
                self.assertIsNone(self.call("Bash", command=command))
        self.assertIsNone(self.edit("src/lib/new.ts"))
        self.assertIsNone(self.edit("src/lib/old.tsx"))

    def test_a_path_that_is_back_is_not_held(self):
        self.start()
        self.p.write("src/lib/old.ts", "back\n")
        self.assertIsNone(self.edit("src/lib/old.ts"))

    def test_a_move_during_the_session(self):
        p = Project(claude_md="# Demo\n\n- Date helpers live in `src/lib/old.ts`\n", files={"src/lib/old.ts": "a\n" * 30})
        self.addCleanup(p.cleanup)
        p.hook("SessionStart", source="startup")
        git(p.root, "mv", "src/lib/old.ts", "src/lib/new.ts")
        p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "git mv src/lib/old.ts src/lib/new.ts"},
               tool_response={"stdout": ""})
        out = p.hook("PreToolUse", tool_name="Write", tool_input={"file_path": p.path("src/lib/old.ts"), "content": "x"})
        self.assertIn("src/lib/new.ts", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_hold_does_not_count_as_a_break_of_a_rule(self):
        self.p.run("add", "--rule", "Never run scripts by hand", "--tool", "Bash", "--pattern", "seed\\.sh", "--force")
        self.start()
        self.assertIn("scripts/db-seed.sh", self.call("Bash", command="./scripts/seed.sh"))
        self.assertIsNone(self.call("Bash", command="./scripts/seed.sh"))  # its first break: a reminder, no block

    def test_a_nested_instruction_file(self):
        p = Project(claude_md="# Demo\n", files={"api/CLAUDE.md": "- Routes are in `src/routes.ts`\n",
                                                "api/src/routes.ts": "r\n" * 30})
        self.addCleanup(p.cleanup)
        git(p.root, "mv", "api/src/routes.ts", "api/src/router.ts")
        git(p.root, "commit", "-q", "-m", "rename")
        p.hook("SessionStart", source="startup")
        edit = lambda path: p.hook("PreToolUse", tool_name="Edit", tool_input={"file_path": p.path(path)})
        self.assertIsNone(edit("src/routes.ts"))
        self.assertIn("api/src/router.ts", edit("api/src/routes.ts")["hookSpecificOutput"]["permissionDecisionReason"])


if __name__ == "__main__":
    unittest.main()
