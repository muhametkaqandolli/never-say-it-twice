import os
import string
import unittest

from tests.helpers import Project, fake, planted

from nsit.redact import PLACEHOLDER, Redactor, redact


class KnownShapes(unittest.TestCase):
    def test_each_token_family_is_removed_and_the_rest_kept(self):
        for name, secret in planted().items():
            with self.subTest(name):
                out, hits = redact("Deploy with %s and then restart the worker." % secret)
                self.assertNotIn(secret, out)
                self.assertIn(PLACEHOLDER, out)
                self.assertTrue(out.startswith("Deploy with "))
                self.assertTrue(out.endswith(" and then restart the worker."))
                self.assertGreaterEqual(hits, 1)

    def test_private_key_block(self):
        body = fake("", 64, seed=1)
        text = "key:\n-----BEGIN RSA " + "PRIVATE KEY-----\n" + body + "\n-----END RSA " + "PRIVATE KEY-----\nafter"
        out, _ = redact(text)
        self.assertNotIn(body, out)
        self.assertIn("after", out)

    def test_url_credentials_keep_scheme_and_host(self):
        pw = fake("", 12, seed=2)
        url = "postgres://admin" + ":" + pw + "@db.internal:5432/app"
        out, _ = redact("Connect to %s first." % url)
        self.assertNotIn(pw, out)
        self.assertIn("postgres://%s@db.internal:5432/app" % PLACEHOLDER, out)

    def test_bearer_token(self):
        tok = fake("", 32, seed=3)
        out, _ = redact("curl -H 'Authorization: Bearer %s' localhost" % tok)
        self.assertNotIn(tok, out)
        self.assertIn("Bearer " + PLACEHOLDER, out)

    def test_secret_named_assignments(self):
        value = "pa55-" + fake("", 10, seed=4)
        for text in ("API_KEY=%s", 'export DB_PASSWORD="%s"', '{"client_secret": "%s"}', "password: %s"):
            with self.subTest(text):
                out, _ = redact(text % value)
                self.assertNotIn(value, out)

    def test_references_and_numbers_are_not_secrets(self):
        for text in ("API_KEY=$API_KEY", "TOKEN_TTL=3600", "password: <your password>", "SECRET=${SECRET}"):
            with self.subTest(text):
                out, hits = redact(text)
                self.assertEqual(out, text)
                self.assertEqual(hits, 0)


class RandomLooking(unittest.TestCase):
    def test_random_strings_are_removed(self):
        for seed in range(20):
            s = fake("", 32, seed=seed)
            out, _ = redact("value %s here" % s)
            self.assertNotIn(s, out, s)
        hexy = fake("", 40, string.hexdigits.lower()[:16], seed=99)
        self.assertNotIn(hexy, redact("hash " + hexy)[0])

    def test_ordinary_rule_text_is_left_alone(self):
        texts = [
            "Fetch data only through src/components/UserProfileCard.tsx and packages/api/src/routes/v2/users.",
            "Use @typescript-eslint/eslint-plugin with create-react-app-template-typescript.",
            "Never call UserProfileCardComponentWrapper from SCREAMING_SNAKE_CASE_CONSTANT_NAME code.",
            "See https://github.com/proxify-hackathons/never-say-it-twice-starter for the kit.",
            "Commit 3f2a9c1b7d4e fixed it; run `pnpm test -- --runInBand` before pushing to main.",
            "Keep test_user_2024_fixture_data_v3 in sync with the schema.",
        ]
        for t in texts:
            with self.subTest(t):
                out, hits = redact(t)
                self.assertEqual(out, t)
                self.assertEqual(hits, 0)


class EnvValues(unittest.TestCase):
    def setUp(self):
        self.secret = "correct-horse-" + fake("", 8, seed=5)
        self.p = Project(files={
            ".env": "NODE_ENV=development\nPORT=3000\nDB_PASSWORD=%s\n" % self.secret,
            ".env.example": "DB_PASSWORD=changeme-please\n",
            "backend/.env.local": "export SHARED='%s-b'\n" % self.secret,
        })

    def tearDown(self):
        self.p.cleanup()

    def test_env_values_are_removed_wherever_they_appear(self):
        r = Redactor(self.p.root)
        out = r.text("The tests failed: could not log in with %s on port 3000." % self.secret)
        self.assertNotIn(self.secret, out)
        self.assertIn("port 3000", out)
        self.assertNotIn(self.secret + "-b", r.text("x %s-b y" % self.secret))

    def test_example_files_and_boring_values_are_ignored(self):
        r = Redactor(self.p.root)
        text = "Use changeme-please only in .env.example; NODE_ENV stays development."
        self.assertEqual(r.text(text), text)

    def test_obj_reaches_nested_values(self):
        r = Redactor(self.p.root)
        data = r.obj({"a": [self.secret, {"b": "ok " + self.secret}], "n": 3})
        self.assertNotIn(self.secret, str(data))
        self.assertEqual(data["n"], 3)


if __name__ == "__main__":
    unittest.main()
