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

DUPLICATE_SCORE = 0.5


def _stem(word):
    if "/" in word or "." in word or len(word) <= 4:
        return word
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            return word[: -len(suffix)]
    return word


def tokens(text):
    text = re.sub(r"['’]", "", (text or "").lower())  # don't -> dont, a stop word
    words = re.findall(r"[a-z0-9][a-z0-9_.\-/@]*", text)
    out = set()
    for w in words:
        w = w.strip(".-/")
        if not w or w in STOP or len(w) < 2:
            continue
        out.add(_stem(w))
    return out


def members(text):
    """The family members a text names, grouped by family."""
    found = {}
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        fam = MEMBER_OF.get(w)
        if fam:
            found.setdefault(fam, set()).add(w)
    return found


def compare(a_text, b_text):
    """(score, reason) for two rule texts; reason is None when they look unrelated."""
    a, b = tokens(a_text), tokens(b_text)
    score = 0.0
    if a and b:
        inter = len(a & b)
        if inter >= 2:  # one shared word is chance; containment weighs more, so a short rule inside a long one counts
            score = 0.4 * inter / len(a | b) + 0.6 * inter / min(len(a), len(b))
    if score >= DUPLICATE_SCORE:
        return score, "says nearly the same"
    ma, mb = members(a_text), members(b_text)
    for fam in sorted(set(ma) & set(mb)):
        if ma[fam] != mb[fam]:
            names = sorted(ma[fam] | mb[fam])
            return max(score, 0.4), "same subject (%s: %s)" % (fam, ", ".join(names))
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
