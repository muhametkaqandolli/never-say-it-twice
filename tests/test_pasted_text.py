"""Text the person pasted is not what the person said: a log with "always" in it states no rule. What they typed next to
it still does."""

import unittest

from tests.helpers import Project
from nsit import capture, draft

LOG = ("[12:01] retry policy: always reconnect, never drop the socket\n[12:02] we use pool A instead of pool B\n"
       "[12:03] Server asked for a token because the old one ended. I told you again: don't push to main.")


def paste(text=LOG, tag="8e89"):
    return '<pasted_content id="%s">\n%s\n</pasted_content id="%s">' % (tag, text, tag)


NOTHING = {"strength": None, "cue": None, "correction": False}


class Typed(unittest.TestCase):
    def test_a_paste_states_no_rule(self):
        for prompt in ("What does this log mean?\n\n" + paste(), paste() + "\nExplain it to me",
                       "Compare\n%s\nwith\n%s" % (paste(), paste(tag="0b12")),
                       "Explain <pasted_content>%s</pasted_content>" % LOG,
                       "Explain this\n" + paste("a </pasted_content> b, never do c"),
                       "Explain this\n" + paste("%s\n%s" % (paste(tag="1111"), LOG)),
                       ("Explain this\n" + paste())[:200]):  # the prompt is saved cut off at 1000 characters
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.classify(prompt), NOTHING)
                self.assertEqual(draft.find(prompt), [])

    def test_a_rule_typed_next_to_a_paste_is_caught(self):
        for prompt in ("From now on never log tokens.\n" + paste(), paste() + "\nFrom now on never log tokens.",
                       "%s\nFrom now on never log tokens.\n%s" % (paste(), paste(tag="0b12"))):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.classify(prompt)["cue"].lower(), "from now on")
                self.assertEqual([d["words"] for d in draft.find(prompt)], ["From now on never log tokens."])

    def test_a_paste_alone_or_passed_on_is_a_weak_sign(self):
        for prompt in (paste("From now on every API route needs a rate limit."),
                       "Ana from design messaged me this, keep it:\n" + paste("Dates are dd.MM.yyyy from now on.")):
            with self.subTest(prompt=prompt):
                found = capture.classify(prompt)
                self.assertEqual((found["strength"], found["cue"].lower(), found["correction"]), ("weak", "from now on", False))
        for prompt in (paste("Traceback: the socket closed"), "Ana says this fails:\n" + paste("exit code 1"), paste("")):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.classify(prompt), NOTHING)

    def test_typed_text_about_the_tag_stays(self):
        text = "Always strip the <pasted_content> tag before you save a prompt"
        self.assertEqual(capture.typed(text), text)
        self.assertEqual(capture.classify(text)["strength"], "strong")


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# App\n\n- Always reconnect the socket through pool A.\n")
        self.addCleanup(self.p.cleanup)

    def note(self, prompt):
        out = self.p.hook("UserPromptSubmit", prompt=prompt) or {}
        return (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    def test_a_question_about_a_log_gets_no_note_and_no_hold(self):
        self.assertEqual(self.note("What does this log mean?\n" + paste(LOG + "\nTidy up CLAUDE.md")), "")
        self.assertIsNone(self.p.hook("Stop"))

    def test_a_correction_typed_under_a_log_is_still_held(self):
        self.assertIn("I told you", self.note(paste() + "\nI told you to look at the socket first"))
        self.assertEqual(self.p.hook("Stop")["decision"], "block")

    def test_a_pasted_rule_gets_a_note_but_no_hold(self):
        self.assertIn("pool A", self.note(paste("Always reconnect the socket through pool A.")))  # the related line
        self.assertIsNone(self.p.hook("Stop"))
        note = self.note("Ana from design messaged me this, keep it:\n" + paste("Dates are always dd.MM.yyyy."))
        self.assertIn("--who 'Ana'", note)
        self.assertIsNone(self.p.hook("Stop"))

    def test_the_note_is_about_the_typed_words_only(self):
        note = self.note("From now on never log tokens.\n" + paste())
        self.assertIn("From now on never log tokens", note)
        for pasted in ("Server", "pool A"):  # a name that passed the rule on, a related line
            self.assertNotIn(pasted, note)


if __name__ == "__main__":
    unittest.main()
