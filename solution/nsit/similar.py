"""Finds rules that say the same thing, or speak about the same subject, as a new rule.

No model: word overlap after dropping filler words, plus families of tools that do the same job
(npm, pnpm, yarn...). Two rules that name different members of one family are flagged as being
about the same subject, because one of them is probably out of date.
"""

import re

STOP = set("""
a an the to of in on for and or but is are be been being it its it's this that these those with as at by
from into onto we you i our your us me my they them their he she his her should must shall can could would
will may might always never dont don't do does did not no yes please only just also all any every each
use using used uses run runs running make makes made add adds added get gets got set sets new one two
before after when whenever while instead than then so if because why since until unless here there
file files code thing things way ok okay like want need needs keep keeps via per
""".split())

FAMILIES = {
    "package manager": {"npm", "pnpm", "yarn", "bun", "npx", "pnpx", "pip", "pipenv", "poetry", "uv", "conda"},
    "test runner": {"jest", "vitest", "mocha", "jasmine", "ava", "pytest", "unittest", "cypress", "playwright"},
    "linter or formatter": {"eslint", "biome", "prettier", "tslint", "ruff", "flake8", "black", "pylint"},
    "bundler": {"webpack", "vite", "rollup", "esbuild", "parcel", "turbopack", "rspack"},
    "database": {"postgres", "postgresql", "mysql", "mariadb", "sqlite", "mongodb", "mongo", "redis"},
    "ORM": {"prisma", "typeorm", "sequelize", "drizzle", "knex", "sqlalchemy", "mongoose"},
    "base branch": {"main", "master", "develop", "trunk"},
    "HTTP client": {"axios", "fetch", "superagent", "httpx"},
    "language": {"typescript", "javascript", "python", "rust"},
}
MEMBER_OF = {m: fam for fam, members in FAMILIES.items() for m in members}
# Names for the same tool: `npx vitest` and `npm run dev` don't disagree about the package manager.
ALIASES = {"npx": "npm", "pnpx": "pnpm", "postgresql": "postgres", "mongo": "mongodb"}
NEGATION = re.compile(r"\b(?:not|never|no|don'?t|do not|instead of|rather than|avoid|stop using|drop|dropped|replaced?)\s+"
                      r"(?:(?!(?:for|with|to|by|favou?r|of)\b)\w+\s+){0,2}$")


def canonical(word):
    return ALIASES.get(word, word)


EXECUTORS = {"npx", "pnpx", "bunx"}  # run a tool under any package manager: no stance on which one to use


# "main", "master" and "develop" are plain words too: "the main pages" and `src/main.tsx` name no branch.
BRANCHES = "(?:%s)" % "|".join(sorted(FAMILIES["base branch"]))
# Part of a name or a path: `main()`, `src/main.tsx`. Not "main/master" or "main-only".
IN_A_NAME_AFTER = re.compile(r"[(_]|\.\w|/(?!%s\b(?![/.(_-]))|-(?!(?:only|based|branch)\b(?!-))" % BRANCHES)
IN_A_NAME_BEFORE = re.compile(r"(?:(?<!\.)\.|[_-]|(?<!\borigin)(?<!\bupstream)(?<!\bheads)/)$")
BOTH_BEFORE = re.compile(r"(?:^|[^\w/.-])%s/$" % BRANCHES)
GIT_WORK = re.compile(r"\b(?:push|merg|rebas|branch|commit|diff|checkout|check out|pull|compar)\w*\b[^.;]*$")
DETERMINER = re.compile(r"\b(?:the|a|an|our|your|its|their|this|each|every)\s+$")
AFTER_A_BRANCH = re.compile(r"\s+(?:branch\w*|is|are|was|has|must|should|can|may|stays?|and|or|not|nor|but|before|after|when"
                            r"|whenever|if|unless|until|once|while|as|for|in|on|at|by|with|without|from|to|into|via|only|first"
                            r"|then|so|because|since|instead|rather|every|again|\w+ly)\b")
# What "main" and "master" describe when they are plain words with no "the" before them ("a link to main pages").
MAIN_THING = re.compile(r"\s+(?:pages?|entry|points?|modules?|functions?|methods?|class(?:es)?|files?|folders?|director(?:y|ies)"
                        r"|menus?|navigation|nav|windows?|threads?|process(?:es)?|loops?|content|layouts?|sections?|areas?"
                        r"|columns?|colou?rs?|features?|things?|ideas?|parts?|goals?|reasons?|components?|screens?|views?"
                        r"|headings?|titles?|texts?|buttons?|databases?|tables?|data|lists?|slides?|templates?|cop(?:y|ies)"
                        r"|passwords?|keys?|records?|dependenc(?:y|ies)|packages?|apps?|sites?|users?|accounts?)\b")


def _names_a_branch(low, m):
    """Whether the word at m ("main", "develop") names a git branch where it stands in the (lowercased) text."""
    before, after = low[:m.start()], low[m.end():]
    if IN_A_NAME_AFTER.match(after) or IN_A_NAME_BEFORE.search(before) and not BOTH_BEFORE.search(before):
        return False
    git_work = bool(GIT_WORK.search(before))
    if m.group(0) == "develop" and re.search(r"\b(?:we|you|they|i|to)\s+$", before) and not (git_work and before.endswith("to ")):
        return False  # "we develop", "to develop and test"
    if not re.match(r"\s+[a-z]", after) or AFTER_A_BRANCH.match(after):
        return True
    if DETERMINER.search(before):
        return False  # "the main pages"
    return git_work if m.group(0) == "develop" else not MAIN_THING.match(after)


def _mentions(text):
    """(match, member, family) for each family member a text names, in order."""
    low = (text or "").lower()
    for m in re.finditer(r"[a-z0-9]+", low):
        name = canonical(m.group(0))
        family = MEMBER_OF.get(name)
        if family and (family != "base branch" or _names_a_branch(low, m)):
            yield m, name, family


def _named(text, family):
    """(member, negated) for each member of a family a line names, in order."""
    low = (text or "").lower()
    found = [(m, name, bool(NEGATION.search(low[:m.start()])))
             for m, name, fam in _mentions(text) if fam == family and m.group(0) not in EXECUTORS]
    # "main/master is protected" means whichever there is, so it takes no side.
    return [(name, negated) for m, name, negated in found
            if family != "base branch" or negated or "/" not in (low[m.end():m.end() + 1], low[max(m.start() - 1, 0):m.start()])
            or re.search(r"\b(?:origin|upstream|heads)/$", low[:m.start()])]


def prefers(text, family):
    """The member of a family a line says to use: the first one it names that is not negated."""
    return next((name for name, negated in _named(text, family) if not negated), None)


def negates(text, family):
    """The members of a family a line says not to use."""
    return {name for name, negated in _named(text, family) if negated}

DUPLICATE_SCORE = 0.5
DIRECTIVE = re.compile(r"\b(?:do not|don'?t|never|always|must not|mustn'?t|should not|shouldn'?t|avoid)\b", re.I)


def _stem(word):
    if "/" in word or "." in word or len(word) <= 4:
        return word
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            return word[: -len(suffix)]
    return word


def tokens(text, whole_commands=True):
    """The words that carry a line's meaning. A command in backticks is one word: two lines that both name
    `pnpm run format` share one thing, not three. whole_commands=False splits it like the rest of the line."""
    out = set()

    def command(m):
        inner = " ".join(m.group(1).split())
        if " " in inner and whole_commands:
            out.add(inner)
            return " "
        return " %s " % inner

    text = re.sub(r"`([^`\n]+)`", command, (text or "").lower())
    text = re.sub(r"['’]", "", text)  # don't -> dont, a stop word
    words = re.findall(r"[a-z0-9][a-z0-9_.\-/@]*", text)
    for w in words:
        w = w.strip(".-/")
        if not w or w in STOP or len(w) < 2:
            continue
        out.add(_stem(w))
    return out


def members(text):
    """The family members a text names, grouped by family."""
    found = {}
    for _, name, fam in _mentions(text):
        found.setdefault(fam, set()).add(name)
    return found


def overlap(a, b):
    """How much two token sets say the same, 0 to 1."""
    if not (a and b):
        return 0.0
    inter = len(a & b)
    if inter < 2:  # one shared word is chance; containment weighs more, so a short rule inside a long one counts
        return 0.0
    return 0.4 * inter / len(a | b) + 0.6 * inter / min(len(a), len(b))


def spans(text):
    """The code spans of a line, as written: `pnpm run lint` -> {"pnpm run lint"}."""
    return {" ".join(s.split()) for s in re.findall(r"`([^`\n]+)`", text or "")}


def distinct_commands(a_text, b_text):
    """Two lines that each name commands, and no command in common, are about different commands:
    "`pnpm run lint` - check style" and "`pnpm run check` - check types" share words, not a meaning."""
    a, b = spans(a_text), spans(b_text)
    return bool(a and b) and not a & b


def compare(a_text, b_text):
    """(score, reason) for two rule texts; reason is None when they look unrelated."""
    score = overlap(tokens(a_text), tokens(b_text))
    if bool(spans(a_text)) != bool(spans(b_text)):
        # One line wrote the command in backticks and the other didn't ("Never use `npm install --force`" and
        # "Never run npm install --force"): split both the same way, or they share no word at all.
        score = max(score, overlap(tokens(a_text, False), tokens(b_text, False)))
    if score >= DUPLICATE_SCORE and not distinct_commands(a_text, b_text):
        return score, "says nearly the same"
    ma, mb = members(a_text), members(b_text)
    for fam in sorted(set(ma) & set(mb)):
        if ma[fam] != mb[fam]:
            names = sorted(ma[fam] | mb[fam])
            return max(score, 0.4), "same subject (%s: %s)" % (fam, ", ".join(names))
    # Two rules about one path may say the same in other words ("never edit `src/components/ui/`" and
    # "`src/components/ui/`: do not modify these"). A description that only names the path is no rule.
    paths = sorted(w for w in tokens(a_text) & tokens(b_text) if "/" in w)
    if paths and DIRECTIVE.search(a_text or "") and DIRECTIVE.search(b_text or ""):
        return max(score, 0.4), "same subject (both are rules about %s)" % paths[0]
    return score, None


def find(text, candidates, limit=5):
    """candidates: iterable of (ref, text, where). Returns [(ref, text, where, score, reason)], best first."""
    hits = []
    for ref, other, where in candidates:
        score, reason = compare(text, other)
        if reason:
            hits.append((ref, other, where, score, reason))
    hits.sort(key=lambda h: -h[3])
    return hits[:limit]
