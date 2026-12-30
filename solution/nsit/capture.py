"""Job 1: notice when the person states a rule, so Claude keeps it.

A cheap word check, no model. Strong cues ("from now on", "never", "we use", "I told you") arm the
Stop guard; weak cues ("don't", "should", "because") only add a short note to the prompt.
"""

import bisect
import re

from .util import shown

STRONG = [
    r"from now on", r"going forward", r"from here on", r"in (?:the )?future", r"\balways\b", r"\bnever\b",
    r"\bwe (?:use|don'?t|never|always|prefer|decided|agreed|switched|moved|want|keep|only)\b",
    r"\b(?:i|we) (?:have )?(?:decided|agreed)\b", r"\bthe rule is\b", r"\bour convention\b",
    r"\bmake sure (?:to|you|that|we)\b", r"\bremember (?:to|that)\b", r"\bkeep in mind\b",
    r"\binstead of\b", r"\brather than\b", r"\buntil\b", r"\bno more\b", r"\bnot allowed\b", r"\banymore\b",
    r"\bstop (?:using|doing|running|adding|calling)\b", r"\bdon'?t (?:ever|use|run|add|touch|edit|push|commit|call)\b",
    r"\bdo not (?:ever|use|run|add|touch|edit|push|commit|call)\b",
]
CORRECTION = [
    # "again" alone is too common ("run the tests again"); it is a correction when aimed at Claude.
    r"\bi (?:told|asked) you\b", r"\bi said\b", r"\byou\b[^.?!]{0,40}\bagain\b", r"\bdon'?t do that again\b",
    r"\bthat'?s (?:wrong|not right|not what)\b",
    r"\bwhy did you\b", r"\bnot what i\b", r"\byou (?:keep|forgot|broke|ignored)\b",
    # A complaint that it happened more than once: "that's the second time", "twice now", "the third time now".
    # Only when the sentence stops there: "that's the second time the CI timed out" is about something else.
    r"\bthat'?s the (?:second|third|fourth|\d+(?:nd|rd|th)) time(?:\s+(?:now|you\b[^.?!]*))?(?=\s*(?:[:;,.!?-]|$))",
    r"\b(?:twice|two times|three times|the (?:second|third) time) now(?=\s*(?:[:;,.!?-]|$))",
]
WEAK = [r"\bdon'?t\b", r"\bdo not\b", r"\bmust\b", r"\bshould(?:n'?t)?\b(?!\s+(?:i|we)\b)", r"\bprefer\b", r"\bavoid\b",
        r"\bbecause\b", r"\bonly\b", r"\bplease (?:use|keep)\b", r"\bconvention\b", r"\bpolicy\b"]

# An instruction about this turn only ("one line, don't run it", "don't push yet", "don't change any code") is
# not a rule: it is taken out before the cues are looked for, so it neither holds the turn nor adds a note.
THIS_TURN = re.compile(
    r"\b(?:don'?t|do not)\s+(?:actually\s+|just\s+)?(?:run|execute|commit|push|apply|install|deploy|merge|change|start)"
    r"\s+(?:it|them|that|this|anything|any code|yet)(?:\s+yet)?\b", re.I)

# Words that look like a cue and aren't: "never mind", and the plugin's own name ("tidy with never-say-it-twice").
NOT_A_CUE = re.compile(r"\bnever\s?mind\b|\bnever-say-it-twice\b", re.I)
# A fault told with one ("the importer always crashes on the third file, never on the first two") states no rule.
FAULT = re.compile(r"\b(?:always|never)\s+(?:crash(?:es)?|fails|hangs?|breaks|times out|flakes)\b", re.I)
ENDS = re.compile(r"[.!?\n]")

# A request to tidy the instructions: the note points at `nsit check`, which lists what to fix with which command.
TIDY = re.compile(r"\b(?:tidy|clean)(?:\s|-)?(?:up)?\b[^.?!\n]{0,40}\b(?:CLAUDE\.md|instructions|rules)\b|"
                  r"\b(?:CLAUDE\.md|instructions)\b[^.?!\n]{0,40}\b(?:messy|untidy|tidy|clean)", re.I)
TIDY_NOTE = ("never-say-it-twice: to tidy the project's instructions, start with `nsit check`. It lists lines said "
             "twice, lines that are out of date and rules that matter in one folder only, each with the `nsit` command "
             "that fixes it (`nsit replace`, `nsit update`, `nsit move`, `nsit retire`). Those commands keep each "
             "rule's reason, who, when and source, and run without a permission prompt. Edit an instruction file by "
             "hand only for what `nsit check` doesn't list.")

# What a prompt saved as a rule's source goes through first. Said wherever Claude is asked to keep a prompt.
FILTERED = ("The prompt passes the secret filter before it is saved: a password, key or token in it is saved as "
            "[secret removed], so a prompt that holds one can still be kept.")

# A question that asks about the project, not a polite request ("can you always..." stays a request).
QUESTION = re.compile(r"(?:^|(?<=[.!?\n]))\s*(?:do|does|did|is|are|was|were|what|which|how|why|when|where|who|"
                      r"has|have|if|should (?:i|we))\b[^.!?\n]*\?", re.I)

_STRONG = [re.compile(p, re.I) for p in STRONG]
_CORRECTION = [re.compile(p, re.I) for p in CORRECTION]
_WEAK = [re.compile(p, re.I) for p in WEAK]


# Claude Code puts pasted text between tags with one id. The saved prompt is cut off, so the closing tag can be missing.
PASTED = re.compile(r"(<pasted_content\s+(id=[^>\s]+)\s*>)(.*?)(</pasted_content\s+\2\s*>|\Z)|"
                    r"(<pasted_content>)(.*?)(</pasted_content>)", re.S)
CUT = " [...]"


def typed(prompt):
    """The prompt without the text pasted into it: a log or a mail that says "always" is not the person's rule."""
    return PASTED.sub(" ", prompt or "")


def shorten_pastes(prompt, most):
    """The prompt with its long pastes cut to their start, so that what the person typed fits in `most` characters.
    When the typed words alone don't, no paste is left and the text is still too long."""
    text = prompt or ""
    if len(text) <= most:
        return text
    sizes = sorted(len(m.group(3) or m.group(6) or "") for m in PASTED.finditer(text))
    room = most - (len(text) - sum(sizes)) - len(CUT) * len(sizes)
    if room < 0:
        return PASTED.sub(CUT + " ", text)
    share = 0
    for i, size in enumerate(sizes):  # a short paste stays whole and leaves its room to the longer ones
        share = room // (len(sizes) - i)
        if size > share:
            break
        room -= size

    def cut(m):
        start, body, end = m.group(1) or m.group(5), m.group(3) or m.group(6) or "", m.group(4) or m.group(7) or ""
        return start + (body if len(body) <= share else body[:share] + CUT) + end
    return PASTED.sub(cut, text)


def _first(patterns, text):
    for p in patterns:
        m = p.search(text)
        if m:
            return m.group(0)
    return None


def classify(prompt):
    """{"strength": "strong"|"weak"|None, "cue": the words matched, "correction": bool}.

    A paste on its own, or passed on ("Ana messaged me this:"), may be a rule or a log: a cue in it is weak at most,
    and "pasted" is then True."""
    text = prompt or ""
    if text.lstrip().startswith("/"):  # a slash command, not a statement
        return {"strength": None, "cue": None, "correction": False}
    said = typed(text)
    found = _read(said)
    if not found["strength"] and said != text and (not said.strip() or relayed(said)):
        cue = _read(text)["cue"]
        if cue:
            return {"strength": "weak", "cue": cue, "correction": False, "pasted": True}
    return found


def _without_faults(text):
    """The text without the sentences that tell of a fault. One pattern for the whole sentence would start again at
    every letter of a long line (minified JSON, base64) and take seconds."""
    if not FAULT.search(text):
        return text
    ends = [m.start() for m in ENDS.finditer(text)] + [len(text)]
    out, pos = [], 0
    for m in FAULT.finditer(text):
        i = bisect.bisect_left(ends, m.start())
        out.append(text[pos:ends[i - 1] + 1 if i else 0])
        pos = max(pos, ends[bisect.bisect_left(ends, m.end())])
    return " ".join(out + [text[pos:]])


def _read(text):
    text = NOT_A_CUE.sub(" ", _without_faults(THIS_TURN.sub(" ", text)))
    correction = _first(_CORRECTION, text)
    said = QUESTION.sub(" ", text)  # "do we always run migrations first?" asks; it doesn't decide
    strong = _first(_STRONG, said)
    if correction or strong:
        return {"strength": "strong", "cue": correction or strong, "correction": bool(correction)}
    weak = _first(_WEAK, said)
    return {"strength": "weak" if weak else None, "cue": weak, "correction": False}


def asks_tidy(prompt):
    return bool(TIDY.search(prompt or ""))


# A rule passed on from someone else: "Ana from design messaged me", "Passing this on from Ana", "Ana says".
RELAY = re.compile(
    r"\b(?:[Pp]assing (?:this|it) on from|[Oo]n behalf of|[Aa] rule from|[Aa] call from)\s+([A-Z][a-z]+)\b"
    r"|\b([A-Z][a-z]+)(?:\s+(?:from|in|on)\s+(?:the\s+)?[a-z]+(?:\s+team)?)?\s+"
    r"(?:says|said|asked|wants|decided|insists|messaged me|told me|told us|asked for)\b")
NOT_A_NAME = {"I", "We", "You", "They", "He", "She", "It", "The", "This", "That", "Claude", "Someone", "Everyone",
              "Nobody", "Our", "My", "Your", "Team", "Design", "Product"}


RELAYED_NOTE = ("It passes on someone else's rule (%s): keep it with `--who '%s'`, or `--who '%s, <their team>'` when the "
                "prompt names their team, so the rule says whose it is and who relayed it.")


def relayed(prompt):
    """The first name a prompt passes a rule on from, or None."""
    for m in RELAY.finditer(prompt or ""):
        name = m.group(1) or m.group(2)
        if name and name not in NOT_A_NAME:
            return name
    return None


def nudge(cue, correction, related):
    """The note added to a rule-like prompt. Written as project facts, not orders."""
    lines = [
        'never-say-it-twice: this prompt reads like a lasting project rule, decision or correction (it says "%s").' % cue,
        "This project keeps its rules with the `nsit` command, which is on PATH. "
        "`nsit add` keeps a new rule with its reason and where it applies, and `nsit replace <id or FILE:LINE>` "
        "changes an existing one instead of adding a contradicting line. The prompt is saved as the rule's source. "
        + FILTERED + " "
        "The never-say-it-twice:keep-rules skill has the details. A one-off request needs nothing kept.",
    ]
    if correction:
        lines.append("A correction of something done against a kept rule is counted with "
                     "`nsit break <id or FILE:LINE> --correction --what \"...\" --why \"<their reason>\"`. With --pattern it can be "
                     "blocked next time.")
    if related:
        lines.append("Rules already kept that look related: " + "; ".join(
            "%s (%s): %s" % (ref, where, shown(text)) for ref, text, where in related))
        if not correction:  # a correction is counted with `nsit break`, said above; a replace would lose the person's line
            lines.append(SAME_LINE % {"ref": related[0][0]})
    return "\n".join(lines)


REASON_WORD = re.compile(r"\b(?:because|since|so that|otherwise|due to|the reason|which means|or else)\b|,\s*so\b", re.I)


def gives_reason(prompt):
    """True when a rule-like prompt seems to say why: a reason word, or two full sentences ("customers misread the
    dates. From now on dates are dd.MM.yyyy."). "We use pnpm, not npm." gives none, so it is not asked for one."""
    text = THIS_TURN.sub(" ", prompt or "")
    if REASON_WORD.search(text):
        return True
    sentences = [s for s in re.split(r"[.!?]+(?:\s+|$)|:\s+", text) if len(s.split()) >= 5]
    return len(sentences) >= 2


SAME_LINE = ("If `%(ref)s` already says this, keep it once: a reason or a scope the prompt gives that it lacks goes "
             "with it through `nsit replace %(ref)s --why '...'` (or --paths). That keeps the line's own words as they "
             "are and adds only what is new.")
