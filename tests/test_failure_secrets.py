"""A password in a failed command is in nothing kept, in any case of letters.

The failure store keyed each failure on the command's first words, lower-cased and unfiltered: `curl deploy:<password>`.
A lower-cased password is still the password. CI on macOS caught it when a made-up password's middle happened to be
all lower case, so the scenario check found it.
"""

import json
import string
import unittest

from tests.helpers import Project, fake


class FailureKey(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n\nSmall app.\n")

    def tearDown(self):
        self.p.cleanup()

    def failed(self, command, error="curl: (6) Could not resolve host: staging.example.invalid"):
        self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error=error)

    def test_a_password_after_a_user_flag(self):
        for alphabet in (string.ascii_lowercase + string.digits, string.ascii_letters + string.digits):
            pw = fake("Q7", 12, alphabet=alphabet) + "=_x"
            self.failed("curl -fsS -u deploy:%s -H 'X-Health-Token: abc' https://staging.example.invalid/health" % pw)
            kept = self.p.kept_text().lower()
            with self.subTest(alphabet=alphabet):
                self.assertNotIn(pw[3:-3].lower(), kept)

    def test_the_same_failure_still_matches_across_sessions(self):
        from nsit import failures
        pw = fake("Q7", 12, alphabet=string.ascii_lowercase + string.digits)
        command = "curl -fsS -u deploy:%s -H 'X-Health-Token: abc' https://staging.example.invalid/health" % pw
        for sid in ("a", "b"):
            self.p.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, session_id=sid,
                        error="curl: (6) Could not resolve host: staging.example.invalid")
        items = failures.all_failures(self.p.root)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["key"], items[1]["key"])
        self.assertTrue(failures.same_failure(items[0], items[1]))


class RecognisedInAnyCase(unittest.TestCase):
    """The filter takes a password it recognised out of later text in any case of letters.

    The input is the one step 2's code leaked with: the failure store kept the command as
    `curl -fsS -u deploy:[secret removed] ...` and, beside it, its key `curl deploy:t2ae8wq5th_o5=xf 'x-health-token:`.
    The filter had just recognised the password in the command, and still let the lower-cased copy through."""

    PASSWORD = "t2ae8wq5th_o5=xF"  # made up, as cases._made_up(16, "=_") makes them
    COMMAND = "curl -fsS -u deploy:%s -H 'X-Health-Token: abc' https://staging.veturo.invalid/health" % PASSWORD
    KEY = "curl deploy:%s 'x-health-token:" % PASSWORD.lower()  # what step 2 kept as the failure's key

    def test_the_lower_cased_key_after_the_command(self):
        from nsit.redact import Redactor
        r = Redactor()
        self.assertNotIn(self.PASSWORD, r.text(self.COMMAND))
        self.assertEqual(r.text(self.KEY), "curl deploy:[secret removed] 'x-health-token:")

    def test_a_failure_record_as_step_2_wrote_it(self):
        from nsit.redact import Redactor
        kept = json.dumps(Redactor().obj({"id": "f1", "command": self.COMMAND, "key": self.KEY}))
        self.assertNotIn(self.PASSWORD[3:-3].lower(), kept.lower())


if __name__ == "__main__":
    unittest.main()
