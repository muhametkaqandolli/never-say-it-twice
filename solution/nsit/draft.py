"""Job 1: find the sentences of a prompt that state a lasting rule, so the hook can save each one as a draft at once.

The hook used to only suggest keeping a rule, and Claude decided; a rule said in plain words ("leave legacy/ alone,
their branch lands in january") then got no note at all and was lost. Now each such sentence is written down as a
draft before Claude even starts, with who said it, when, and a first guess at its reason, place and end. Claude
completes it (`nsit keep`) or drops it (`nsit drop`). A draft nobody completed is asked about once more at the next
session start, and then dropped.

A word check, no model, one sentence at a time:
- a sentence limited to now ("this time", "for this fix", "today", a question) is never a draft;
- a sentence that says how things are done here, what to leave alone, when a step comes, or for how long, is one;
- its words leave no doubt when they say "never", "always", "from now on", "until ..." and the like.
"""

import os
import re

from . import general as G
from . import shell
from . import similar as S
from .capture import typed
from .util import shown, walk

# ---------- sentences ----------

_SPLIT = re.compile(r"(?<=[.!?])\s+(?=\S)|\n+|;\s+(?=[a-z])")
LEAD_IN = re.compile(
    r"^(?:(?:also|and|oh|ok|okay|so|btw|by the way|please|pls|fyi|note|heads up|one more thing|another thing|"
    r"just so you know|reminder|quick note|side note|ps)\s*[,:\-–—]*\s+)+", re.I)
_TRAIL = re.compile(r"\s*(?:,\s*)?\b(?:btw|by the way|fyi|please|pls)\b\s*[.!]*$", re.I)


def sentences(text):
    return [s.strip() for s in _SPLIT.split(typed(text)) if s.strip()]


def bare(sentence):
    """The sentence without a lead-in ("also, btw, heads up:") or a trailing "btw": what it says, not how."""
    s = LEAD_IN.sub("", sentence.strip())
    s = re.sub(r"\b([Dd])ont\b", r"\1on't", s)  # typed fast: "dont change the CI config"
    return _TRAIL.sub("", s).strip()


# ---------- what makes a sentence a rule ----------

# Words that say it lasts, plain enough that dropping a draft with them needs a reason. "until"
# counts only after a ban or a hold ("hands off X until ..."), never in a loop ("retry until it passes").
LASTS = re.compile(
    r"\b(?:from now on|going forward|from here on|in (?:the )?future|always|never|no longer|any ?more|"
    r"for good|every time|whenever|each time|as a rule|the rule is|by convention|permanently|off[- ]limits|"
    r"hands off|nothing\b[^.]{0,30}\b(?:goes|gets|should|may|can|is)|nobody|no one|for the record|for future reference|"
    r"for the future|that'?s the (?:convention|rule|policy)|(?:convention|rule) here)\b|"
    r"^(?:house |team |project |repo |golden |general )?(?:rule|convention|decision|policy|guideline|standard|"
    r"agreement|principle)s?\b[^:]{0,30}:|"
    r"\b(?:don'?t|do not|never|leave|hold|freeze|frozen|keep|stay|no|avoid|nothing|nobody|hands off|skip|pause|off)"
    r"\b(?!\s+(?:going|trying|at it|running|retrying|looping|waiting|to do|else|much))[^.]{0,80}\b(?:until|till)\b|"
    r"\b(?:until|till)\b[^.]{0,80}\b(?:don'?t|do not|never|leave|hold off|hands off|avoid|freeze|no \w+ \w+)\b", re.I)
# A place to keep away from: "leave legacy/ alone", "stay off the stream exporter", "don't bother with anything under X".
KEEP_AWAY = re.compile(
    r"\bleave\b[^.]{1,60}\balone\b|\b(?:stay|keep)\s+(?:off|out of|away from|clear of)\b|\bhands off\b|"
    r"\boff[- ]limits\b|\b(?:is|are|stays?)\s+(?:frozen|read[- ]only|append[- ]only|generated|vendored)\b|"
    r"\bfreeze (?:it|them|\w+/)|"
    r"\b(?:don'?t|do not|never)\s+(?:ever\s+)?(?:touch|edit|change|modify|refactor|reformat|rename|move|delete|bother with|"
    r"go near|mess with|write to)\s+(?:anything\s+|any (?:file|code)s?\s+)?(?:(?:in|under|inside|within)\b|"
    r"(?:the\s+)?[\w.-]+\s+(?:folder|directory|dir|module|package)\b|[\w.-]+/)", re.I)
# How things are done here.
CONVENTION = re.compile(
    r"\b(?:use|prefer|stick (?:to|with))\s+[`'\"]?[\w.@:/-]+[`'\"]?,?\s+(?:not|instead of|rather than|over)\b|"
    r"\b(?:we|the team|everyone|everybody)\s+(?:use|uses|write|name|keep|store|run|ship|deploy|prefer|do|don'?t|only|"
    r"always|never|put|tag|format)\b|"
    r"\b(?:we'?re|we are)\s+(?:on|using|moving to|switching to|standardi[sz]ing on|done with)\b|"
    r"\bour (?:convention|standard|style|policy|rule|process)\b|"
    r"\b\w+s?\s+(?:go|goes|live|lives|belong|belongs)\s+(?:in|under|into|inside|next to|at)\b|"
    r"\b(?:must|shall|should)(?:n'?t| not)?\s+(?:always\s+|never\s+)?(?:be|use|go|live|run|have|start|end|stay|get|"
    r"include|follow|pass)\b|"
    r"\b(?:\d|two|four)[- ]space\b|\btabs?\b[^.]{0,30}\bspaces?\b|\b(?:camel|snake|kebab|pascal)[ _-]?case\b|"
    r"\bplain \w+ only\b|\b\w+ only\b(?=[,.]|$)|\bonly (?:from|on|in|through|via|with)\b|"
    r"\bis the only (?:way|place|thing|one)\b|"
    r"\b\w+s?\s+(?:go|goes|get|gets)\s+out\s+as\b|"
    r"\b(?:are|is)\s+(?:always\s+)?(?:sent|returned|written|stored|served|shown|formatted|saved|logged)\s+as\b|"
    r"^(?:the\s+)?(?:\w+\s+){0,2}\w+s\s+(?:are|is)\s+(?:to be\s+)?(?:named|tested|stored|written|kept|built|deployed|"
    r"formatted|generated|edited|reviewed|called|protected|required|cached|created|logged|versioned|pinned)\b|"
    r"^(?:the\s+)?(?:\w+\s+){0,2}\w*[^s\W]s\s+(?:shouldn'?t|should not|must not|mustn'?t|must|should|can'?t|cannot|never|always|"
    r"include|require|use|need|cap|expire|go through|are capped)\b|"
    r"^(?:the\s+)?\w+\s+is\s+(?:stored|kept|protected|formatted|written|named|pinned|versioned|shared)\b|"
    r"\b(?:only|just)\s+supports?\b|\bonly ever\b|"
    r"^(?:don'?t|do not|never|avoid|prefer|stick (?:to|with)|please keep|keep the|no (?:new\s+)?\w+(?:\s+\w+)? without)\b"
    r"(?=[^\n]*(?:,|\b(?:in|to) (?:new|production|prod|any|the|this|our)\b|\bwithout\b|\bover\b|\boutside\b|"
    r"[\w-]+/[\w./-]+|\b(?:code|files?|api|endpoints?|exports?|repo|project|dependenc\w+|format|compatible|as is|"
    r"exactly)\b))|"
    r"^use\b[^\n]*\bfor (?:anything|everything|all|every|any|each)\b|"
    r"\bno \w+(?:\s+\w+)? without\b|\bwe(?:'ll| will)? (?:use|standardi[sz]ed on|settled on)\b|"
    r"\blet'?s (?:go with|use|stick|not|keep|avoid|never|always|standardi[sz]e)\b|"
    r"\bi(?:'d| would)? (?:like|want|prefer|need)\s+(?:all|every|each|any|us to|you to always|\w+ \w+ over|\w+ over)\b|"
    r"\bprefer\b[^.]*\bover\b|\bmake sure (?:every|all|each|any)\b|\bremember that\b|\bkeep in mind\b|"
    r"\bit'?s important that\b|\b(?:per|according to) (?:the|our)\b|\bthe agreement\b|\bstop \w+ing\b|"
    r"\b(?:all|every|each|any)\b[^.,]{0,40}?\b(?:needs?|requires?|must|should|has to|have to|gets?)\b", re.I)
# When a step comes: "whenever you touch migrations/ run X", "before you say done", "after every deploy".
STEP = re.compile(
    r"\b(?:whenever|every time|each time)\b|\bfor the next (?:\d+|two|three|four|few|couple of)\s+\w+|"
    r"\bbefore (?:every|each|any|you|we|anyone|running|deploying|merging|migrating|pushing|committing|releasing|"
    r"shipping|tagging|publishing|saying|calling it)\b|\bafter (?:every|each|any)\b|"
    r"\b(?:needs?|requires?)\s+(?:a |an |the |two )?(?:sign-?off|approval|review|ticket|changelog|test)s?\b|"
    r"\bask (?:me|\w+) (?:before|first)\b", re.I)
# A decision, or something that is now different.
DECIDED = re.compile(
    r"\b(?:we|i|they|the team|\w+)\s+(?:have\s+)?(?:agreed|decided|settled on|went with|chose|picked)\b|"
    r"\b(?:switched|moved|migrated)\s+(?:to|from|away from|over to)\b|"
    r"\b(?:is|are)\s+(?:now\s+)?(?:deprecated|dead|retired|gone|done|frozen|replaced)\b|\breplaced by\b|"
    r"\bno more\b|"
    r"\b(?:gets?|get) (?:checked|built|run|done|deployed|tested) (?:through|with|via|by)\b[^.]*\bnow\b", re.I)
# Someone else's requirement passed on: "Priya on mobile said their parser chokes", "the client insists on".
RELAYED = re.compile(
    r"\b[A-Z][a-z]+(?:\s+(?:from|on|in|at)\s+(?:the\s+)?[\w-]+(?:\s+(?:team|side|squad|group|crew))?)?\s+"
    r"(?:said|says|wants|asked for|insists|"
    r"needs|told (?:me|us)|cuts|reads|parses|relies on)\b|"
    r"\b(?:the\s+)?(?:client|customer|designers?|design team|legal|security|finance|ops|product|mobile team|\w+ team|"
    r"boss|lead|cto|pm|auditors?)\s+(?:insists?|wants?|asked(?: us| me)?(?: to| for)?|requires?|needs|consumes?|"
    r"relies on|audits?)\b")
PATH_WORD = re.compile(r"(?<![\w/])(?:[\w.-]+/[\w./*-]*|[\w-]+\.(?:js|ts|py|md|json|ya?ml|toml|sql|sh|go|rs|rb|css|html))"
                       r"(?![\w/])")
SAYS_REASON = re.compile(r"\b(?:because|since|so that|otherwise|due to)\b|,\s*(?:it|they|that|which)\b|"
                         r"\bas (?:it|they|we|that|this|there)(?:'s|'re| is| are| was| were| has| have| does| will)? "
                         r"(?!(?:is|are|was|were)\b)\w+|"
                         r"\b(?:that'?s what|last (?:time|week|month|year)|burned us|broke|outage|incident)\b", re.I)
SAYS_END = re.compile(r"\b(?:when|once|after|until|till|as soon as)\b[^.]*\b(?:fixed|done|ships?|shipped|lands?|"
                      r"landed|merged?|released?|over|live|out|ready|finished|flips?|back)\b", re.I)
FOR_NOW = re.compile(r"\bfor now\b", re.I)


# ---------- about now only ----------

_HARD_NOW = re.compile(
    r"\b(?:this time|just (?:this )?once|this once|for (?:this|the) (?:one|fix|change|pr|pull request|commit|task|ticket|"
    r"bug|patch|diff|session|run|demo|hotfix)|in this (?:pr|pull request|change|commit|diff|flow|case|function|method|"
    r"component|screen|session|ticket|handler|endpoint|route|query|request|class|loop|test|branch)|for this one|"
    r"the same (?:error|thing|issue|problem|failure|result|bug|message)|"
    r"from (?:now|here) on\s+(?:down|up|to|until|till|through|in this))\b|^i (?:think|guess|suspect|believe|noticed)\b",
    re.I)
_NOW = re.compile(
    r"\b(?:right now|at the moment|for the moment|(?<!like )(?<!as of )(?<!than )today|tonight|"
    r"this (?:morning|afternoon|evening)|yet|no need to|don'?t (?:need|bother) to|in a hurry|asap|real quick|quick q)\b",
    re.I)
_THAT_THING = re.compile(
    r"\b(?:that|this|these|those)\s+(?:\w+\s+)?(?:line|lines|variable|variables|function|method|test|tests|block|call|"
    r"import|bit|part|one|loop|check|comment|typo|change|edit|thing)\b", re.I)
_DESCRIBES = re.compile(
    r"\byou must have (?:missed|forgotten|\w+ed)\b|"
    r"\b(?:it|that|this|which|who|they|he|she)(?:'s| is| are)?\s+(?:always|never|still|keeps?|no longer)\b|"
    r"^(?:the\s+|this\s+|my\s+|our\s+)?[\w.-]+(?:\s+[\w.-]+)?\s+never\s+[a-z]+s\b|"
    r"\bi\s+(?:can|could|will|just)?\s*(?:always|never)\s+(?:remember|recall|forget|know|get|find|figure|understand)\b|"
    r"\b(?:always|never|keeps?)\s+(?:fails?|failing|works?|returns?|crash(?:es)?|hangs?|times? out|happens?|rounds?|"
    r"shows?|breaks?|flakes?|prints?|throws?|errors?)\b", re.I)
_QUESTION = re.compile(r"\?\s*$|^(?:can|could|would|will|do|does|did|is|are|was|were|what|which|how|why|when|where|"
                       r"who)\b[^.]*$", re.I)
_NEVER_MIND = re.compile(r"\b(?:never ?mind|nvm)\b", re.I)

# A sentence that asks for work now: "fix the typo", "add a column", "run the tests after".
WORK = re.compile(
    r"^(?:(?:can|could|would) you\s+)?(?:add|fix|write|create|make(?! sure)|update|rename|move|refactor|implement|build|"
    r"run|rerun|show|explain|check|test|remove|delete|change|look|find|debug|investigate|help|bump|set up|setup|generate|"
    r"convert|review|try|retry|merge|commit|push|deploy|open|list|read|tell|give|describe|summari[sz]e|revert|undo|"
    r"clean|tidy|format|lint|put|get|sort|track|wrap|finish|continue|start|stop the|publish|ship|release|pull|"
    r"install|upgrade|downgrade|swap|replace|split|extract|copy|paste|print|log|draw|render|wire|hook|insert|append|"
    r"need|new|loop|wait|retry)\b", re.I)


def about_now(s):
    """A sentence limited to this turn: never a draft, whatever else it says."""
    if _QUESTION.search(s) or _NEVER_MIND.search(s) or _HARD_NOW.search(s):
        return True
    if _DESCRIBES.search(s) and not re.search(r"\b(?:we|you|nobody|no one|everyone)\b[^.,]{0,20}\b(?:always|never)\b",
                                              s, re.I):
        return True
    if _NOW.search(s) and not LASTS.search(s):
        return True
    if _THAT_THING.search(s) and not (LASTS.search(s) or PATH_WORD.search(s)):
        return True
    if re.match(r"(?:don'?t|do not)\b[^.]*,\s*(?:just|only)\s+\w+", s, re.I) and not LASTS.search(s):
        return True  # "don't change the tests, just fix the implementation"
    if re.search(r"\b(?:is|are)\s+(?:now\s+)?(?:done|finished|ready|fixed|merged)\s*,\s*(?:so\s+|please\s+|now\s+)?"
                 r"(?:get|ship|deploy|push|merge|publish|release|put|make|take|send|roll)\b", s, re.I):
        return True  # "the guide page is done, get it live": work that is finished, and the next step
    return False


def is_rule(sentence, after=""):
    """True when the sentence states something meant to last beyond this turn."""
    s = bare(sentence)
    if len(s) < 12 or len(s.split()) < 4 or about_now(s):
        return False
    if FOR_NOW.search(s) and not (KEEP_AWAY.search(s) or SAYS_REASON.search(s) or SAYS_END.search(after)):
        return False  # "skip the README for now": a request about today
    if G.clause(s, after):
        return True  # "forms validate on blur": no cue word, only a general statement
    if WORK.match(s):
        # what the work quotes is not said to Claude: "commit it with this message: never run db reset here"
        s = re.sub(r"`[^`]*`|\"[^\"]*\"|\b(?:message|title|text|comment|subject|saying)\s*:.*$", " ", s, flags=re.I)
        main = re.split(r"\bso\b", s, maxsplit=1)[0]  # "sort it so the newest is always first" asks for work
        # "retire the ones that never came up" describes the ones; "any more" and "no longer" say how things are
        main = re.sub(r"\b(?:that|which|who|where)\b[^,.;:]*|\b(?:any ?more|no longer)\b", " ", main, flags=re.I)
        if not (LASTS.search(main) or KEEP_AWAY.search(main) or STEP.search(main)
                or re.search(r"\bin this (?:repo|project|codebase)\b|,\s*not\s+\w+|\b(?:instead of|rather than)\b",
                             main, re.I)):
            return False  # "add a total column": work for now, even when it says how
    if WORK.match(s) and re.search(r",\s*not\s+\w+|\b(?:instead of|rather than)\b", s, re.I) \
            and not re.search(r"\bhere\s*[.!]?$", s, re.I):
        return True  # "run migrations through the deploy script, not by hand"
    return bool(LASTS.search(s) or KEEP_AWAY.search(s) or CONVENTION.search(s) or STEP.search(s)
                or DECIDED.search(s) or RELAYED.search(s)
                or (FOR_NOW.search(s) and (SAYS_REASON.search(s) or SAYS_END.search(after))))


def leaves_no_doubt(sentence):
    """Its own words say it lasts: then dropping it needs a reason, and the person hears when it is left open."""
    s = bare(sentence)
    return bool(not about_now(s) and (LASTS.search(s) or KEEP_AWAY.search(s)))


# ---------- first guesses for the draft ----------

_PROBLEM = re.compile(
    r"\b(?:last (?:time|week|month|year|quarter)|broke|burned|outage|incident|lost|cost|conflict|chokes?|fails?|eats?|"
    r"rationale|leaked|misread\w*|confus\w+|complain\w*|keeps? (?:breaking|failing|getting)|got wrong|wrong)\b", re.I)


def guess_why(sentence, after="", before=""):
    """The reason, in the person's words, when the sentence, the one after it or the one before it gives one."""
    s = bare(sentence)
    m = re.search(r"\b(?:because|since|so that|otherwise|due to)\b\s+(.+)$", s, re.I)
    if m:
        return m.group(0).rstrip(".! ")
    m = re.search(r",\s*((?:it|they|that|which|their|our|the|we|this|these|those)\b(?:'s)?[^,]{6,}(?:,[^,]+)*)$", s, re.I)
    if m and not KEEP_AWAY.search(m.group(1)) and not WORK.match(m.group(1)) and not is_rule(m.group(1)) \
            and re.search(r"\b(?:is|are|was|were|'s|'re|has|have|had|does|do|did|will|would|can|\w+s|\w+ed)\b",
                          m.group(1)):
        return m.group(1).rstrip(".! ")
    m = re.search(r"^(.{8,}?)\s+so\s+(?:never|always|don'?t|only|plain)\b", s, re.I)
    if m and RELAYED.search(m.group(1)):
        return m.group(1).rstrip(",. ")
    m = RELAYED.search(s)  # "ISO in UTC, Priya on mobile said their parser chokes on epoch numbers"
    if m and m.start() > 0 and re.search(r"\b(?:said|says|told|chokes?|breaks?|fails?|crash\w*|reads|parses|"
                                         r"relies on|cuts|needs)\b", s[m.start():], re.I):
        return s[m.start():].rstrip(".! ")
    for other in (bare(after), bare(before)):
        if other and not is_rule(other) and not WORK.match(other) and not _QUESTION.search(other) \
                and _PROBLEM.search(other):
            other = re.sub(r"^(?:rationale|reason|why)\s*:\s*", "", other, flags=re.I)
            return re.sub(r"^[^:]{0,40}\b(?:messaged|told|wrote|said)\b[^:]*:\s*", "", other, flags=re.I).rstrip(".! ")
    return ""


def relayed_by(sentence):
    """Who the sentence passes a requirement on from: "Priya on mobile said ..." -> Priya, "the client insists" -> the
    client. Empty when it is the person's own."""
    m = RELAYED.search(bare(sentence))
    if not m:
        return ""
    who = m.group(0).split()[0]
    return who if who[:1].isupper() and who.lower() not in {"the", "our", "we", "i"} else \
        re.sub(r"\s+(?:insists?|wants?|asked|requires?|needs|consumes?|relies|audits?)\b.*$", "", m.group(0)).strip()


def guess_until(sentence, after=""):
    """An end in words: "until Dana's branch is merged", "for now ... when it's fixed"."""
    s = bare(sentence)
    m = re.search(r"\b(?:until|till)\s+(.+?)(?=,|\.|;|$)", s, re.I)
    if m and LASTS.search(s):
        return "until " + m.group(1).strip()
    m = re.search(r"\b((?:when|once|as soon as|after)\s+[^,.;]*?\b(?:ships?|shipped|lands?|landed|merged?|released?|"
                  r"is out|goes live|is fixed|gets fixed|is done)\b(?:(?!\s+(?:and|but|so)\b)[^,.;])*)", s, re.I)
    if m:
        return m.group(1).strip()
    if FOR_NOW.search(s) and after and SAYS_END.search(after):
        return bare(after).rstrip(".! ")
    return ""


_PLACE_BEFORE = {"in", "under", "inside", "within", "of", "off", "from", "into", "touch", "edit", "change", "modify",
                 "with", "alone", "leave"}
_TOO_COMMON = {"src", "app", "lib", "test", "tests", "docs", "bin", "the", "this", "that", "page", "code", "file"}
_SKIP = {".git", "node_modules", ".claude", "dist", "build", "vendor", ".venv", "venv", "__pycache__", "target"}


def _folders(root, most=1500):
    found = {}
    count = 0
    for dirpath, dirnames, _ in walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP and not d.startswith("."))
        if os.path.relpath(dirpath, root).count(os.sep) >= 3:
            dirnames[:] = []
        for d in dirnames:
            rel = os.path.relpath(os.path.join(dirpath, d), root).replace(os.sep, "/")
            found.setdefault(d.lower(), []).append(rel)
            count += 1
            if count >= most:
                return found
    return found


def guess_paths(sentence, root, here=""):
    """The folders or files the sentence names that exist in the project, as globs: `legacy/` -> `legacy/**`.
    In a session that started in a subfolder (here), one there comes first."""
    out = []
    s = bare(sentence)
    for word in PATH_WORD.findall(s):
        w = word.strip("`'\".,").rstrip("/")
        if not w or ".." in w or w.startswith("/"):
            continue
        if re.search(r"\b(?:go|goes|live|lives|belong|belongs|moved?|put|through|via|into|to)\b\W+(?:\w+\W+){0,2}"
                     + re.escape(word.strip("`'\".,")), s, re.I):
            continue  # "release notes live in docs/RELEASES.md": where things go, not where the rule applies
        if here and os.path.exists(os.path.join(root, here, w)):
            w = here + "/" + w
        full = os.path.join(root, *w.split("/"))
        if os.path.isdir(full):
            out.append(w + "/**")
        elif os.path.isfile(full):
            out.append(w)
    if not out:
        folders = None
        words = re.findall(r"[A-Za-z][\w-]*", s)
        for i, w in enumerate(words):
            if w.lower() in _TOO_COMMON or len(w) < 3:
                continue
            before = words[i - 1].lower() if i else ""
            nxt = words[i + 1].lower() if i + 1 < len(words) else ""
            if before not in _PLACE_BEFORE and nxt not in {"folder", "directory", "dir", "module", "package", "alone"}:
                continue
            folders = folders if folders is not None else _folders(root)
            hits = folders.get(w.lower()) or []
            if len(hits) == 1:
                out.append(hits[0] + "/**")
    seen = []
    for p in out:
        if p not in seen:
            seen.append(p)
    return seen[:3]


def guess_on(sentence):
    """A moment rule's trigger, when the sentence ties a step to a command: "whenever you touch migrations/ run X"."""
    s = bare(sentence)
    if not STEP.search(s):
        return ""
    for word, pattern in (("migrat", "migrat"), ("deploy", "deploy"), ("release", "release"), ("publish", "publish"),
                          ("push", "git push"), ("commit", "git commit"), ("tag", "git tag"), ("merg", "git merge")):
        if re.search(r"\b(?:before|after|whenever|every time|each time)\b[^.]{0,40}\b" + word, s, re.I):
            return "Bash:" + pattern
    return ""


_BANS = re.compile(r"\b(?:never|don'?t(?: ever)?|do not(?: ever)?)\s+(?:run|use|do|call|execute)\s+(.+)", re.I)
_BARE_BAN = re.compile(r"\b(?:never|don'?t(?: ever)?|do not(?: ever)?)\s+(git\s.+)", re.I)  # "never git push --force"
_PROGRAM = re.compile(r"[a-z][\w.-]*$")
_NO_PROGRAM = {"the", "a", "an", "any", "our", "your", "my", "this", "that", "these", "those", "it", "them", "all"}
_AFTER_COMMAND = {"in", "on", "here", "again", "anymore", "any", "ever", "because", "since", "as", "it", "that", "which",
                  "without", "against", "from", "to", "for", "or", "and", "unless", "until", "till", "when", "while", "if",
                  "by", "at", "with", "after", "before", "during", "outside", "directly", "locally", "yourself", "manually",
                  "please", "command", "now", "often", "otherwise"}
_ARGUMENT = re.compile(r"[\w./:@=~*+%,-]*[\w/.*]$")  # a word a command can hold: not "(it", not a dash
_ALWAYS_SO = re.compile(r"(?:here|again|any ?more|ever|yourself|manually|please|command|"
                        r"in (?:this|the|our) (?:repo|repository|project|codebase|app)|[\s,.;:!()\u2013\u2014-])*", re.I)
_REASON = re.compile(r"$|(?:because|since|as|it|that|otherwise)\b", re.I)
_CONDITION = re.compile(r"(?:on|in|at|for|from|to|during|when|whenever|while|if|until|till|before|after|outside|by|with|against)\b"
                        r"(?! (?:now on|here on|general|(?:the )?future|(?:this|the|our) (?:repo|repository|project|codebase|app))\b)",
                        re.I)
_SOMETIMES = re.compile(r"\b(?:unless|without|except|until|till|as long as|at least|ask (?:me|us|first|\w+ first)|check with|"
                        r"only (?:if|when|on|in|for|after|with|\w+ (?:may|can|should)))\b", re.I)
_THEN_ALLOWED = re.compile(r"^(?:unless|except|until|till|only)\b|\bask (?:me|us|first|\w+ first)\b|\bcheck with\b|"
                           r"\b(?:ok|okay|fine|allowed) (?:on|in|if|when|for|locally)\b", re.I)
_DESTROYS = {"reset", "drop", "dropdb", "delete", "destroy", "wipe", "purge", "prune", "truncate", "flushall", "flushdb",
             "nuke", "rm"}
_LOSES = re.compile(r"\b(?:wip(?:es?|ed)|eras(?:es?|ed)|destroy(?:s|ed)?|delet(?:es?|ed))\b|"
                    r"\b(?:los(?:es?|t))\s+(?:\S+\s+){0,3}?(?:data|databases?|db|work|changes|commits?|history|files?|uploads?|"
                    r"rows?|records?|tables?|backups?|volumes?|everything)\b", re.I)  # not "we lost two hours to it"
_LONG_FLAG = {"f": "--force", "r": "--recursive"}


def _banned_pattern(tokens):
    """A pattern for a command as someone would type it: its words in order, with flags allowed between them, and each
    flag it names anywhere after the program. For git and rm, `-rf` is also `-fr`, `-r -f` and the long names."""
    if tokens[0] == "sudo":
        tokens = tokens[1:]  # the shell reader takes it away
    flags = []
    for t in tokens:
        if not t.startswith("-"):
            continue
        short = re.match(r"-([A-Za-z]+)$", t)
        if tokens[0] not in ("git", "rm"):
            flags.append(re.escape(t))
        elif short:
            for c in short.group(1):
                either = "[rR]" if tokens[0] == "rm" and c in "rR" else c
                long_ = _LONG_FLAG.get("r" if either == "[rR]" else c)
                flags.append(r"-[A-Za-z]*%s[A-Za-z]*" % either + ("|" + long_ if long_ else ""))
        else:
            flags.append(re.escape(t) + ("|-[A-Za-z]*f[A-Za-z]*" if t == "--force" else ""))
    words = [re.escape(t) for t in tokens if not t.startswith("-")]
    return r"\b" + words[0] + "".join(r"(?=.*\s(?:%s)(?![\w-]))" % f for f in flags) + \
        "".join(r"\s+(?:-\S+\s+)*" + w for w in words[1:]) + r"(?![\w-])"


def guess_block(sentence, why="", after=""):
    """A pattern that blocks the destructive command a sentence bans outright: "never run supabase db reset, it wipes
    the dev database". Empty when it names no command, the command destroys nothing, or it is allowed sometimes ("on
    main", "without asking", "Ask me first." in the sentence after): then Claude decides, and a first break is only
    reminded. Empty too when the pattern would not match the very command it was made from."""
    m = _BANS.search(sentence) or _BARE_BAN.search(sentence)
    if not m or _SOMETIMES.search(sentence) or _THEN_ALLOWED.search(bare(after)):
        return ""
    if any(_CONDITION.match(c.strip()) for c in re.split(r"[,.;:]", sentence[:m.start()])):
        return ""  # "On main, never ..."
    said = m.group(1).strip()
    ticked = re.match(r"`([^`]+)`(.*)", said, re.S)
    if ticked:
        tokens, rest = ticked.group(1).split(), ticked.group(2)
    else:
        tokens, rest = [], ""
        for w in re.finditer(r"[^\s\u2013\u2014]+|[\u2013\u2014]", said):
            word = w.group(0).rstrip(".,;:!")
            if word.lower() in _AFTER_COMMAND or not _ARGUMENT.match(word):
                rest = said[w.start():]
                break
            tokens.append(word)
            if word != w.group(0):
                rest = said[w.end() - 1:]  # what follows a comma or a full stop is the reason, or a condition
                break
    if len(tokens) < 2 or not _PROGRAM.match(tokens[0]) or tokens[0] in _NO_PROGRAM:
        return ""
    then = rest[_ALWAYS_SO.match(rest).end():]
    told_apart = re.search(r"[,.;:!(\u2013\u2014]|\s-\s*$", rest[:len(rest) - len(then)])
    if _CONDITION.match(then) or not (told_apart or _REASON.match(then)):
        return ""
    forced = tokens[:2] == ["git", "push"] and {"--force", "-f"} & set(tokens)
    if not (forced or _DESTROYS & set(tokens) or _LOSES.search(why or "")):
        return ""
    pattern = _banned_pattern(tokens)
    return pattern if shell.matches(pattern, " ".join(tokens)) else ""


_SECRET = re.compile(r"\b(?:password|passphrase|passwd|token|api[ _-]?key|secret|credentials?|private key)s?\b"
                     r"[^.]{0,30}?(?:\bis\b|=|:)", re.I)
_LIMIT = re.compile(r"^(?:please\s+)?(?:don'?t|do not|keep|leave|stay|avoid|no need)\b", re.I)


def limits_the_task(s, after, task):
    """ "Which commits are not on master? ... Don't change any code.": a limit on the request it follows, not a rule.
    It is a rule when it says it lasts or gives a reason or an end ("don't touch legacy/, it's deleted when v2 ships")."""
    s = bare(s)
    return bool(task and _LIMIT.match(s) and not LASTS.search(s) and not guess_why(s, after)
                and not SAYS_REASON.search(s) and not SAYS_END.search(s) and not FOR_NOW.search(s)
                and not re.search(r",\s*(?:[\w'-]+\s+){3,}", s))


def find(prompt, root=None, most=3, here=""):
    """[{"words", "why", "until", "paths", "on", "sure"}] for each sentence of the prompt that states a rule."""
    text = prompt or ""
    if text.lstrip().startswith("/"):
        return []
    all_ = sentences(text)
    out = []
    task = False  # an earlier sentence asks for work or asks a question
    for i, s in enumerate(all_):
        if i:
            last = bare(all_[i - 1])
            task = task or bool(WORK.match(last) or _QUESTION.search(last)
                                or re.match(r"(?:please|pls|could you|can you)\s+\w+|use (?:the|this|our|my) [\w-]+ to\b",
                                            all_[i - 1].strip(), re.I))
        after = all_[i + 1] if i + 1 < len(all_) else ""
        if not is_rule(s, after) or (i and limits_the_task(s, after, task)) or _SECRET.search(s):
            continue
        words = bare(s)
        plain = G.clause(words, after)
        if plain and plain != words and WORK.match(words):
            words = plain  # "finish the grid, and gameplay code doesn't touch the UI": the task is no part of the rule
        until = guess_until(s, after)
        if until and until not in words and after and bare(after).rstrip(".! ") == until:
            words = words.rstrip(".! ") + ". " + bare(after)  # "ops will flip the flag when it's fixed" is its end
        why = guess_why(s, after, all_[i - 1] if i else "")
        out.append({
            "words": words,
            "why": why,
            "block": guess_block(bare(s), why, after),
            "relayed": relayed_by(s),
            "until": until,
            "paths": guess_paths(s, root, here) if root else [],
            "on": guess_on(s),
            "sure": leaves_no_doubt(s),
        })
        if len(out) >= most:
            break
    return out


def for_now_only(prompt, most=3):
    """The sentences of a prompt said for this turn only ("no note needed for this one, it's just a typo"), so the
    note can say to leave them out of the rule: Sonnet once kept "typo fixes need no entry" from one."""
    out = []
    for s in sentences(prompt):
        b = bare(s)
        if _QUESTION.search(b) or is_rule(b):
            continue
        if _HARD_NOW.search(b) or _NOW.search(b) or FOR_NOW.search(b):
            out.append(b)
    return out[:most]


# ---------- lines a draft makes out of date ----------

_THING = r"[\w.:@/-]+(?:\s+[\w.:@/-]+){0,2}?"
GONE = re.compile(
    r"(?:^|[,;:]\s*|\band\s+|\bbtw\s+)(?P<subj>(?:the\s+|our\s+|that\s+)?" + _THING + r")\s+"
    r"(?:is|are|'s|'re|was|were|has been|have been|got|gets)\s+(?:now\s+)?(?:gone|done|over|dead|frozen|retired|"
    r"deprecated|removed|replaced|dropped|archived|obsolete|history|no longer (?:used|needed|in use|maintained|true))\b|"
    r"\b(?:moved|switched|migrated)\s+(?:away\s+)?from\s+(?P<from>" + _THING + r")(?=\s+(?:to|for)\b|[,.;]|$)|"
    r"\bno more\s+(?P<nomore>" + _THING + r")(?=[,.;]|$)|"
    r"\binstead of\s+(?P<instead>" + _THING + r")(?=[,.;]|$)", re.I)
_GENERIC = {"the", "our", "that", "file", "files", "folder", "thing", "things", "stuff", "old", "one", "it", "this", "all",
            "config", "setup", "way", "now"}


def _words_of(text):
    """Lower-case words, a file name also without its extension: `CHANGELOG.md` -> changelog, md; test:unit -> test, unit."""
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def gone(sentence):
    """The things a sentence says are gone, done or replaced: "tabs are done" -> [{"tabs"}]."""
    out = []
    for m in GONE.finditer(bare(sentence)):
        thing = next(g for g in m.groups() if g)
        words = {w for w in _words_of(thing) if len(w) >= 3 and w not in _GENERIC}
        if words:
            out.append(words)
    return out


def outdated(sentence, candidates, most=2):
    """Kept rules and lines a person wrote that name what the sentence says is gone: [(ref, text, where)]. They are
    shown with the draft, so the line is replaced instead of a contradicting one added beside it."""
    things = gone(sentence)
    if not things:
        return []
    hits = []
    for ref, text, where in candidates:
        have = _words_of(text)
        if any(words & have for words in things):
            hits.append((ref, text, where))
    return hits[:most]


# ---------- the old line a change may leave behind ----------
# Found in review: "from now on, dates are saved in UTC" was kept beside "Store dates in local time",
# because one shared word is under the bar similar.py calls related. A sentence that says something is different from
# now on gets the closest lines by any word they share, and Claude settles which one it replaces.

CHANGES = re.compile(
    r"\b(?:from now on|going forward|from here on|in (?:the )?future|no longer|any ?more|instead(?! of \w+ing)|rather than(?! \w+ing)|"
    r"(?:switch|mov|migrat|chang)(?:ed|ing) (?:to|over to|from|away from|how)|replac(?:ed|es|ing)|stop(?:ped)? \w+ing|"
    r"the new (?:way|rule|convention|standard|policy|format)|(?<!right )(?<!for )(?<!just )now)\b", re.I)
_FROM_NOW = re.compile(r"\b(?:from now on|going forward|from here on|in (?:the )?future)\b", re.I)
_NOTHING_NOW = re.compile(r"^(?:no|nothing)\b[^.]*\bnow\W*$", re.I)  # "nothing to change now"
# Words that say little about what a line is on: sharing only these is chance.
_WEAK_WORDS = set("""
now future forward going here longer anymore instead rather switch switched switching move moved moving migrate migrated
change changed changing replace replaced stop stopped way rule convention standard policy format always write written
store stored save saved put name named start call create show send return handle work follow go goes live come comes
src app lib have has keep kept project repo line lines more most other same first last through them about
""".split())


def _subjects(text):
    """What a line is about: its words without filler, cut to a common stem (dates, date; styles, style)."""
    out = set()
    for w in re.findall(r"[a-z0-9]+", re.sub(r"['’]", "", CHANGES.sub(" ", (text or "").lower()))):
        if len(w) < 3 or w in S.STOP or w in _WEAK_WORDS:
            continue
        for end in ("ing", "ed", "es", "s", "e"):
            if w.endswith(end) and len(w) - len(end) >= 3 and not w.endswith("ss"):
                w = w[:-len(end)]
                break
        out.add(w)
    return out


def changes(text):
    """The sentences that say something is done differently from now on."""
    return [s for s in sentences(text) if CHANGES.search(s) and not about_now(bare(s))
            and not _NOTHING_NOW.search(bare(s)) and (_FROM_NOW.search(s) or is_rule(s))]


def closest(texts, candidates, skip=(), most=3):
    """The kept rules and lines nearest to a change, however little they share: [(ref, text, where)], best first.
    A word few lines have weighs more. Nothing shared: nothing listed, since a random line would only mislead."""
    lines = [(ref, text, where, _subjects(text)) for ref, text, where in candidates]
    about = set().union(*[_subjects(t) for t in texts]) if texts else set()
    hits = []
    for ref, text, where, have in lines:
        weight = sum(1.0 / sum(w in other for _, _, _, other in lines) for w in about & have)
        if weight and ref not in skip:
            hits.append((weight, (ref, text, where)))
    hits.sort(key=lambda h: -h[0])
    return [hit for _, hit in hits[:most]]


def old_line_note(near, did=None):
    """Asks Claude to settle which line a change replaces."""
    lead = "never-say-it-twice: the prompt changes how something is done, so an older instruction may now be wrong. "
    if not near:
        return lead + ("None shares its words, so read the project's instructions for one that says otherwise. If there "
                       "is one, change it with `nsit replace <id or FILE:LINE>` instead of adding a second line.")
    return (lead + "The closest: " + "; ".join('%s: "%s"' % (ref, shown(text)) for ref, text, _ in near) +
            ". If the new way replaces one, change that line: `%s`. If you can't tell which one it replaces, ask the "
            "person. If it replaces none, keep the new rule as usual." % replace_command(near[0][0], did))


def replace_command(ref, did=None):
    return "nsit replace %s%s --rule '<the rule as it stands now>'" % (ref, " --draft %s" % did if did else "")


# ---------- the drafts kept between sessions ----------
# Local to this computer: .claude/never-say-it-twice/.state/drafts.json, kept out of git, through the secret filter.
# A draft keeps the sentence that is the rule, never the whole prompt: the prompt goes when its session ends, and a
# draft outlives it only to be kept or dropped at the next start. It knows its prompt by a hash.

DRAFTS = "drafts.json"
MOST_OPEN = 20


def _path(root):
    from .state import _path as state_path
    return state_path(root, DRAFTS)


def load(root):
    from .state import read_json
    data = read_json(_path(root))
    data.setdefault("next", 1)
    data.setdefault("items", {})
    return data


def _save(root, data, redactor):
    from .state import write_json
    items = data["items"]
    if len(items) > MOST_OPEN:  # the oldest go first; a draft is a question, not a record
        for did in sorted(items, key=lambda k: items[k].get("when") or "")[:len(items) - MOST_OPEN]:
            items.pop(did)
    write_json(root, _path(root), data, redactor)


def prompt_key(text):
    import hashlib
    return hashlib.sha256((text or "").strip()[:1000].encode("utf-8")).hexdigest()[:16]


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip(" .!")


def save_found(root, found, who, session_id, revision, redactor):
    """Write each found sentence down as a draft, after the hook saved the prompt. Returns the drafts with their ids."""
    from .rules import load_last_prompt
    from .util import locked, now_iso
    key = prompt_key(load_last_prompt(root) or "")
    out = []
    with locked(root):
        data = load(root)
        for item in found:
            did = "d%d" % int(data["next"])
            data["next"] = int(data["next"]) + 1
            rec = dict(item, id=did, key=key, who=who, when=now_iso(),
                       session=session_id, revision=revision, asked=0, asked_in=None)
            rec["words"] = redactor.text(rec["words"])
            data["items"][did] = rec
            out.append(rec)
        _save(root, data, redactor)
    return out


def get(root, did):
    return load(root)["items"].get(did)


def open_drafts(root):
    items = load(root)["items"]
    return [items[k] for k in sorted(items, key=lambda k: int(re.sub(r"\D", "", k) or 0))]


def close(root, did, redactor):
    """Take a draft away: it was kept, dropped, or settled by another command. The caller holds the lock."""
    data = load(root)
    rec = data["items"].pop(did, None)
    if rec is not None:
        _save(root, data, redactor)
    return rec


def mark_asked(root, drafts, session_id, redactor):
    """Remember which session was asked about these, with the old lines they name as they are now. It counts as asked
    once that session had a turn (`had_a_turn`): one that is opened and closed could answer nothing."""
    from .util import locked
    with locked(root):
        data = load(root)
        for d in drafts:
            rec = data["items"].get(d["id"])
            if rec is not None:
                rec["asked_in"] = session_id
                rec["outdated"] = [list(hit) for hit in d.get("outdated") or []]
        _save(root, data, redactor)


def had_a_turn(root, session_id, redactor_of):
    """Count the drafts this session was asked about at its start, now that it had a turn to answer."""
    from .util import locked

    def waiting(data):
        return [d for d in data["items"].values() if d.get("asked_in") == session_id and not d.get("asked")]
    if not waiting(load(root)):  # nearly always: no lock and no write
        return
    with locked(root):
        data = load(root)
        for d in waiting(data):
            d["asked"] = 1
        _save(root, data, redactor_of(root))


_WORDS = re.compile(r"[a-z][a-z0-9_.-]{2,}")


def settled_by(root, source_text, rule_text):
    """The draft a rule just kept from the last prompt settles: the only draft of that prompt, or the one sharing most
    words with the rule. None when no draft came from that prompt."""
    if not source_text:
        return None
    key, said = prompt_key(source_text), _norm(source_text)
    same = [d for d in open_drafts(root) if d.get("key") == key or (_norm(d["words"]) and _norm(d["words"]) in said)]
    if len(same) == 1:
        return same[0]
    rule = set(_WORDS.findall((rule_text or "").lower()))
    best, score = None, 0.3
    for d in same:
        words = set(_WORDS.findall(d["words"].lower()))
        overlap = len(rule & words) / float(max(1, len(words)))
        if overlap >= score:
            best, score = d, overlap
    return best


# ---------- what Claude and the person are told ----------

def _q(text):
    """A value for a shell command line in single quotes."""
    return "'%s'" % str(text).replace("'", "'\\''")


def keep_command(d):
    block = " --pattern %s --block-first" % _q(d["block"]) if d.get("block") else ""
    if d.get("outdated"):
        cmd = "nsit replace %s --draft %s --rule %s" % (d["outdated"][0][0], d["id"], _q("<one plain sentence>"))
        if d.get("why"):
            cmd += " --why %s" % _q(d["why"])
        return cmd + block
    cmd = "nsit keep %s --rule %s" % (d["id"], _q("<one plain sentence>"))
    cmd += " --why %s" % _q(d["why"] if d.get("why") else "<their reason, if they gave one>")
    if d.get("paths"):
        cmd += " --paths %s" % _q(",".join(d["paths"]))
    elif d.get("on"):
        cmd += " --on %s" % _q(d["on"])
    if d.get("until"):
        cmd += " --until-text %s" % _q(d["until"])
    return cmd + block


def prompt_note(drafts, related=None, filtered="", same_line="", now_only=()):
    """Added to the prompt: the drafts just written, and how to complete or drop each before the turn ends."""
    lines = ["never-say-it-twice: this prompt reads like a lasting project rule, so its words were saved as %s, not "
             "yet %s:" % ("a draft" if len(drafts) == 1 else "%d drafts" % len(drafts),
                          "a rule" if len(drafts) == 1 else "rules")]
    for d in drafts:
        lines.append('- %s: "%s"' % (d["id"], d["words"][:300]))
        guess = []
        if d.get("why"):
            guess.append('why "%s"' % d["why"][:160])
        if d.get("paths"):
            guess.append("applies to %s" % ", ".join(d["paths"]))
        elif d.get("on"):
            guess.append("comes up before %s" % d["on"].replace(":", " "))
        if d.get("until"):
            guess.append('ends "%s"' % d["until"][:120])
        if d.get("block"):
            guess.append("bans a destructive command, so its pattern blocks it from the first time")
        if guess:
            lines.append("  first guess: " + "; ".join(guess))
        for ref, text, where in d.get("outdated") or []:
            lines.append('  it makes %s out of date: "%s". Replace that line rather than keep a second one beside '
                         "it, and write the rule as it stands now: naming the command or value that is gone keeps it "
                         "in the file." % (ref, shown(text)))
        if d.get("relayed"):
            lines.append("  it passes on what %s needs, with the reason: that holds for later changes of this kind "
                         "too, unless the person said it is for this one only." % d["relayed"])
    if now_only:
        lines.append("Said for this turn only, so leave it out of every rule: %s."
                     % "; ".join('"%s"' % s[:160].rstrip(".!") for s in now_only))
    lines.append("Before you finish this turn, complete each one or drop it:")
    for d in drafts:
        lines.append("  `%s`" % keep_command(d))
    lines.append("`nsit keep` and `nsit replace --draft` take `nsit add`'s flags (--paths, --on, --until, --until-text, --tool/--pattern, and "
                 "--block-first when it bans something destructive); the "
                 "person's words, who and when come from the draft. A draft that repeats or changes a rule already kept "
                 "goes through `nsit replace <id or FILE:LINE>` instead, which settles it. One about this turn only: "
                 "`nsit drop %s`." % drafts[0]["id"])
    if related:
        lines.append("Rules already kept that look related: " + "; ".join(
            "%s (%s): %s" % (ref, where, shown(text)) for ref, text, where in related))
        if same_line:
            lines.append(same_line)
    if filtered:
        lines.append(filtered)
    return "\n".join(lines)


def stop_reason(drafts, filtered=""):
    return ("never-say-it-twice: the %s saved from the person's words %s neither kept nor dropped: %s. Keep each that "
            "is a rule of this project (`%s`; `nsit keep` takes `nsit add`'s flags), or drop it if it was about this "
            "turn only (`nsit drop %s`), then finish. %s"
            % ("draft" if len(drafts) == 1 else "drafts", "is" if len(drafts) == 1 else "are",
               "; ".join('%s "%s"' % (d["id"], d["words"][:160]) for d in drafts), keep_command(drafts[0]),
               drafts[0]["id"], filtered)).strip()


def start_note(asked, dropped):
    """Session start: what happens to drafts an earlier session left open."""
    lines = []
    if asked:
        lines.append("never-say-it-twice: an earlier session left %s open, neither kept nor dropped. Keep each that is a "
                     "rule of this project, or drop it (`nsit drop %s --reason '<why it is no rule>'`). Words from a text the person pasted (an issue, "
                     "a log) are not their rule: ask them first. One left open again is dropped at the next session start."
                     % ("a draft" if len(asked) == 1 else "%d drafts" % len(asked), asked[0]["id"]))
        for d in asked:
            lines.append('- %s: "%s"' % (d["id"], d["words"][:160]))
            lines += ['  it makes %s out of date: "%s"' % (ref, shown(text)) for ref, text, _ in d.get("outdated") or []]
            lines.append("  `%s`" % keep_command(d))
    if dropped:
        lines.append("never-say-it-twice: dropped %s nobody kept after being asked twice: %s."
                     % ("a draft" if len(dropped) == 1 else "%d drafts" % len(dropped),
                        "; ".join('%s "%s"' % (d["id"], d["words"][:120]) for d in dropped)))
    return "\n".join(lines)


def start_message(asked, dropped):
    """What the person is told about them: only those whose words say they last. The others may well be no rule."""
    said = []
    for drafts, what in ((asked, "not a rule yet, from an earlier session: %s. Claude is asked to keep or drop it; say so if it holds."),
                         (dropped, "dropped, as nobody kept it in two sessions: %s. If it holds, say it again.")):
        sure = "; ".join('"%s"' % d["words"][:100] for d in drafts if d.get("sure"))
        if sure:
            said.append("never-say-it-twice: " + what % sure)
    return "\n".join(said)
