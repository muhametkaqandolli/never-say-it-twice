"""Text the person pasted is not what the person said: a log with "always" in it states no rule. What they typed next to
it still does."""

import unittest

from tests.helpers import Project
from nsit import capture, draft
from nsit import places as P
from nsit import rules as R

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


class SavedPrompt(unittest.TestCase):
    """The prompt is saved short, as the source of the next rule: a long paste is shortened, not the typed words."""
    LONG = "\n".join("[12:%02d] the pool is empty, always reconnect" % (n % 60) for n in range(400))
    SAID = "From now on never log tokens."

    def setUp(self):
        self.p = Project(claude_md="# App\n")
        self.addCleanup(self.p.cleanup)

    def saved(self, prompt):
        self.p.hook("UserPromptSubmit", prompt=prompt)
        text = R.load_last_prompt(self.p.root)
        self.assertLessEqual(len(text), 1000)
        return text

    def test_the_typed_words_stay_wherever_the_paste_is(self):
        for prompt in (paste(self.LONG) + "\n" + self.SAID, self.SAID + "\n" + paste(self.LONG),
                       "Look at this:\n%s\n%s\n%s" % (paste(self.LONG), self.SAID, paste(self.LONG, tag="0b12"))):
            with self.subTest(prompt=prompt[:40]):
                text = self.saved(prompt)
                self.assertEqual(capture.typed(text), capture.typed(prompt))
                self.assertIn("[12:00] the pool is empty", text)  # the start of the paste says what it was
                self.assertIn("[...]", text)
                self.assertEqual(capture.classify(text), capture.classify(prompt))

    def test_a_short_paste_next_to_a_long_one_stays_whole(self):
        text = self.saved("%s\n%s\n%s" % (paste("exit code 1", tag="0b12"), paste(self.LONG), self.SAID))
        self.assertIn(paste("exit code 1", tag="0b12"), text)
        self.assertIn(self.SAID, text)

    def test_a_short_prompt_is_saved_as_it_is(self):
        for prompt in (paste() + "\n" + self.SAID, self.SAID, "x" * 1000):
            self.assertEqual(self.saved(prompt), prompt)

    def test_a_long_typed_prompt_keeps_its_start_and_end(self):
        for prompt in ("Fix the login page. " + "It has a slow query. " * 100 + self.SAID,
                       "Fix the login page. " + paste(self.LONG) + "It has a slow query. " * 100 + self.SAID,
                       "Fix the login page. " + "".join(paste("exit code %d" % n) for n in range(40)) + self.SAID):
            text = self.saved(prompt)
            self.assertTrue(text.startswith("Fix the login page. "), text)
            self.assertTrue(text.endswith(self.SAID), text)

    def test_the_rule_shows_the_typed_words_as_its_source(self):
        self.p.hook("UserPromptSubmit", prompt=paste(self.LONG) + "\n" + self.SAID)
        code, out, err = self.p.run("add", "--rule", "Never log tokens", "--why", "they end up in the backups", "--paths", "src/**")
        self.assertEqual(code, 0, out + err)
        rec, = R.Index(self.p.root, P.Files(self.p.root)).active()
        self.assertIn(self.SAID, rec["source"]["text"])
        source = next(l for l in self.p.read(rec["file"]).splitlines() if l.startswith("source: "))
        self.assertIn(self.SAID, source)
        self.assertLess(len(source), 300)

    def test_a_replace_after_such_a_prompt_takes_the_new_source(self):
        self.p.run("add", "--rule", "Mask tokens in the logs", "--why", "x", "--who", "Ana", "--source", "mask them")
        self.p.hook("UserPromptSubmit", prompt=paste("\n".join("line %d" % n for n in range(400))) + "\n" + self.SAID)
        code, out, err = self.p.run("replace", "r1", "--rule", "Never log tokens", "--why", "they end up in the backups")
        self.assertEqual(code, 0, out + err)
        rec, = R.Index(self.p.root, P.Files(self.p.root)).active()
        self.assertEqual(rec["who"], "Test Person")
        self.assertIn(self.SAID, rec["source"]["text"])


if __name__ == "__main__":
    unittest.main()
