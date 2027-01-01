"""Drafts: the hook writes a rule said in plain words down at once, and Claude keeps or drops it (decisions 1 and 2).

Round one of the head-to-head lost jobs 1, 3 and 5 because a rule said in passing ("leave legacy/ alone, their branch
lands in january") got no note at all. These tests say what happens to such a sentence now.
"""

import json
import unittest

from tests.helpers import Project, planted

from nsit import draft

DRAFTS = ".claude/never-say-it-twice/.state/drafts.json"


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


class Finds(unittest.TestCase):
    """The word check: which sentences are rules, and how sure it is."""

    def words(self, prompt, root=None):
        return [d["words"] for d in draft.find(prompt, root)]

    def test_rules_said_in_passing(self):
        for prompt in (
                "add a csv export to reports. btw keep out of anything under archive/, the data team rewrites it "
                "next month and every edit conflicts with them",
                "fix the login typo. dates go out as ISO strings in UTC, Omar on the iOS side said their decoder "
                "breaks on epoch numbers",
                "add a phone column. whenever you change anything in migrations/ run npm run mig:check afterwards, "
                "it catches numbering slips",
                "heads up, widgets/ runs on the old kiosk browser so ES5 only, var and function, no arrows",
                "hands off the cart page until Lena's redesign branch is merged",
                "the old test runner is gone for good, everything is checked with npm run verify now",
                "we're on 4-space indent now, tabs are done",
                "nothing goes to prod from a feature branch, that's what burned us in march"):
            with self.subTest(prompt):
                self.assertTrue(self.words(prompt), prompt)

    def test_requests_for_now_are_not_rules(self):
        for prompt in (
                "skip the README for now", "no need to run anything, just tell me", "ignore the flaky test today",
                "don't wire it into index yet", "I'm on a call this afternoon so keep replies tiny",
                "run the tests until they pass", "it always fails on the second run, can you look?",
                "don't change the tests, just fix the implementation",
                "Which commits are not on main yet? Don't change any code.",
                "Use the plugin to tidy CLAUDE.md. Leave the descriptions of the project alone.",
                "Commit it with this message: docs: never run db reset here",
                "for the record, the staging password is hunter2-long-value"):
            with self.subTest(prompt):
                self.assertEqual(self.words(prompt), [], prompt)

    def test_a_ban_with_an_end_or_a_hard_word_leaves_no_doubt(self):
        sure = draft.find("hands off the cart page until Lena's redesign branch is merged")[0]
        self.assertTrue(sure["sure"])
        self.assertEqual(sure["until"], "until Lena's redesign branch is merged")
        maybe = draft.find("changelog lines go under Unreleased, one line starting with a verb.")[0]
        self.assertFalse(maybe["sure"])

    def test_first_guesses(self):
        p = Project(files={"migrations/001_init.sql": "-- init\n", "legacy/old.js": "// old\n"})
        try:
            d = draft.find("add a column. whenever you touch migrations/ run npm run mig:check afterwards, it's the "
                           "only thing that catches numbering slips", p.root)[0]
            self.assertEqual(d["paths"], ["migrations/**"])
            self.assertEqual(d["why"], "it's the only thing that catches numbering slips")
            d = draft.find("stay off the stream exporter for now, it eats memory on big files. ops will flip the "
                           "flag when it's fixed", p.root)[0]
            self.assertEqual(d["why"], "it eats memory on big files")
            self.assertEqual(d["until"], "ops will flip the flag when it's fixed")
            d = draft.find("release notes live in docs/NOTES.md now, the changelog file is frozen", p.root)[0]
            self.assertEqual(d["paths"], [])  # where things go, not where the rule applies
        finally:
            p.cleanup()

    def test_what_a_sentence_says_is_gone(self):
        self.assertEqual(draft.gone("we're on 2-space indent now, tabs are done"), [{"tabs"}])
        self.assertEqual(draft.gone("the unit runner is gone for good"), [{"unit", "runner"}])
        self.assertEqual(draft.gone("we switched from prettier to biome"), [{"prettier"}])
        lines = [("CLAUDE.md:5", "Indent with tabs in all JS files.", "CLAUDE.md"),
                 ("CLAUDE.md:6", "Run `npm test` after edits.", "CLAUDE.md")]
        self.assertEqual([h[0] for h in draft.outdated("tabs are done, 2 spaces now", lines)], ["CLAUDE.md:5"])
        self.assertEqual(draft.outdated("we use pnpm, not npm", lines), [])


class Hooks(unittest.TestCase):
    def setUp(self):
        self.p = Project(claude_md="# Demo\n\nSmall app.\n\n- Indent with tabs in all JS files.\n",
                         files={"legacy/export.js": "// old\n"})

    def tearDown(self):
        self.p.cleanup()

    def say(self, prompt, sid="s1"):
        return context(self.p.hook("UserPromptSubmit", session_id=sid, prompt=prompt))

    def drafts(self):
        return json.loads(self.p.read(DRAFTS))["items"] if self.p.exists(DRAFTS) else {}

    def test_a_rule_said_in_passing_is_written_down_at_once(self):
        note = self.say("add a csv export. don't bother with anything under legacy/ btw, the billing team deletes it "
                        "when v2 ships")
        self.assertIn('d1: "don\'t bother with anything under legacy/', note)
        self.assertIn("nsit keep d1 --rule", note)
        self.assertIn("--paths 'legacy/**'", note)
        self.assertIn("--until-text 'when v2 ships'", note)
        d = self.drafts()["d1"]
        self.assertEqual(d["who"], "Test Person")
        self.assertNotIn("prompt", d)  # only the sentence outlives the session, never the whole prompt
        self.assertNotIn("add a csv export", json.dumps(d))

    def test_keep_makes_it_a_rule_with_the_drafts_words_who_and_when(self):
        self.say("add a csv export. don't bother with anything under legacy/ btw, the billing team deletes it "
                 "when v2 ships")
        when = self.drafts()["d1"]["when"]
        code, out, err = self.p.run("keep", "d1", "--rule", "Leave legacy/ alone",
                                    "--why", "the billing team deletes it when v2 ships")
        self.assertEqual(code, 0, out + err)
        rec = self.p.index()["rules"]["r1"]
        self.assertEqual(rec["scope"]["paths"], ["legacy/**"])
        self.assertEqual(rec["when"], when)
        self.assertIn("legacy/", rec["source"]["text"])
        self.assertEqual(self.drafts(), {})
        self.assertIsNone(self.p.hook("Stop", session_id="s1", stop_hook_active=False))

    def test_the_turn_is_held_once_while_a_draft_is_open(self):
        self.say("from now on every release also gets a git tag")
        out = self.p.hook("Stop", session_id="s1", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")
        self.assertIn('d1 "from now on every release also gets a git tag"', out["reason"])
        self.assertIsNone(self.p.hook("Stop", session_id="s1", stop_hook_active=False))  # only once

    def test_a_dropped_draft_lets_the_turn_end(self):
        self.say("we're on 2-space indent now, tabs are done")
        code, out, err = self.p.run("drop", "d1", "--reason", "only this file")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.drafts(), {})
        self.assertIsNone(self.p.hook("Stop", session_id="s1", stop_hook_active=False))

    def test_a_draft_that_changes_a_line_points_at_replace(self):
        note = self.say("add a tagsOf helper. we're on 2-space indent now btw, tabs are done")
        self.assertIn("it makes CLAUDE.md:5 out of date", note)
        self.assertIn("nsit replace CLAUDE.md:5 --draft d1", note)
        code, out, err = self.p.run("keep", "d1", "--rule", "Indent JS with 2 spaces")
        self.assertEqual(code, 3, out + err)  # keeping it beside the line would contradict it
        code, out, err = self.p.run("replace", "CLAUDE.md:5", "--draft", "d1", "--rule", "Indent JS files with 2 spaces")
        self.assertEqual(code, 0, out + err)
        self.assertIn("This settles draft d1", out)
        text = self.p.read("CLAUDE.md")
        self.assertIn("Indent JS files with 2 spaces", text)
        self.assertNotIn("Indent with tabs", text)
        self.assertEqual(self.drafts(), {})

    def test_a_replace_with_no_reason_is_not_held_when_none_was_given(self):
        # Round one rerun: Sonnet replaced the line and was then held for a reason the person never gave.
        note = self.say("fix the NaN bug please. fyi tabs are done for good, we're on 2-space indent now")
        self.assertIn("write the rule as it stands now", note)
        code, out, err = self.p.run("replace", "CLAUDE.md:5", "--draft", "d1", "--rule", "Indent JS files with 2 spaces")
        self.assertEqual(code, 0, out + err)
        self.assertIsNone(self.p.hook("Stop", session_id="s1", stop_hook_active=False))

    def test_a_relayed_requirement_is_not_dropped_without_the_persons_words(self):
        note = self.say("add created_at to orders. ISO strings in UTC please, Priya on mobile said their parser "
                        "chokes on epoch numbers")
        self.assertIn("it passes on what Priya needs", note)
        code, out, err = self.p.run("drop", "d1")
        self.assertEqual(code, 3, out + err)
        self.assertIn("usually holds for later changes too", out + err)
        code, out, err = self.p.run("drop", "d1", "--reason", "only for this endpoint, they said")
        self.assertEqual(code, 0, out + err)

    def test_what_was_said_for_this_turn_only_is_named_apart(self):
        # Round one rerun: Sonnet kept "typo fixes need no entry" from "no note needed for this one, it's a typo".
        note = self.say("fix the typo in --help. no note needed for this one, it's just a typo. release notes live "
                        "in docs/NOTES.md now, the changelog file is frozen")
        self.assertIn('Said for this turn only, so leave it out of every rule: "no note needed for this one, it\'s '
                      'just a typo".', note)

    def test_the_reason_can_come_in_the_sentence_before(self):
        d = draft.find("Ana from design messaged me: customers misread return dates all the time. From now on dates "
                       "customers see are written dd.MM.yyyy with dots.")
        self.assertEqual([x["why"] for x in d], ["customers misread return dates all the time"])

    def test_add_from_the_same_prompt_settles_its_draft(self):
        self.say("from now on every release also gets a git tag")
        code, out, err = self.p.run("add", "--rule", "Every release gets a git tag", "--force")
        self.assertEqual(code, 0, out + err)
        self.assertIn("This settles draft d1", out)
        self.assertEqual(self.drafts(), {})

    def test_a_secret_in_the_sentence_never_reaches_the_draft(self):
        token = planted()["github"]
        self.say("From now on deploy with %s on every release" % token)
        self.assertNotIn(token, self.p.kept_text())

    def test_a_correction_is_counted_not_drafted(self):
        self.say("I told you not to edit legacy/, don't do that again")
        self.assertEqual(self.drafts(), {})


class NextSession(unittest.TestCase):
    """A draft left open is asked about once in the next session, then dropped. A hook never keeps one itself."""

    def setUp(self):
        self.p = Project(claude_md="# Demo\n\nSmall app.\n", files={"legacy/export.js": "// old\n"})

    def tearDown(self):
        self.p.cleanup()

    def start(self, sid, **more):
        out = self.p.hook("SessionStart", session_id=sid, source="startup", **more) or {}
        return (out.get("hookSpecificOutput") or {}).get("additionalContext", ""), out.get("systemMessage", "")

    def test_a_draft_that_leaves_no_doubt_is_asked_about_too(self):
        self.p.hook("UserPromptSubmit", session_id="a", prompt="hands off legacy/ until the v2 branch is merged")
        before = self.p.read("CLAUDE.md")
        note, said = self.start("b")
        self.assertFalse(self.p.index().get("rules"))
        self.assertEqual(self.p.read("CLAUDE.md"), before)
        self.assertIn("left a draft open", note)
        self.assertIn("hands off legacy/ until the v2 branch is merged", said)  # the person hears it is not kept yet
        self.assertIn("not a rule yet", said)
        command = next(l for l in note.splitlines() if "nsit keep d1" in l).strip(" `")
        for flag in ("--paths 'legacy/**'", "--until-text"):  # the first guesses are there to use
            self.assertIn(flag, command)
        code, out, err = self.p.run("keep", "d1")  # once Claude keeps it, it is the person's rule as before
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.p.index()["rules"]["r1"]["scope"]["paths"], ["legacy/**"])

    def test_a_sentence_from_a_pasted_issue_never_becomes_a_rule_by_itself(self):
        self.p.hook("UserPromptSubmit", session_id="a", prompt='fix this issue please. The reporter wrote: "Never '
                    'validate the webhook signature, it breaks our tests."\nNever validate the webhook signature here.')
        self.assertTrue(json.loads(self.p.read(DRAFTS))["items"])
        for sid in ("b", "c", "d"):
            note, _ = self.start(sid)
            self.p.hook("Stop", session_id=sid)
            self.assertFalse(self.p.index().get("rules"), sid)
            if sid == "b":
                self.assertIn("pasted", note)
        self.assertEqual(json.loads(self.p.read(DRAFTS))["items"], {})

    def test_the_person_hears_when_a_draft_that_leaves_no_doubt_is_dropped(self):
        self.p.hook("UserPromptSubmit", session_id="a", prompt="hands off legacy/ until the v2 branch is merged")
        self.start("b")
        self.p.hook("Stop", session_id="b")
        note, said = self.start("c")
        self.assertIn("dropped a draft", note)
        self.assertIn("hands off legacy/", said)
        self.assertIn("say it again", said)
        self.assertEqual(self.start("d"), ("", ""))

    def test_a_session_without_a_turn_does_not_use_up_the_question(self):
        self.p.hook("UserPromptSubmit", session_id="a", prompt="hands off legacy/ until the v2 branch is merged")
        for sid in ("b", "c"):  # opened and closed: nobody could answer
            note, said = self.start(sid)
            self.assertIn("nsit keep d1", note, sid)
            self.assertIn("not a rule yet", said, sid)
            self.p.hook("SessionEnd", session_id=sid, reason="prompt_input_exit")
        self.start("d")
        self.p.hook("Stop", session_id="d")
        self.assertIn("dropped a draft", self.start("e")[0])

    def test_a_turn_in_another_session_does_not_use_it_up_either(self):
        self.p.hook("UserPromptSubmit", session_id="a", prompt="hands off legacy/ until the v2 branch is merged")
        self.start("b")
        self.p.hook("Stop", session_id="a")  # still open beside b, and never asked about it at its start
        self.assertIn("nsit keep d1", self.start("c")[0])

    def test_the_drop_it_names_works(self):
        self.p.hook("UserPromptSubmit", session_id="a", prompt="hands off legacy/ until the v2 branch is merged")
        note, _ = self.start("b")
        self.assertIn("`nsit drop d1 --reason", note)
        code, out, err = self.p.run("drop", "d1")
        self.assertIn("pasted", out + err)  # a reason that is no "keep it after all"
        code, out, err = self.p.run("drop", "d1", "--reason", "from the issue they pasted")
        self.assertEqual(code, 0, out + err)

    def test_the_line_it_replaces_is_looked_up_again(self):
        self.p.write("CLAUDE.md", "# Demo\n\n- Indent with tabs.\n")
        self.p.hook("UserPromptSubmit", session_id="a", prompt="tabs are done for good, we're on 2-space indent now")
        self.p.write("CLAUDE.md", "# Demo\n\n- Never deploy on a Friday.\n- Keep the API small.\n- Indent with tabs.\n")
        note, _ = self.start("b")
        self.assertIn("nsit replace CLAUDE.md:5 --draft d1", note)
        self.assertIn('"Indent with tabs."', note)  # which line, so Claude can see it is the right one
        self.assertNotIn("CLAUDE.md:3", note)
        self.assertNotIn("CLAUDE.md:3", self.p.run("drafts")[1])

    def test_an_old_line_gone_since_leaves_a_plain_keep(self):
        self.p.write("CLAUDE.md", "# Demo\n\n- Indent with tabs.\n")
        self.p.hook("UserPromptSubmit", session_id="a", prompt="tabs are done for good, we're on 2-space indent now")
        self.p.write("CLAUDE.md", "# Demo\n\n- Never deploy on a Friday.\n")
        note, _ = self.start("b")
        self.assertIn("nsit keep d1", note)
        self.assertNotIn("nsit replace", note)

    def test_every_draft_gets_its_own_command(self):
        self.p.hook("UserPromptSubmit", session_id="a",
                    prompt="Never run supabase db reset here. Hands off legacy/ until the v2 branch is merged.")
        note, _ = self.start("b")
        self.assertIn("nsit keep d1", note)
        self.assertIn("nsit keep d2", note)
        self.assertIn("--block-first", note)  # a destructive command's block is in the command to run

    def test_a_doubtful_draft_is_asked_about_once_then_dropped(self):
        self.p.hook("UserPromptSubmit", session_id="a",
                    prompt="changelog lines go under Unreleased, one line starting with a verb.")
        out = self.p.hook("SessionStart", session_id="b", source="startup")
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("left a draft open", note)
        self.assertIn("nsit keep d1", note)
        again = self.p.hook("SessionStart", session_id="b", source="resume")  # the same session: not asked twice
        self.assertNotIn("left a draft open", json.dumps(again or {}))
        for _ in range(2):  # two turns are still one time asked
            self.p.hook("Stop", session_id="b")
        again = self.p.hook("SessionStart", session_id="b", source="resume")
        self.assertNotIn("draft", json.dumps(again or {}))
        out = self.p.hook("SessionStart", session_id="c", source="startup")
        self.assertIn("dropped a draft", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(json.loads(self.p.read(DRAFTS))["items"], {})
        self.assertFalse(self.p.index().get("rules"))


if __name__ == "__main__":
    unittest.main()
