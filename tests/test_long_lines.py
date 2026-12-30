"""A long unbroken line in a prompt (minified JSON, base64) is read in time: the prompt hook has 10 seconds."""

import base64
import random
import time
import unittest

from tests import helpers  # noqa: F401 (puts solution/ on the path)
from nsit import capture
from nsit.redact import Redactor

LONG = 60000


def lines():
    r = random.Random(5)
    yield "base64", base64.b64encode(bytes(r.randrange(256) for _ in range(LONG))).decode()[:LONG]
    yield "json", "".join('{"id":%d,"name":"value-%d","ok":true},' % (r.randrange(9999), r.randrange(99)) for _ in range(LONG // 36))[:LONG]
    yield "spaces", " " * LONG


class LongLines(unittest.TestCase):
    def test_a_long_line_is_read_in_under_a_second(self):
        for name, line in lines():
            with self.subTest(line=name):
                start = time.perf_counter()
                found = capture.classify("What is this? " + line + "\nFrom now on never use tabs.")
                self.assertLess(time.perf_counter() - start, 1)
                self.assertEqual((found["strength"], found["cue"].lower()), ("strong", "from now on"))

    def test_secrets_in_a_long_line_are_found_in_time(self):
        secret = "a7Bx9" + "Kq2Lm4Tz"
        line = dict(lines())["json"]
        start = time.perf_counter()
        out = Redactor(None).text(line + '{"note":"the login is deploy with ' + secret + '"}')
        self.assertLess(time.perf_counter() - start, 8)  # about 1 second; 100 when each value read the whole line again
        self.assertNotIn(secret, out)
        self.assertIn('"name":"value-', out)


class Faults(unittest.TestCase):
    def cue(self, text):
        return capture.classify(text)["cue"]

    def test_only_the_sentence_with_the_fault_is_left_out(self):
        for text in ("The importer always crashes on the third file, never on the first two",
                     "It always fails here and never hangs there", "It never\ncrashes, always on time"):
            with self.subTest(text=text):
                self.assertIsNone(self.cue(text))
        for text in ("From now on use pnpm. The importer always crashes on it.", "The importer always crashes! From now on use pnpm",
                     "It always fails.\nFrom now on use pnpm\nIt never hangs."):
            with self.subTest(text=text):
                self.assertEqual(self.cue(text), "From now on")


if __name__ == "__main__":
    unittest.main()
