"""Secrets by where they stand and by what they look like.

People rarely write "the password is X". They write "I got in as deploy with X", "X is the deploy token",
"(guest / X)", the same in another language, or paste a link or a log line with the secret in it. redact.py knows
the token families, the .env values and KEY=value; this module finds the rest, in three ways:

* by shape alone: a generated string, a code in groups, a word with a symbol inside, a long hex run;
* by sentence: a passphrase such as Word-Word-58 counts when its sentence is about getting in somewhere, and one
  such as word-word-19-word also when it is about opening, unlocking or answering a prompt;
* by place: a plainer value (a PIN, word-word-52) counts only where a secret is named: "pin: X", "log in with X".

Names that only look alike must stay: files, branches, tickets, versions, hosts, classes, algorithms.
"""

import bisect
import re

# ---------- the words that name a secret ----------

PASS = (r"(?:pass(?:word|wd|phrase|code)s?|pwd|passwort\w*|kennwort\w*|zugangscode|mots?\s+de\s+passe|mdp|contrase[ñn]as?|"
        r"clave(?!\s+(?:primaria|for[áa]nea))|senhas?|palavra-passe|parola(?:\s+d['’]ordine)?|wachtwoord\w*|has[łl]o|has[łl]em|"
        r"l[öo]senord\w*|adgangskode\w*|kodeord\w*|passord\w*|salasana\w*|heslo|heslem|[şs]ifre\w*|parolas[ıi]|jelsz[óo]\w*|"
        r"fjal[ëe]kalim\w*|lozink\w*|šifra|парол\w*|лозинк\w*|κωδικ\w*|kata\s+sandi|mật\s+khẩu|密码|密碼|口令|パスワード|"
        r"暗証番号|비밀번호|암호|كلمة\s+(?:المرور|السر)|סיסמ[הא]|पासवर्ड|รหัสผ่าน)")
KEY = (r"(?:(?:api|access|secret|private|auth|signing|encryption|session|licen[cs]e|deploy|service|webhook|payment|master|"
       r"activation|product|serial|account)[ _\-]?keys?|tokens?|secrets?|credentials?|creds|"
       r"cl[ée]s?\s+(?:api|secr[èe]te|priv[ée]e|d['’]acc[èe]s|de\s+licence)|chiave\s+(?:api|segreta|di\s+licenza|d['’]accesso)|"
       r"chave\s+(?:api|secreta|de\s+licen[çc]a|de\s+acesso)|(?:api|zugangs|lizenz)-?schl[üu]ssel|(?:api|toegangs)-?sleutel|"
       r"klucz\w*\s+(?:api|dost[ęe]pu)|identifiants?|zugangsdaten|schl[üu]ssel(?=\s+(?:ist|lautet)\b|:)|"
       r"(?:wi-?fi|wlan|wpa\d?|network)[ -]key|cl[ée]\s+(?:du\s+)?wi-?fi)")
CODE = (r"(?:(?:door|access|recovery|backup|entry|verification|security|alarm|gate|unlock|log-?in|sign-?in|pairing|one-?time|"
        r"2fa|mfa|invit\w+|activation|reset|safe|service|maintenance|admin|bypass|emergency)\s+codes?|"
        r"pin[ -]?codes?|(?:code|c[óo]digo|codice|kodi?)\s+pin|(?-i:PIN)|(?:unlock|lock|swipe)\s+pattern|(?:safe|lock|door)\s+combination|"
        r"(?:(?:the|my|your|our|his|her|their|admin|door|terminal|kiosk|card|sim|phone|tablet|device|lock|unlock|test|new|old)\s+)pin|"
        r"pin(?=\s*[:=]|\s+(?:is|was|for\s+the|there|on\s+the)\b)|"
        r"c[óo]digos?\s+(?:de\s+)?(?:acceso|acesso|recup\w+|seguri\w+|seguran\w+|desbloq\w+)|"
        r"codic[ei]\s+(?:di\s+|d['’])?(?:recupero|accesso|sicurezza|sblocco)|codes?\s+(?:d['’]acc[èe]s|de\s+(?:r[ée]cup\w+|secours|s[ée]curit[ée]))|"
        r"(?:zugangs|wiederherstellungs|t[üu]r|sicherheits|toegangs|herstel|adgangs)-?codes?|kod\w*\s+(?:dost[ęe]pu|odzyskiwania)|"
        r"kod\w*\s+(?:i\s+)?(?:hyrjes|rikuperimit))")
LOGIN = (r"(?:log(?:ged|ging|s)?[ -]?(?:in|into|on|ins)\b|htpasswd\b|su\s+-|sign(?:ed|ing|s)?[ -]?in\b|ssh(?:['’]?d|ed)?\b|sudo\b|basic\s+auth\b|"
         r"authenticat\w+|unlock\w*|wi-?fi\b|g?wlan\b|vpn\b|bastion\b|einlogg\w*|anmeld\w*|connecte-toi|me\s+connect\w*|"
         r"inicia\w*\s+sesi[óo]n|zalogu\w*|inlogg\w*|logga\s+in|accedi|entra\s+(?:con|com)|hyj|user\s?name\b|"
         r"user\b[^.;\n]{0,40}\bpass\b|(?:door|gate|safe|keypad|locker)s?\s+(?:open|unlock)|войти|войди)")
# Getting into a thing that is locked, without naming a password: "the laptop unlocks with X".
UNLOCK = (r"(?:decrypt\w*|filevault|bitlocker|luks|keychain|keyring|keystore|lock\s+screen|gpg|pgp|ldap\w*|bind\s+(?:rejected|failed)|"
          r"auth\w*\s+fail\w*|access\s+denied|d[ée]verrouill\w*|d[ée]chiffr\w*|desbloque\w*|descifr\w*|sblocc\w*|decifr\w*|entsperr\w*|"
          r"entschl[üu]ssel\w*|ontgrendel\w*|odblok\w*|l[åa]s\w*\s+upp|odemk\w*|kilid\w*|zhblloko\w*|разблок\w*|otklju[čc]\w*|ξεκλειδ\w*|"
          r"解除|解锁|解鎖|잠금)")
OPEN = (r"(?:open(?:s|ed|ing)?|encrypted|prompt(?:s|ed)?|dialog|asks?|asked|type[sd]?|typing|enter(?:s|ed|ing)?|suppl(?:y|ies|ied)|"
        r"let(?:s|ting)?\s+(?:me|you|us|them|anyone|people)\s+in|(?:get|gets|got|getting)\s+(?:\w+\s+)?in(?:to)?|came?\s+in|coming\s+in|"
        r"vault|bitwarden|1password|lastpass|keepass\w*|guests?|wak\w+\s+up|locker|safe|gate|door|intercom|hotspot|router|bios|certificate|"
        r"p12|pfx|jks|kdbx|screen|accept(?:s|ed)?|reject(?:s|ed)?|tried|answer(?:s|ed)?|challenge|"
        r"ouvr\w*|ouvert\w*|coffre|saisi\w*|tape[rz]?|entre[rz]|abr[ei]\w*|caja\s+fuerte|cofre|teclea\w*|introdu\w*|ingres\w*|digit\w*|"
        r"apr[ei]\w*|inseri\w*|cassaforte|batt\w+|öffne\w*|tresor|tipp\w*|eingeb\w*|eingegeben|gib\w*|kluis|typ\w*|invoer\w*|otw\w*|sejf\w*|"
        r"wpis\w*|poda\w*|öppna\w*|skriv\w*|åbn\w*|avaa\w*|aukea\w*|syötä\w*|otev\w*|zad[aá]\w*|aç\w*|gir\w*|yaz\w*|hap\w*|shkru\w*|shtyp\w*|"
        r"kasafort\w*|откры\w*|ввод\w*|ввест\w*|набер\w*|відкр\w*|otvar\w*|unos\w*|ανοίγ\w*|πληκτρολ\w*|打开|打開|输入|輸入|開|入力|열|입력)")

_B, _E = r"(?<![A-Za-z0-9_])", r"(?![A-Za-z0-9_])"
NOUN = _B + r"(?:" + "|".join((PASS, KEY, CODE)) + r")" + _E
CONTEXT = re.compile(_B + r"(?:" + "|".join((PASS, KEY, CODE, LOGIN, UNLOCK)) + r")", re.I)
OPENING = re.compile(_B + r"(?:" + "|".join((PASS, KEY, CODE, LOGIN, UNLOCK, OPEN)) + r")" + _E, re.I)
PIN_WORD = re.compile(_B + r"(?:" + PASS + "|" + CODE + r")" + _E, re.I)
ADMIN = re.compile(r"\b(?:admin\w*|root|console|konsole|consola|panel\w*|superuser)\b", re.I)

# After the word, these make it the name of something else: "password policy", "token bucket", "key column".
ABOUT = (r"(?:names?|polic\w+|fields?|columns?|headers?|length|formats?|types?|reset|pages?|screens?|flows?|buckets?|expir\w+|"
         r"rotation|managers?|stores?|vaults?|files?|ids?|hash\w*|algorithms?|rules?|checks?|tests?|endpoints?|routes?|tables?|"
         r"class\w*|prefix\w*|versions?|ttl|lifetime|middleware|handlers?|services?|helpers?|components?|forms?|inputs?|"
         r"prompts?|hosts?|limits?|refresh|validation|rate|module|providers?|logic|"
         r"icons?|colou?rs?|sizes?|images?|buttons?|labels?|styles?|width|height)")
COPULA = (r"(?:(?:is|was|are|be|it['’]?s|lautet|ist|war|est|es|era|é|è|är|er|je|jest|este|[ëe]sht[ëe]|adalah|là|olan|это|είναι)(?!\w)|"
          r"[:=：＝]|->|=>|→|[-–—](?=\s)|是|は|는|은)")
GAP = r"(?:(?!\b(?:and|but|then|when|if|because|which|that|und|mais|pero)\b)[^.;!?\n]){0,55}?"
FILL = r"\s*(?:(?:still|now|currently|just|always|set\s+to|simply|noch|jetzt|toujours)\s+)?[\"'“”„‘«(\[*_`]*\s*$"

SETTING = r"(?-i:\b[A-Z][A-Z0-9_]*_(?:AUTH|TOKEN|KEY|SECRET|PW|PASS|PASSWORD|PAT|PIN)\b)"  # TWILIO_AUTH
OPENS = r"\b(?:door|gate|safe|lock|keypad|cabinet|locker)s?\b[^.;\n]{0,30}\b(?:open|unlock)\w*\s+(?:with|by\s+typing)" + FILL
# What stands before a value that is one by its place.
BEFORE = [re.compile(p, re.I) for p in (
    NOUN + r"(?!\s+" + ABOUT + r"\b)" + GAP + COPULA + FILL,
    _B + r"(?:" + PASS + "|" + CODE + r")" + _E + r"\s*[\"'“”„‘«(\[`]*$",
    _B + KEY + _E + r"\s*[(\[]\s*$",
    _B + r"(?:has[łl]o|heslo)\b[^.;\n]{0,60}\sto\s+$",
    r"\b(?:set|sets|chang\w+|reset|updat\w+|rotat\w+|switch\w*)\b[^.;\n]{0,50}" + NOUN + r"(?:\s+to|[^.;\n]{0,50}\b(?:from|to))" + FILL,
    r"\buser(?:name)?\b[^.;\n]{0,40}\bpass\s*[:=]?" + FILL,
    OPENS,
    _B + CODE + r"\s*:\s*(?:[\w-]{4,14}\s*,\s*)*$",
    r"(?:" + LOGIN + "|" + UNLOCK + r")[^.;\n]{0,60}\b(?:with|using|mit|avec|con|com|met|med|me|z|ile)" + FILL,
    r"\bas\s+(?:the\s+|a\s+|our\s+|my\s+)?" + NOUN + r"[^.;\n]{0,50}\b(?:used?|using|took|chose|set|picked)" + FILL,
)]
# The same for a passphrase only: "gpg wants X", "guests need X".
WANTS = re.compile(r"\b(?:needs?|wants?|takes?|expects?|requires?|say|says|only\s+for|and\s+then|and)" + FILL, re.I)
TYPED = re.compile(r"\b(?:typed?|typing|hand-type|enter(?:ed|ing)?|punch(?:ed)?(?:\s+in)?|key(?:ed)?\s+in|tippe\w*|eingeben|"
                   r"suppl(?:y|ied)|give\s+it|gave\s+it|answer(?:ed)?(?:\s+with)?|tape[rz]?|saisi\w*|batto|digit(?:o|ando|are|ar|e)|teclea\w*|"
                   r"introdu\w*|ingres\w*|inserisc\w*|wpis\w*|skriv\w*)" + FILL, re.I)
PAIR = re.compile(r"(?:^|[\s(])[\w.@+-]{2,40}\s*/\s*$")
# What stands after one: "X as its passphrase", "X is the staging deploy token", "7316 for the terminal pin".
_WORDS = r"(?:(?!(?:for|of|with|to|in|on|and|where|that|which|not)\b)[\w'’-]+\s+){0,3}?"
AFTER = re.compile(r"^[\"'”’»)\]*_`]*\s+(?:as|is|are|was|ist|est|es|é|è|als|comme|como|come)\s+" + _WORDS + NOUN + r"(?!\s+" + ABOUT + r"\b)", re.I)
# "X now, that's for the office vpn"
AFTER_FOR = re.compile(r"^[\"'”’»)\]*_`]*(?:\s+now)?,?\s+(?:that['’]?s|it['’]?s|which\s+is|is)\s+(?:the\s+one\s+)?for\s+(?:the|my|our|your)\s+"
                       r"(?:\w+\s+){0,2}?(?:" + LOGIN + "|" + PASS + r")", re.I)
AFTER_USER = re.compile(r"^[\"'”’»)\]*_`]*\s+(?:after|next\s+to)\s+(?:the|that|its|my|our)\s+user\s?name\b", re.I)
AFTER_PIN = re.compile(r"^[\"'”’»)\]*_`]*\s+(?:as|is|for|at|on)\s+" + _WORDS + _B + r"(?:" + PASS + "|" + CODE + r")" + _E, re.I)
COUNTED = re.compile(r"^\s*(?:-\s*)?(?:digits?|char\w*|letters?|numbers?|attempts?|times|min\w*|sec\w*|hours?|days?|weeks?|ms|px|%|"
                     r"bytes?|bits?|users?|people|tokens?|requests?|stellig\w*|zeichen)\b", re.I)

# The word right before or after a name that is not a secret.
NAMED = re.compile(r"\b(?:branch|commit|ticket|issue|pr|host|server|port|line|version|release|tag|until|job|pipeline|build|agent|"
                   r"region|instance|table|column|field|file|class|function|method|component|user|username|account|named|called|"
                   r"as|to|into|on|at|from|via|by|in|image|container|cluster|node|pattern|namespace|bucket|package|model|module|service)\s+[\"'`]?$", re.I)
NAMED_AFTER = re.compile(r"^[\"'`]?\s+(?:branch|release|server|host|agent|cluster|table|ticket|milestone|sprint|image|container|"
                         r"model|is\s+(?:merged|tagged|released|deployed|live))\b", re.I)
HASHED = re.compile(r"\b(?:commits?|sha\d*|digest|rev(?:ision)?|checksum|md5|etag|build|cherry-pick|revert|bisect|at|@)\b[^.;\n]{0,25}$", re.I)

# ---------- names that are not secrets ----------

TECH = re.compile(
    r"(?:oauth\d?|oidc|saml\d?|jw[tse]|[hrep]s(?:256|384|512)|sha\d*|md5|aes\d*|gcm|cbc|base\d\d(?:url)?|utf\d*|argon2\w*|ed25519|x?25519|"
    r"p(?:256|384|521)|secp\w+|rsa\d*|ec2|s3|k8s|i18n|l10n|a11y|e2e|2fa|mfa|u2f|fido2?|totp|hotp|http\d?|https|tls\w*|ssl\w*|"
    r"v\d+\w*|node\d*|php\d*|python\d*|py\d+|java\d*|ipv[46]|win(?:dows)?\d*|macos\d*|ios\d*|x64|x86|arm64|amd64|pkcs\d+|pbkdf2|"
    r"bcrypt|scrypt|uint\d+\w*|int\d+|float\d+|web3|auth0|es20\d\d|es\d|h2|mp[34]|log4j|neo4j|postgres\d*|mysql\d*|redis\d*)", re.I)
FILE = re.compile(r"^[\w\-.]+\.[A-Za-z][A-Za-z0-9]{0,5}$")
SIZE_OR_COLOUR = re.compile(r"^\d+x\d+$|^#(?:[0-9A-Fa-f]{3}){1,2}$")
DATE = re.compile(r"^\d{4}-\d{2}(?:-\d{2}.*)?$|^\d{1,2}:\d{2}")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$|^@?[\w./-]+@[\^~]?v?\d")
UUID = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.I)
TICKET = re.compile(r"^[A-Z][A-Z0-9]*-(?:\d+|[0-9A-F]{6,})$")  # OPS-4412, INC-4F7A2B9C
RESOURCE = re.compile(r"^[a-z]{1,8}-[0-9a-f]{8,17}$")  # ami-0abc..., vpc-..., a pod's hash
ID_FIELD = re.compile(r"(?:\b(?<!session )(?<!session_)(?:id|ID|uuid|guid)|[a-z]Id|_id)[\"'`]*\s*[:=]\s*[\"'`]*$")
STATE_WORDS = set("""required expired invalid missing wrong incorrect empty null none undefined revoked valid optional weak short long
  hidden reset changed blank default needed stored hashed encrypted plain here there that this what used unused shared rotated
  password passwort token secret secrets passphrase login true false string number text not too never only must should same""".split())

DELIMS = r"\s\"'`“”„‘’«»()\[\]{}<>,;|　-ヿ㐀-鿿가-힯＀-＠"
TOKEN = re.compile(r"[^" + DELIMS + r"]+")
SENTENCE = re.compile(r"(?<=[.!?…])[ \t]+(?=[^\sa-zà-öø-ÿ])|\n")


def _runs(s):
    """The string cut into runs of one kind: digits, lower case, upper case, other."""
    return re.findall(r"[0-9]+|[a-zß-öø-ÿ]+|[A-ZÀ-ÖØ-Þ]+|[^0-9a-zß-öø-ÿA-ZÀ-ÖØ-Þ]+", s)


def _has(s):
    """(a digit, a lower-case letter, an upper-case letter) in it."""
    return any(c.isdigit() for c in s), any(c.islower() for c in s), any(c.isupper() for c in s)


def _mixed(s):
    digit, lower, upper = _has(s)
    return digit and (lower or upper)


def generated(s):
    """Letters of both cases and digits shuffled together, as no person names a thing: c3Vx8Lp1Tz6Nq."""
    if len(s) < 9 or not s.isalnum() or not all(_has(s)):
        return False
    runs = _runs(s)
    return (sum(r.isdigit() for r in runs) >= 2 and max(len(r) for r in runs if not r.isdigit()) <= 3
            and len(runs) >= 0.5 * len(s))


def hex_run(s):
    """A hex string too long for a short commit id: 8e1f6b42d0c7a3."""
    return re.fullmatch(r"[0-9a-f]{13,}", s) is not None and sum(c.isdigit() for c in s) >= 3 and len(_runs(s)) >= 5


def grouped(s, least=3):
    """A code in groups: 5RTM-8K2W-QJ6N, Wr7-Kd3p-Yn5, 7391-KLMW-2284."""
    groups = s.split("-")
    if len(groups) < least or not all(3 <= len(g) <= 6 and g.isalnum() for g in groups):
        return False
    mixed = sum(_mixed(g) for g in groups)
    if all(TECH.fullmatch(g) for g in groups if _mixed(g)) and mixed:  # PBKDF2-SHA256
        return False
    if s.upper() == s:
        if len(set(map(len, groups))) != 1 or len(groups[0]) < 4:
            return False
        return mixed >= 2 or (len(groups) >= 3 and any(g.isalpha() for g in groups[1:])
                              and (mixed > 0 or any(g.isdigit() for g in groups)))
    return mixed >= max(2, len(groups) - 1) and (s.lower() != s or len(groups[0]) >= 4 and mixed == len(groups))


def prefixed(s):
    """A token with its maker's prefix: hk_Ms52vRt8Wy4, rel_tok_7k2p9w."""
    m = re.fullmatch(r"((?:[A-Za-z]{1,10}[_-])+)([A-Za-z0-9]{6,})", s)
    if not m or not _mixed(m.group(2)) or TECH.fullmatch(m.group(2)):
        return False
    last, runs = m.group(2), _runs(m.group(2))
    digits = sum(r.isdigit() for r in runs)
    if digits >= 2 and re.search(r"(?:^|[_-])(?:tok(?:en)?|key|secret|pass|pwd|sk|pk)[_-]$", m.group(1), re.I):
        return True
    return digits >= 2 and all(_has(last)) and len(runs) >= 5 or digits >= 3 and len(last) >= 8 and s[-len(last) - 1] == "_"


def _not_a_symbol_secret(s):
    return re.fullmatch(r"[\w-]+#\d+|[\w-]+[~^]\d*", s) is not None or re.search(r"%[0-9A-Fa-f]{2}", s) is not None  # repo#212, Main~2


def with_symbol(s):
    """Upper and lower case, a digit and a symbol between them: River!Stone41."""
    return (len(s) >= 8 and all(_has(s)) and re.fullmatch(r"[\w!#$%^*~&+?@-]+", s) is not None
            and re.search(r"\w[!#$%^*~]+\w", s) is not None and not _not_a_symbol_secret(s))


def shuffled_caps(s):
    return re.fullmatch(r"[0-9A-Z]{6,12}", s) is not None and len(_runs(s)) >= 5


def base32(s):
    """The seed of an authenticator app."""
    return re.fullmatch(r"[A-Z2-7]{16,}", s) is not None and len(_runs(s)) >= 5


def by_shape(s, before=""):
    if UUID.match(s) or RESOURCE.match(s):
        return False
    if hex_run(s):
        return not HASHED.search(before)
    if shuffled_caps(s):
        return not before.endswith("#")
    return generated(s) or base32(s) or grouped(s) or prefixed(s) or with_symbol(s)


DOTTED = re.compile(r"^(?:[A-Z][a-z]{2,}\.){2,}\d{2,4}$")  # Maroon.Kettle.77


THE = re.compile(r"\b(?:the|an?|our|your|their|this|that|le|les|el|los|il|lo|der|die|das|den|dem|het|run|make|npm|yarn|pnpm|git|docker|"
                 r"checkout|flag|from|than|like|vs|conteneur|bucket|datenbank|skript|script|serveur|servidor|queue|topic|image\w*)\s+[\"'`]?$", re.I)


def _known_name(s):
    """A file, a version, a date, a ticket, a reference, code: not a secret whatever the sentence says."""
    return (s[0] in "$-@" or any(x in s for x in ("/", "\\", "::", "->", "..", "==")) or FILE.match(s) is not None and not counted_words(s)
            or re.fullmatch(r"[~^]?v?\d+(?:\.[\dx*]+)+", s) is not None or DATE.match(s) is not None
            or SIZE_OR_COLOUR.match(s) is not None or EMAIL.match(s) is not None or TICKET.match(s) is not None
            or re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", s) is not None and not DOTTED.match(s) and not counted_words(s))


def _tech(s):
    return any(TECH.fullmatch(p) for p in re.split(r"[-_.+]", s) if p)


def passphrase(s):
    """Word-Word-58, seven-Otters-3-moons, gl4ss-Onion-88: words and a number, and not all in one case."""
    pieces = [p for p in re.split(r"[-_]", s) if p]
    if len(pieces) < 3 or _tech(s) or s.startswith("X-") or not re.fullmatch(r"[^\W_]+(?:[-_][^\W_]+)+", s):
        return False
    words = [p for p in pieces if not p.isdigit()]
    if "_" in s and re.fullmatch(r"\d", pieces[-1]) and not any(c.isdigit() for w in words for c in w):  # otp_Verify_1
        return False
    return len(words) >= 2 and any(c.isdigit() for c in s) and any(len(w) > 2 and _has(w)[1] and _has(w)[2] for w in words)


# Pieces of a sentence, as in test_refund_after_30_days_keeps_tax, and of the names things get in a project.
GLUE = set("""after before when with without and the for from into not has have is are should must can keeps returns on off to
  of in by per test tests days day hours minutes seconds users items rows""".split())
INFRA = set("""api app apps web www db sql data database cache queue worker workers job jobs cron node nodes pod cluster server service
  svc stage staging prod production dev develop test qa build builds release hotfix feature fix bugfix sprint chore main master core
  client admin backend frontend mobile ios android linux alpine slim debian ubuntu windows amd arm gpu cpu load lambda proxy gateway
  address phone hash name id line lines status date count index field column table type code key value amount price total step
  steps modal form page button view views list item items card menu header footer panel tab screen open verify check
  ingress image images bucket logs log report reports backup backups export import invoice invoices order orders user users customer
  payment payments billing checkout search auth login session email mail sync batch stream topic event events redis postgres mysql
  mongo kafka nginx docker kube helm terraform version beta alpha canary north south east west central""".split())


def counted_words(s):
    """quiet-otter-41-lamp, maple_stove42_wander, velvet.anchor.7pm.tide: words with a number somewhere before the end."""
    for sep in "-_.":
        pieces = s.split(sep)
        if len(pieces) < (4 if sep == "." else 3):
            continue
        if not all(re.fullmatch(r"[^\W\d_]{3,}\d{0,3}|\d{1,3}[^\W\d_]{0,3}", p) for p in pieces):
            return False
        words = [re.sub(r"\d", "", p).lower() for p in pieces if not p[0].isdigit()]
        return (len(words) >= 3 and any(c.isdigit() for c in "".join(pieces[:-1])) and pieces[-1].isalpha()
                and len(pieces) <= 6 and not GLUE & set(words))
    return False


def infra(s):
    """Named like a thing in the project: two or more words that such names are made of."""
    return sum(w in INFRA for w in re.split(r"[-_.\d]+", s.lower())) >= 2


CODE_NAME = re.compile(r"(?:Form|Page|Controller|Service|Test|Modal|Screen|Component|Handler|View|Model|Cache|Config|Client|Server|Step|"
                       r"Type|Table|Button|List|Item|Provider|Factory|Manager|Helper|Migration|Job|Event|Error|Request|Response|Hook|"
                       r"Context|Level|Phase|Section|Version|Layout|Header|Footer|Card|Panel|Router|Module|Schema|Api|App|Web|Http)s?")


def word_in_word(s):
    """Silver9Pine: two capitalised words with a number between them, and not a class."""
    return re.fullmatch(r"[A-Z][a-z]{2,}\d{1,4}[A-Z][a-z]{2,}", s) is not None and not CODE_NAME.search(s) and not _tech(s)


def cased_words(s):
    """Marigold_Ferry88: capitalised words joined by a mark, a number at the end."""
    return re.fullmatch(r"[A-Z][a-zà-ÿ]{2,}(?:[-_+.][A-Z][a-zà-ÿ]{2,})+[-_+.]?\d{2,4}", s) is not None and not _tech(s) and not infra(s)


def in_context(s, before, after):
    """A value whose sentence is about a password, a token or getting in."""
    digit, lower, upper = _has(s)
    letter = lower or upper
    if len(s) >= 6 and letter and not _not_a_symbol_secret(s):
        if re.search(r"\w[!#$%^*~&]+\w", s) and (digit or lower and upper):
            return True
        if re.search(r"[+$#%&^~*]$", s) and digit and not re.search(r"\d[+%]$", s) \
                and not _tech(s.rstrip("+$#%&^~*")):
            return True
    if "+" in s[1:-1] and digit and lower and upper and len(s) >= 8 and not _tech(s):
        return True
    if grouped(s, 2) and s.upper() == s or DOTTED.match(s):
        return True
    if digit and lower and upper and len(s) >= 7 and s.isalnum() and not _tech(s):
        runs = _runs(s)
        if sum(r.isdigit() for r in runs) >= 2 and max(len(r) for r in runs if not r.isdigit()) <= 4:
            return True
    if NAMED.search(before) or NAMED_AFTER.match(after):
        return False
    return passphrase(s) or counted_words(s)


def in_place(s):
    """A value that stands where a secret is named: a letter and a digit are enough, if it isn't a known name."""
    return len(s) >= 5 and _mixed(s) and not _tech(s) and re.search(r"[^\w!#$%^*~&+?@-]", s) is None


# ---------- links ----------

URL = re.compile(r"\b[a-z][a-z0-9+.\-]{0,30}://[^\s\"'`<>()\[\]{}|，。]+", re.I)
# Links whose ids are public: a video, a design, a document.
PUBLIC = re.compile(r"(?:^|\.)(?:youtube\.com|youtu\.be|vimeo\.com|loom\.com|figma\.com|miro\.com|google\.com|forms\.gle|goo\.gl|notion\.\w+|"
                    r"linear\.app|github\.com|gitlab\.com|bitbucket\.org|atlassian\.net|trello\.com|asana\.com|codepen\.io|codesandbox\.io|"
                    r"stackblitz\.com|stackoverflow\.com|npmjs\.com|medium\.com)(?::\d+)?$", re.I)
PARAM = re.compile(r"[?&#;](?P<name>[\w.\-]+)=(?P<value>[^&#;\s]+)")
SECRET_PARAM = re.compile(r"(?:^|[_.\-])(?:token|sig|signature|sgn|sign|auth|secret|password|passwd|pwd|pw|pass|otp|jwt|sas|"
                          r"credential|apikey|key|k|code|access|ticket|session|sid|hmac|h)$", re.I)
HOOKISH = re.compile(r"^(?:(?:web)?hooks?|incoming|triggers?|invit\w*|uitnodiging|einladung|convite|invito|join|shared?|s|"
                     r"magic(?:-link)?|(?:password-)?reset|verify|confirm|unsubscribe|dl|download|t|l)$", re.I)
IDS_HERE = re.compile(r"^(?:commits?|blob|tree|compare|raw|issues|pull|file|design|proto|board|d|document|spreadsheets|presentation)$", re.I)


def _tokenish(s):
    """Letters and digits taking turns, so not a word, a number or name-2."""
    return _mixed(s) and not _known_name(s) and not _tech(s) and len(_runs(re.sub(r"[-_]|%..", "", s))) >= 4


def public_link(url):
    return PUBLIC.search(re.split(r"[/?#]", url.split("://", 1)[1], maxsplit=1)[0]) is not None


def in_links(text):
    """The secret parts of the links in a text, as (start, end)."""
    for m in URL.finditer(text):
        url = m.group(0).rstrip(".,:!?*_")
        rest, public = re.split(r"[?#]", url, maxsplit=1)[0], public_link(url)
        for p in PARAM.finditer(url):
            value, secret = p.group("value"), SECRET_PARAM.search(p.group("name"))
            if len(value) >= 6 and (secret and _tokenish(value) or not public and by_shape(value)):
                yield m.start() + p.start("value"), m.start() + p.end("value")
        if public:
            continue
        pos, hook, last = rest.find("://") + 3, False, ""
        for i, part in enumerate(rest[pos:].split("/")):
            if i == 0:
                user = part.rsplit("@", 1)[0] if "@" in part else ""  # https://<token>@host
                if user and ":" not in user and by_shape(user):
                    yield m.start() + pos, m.start() + pos + len(user)
            else:
                if (by_shape(part) or hook and len(part) >= 8 and _tokenish(part)) and not IDS_HERE.match(last):
                    yield m.start() + pos, m.start() + pos + len(part)
                hook = hook or HOOKISH.match(part) is not None
            last = part
            pos += len(part) + 1
        fragment = url.split("#", 1)[1] if "#" in url else ""
        if fragment and "=" not in fragment and by_shape(fragment):
            yield m.start() + len(url) - len(fragment), m.start() + len(url)


# ---------- the whole text ----------

QUOTED = re.compile(r"(?<![\w/.-])" + PASS + _E + r"(?!\s+" + ABOUT + r"\b)(?:(?!\b(?:and|but|then|when|if)\b)[^.;!?\n=<>/\"`→]){0,45}?"
                    + COPULA + r"\s*[\"'“„«`](?P<value>[^\"'“”„«»`\n]{4,60})[\"'”“»`]", re.I)


def _quoted_words(text):
    """the wifi password is "swordfish": a plain word or a few, in quotes right after the password is named."""
    for m in QUOTED.finditer(text):
        words = m.group("value").split()
        if not words or words[0].lower().strip(".,!") in STATE_WORDS or _tech(words[0]) or re.search(r"[<{$/\\]", m.group("value")):
            continue
        if len(words) == 1 and words[0].isalpha() and words[0][1:].islower() or 3 <= len(words) <= 7:
            yield m.span("value")


# recovery words: maple orbit 7 canyon
PHRASE = re.compile(_B + r"(?:pass\s?phrase|(?:seed|recovery|secret|backup|mnemonic|unlock|master|a)\s+(?:phrase|words?)|mnemonic)" + _E
                    + r"[^.:;!?\n]{0,30}(?::|\bis\b)\s*(?P<value>[a-z]{3,}(?:[ \t]+(?:[a-z]{3,}|\d{1,4}))+)", re.I)


def _phrases(text):
    for m in PHRASE.finditer(text):
        words = m.group("value").split()
        counted = any(w.isdigit() for w in words)
        if len(words) >= (3 if counted else 6) and words[0].lower() not in STATE_WORDS and not GLUE & {w.lower() for w in words} \
                and m.group("value") == m.group("value").lower():
            yield m.span("value")


class _Sentences:
    """Where each sentence of a text starts and ends, and which of them speak of a secret or of getting in."""

    def __init__(self, text):
        self.text, self.spans, start = text, [], 0
        for m in SENTENCE.finditer(text):
            self.spans.append((start, m.start(), m.group(0) == "\n"))
            start = m.end()
        self.spans.append((start, len(text), True))
        self.starts = [a for a, _, _ in self.spans]
        self._speaks, self._says = {}, {}

    def at(self, pos):
        return bisect.bisect_right(self.starts, pos) - 1

    def speaks(self, i):
        if i not in self._speaks:
            self._speaks[i] = CONTEXT.search(self.text, *self.spans[i][:2]) is not None
        return self._speaks[i]

    def says(self, i, *patterns):
        """Is one of these in the sentence? Kept, so a long line with many values in it is searched once."""
        if (i, patterns) not in self._says:
            sentence = self.text[self.spans[i][0]:self.spans[i][1]]
            self._says[i, patterns] = any(p.search(sentence) for p in patterns)
        return self._says[i, patterns]

    def near(self, i):
        """This sentence, or the one beside it on the same line. A value alone on its line looks one line up."""
        if self.speaks(i) or not self.spans[i][2] and i + 1 < len(self.spans) and self.speaks(i + 1):
            return True
        if not i:
            return False
        alone = len(self.text[self.spans[i][0]:self.spans[i][1]].split(None, 3)) <= 3
        return (alone or not self.spans[i - 1][2]) and self.speaks(i - 1)


def find(text, skip=""):
    """Every secret this module recognises, as a sorted list of (start, end) that don't overlap. `skip` is the
    placeholder of those removed already."""
    clear = text.replace(skip, " " * len(skip)) if skip else text  # "secret removed" is no context
    spans = list(in_links(clear)) + list(_quoted_words(clear)) + list(_phrases(clear))
    links = [m.span() for m in URL.finditer(clear)]
    sentences = _Sentences(clear)
    for m in TOKEN.finditer(clear):
        raw, start = m.group(0), m.start()
        if not 4 <= len(raw) <= 200 or re.search(r"&[\w.-]+=|[-_](?:\.\.\.|…)$", raw):  # a query string, a value already cut short
            continue
        if not (re.search(r"\d", raw) or re.search(r"\w[!$%^*~&]\w", raw)):
            continue
        if any(a <= start < b for a, b in links):
            continue
        bold = len(raw) - len(raw.lstrip("*_"))
        if bold and raw.endswith(raw[:bold]):  # **X** in Markdown
            raw, start = raw[bold:-bold], start + bold
        raw = re.sub(r"[:.]?(?:\*\*|__)$", "", raw)  # only its end: `**Sign-in and 2FA:**`
        lead = len(raw) - len(raw.lstrip(".:=–—"))
        raw, start = raw[lead:], start + lead
        named = re.match(r"[A-Za-z_][\w.\-]*[=:](?=[^=:/\\])", raw)  # name=value, user:value
        if named:
            raw, start = raw[named.end():], start + named.end()
        value = raw.rstrip(".:?…")
        setting = named is not None and named.group(0).endswith("=")  # m=65536: its own name says what it is
        if len(value) >= 4 and not _known_name(value) and _is_secret(clear, sentences, value, start, setting):
            spans.append((start, start + len(value)))
    return _merge(spans)


def _is_secret(text, sentences, value, start, setting=False):
    i, end = sentences.at(start), start + len(value)
    first, last, _ = sentences.spans[i]
    before, after = text[max(first, start - 140):start], text[end:end + 90]
    core = value.rstrip("!")  # the sentence's own mark, or the end of the password
    if ID_FIELD.search(before) or after.startswith("(") and re.fullmatch(r"\w+", value):  # an id, a function call
        return False
    if by_shape(core, before):
        return True
    if _opens_something(core, before, after, lambda *patterns: sentences.says(i, *patterns)):
        return True
    if in_place(value) and re.search(SETTING + r"\s+(?:to|as)\s+[\"'`]?$", before):
        return True
    if not sentences.near(i) or re.fullmatch(r"[0-9a-f]{7,40}", value) and HASHED.search(before):
        return False
    if in_context(core, before, after):
        return True
    if value != core and len(value) >= 6 and _mixed(value) and not _tech(core) and re.match(r"\s+[a-zà-öø-ÿ]", after):
        return True
    if setting:
        return False
    if re.fullmatch(r"\d{4,10}[#*]?|\d{3,6}(?:-\d{3,6})+", value):
        return _pin(before, after, lambda *patterns: sentences.says(i, *patterns))
    if text[first:last].strip(" \t*_`\"'.") == value and i and sentences.speaks(i - 1) and in_place(value):
        return True  # "here is the login:" and the value alone on the next line
    return _in_slot(value, before, after, lambda *patterns: sentences.says(i, *patterns))


def _opens_something(s, before, after, says):
    """A passphrase in a sentence about opening, unlocking or answering something: "gpg wants word-word-19-word".
    `says` tells whether the sentence has one of the patterns it gets."""
    wanted = WANTS.search(before) is not None
    if not (counted_words(s) or cased_words(s) or word_in_word(s) or wanted and passphrase(s)):
        return False
    if not says(OPENING, ADMIN):
        return False
    if TYPED.search(before) or wanted and not infra(s) or any(p.search(before) for p in BEFORE):
        return True
    code = before.endswith("`") and re.fullmatch(r"[a-z0-9_]+", s)
    return not (code or infra(s) or _tech(s) or NAMED.search(before) or THE.search(before) or NAMED_AFTER.match(after))


def _pin(before, after, says):
    if COUNTED.match(after):
        return False
    if re.search(OPENS, before, re.I):
        return True
    if not says(PIN_WORD):
        return False
    if AFTER_PIN.match(after) or TYPED.search(before):
        return True
    if re.search(r"\be\s+$", before) and PIN_WORD.search(before):  # Italian, with the accent left out
        return True
    found = [m.start() for m in (p.search(before) for p in BEFORE) if m]
    return bool(found) and PIN_WORD.search(before, min(found)) is not None


def _in_slot(value, before, after, says):
    if not in_place(value) or COUNTED.match(after):
        return False
    if AFTER.match(after) or AFTER_USER.match(after) or AFTER_FOR.match(after) or TYPED.search(before) or any(p.search(before) for p in BEFORE):
        return True
    return PAIR.search(before) is not None and says(CONTEXT, ADMIN)


def _merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a < out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out
