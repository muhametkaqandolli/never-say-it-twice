"""A prompt that changes how something is done names the old line it may replace, even with one word in common.

The contest's judges found it: CLAUDE.md said "Store dates in local time", the person said "from now on, dates are
saved in UTC", and both lines stayed. One shared word scored 0, so nobody was told about the old one.
"""

import json
import unittest

from tests.helpers import Project

OTHERS = ["Keep functions short", "Errors go to Sentry", "Write docs in English", "Ask before adding a dependency"]

# (the old line, the prompt that replaces it). The first five are the ones measured before the fix; the rest were
# written down before the matching code was.
PAIRS = [
    ("Store dates in local time", "from now on, dates are saved in UTC"),
    ("Use REST for new endpoints", "from now on, new endpoints are GraphQL"),
    ("Put styles in CSS modules", "from now on we style with Tailwind"),
    ("Name branches feature/<ticket>", "from now on branches start with the ticket number"),
    ("Use jest for tests", "from now on use vitest"),
    ("Prices are floats in euros", "going forward every price is an integer number of cents"),
    ("Log with console.log", "from now on logs go through pino"),
    ("Buttons are blue", "we switched to green buttons"),
    ("API responses use snake_case", "from now on responses are camelCase"),
    ("Deploys happen on Fridays", "we no longer deploy on Fridays, Tuesdays instead"),
    ("Indent with tabs", "from now on indent with 2 spaces"),
    ("Migrations are written by hand", "from now on migrations come from drizzle-kit"),
]
# Prompts that change no rule: no old line is named, whatever words they share with the file.
QUIET = [
    "Add a dates column to the orders table",
    "Why do we store dates in local time?",
    "Fix the bug where dates show in local time",
    "Rename the dates helper and run the tests",
    "for this fix, store the date in UTC",
    "The dates page is now loading, thanks. Commit it",
    "Move the date helpers to src/lib",
    "Show me the endpoints that return dates",
    "We always store dates as text. Nothing to change now",
    "The export shows dates in local time instead of converting them, never seen that before",
]


def said(out):
    return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False) if out else ""


class OldLine(unittest.TestCase):
    def project(self, *lines):
        p = Project(claude_md="# Demo\n\n" + "".join("- %s\n" % l for l in lines))
        self.addCleanup(p.cleanup)
        return p

    def test_the_prompt_names_the_line_it_may_replace(self):
        for old, prompt in PAIRS:
            with self.subTest(prompt):
                p = self.project(*(OTHERS + [old]))
                out = said(p.hook("UserPromptSubmit", prompt=prompt))
                self.assertIn("CLAUDE.md:7", out)
                self.assertIn(old, out)

    def test_other_prompts_name_none(self):
        for prompt in QUIET:
            with self.subTest(prompt):
                p = self.project("Store dates in local time", "Endpoints return JSON")
                self.assertNotIn("may now be wrong", said(p.hook("UserPromptSubmit", prompt=prompt)))

    def test_a_lasting_rule_that_changes_nothing_names_none(self):
        p = self.project("Store dates in local time")
        self.assertNotIn("may now be wrong", said(p.hook("UserPromptSubmit", prompt="never log a date of birth")))

    def test_with_no_word_in_common_it_asks_for_a_look(self):
        p = self.project(*OTHERS)
        out = said(p.hook("UserPromptSubmit", prompt="from now on we host in Frankfurt"))
        self.assertIn("may now be wrong", out)
        self.assertNotIn("CLAUDE.md:3", out)

    def test_keep_waits_until_the_old_line_is_settled(self):
        p = self.project(*(OTHERS + ["Store dates in local time"]))
        p.hook("UserPromptSubmit", prompt="from now on, dates are saved in UTC")
        code, out, err = p.run("keep", "d1", "--rule", "Dates are saved in UTC")
        self.assertEqual(code, 3, out + err)
        self.assertIn("nsit replace CLAUDE.md:7 --draft d1", out + err)
        self.assertNotIn("UTC", p.read("CLAUDE.md"))
        code, out, err = p.run("replace", "CLAUDE.md:7", "--draft", "d1", "--rule", "Dates are saved in UTC")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("local time", p.read("CLAUDE.md"))
        self.assertIn("Dates are saved in UTC", p.read("CLAUDE.md"))

    def test_add_waits_too_and_force_keeps_both(self):
        p = self.project(*(OTHERS + ["Store dates in local time"]))
        p.hook("UserPromptSubmit", prompt="from now on, dates are saved in UTC")
        self.assertEqual(p.run("add", "--rule", "Dates are saved in UTC")[0], 3)
        self.assertEqual(p.run("add", "--rule", "Dates are saved in UTC", "--force")[0], 0)
        self.assertIn("local time", p.read("CLAUDE.md"))

    def test_add_does_not_wait_when_the_prompt_changes_nothing(self):
        p = self.project("Store dates in local time")
        p.hook("UserPromptSubmit", prompt="never log a date of birth")
        self.assertEqual(p.run("add", "--rule", "Never log a date of birth")[0], 0)

    def test_a_kept_rule_can_be_the_old_line(self):
        p = self.project("Keep functions short")
        p.run("add", "--rule", "Store dates in local time")
        self.assertIn("r1", said(p.hook("UserPromptSubmit", prompt="from now on, dates are saved in UTC")))


if __name__ == "__main__":
    unittest.main()
