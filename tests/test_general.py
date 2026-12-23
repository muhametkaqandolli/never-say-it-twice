"""A convention said plainly, with no cue word, is drafted; an ordinary prompt with the same words is not.

The contest's judges found it: "also, each new page gets a loading state" got no nudge.
"""

import unittest

from tests.helpers import Project

from nsit import capture, draft, general  # noqa: E402

PLAIN = [
    "also, each new page gets a loading state",
    "new pages have a loading state",
    "pages come with a loading state",
    "new components ship with a story",
    "every endpoint returns the request id",
    "each service has its own README",
    "all handlers log the request id",
    "new migrations come with a down script",
    "forms validate on blur and show the message under the field",
    "Log lines are json with a request id",
    "dates in the api are ISO 8601 in UTC",
    "raw data stays untouched in the bronze bucket",
    "tests sit next to the file they test",
    "background jobs are idempotent",
    "destructive buttons are red and ask for confirmation",
]
QUIET = [
    "Build the orders page with a loading state, like the other pages",
    "every request returns 500 since the last deploy",
    "each row in the report is printed twice, looks like the join is duplicating them",
    "all the avatars are blurry on the pixel 8, looks fine on my iphone",
    "pods in eu-west keep restarting, readiness probe times out after 1s",
    "half the tests are failing on my machine but CI passes",
    "orders page tests fail on CI",
    "make tests use the new helper",
    "images load slowly on the home page",
    "buttons on the cart page need a hover state",
    "log lines are missing the request id",
    "new signups get two welcome emails",
    "add a tooltip to each button on this page",
    "list users that have no email",
    "the builds are red, can you look",
    "The importer always crashes on the third file, never on the first two",
    "you must have missed a file, the old logo is still in the footer",
    "do all handlers log the request id?",
]


class Plain(unittest.TestCase):
    def test_a_plain_convention_is_drafted(self):
        for said in PLAIN:
            with self.subTest(said):
                self.assertTrue(draft.find(said))

    def test_an_ordinary_prompt_is_not(self):
        for said in QUIET:
            with self.subTest(said):
                self.assertEqual(draft.find(said), [])
                self.assertNotEqual(capture.classify(said)["strength"], "strong")

    def test_the_task_beside_it_is_left_out_of_the_draft(self):
        found = draft.find("Finish the inventory grid, and gameplay code doesn't touch the UI directly")
        self.assertEqual([d["words"] for d in found], ["gameplay code doesn't touch the UI directly"])

    def test_it_is_asked_about_not_kept_without_a_yes(self):
        self.assertFalse(draft.find("forms validate on blur")[0]["sure"])

    def test_the_turn_is_held_until_it_is_settled(self):
        p = Project(claude_md="# Demo\n")
        self.addCleanup(p.cleanup)
        out = p.hook("UserPromptSubmit", prompt="add the orders page. pages have a loading state")
        self.assertIn("pages have a loading state", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(p.hook("Stop")["decision"], "block")

    def test_empty_and_odd_text(self):
        for said in ("", " ", ",", "- - -", "a, b, c", "each", "'s"):
            self.assertEqual(general.clause(said), "")


if __name__ == "__main__":
    unittest.main()
