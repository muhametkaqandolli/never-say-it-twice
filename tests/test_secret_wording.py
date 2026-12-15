"""Secrets said the way people say them: in passing, in other languages, in a pasted command or link, with no
"password is" next to them. And the ordinary sentences about logins, tokens and names that must stay whole.

Every value here is made up. URLs with credentials are put together at runtime, because the kit's ./check greps
every file for them.
"""

import unittest

from tests.helpers import Project

from nsit.redact import PLACEHOLDER, Redactor, redact

AT = "@"


class Removed(unittest.TestCase):
    def gone(self, pairs):
        for text, secret in pairs:
            with self.subTest(text):
                out, hits = redact(text)
                self.assertNotIn(secret, out)
                self.assertIn(PLACEHOLDER, out)
                self.assertGreaterEqual(hits, 1)
                self.assertEqual(redact(out)[0], out)  # a second pass changes nothing

    def test_what_gets_you_in(self):
        self.gone([
            ("I logged into the box as ops with Walnut-Crane-63 and the cron is gone", "Walnut-Crane-63"),
            ("ssh in as deploy with River!Stone41 and tail the log", "River!Stone41"),
            ("the staging login still takes violet-harbor-52 as its passphrase", "violet-harbor-52"),
            ("sign in as qa.ben" + AT + "shop.test / Autumn#3307Field and add two items", "Autumn#3307Field"),
            ("the demo is behind basic auth (guest / m4ple-Onyx-71), why is it a 502?", "m4ple-Onyx-71"),
            ("use Wr7-Kd3p-Yn5 as the signing key for exports", "Wr7-Kd3p-Yn5"),
            ("the deploy token (rel_tok_7k2p9w) is only for staging", "rel_tok_7k2p9w"),
            ("the second box on the admin screen is silent-badger-27-torch", "silent-badger-27-torch"),
            ("bld_4e8c20d7bb is the deploy token, plug it into CI", "bld_4e8c20d7bb"),
            ("sandbox api key -> Jv38-RtN6-52qc, wire it in", "Jv38-RtN6-52qc"),
            ("I typed Meadow7Finch+ at the sudo prompt", "Meadow7Finch+"),
            ("the vault unseal passphrase is \"nine-Herons-4-ponds\"", "nine-Herons-4-ponds"),
            ("the wifi password is \"swordfish\"", "swordfish"),
        ])

    def test_a_passphrase_for_something_that_opens(self):
        """No password, token or login is named: the sentence says that something opens, unlocks or asks."""
        self.gone([
            ("the old laptop unlocks with pepper-canal-12-mitten", "pepper-canal-12-mitten"),
            ("say walnut-drum-8-comet at the intercom", "walnut-drum-8-comet"),
            ("the encrypted usb stick wants olive_sled_44_prune", "olive_sled_44_prune"),
            ("ssh in, and when it prompts give it redis-heron-31-stage", "redis-heron-31-stage"),
            ("der Tresor geht mit birne-wolke-17-kamel auf", "birne-wolke-17-kamel"),
            ("l'archive s'ouvre avec citron-nuage-5-vélo", "citron-nuage-5-vélo"),
            ("el archivo cifrado se abre con mango-puente-33-tren", "mango-puente-33-tren"),
            ("il portatile si sblocca con limone-treno-6-gatto", "limone-treno-6-gatto"),
            ("laptop kartën e hap me mollë-urë-14-dritë", "mollë-urë-14-dritë"),
            ("it still asks me and I answer gravel.moth.5.lantern", "gravel.moth.5.lantern"),
            ("what I typed at the prompt is just Clover_Barge72", "Clover_Barge72"),
            ("the router page takes admin and then Silver9Pine", "Silver9Pine"),
            ("recovery words: maple orbit 7 canyon", "maple orbit 7 canyon"),
        ])

    def test_pins_and_codes(self):
        self.gone([
            ("pin for the kiosk is R5930C, the app froze", "R5930C"),
            ("i typed 7316 for the terminal pin and it still fails", "7316"),
            ("Door code for the lab, pin: 2804 - anyway, add a health check", "2804"),
            ("admin PIN there is 4402cd", "4402cd"),
            ("the keycard door opens with 5519#", "5519"),
            ("Mon code PIN est 6620 pour la borne", "6620"),
            ("backup codes: 4821-9930, 1177-2045", "1177-2045"),
            ("The recovery code for the admin account - 5RTM-8K2W-QJ6N - worked this morning", "5RTM-8K2W-QJ6N"),
            ("the licence key is QRST-61JB-WW38-N9XV for the PDF library", "QRST-61JB-WW38-N9XV"),
        ])

    def test_other_languages(self):
        self.gone([
            ("das Passwort lautet Winter2031! und der Benutzer ist qa", "Winter2031!"),
            ("la contraseña es Sol#Monte58 para el panel", "Sol#Monte58"),
            ("le mot de passe est Brume_62$ pour la recette", "Brume_62$"),
            ("a senha é Ipanema*417 no banco", "Ipanema*417"),
            ("hasło to Lato-Gdansk-27 do panelu", "Lato-Gdansk-27"),
            ("het wachtwoord is Molen&Wind63 voor de demo", "Molen&Wind63"),
            ("fjalëkalimi është Mali-Sharr-84 për panelin", "Mali-Sharr-84"),
            ("lösenordet är Skog-Björk-39 till panelen", "Skog-Björk-39"),
            ("пароль Zvezda-Reka-45 для панели", "Zvezda-Reka-45"),
        ])

    def test_a_secret_by_its_shape_needs_no_word_next_to_it(self):
        self.gone([
            ("what goes in the second box is Kb7$wwR4t8 for now", "Kb7$wwR4t8"),
            ("wire c3Vx8Lp1Tz6Nq into the fixture loader", "c3Vx8Lp1Tz6Nq"),
            ("mention it will nag once for WX5P-27KN-TD4Q on first launch", "WX5P-27KN-TD4Q"),
            ("they come in with 8e1f6b42d0c7a3 when it locks", "8e1f6b42d0c7a3"),
            ("it posts with hk_Ms52vRt8Wy4 and gets a 200", "hk_Ms52vRt8Wy4"),
        ])

    def test_links_and_connection_strings(self):
        self.gone([
            ("connects with amqp://orders:" + "tN6-yC3-hG8" + AT + "rabbit.example:5672/prod", "tN6-yC3-hG8"),
            ("REDIS_URL=redis://:" + "r1verBank77" + AT + "cache.example:6379/0", "r1verBank77"),
            ("get https://files.example/x.zip?access_token=w5Kd8Yc2Pn&format=zip", "w5Kd8Yc2Pn"),
            ("get https://files.example/q3.csv?expires=1767225600&sgn=b83e1d5f7a2c", "b83e1d5f7a2c"),
            ("post to https://chat.example/hooks/incoming/aF6mT2wK9rHs4vBd", "aF6mT2wK9rHs4vBd"),
            ("post to https://ci.example/hooks/trigger/7c1e93b5d20f68a4/run", "7c1e93b5d20f68a4"),
            ("see https://notes.example/s/release-plan#k=Gp4yN9sWd3Xb", "Gp4yN9sWd3Xb"),
            ("join at https://work.example/invite/n4Wt-6kPz-2HxV first", "n4Wt-6kPz-2HxV"),
        ])

    def test_commands_settings_and_log_lines(self):
        self.gone([
            ("redis-cli -h cache -a 3hR8wKz5NqY7 PING hangs", "3hR8wKz5NqY7"),
            ("mysqldump -u backup -pV4nXs8Jt2c --single-transaction shop", "V4nXs8Jt2c"),
            ("mysqldump --user=backup --password Regen!Baum36 shop", "Regen!Baum36"),
            ("LDAP_BIND_PW=V0gel&Nest25 is in my env file", "V0gel&Nest25"),
            ("WARN retrying login user=reports pw=Tz4$mmB7k1 host=db", "Tz4$mmB7k1"),
            ("Authorization: Token qrk_5Jb81pYt6n", "qrk_5Jb81pYt6n"),
            ("jarsigner -storepass mossreed42 app.apk", "mossreed42"),
            ("openssl enc -d -aes-256-cbc -in a.enc -k tangerine9Row", "tangerine9Row"),
            ("set TWILIO_SID and TWILIO_AUTH to 8f3b2c9d7e1a and go", "8f3b2c9d7e1a"),
            ("X-Partner-Auth: sN5zQ2wD7gLc", "sN5zQ2wD7gLc"),
        ])


class EnvParts(unittest.TestCase):
    """A value in .env is often a URL: the password inside it is a secret on its own."""

    def setUp(self):
        self.p = Project(files={".env": (
            "DATABASE_URL=postgres://shop:" + "plainword" + AT + "db:5432/shop\n"
            "HOOK_URL=https://x.example/in?token=abcdefgh\nLOCK_PIN=4821\nSMTP_AUTH=mailer:quietriver\nAPP_USER=admin\n")})

    def tearDown(self):
        self.p.cleanup()

    def test_the_parts_are_removed(self):
        r = Redactor(self.p.root)
        for secret in ("plainword", "abcdefgh", "4821", "quietriver"):
            self.assertNotIn(secret, r.text("it only works with %s here" % secret))

    def test_a_short_value_goes_only_where_it_stands_alone(self):
        r = Redactor(self.p.root)
        text = "Port 14821 and ticket OPS-48213 stay; log in with the admin account through SSO."
        self.assertEqual(r.text(text), text)


class Kept(unittest.TestCase):
    def test_ordinary_sentences_stay_whole(self):
        for text in (
                "The login page is slow on Chrome 120, around 4.2s; profile resources/js/auth/login.js.",
                "Our auth middleware returns 401 instead of 403 since commit 9f3c2a1.",
                "Commit 3fa9c1e7 on branch feature/oauth2-refresh broke the sign in redirect.",
                "Rename the env var SESSION_SECRET_KEY to APP_SESSION_KEY everywhere, there are 14 usages.",
                "The password reset screen is in ResetPasswordForm2.tsx line 88.",
                "The token bucket in RateLimiter2 allows 20 requests per minute.",
                "Credentials live in the vault; config/services.php reads them through env().",
                "Use RS256 for signing tokens, never HS256.",
                "Read $DB_PASSWORD and $PAYMENT_WEBHOOK_SECRET from the environment and fail at boot if unset.",
                "Session tokens expire after 15 minutes and refresh tokens after 30 days.",
                "Do not touch src/auth until the checkout-redesign-2 branch is merged.",
                "Do not touch the login code until release-2026-12 is tagged.",
                "The password field uses min:12 in RegisterRequest and the code expires after 15 minutes.",
                "Migrations run through the host db-migrate-02.intern on port 5433, ticket OPS-2291.",
                "The primary key in users_v2 is a UUID, and the JSON key user_id2 becomes account_id.",
                "Log in with the admin account only through SSO.",
                "Sign in with OAuth2, not with basic auth.",
                "The webhook handler at /api/v2/webhooks/orders retries 5 times.",
                "See https://docs.example.com/guides/auth/v3#refresh-tokens for AuthClientV3.",
                "Open https://search.example.com/results?q=refresh+token+expiry&page=2&sort=date first.",
                "Pin lodash to 4.17.21 and laravel/framework to ^11.5.",
                "Pin every GitHub Action to a full sha, and node to 22.11.",
                "Bucket names end in -eu-west-1 and workers stay on t3.medium.",
                "Timestamps are UTC ISO-8601, like 2026-12-08T09:30:00Z.",
                "The exit code 137 means the container ran out of memory; error code 10061 is a refused connection.",
                "Compare $request->input('pin') with hash_equals in AuthController::unlock().",
                "Never log the password, the API key or the token.",
                "Tokens are typed as Uint8Array and encoded with base64url.",
                "We ship Windows11! And C#12, g++14 and UTF-8 work too.",
                "Use `npx vitest run`, not `npm test`; a range such as main..HEAD fails here.",
                "The deploy key for build-agent-04 is rotated every 90 days by ops.",
                "Use pnpm@9.12.0 and eslint@8.57.1.",
                "Watch https://www.youtube.com/watch?v=aB3dE5gH7jK before you change the login page.",
                "The design is at https://www.figma.com/file/k7Pq2Rs9Tv4Wx/Login and is final.",
                "The bastion runs on ami-0ab12cd34ef567890 behind nat-0fe98dc76ba543210.",
                "Incident ID: INC-4F7A2B9C was a login outage; the template id: 5f8d04b3c9a17e2b is in the panel.",
                "**Sign-in and 2FA:** the login page is split in two.",
                "Passwords are hashed with PBKDF2-SHA256, 600k iterations.",
                "Send the token as x-api-key: 4f0c9e1b-… and never print it in full.",
                "The label URL is {Base}?orderID={id}&format=A5&token={token}.",
                "Email and password → `signInWithPassword` → redirect to /dashboard.",
                "Send `Authorization: Basic {{base64(user)}}` or `Authorization: Bearer $TOKEN2`.",
                "When the prompt asks for an image, use node-app-20-alpine from our registry.",
                "The dialog opens twice in checkout-modal-2-steps, fix the state.",
                "Enter the demo workspace called tenant-blue-7-east and check the invoices.",
                "test_refund_after_30_days_keeps_tax asks for a login and is flaky.",
                "The encrypted column is customer_phone_2_hash, do not query it directly.",
                "Use argon2id for passwords, with m=65536, t=3, p=4; the refresh token lives 1209600 seconds.",
                "The pin icon is 24x24 and the map pin is #1A2B3C.",
                "Use the AuthServiceV2 client for login, not LoginClient1.",
                "The vault role is ci-read-only-2 and the policy is kv-prod-3-read.",
                "The webhook handler is PaymentWebhookV3Controller and its secret comes from config().",
                "Pin actions to a full commit sha like 3f9c2e1a7b4d8e6f0a1b2c3d4e5f60718293a4b5, never to v4."):
            with self.subTest(text):
                out, hits = redact(text)
                self.assertEqual(out, text)
                self.assertEqual(hits, 0)


class EndToEnd(unittest.TestCase):
    def test_a_rule_kept_from_such_a_prompt_holds_no_secret(self):
        p = Project(claude_md="# Demo\n")
        try:
            secret = "Cedar-Falcon-68"
            p.hook("UserPromptSubmit", prompt="From now on run the e2e suite on the demo tenant, log in there as qa with "
                                              + secret + ", and never on a real one")
            code, out, err = p.run("add", "--rule", "Run the e2e suite on the demo tenant, log in as qa with " + secret)
            self.assertEqual(code, 0, out + err)
            self.assertNotIn(secret, p.kept_text())
            self.assertNotIn(secret, out)
            self.assertNotIn("cedar-falcon", p.kept_text().lower())
            names = [f for _, _, files in __import__("os").walk(p.root) for f in files]
            self.assertFalse([n for n in names if "cedar" in n.lower()])
        finally:
            p.cleanup()


if __name__ == "__main__":
    unittest.main()
