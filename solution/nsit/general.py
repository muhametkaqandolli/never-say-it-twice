"""A convention said plainly: "forms validate on blur", "each new page gets a loading state".

The contest's judges found that a convention with no cue word ("always", "from now on") was not noticed. Those
sentences share a shape, not words: a general subject (each page, all handlers, a bare plural like "log lines", or a
word like "code") and a verb in the present. What must stay quiet shares some of it, and differs in one of these:
- it is about one thing: "the export button", "this page", "all the avatars";
- it tells of a fault: "are blurry", "keep restarting", "is printed twice";
- it names a moment: "since the last deploy", "right now", "again".

No model, one sentence at a time. `clause(sentence)` gives the part that states the convention, or "".
"""

import re

# Verbs a general statement uses, in the base form a plural takes. Verbs of failing are left out on purpose.
VERBS = set("""
accept align animate ask assert authenticate authorize batch begin belong branch bubble bundle cache call carry
check close collapse come compile consume contain convert count cover cross default deploy depend describe display
document drop emit end enter exit expire export expose extend face fade fall fetch fit flow follow format generate
get give go group handle hide hit hold honor honour ignore implement import include inherit inject invalidate join
keep land lead lean leave link list listen live load lock log make map match mention merge mirror mock name need nest
omit open order own pass persist pin point poll precede print produce publish pull push queue raise read receive record
redirect refer reference register release render replicate report require reset resolve respect respond retry return
rotate round run save scale scroll scrub send set ship show sit skip snap sort spawn speak split squash stack start
state stay stop store stream subscribe support swap sync tag take talk target throw tie touch track travel trigger
truncate unsubscribe use validate verify version wait wear work wrap write
""".split())
# Nouns with no plural that a convention is said about: "gameplay code doesn't touch the UI", "raw data stays in bronze".
MASS = r"(?:code|data|logic|config|configuration|state|css|sql|copy|text|markup|documentation|content|input|output|" \
       r"business logic|telemetry|logging|styling|validation|infrastructure|infra|money|time)"
# A subject that is people, or that points at something at hand, is a wish, a report or a request.
_NOT_GENERAL = re.compile(
    r"^(?:the|this|that|these|those|my|your|his|her|their|its|it|they|i|we|you|he|she|there|here|some|most|many|few|"
    r"several|half|both|two|three|four|five|\d+|all (?:the|of|my|these|those|three|four|\d+)|"
    r"(?:some |many |our |the |new )?(?:users|customers|people|players|clients|testers|everyone|somebody|someone))\b", re.I)
# The first word of a request. Words that are as often a noun ("log lines", "test files", "release notes") are not here.
_ORDER = re.compile(
    r"^(?:add|fix|write|create|make|update|rename|move|refactor|implement|run|rerun|explain|remove|delete|find|debug|"
    r"investigate|help|bump|setup|generate|convert|try|retry|open|read|tell|give|describe|summari[sz]e|revert|undo|"
    r"clean|tidy|put|get|wrap|finish|continue|start|stop|publish|install|upgrade|downgrade|swap|replace|split|extract|"
    r"paste|insert|append|need|wait|let|lets|let's|have|use|keep|see|look|show|please|can|could|would|should|do|does|did|"
    r"is|are|was|were|why|what|when|where|who|how|which|if|because|since|after|before|error|failed|not|no|maybe|"
    r"go|take|turn|hook|wire|set|bring|double|ensure|allow|enable|disable|support|port|migrate|seed|mark|hide|"
    r"build|draft|draw|sketch|check)\b", re.I)
_FAULT = (r"(?:\w+ing|broken|missing|wrong|gone|back|done|ready|fine|ok|okay|blurry|empty|blank|slow|stuck|down|up|"
          r"dead|late|off|out|stale|corrupt(?:ed)?|duplicated|doubled|unreadable|undefined|null|nan|cut|lost|"
          r"failed|crashed|skipped|ignored|swallowed|different|weird|odd|misaligned|flaky|outdated|unused|merged|"
          r"finished|fixed|deployed|too|so|very|really|pretty|almost|nearly)")
_MOMENT = re.compile(
    r"\b(?:since (?:the|this|last|yesterday|we|i|my|monday|tuesday|wednesday|thursday|friday|v?\d)|yesterday|today|tonight|"
    r"last (?:night|week|month|time|deploy|release)|this (?:morning|week|sprint|time)|right now|at the moment|currently|"
    r"again|twice|suddenly|sometimes|randomly|lately|anymore|any more|for (?:an|\d+) (?:hours?|minutes?|days?)|"
    r"on my (?:machine|laptop|phone|mac|side|end)|locally for me|so far|yet|still|now|no matter what|for some reason|"
    r"even (?:though|when|if)|instead of the|looks? like|seems?|should be|supposed to|typos?|(?:a|the) bug|not sure|"
    r"slowly|badly|incorrectly|wrongly|(?:gets?|shows?|sends?) (?:two|three|double|the wrong)|"
    r"nan|undefined|(?:a|an) (?:4|5)\d\d|(?:returns?|gets?|throws?|gives?) (?:4|5)\d\d|after (?:the|my|your) (?:\w+ ){0,2}"
    r"(?:update|deploy|upgrade|merge|change|migration|release|refactor))\b", re.I)
# What follows a report: "each row is printed twice. find out why".
_THEN_FIX = re.compile(r"\b(?:why|fix (?:it|that|this|them)|find out|look into|investigate|any ideas?|can you (?:check|look|see|fix)|"
                       r"have a look|take a look|what'?s (?:wrong|going on)|make (?:it|them) stop)\b", re.I)

_PLURAL = re.compile(r"^(?:[A-Za-z][\w./'@-]*[^su\W]s|[A-Za-z]*(?:PRs|APIs|URLs|IDs|ADRs|CTAs)|statuses|classes|processes|buses|"
                     r"aliases|indices|schemas|children|menus)$")
_MASS = re.compile(r"^%s$" % MASS, re.I)
_LINKS = {"in", "on", "for", "of", "from", "with", "to", "under", "at", "between", "without", "that", "which"}
_ADVERBS = {"also", "only", "just", "all", "each", "usually", "normally", "generally", "typically", "simply", "always"}
_NEGATED = {"don't", "dont", "doesn't", "doesnt", "do", "does", "never", "can't", "cannot", "can", "must", "should", "may"}


def _third(verb):
    """The base form of a verb after "each page": gets -> get, goes -> go, carries -> carry."""
    for end, back in (("ies", "y"), ("es", ""), ("s", "")):
        if verb.endswith(end) and verb[:-len(end)] + back in VERBS:
            return verb[:-len(end)] + back
    return None


def _holds(verb, rest, plural, subject):
    """True when this word, after this subject, is the verb of a general statement."""
    verb = verb.lower()
    if len(rest) < 2:
        return False
    if verb in ("are", "is"):
        if plural != (verb == "are"):
            return False
        if re.match(r"(?:red|green)\b", rest, re.I) and re.search(r"\b(?:builds?|tests?|checks?|pipelines?|ci|jobs?)\b",
                                                                 subject, re.I):
            return False  # "the builds are red" tells how it went; "destructive buttons are red" is a design
        return not re.match(r"(?:all |always |both |just |only |not )?%s\b" % _FAULT, rest, re.I)
    if verb in ("have", "has"):
        return plural == (verb == "have") and not re.match(r"(?:been|to|no\s+\w+$|disappeared|stopped)\b", rest, re.I)
    if verb in _NEGATED:
        return bool(re.match(r"(?:not\s+)?[a-z]{2,}\s+\S", rest, re.I)) and not re.match(r"(?:not\s+)?(?:work|load|show|open|run)\b",
                                                                                       rest, re.I)
    base = verb if plural else _third(verb)
    if base not in VERBS:
        return False
    return not (base in ("keep", "start", "stop") and re.match(r"\w+ing\b", rest))


# "buttons on the cart page need a hover state": the subject is in one place at hand.
_AT_HAND = re.compile(r"\b(?:on|in|of|for|from) (?:the|this|that) (?:[\w-]+ ){0,2}(?:page|screen|modal|dialog|view|form|list|"
                      r"sidebar|header|footer)$", re.I)


def _states(text):
    """True when the text is a general subject and its verb in the present."""
    words = re.sub(r"[`\"]", "", text).split()
    each = words[0].lower() in ("each", "every", "any")
    for i, word in enumerate(words[:5]):
        if i == 0 and each:
            continue
        plural = not each and bool(_PLURAL.match(word))
        if not (each or plural or _MASS.match(word)):
            continue
        j = i + 1
        if j < len(words) and words[j].lower() in _LINKS:  # "dates in the api are", "every command that prints data has"
            spots = range(j + 2, min(j + 7, len(words)))
        else:
            while j < len(words) and words[j].lower() in _ADVERBS:
                j += 1
            spots = [j] if j < len(words) else []
        if any(_holds(words[k], " ".join(words[k + 1:]), plural, " ".join(words[:k]))
               and not _AT_HAND.search(" ".join(words[:k])) for k in spots):
            return True
    return False


def _clauses(sentence):
    """(start, text) of the sentence and of each part after a comma, a colon or a dash."""
    yield 0, sentence
    for m in re.finditer(r"(?:[,:]|\s[-–—]+)\s+(?:(?:and|but|so|because|since|as)\s+)?", sentence):
        yield m.end(), sentence[m.end():]


def clause(sentence, after=""):
    """The part of a sentence that states a convention plainly, from there to its end; "" when none does."""
    if "?" in sentence or _MOMENT.search(sentence) or _THEN_FIX.search(sentence) or _THEN_FIX.search(after or ""):
        return ""
    for start, text in _clauses(sentence):
        text = text.strip()
        if len(text.split()) < 4 or _NOT_GENERAL.match(text) or _ORDER.match(text):
            continue
        if _states(text):
            return text
    return ""
