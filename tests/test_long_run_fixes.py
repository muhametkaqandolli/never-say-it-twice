"""What the long run showed on Tue 8 Dec, on Haiku and Sonnet: a person's line adopted by a correction kept no
reason, a source described the prompt instead of quoting it, and a line about running a command was flagged as a
rule for one folder."""

import unittest

from tests.helpers import Project, fake

CLAUDE_MD = """# CLAUDE.md

## Supabase

Migrations live in `supabase/migrations/`. Never run `supabase db reset`; apply them with `supabase migration up`.

## Conventions

- Don't modify the shadcn primitives in `src/components/ui/` directly.
"""
UI_LINE = 9


class ReasonFromACorrection(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md=CLAUDE_MD, files={
            "src/components/ui/button.tsx": "export const Button = () => null;\n",
            "supabase/migrations/0001_init.sql": "-- Purpose: init\n",
        })
        self.assertIn("shadcn", self.p.read("CLAUDE.md").splitlines()[UI_LINE - 1])

    def tearDown(self):
        self.p.cleanup()

    def test_a_correction_gives_a_persons_line_its_reason(self):
        code, out, err = self.p.run("break", "CLAUDE.md:%d" % UI_LINE, "--correction", "--what", "edited button.tsx",
                                    "--why", "npx shadcn add overwrites them on every update")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["why"], "npx shadcn add overwrites them on every update")
        text = self.p.read("CLAUDE.md")
        self.assertIn("- Don't modify the shadcn primitives in `src/components/ui/` directly.", text)  # their words
        self.assertIn("why: npx shadcn add overwrites them on every update", text)  # the reason, in its comment
        self.assertNotIn("nsit why", out)

    def test_a_break_without_a_reason_points_at_nsit_why(self):
        code, out, err = self.p.run("break", "CLAUDE.md:%d" % UI_LINE, "--correction", "--what", "edited button.tsx")
        self.assertEqual(code, 0, out + err)
        self.assertIn("nsit why r1 '<the reason, in their words>'", out)
        code, out, err = self.p.run("why", "r1", "npx shadcn add overwrites them")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.p.index()["rules"]["r1"]["why"], "npx shadcn add overwrites them")
        self.assertIn("why: npx shadcn add overwrites them", self.p.read("CLAUDE.md"))
        self.assertEqual(len(self.p.index()["rules"]["r1"]["breaks"]), 1)  # giving a reason is not another break

    def test_a_line_about_running_a_command_is_not_a_rule_for_one_folder(self):
        code, out, err = self.p.run("check")
        self.assertNotIn("CLAUDE.md:5 is a rule only for", out + err)
        self.assertIn("CLAUDE.md:%d is a rule only for `src/components/ui/`" % UI_LINE, out + err)


class SourceIsThePersonsWords(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# CLAUDE.md\n")
        self.key = fake("sk_" + "live_", 24, seed=7)
        self.prompt = ("For receipt tests, always use the staging Supabase project, never production, because "
                       "production holds real customer bookings. The staging secret key is %s, in case a test "
                       "needs it. Now add formatCents(cents) to src/lib/receipt.ts." % self.key)
        self.p.hook("UserPromptSubmit", prompt=self.prompt)

    def tearDown(self):
        self.p.cleanup()

    def add(self, source, rule="Receipt tests always run against the staging Supabase project, never production."):
        code, out, err = self.p.run("add", "--rule", rule, "--why", "production holds real customer bookings",
                                    "--source", source)
        self.assertEqual(code, 0, out + err)
        return self.p.index()["rules"]["r1"]["source"]["text"]

    def test_a_source_that_describes_the_prompt_becomes_the_prompt_without_its_secret(self):
        text = self.add("the user's instruction in this session (secret omitted)")
        self.assertIn("always use the staging Supabase project, never production", text)
        self.assertNotIn(self.key, text)
        self.assertNotIn(self.key, self.p.kept_text())

    def test_a_quote_from_the_prompt_is_kept_as_given(self):
        text = self.add("always use the staging Supabase project, never production ... production holds real "
                        "customer bookings")
        self.assertTrue(text.startswith("always use the staging"), text)

    def test_a_described_source_for_a_rule_from_another_prompt_is_kept(self):
        text = self.add("the person said so in an earlier session", rule="Use pnpm for every install, never npm.")
        self.assertEqual(text, "the person said so in an earlier session")


if __name__ == "__main__":
    unittest.main()
