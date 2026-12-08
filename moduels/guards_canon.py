"""Tier 3 (Priority 2): Story Bible v1.3 Household & 39-Character Canon Guard.
[v2.1.4 Forge v1.3:
 - Unicode-normalized scan via strip_renpy_tags (NFD+Mn strip+bidi+NFKC+homoglyphs)
 - Hard canon Bob's-employee overwrite guard (English + Hindi) excluding Zuri
 - Daughter-calls-Dad-'Bob' detector + case-preserving autofix
 - Caroline/Sara calling MC 'bro'/'dude' blocked (while Chad->MC 'bro' stays legal)
 - Legal inverse traps whitelisted cleanly (Linda<->Liza sisters, Liza<->Yazmin wives,
   Zuri<->Suri twins, Sidra<->Isla partners, Sara/Caroline->Mom/Dad, Bob flashback 'tumhare papa')
 - Canon-breaking mis-relations caught (e.g. calling Linda Liza's mother)]
[V12-35: Age-simile exemption — "meri mom jitni umar ki hai" never triggers family_marker:mom]
[V12-36: Third-party perception sibling exemption — "log humein bhai-behen samajh lenge" never
 triggers family_marker:behen]
[V13-M22: Exempt 3rd-party familial possessives (e.g. "meri dadi ka") from address_term_to_mc]"""
import re
from .canon import (
    FEMALE_SPEAKERS,
    HOUSEHOLD_PARENTS,
    LANDLORD_DAUGHTERS,
    MALE_SPEAKERS,
    MC_SPEAKERS,
    NO_AUNTY_CHARACTERS,
    canonical_character_id,
    is_intimacy_context,
    speaker_role_for,
)
from .guards_structural import mask_tags, strip_renpy_tags, unmask_tags

STRICT_MC_KINSHIP_TERMS = {
    "bhanja", "bhanje", "bhanji", "bhatija", "bhatije", "bhatiji",
    "nephew", "nephews", "nephew's", "niece", "nieces",
    "aunt", "auntie", "aunties", "auntie's", "aunty", "aunty's",
    "uncle", "cousin", "stepson", "stepbrother", "stepsister",
    "stepmom", "stepdad", "mausi", "mausaji", "bua", "buaji",
    "chacha", "chachi", "mami", "maama", "maami",
}

FORBIDDEN_FAMILY_TERMS_MC = {
    "maa", "mummy", "mom", "mommy", "mother", "mum", "mama",
    "papa", "dad", "father", "daddy", "pitaji", "pita", "mata", "baap",
    "didi", "behen", "behan", "behenon", "bahan", "sister", "brother",
    "son", "daughter", "beti",
    "family", "parivaar", "gharwale", "rishtedaar",
    "sautan", "saga",
    "beta",
} | STRICT_MC_KINSHIP_TERMS

ADDRESS_TERMS_TO_MC = {
    "bhatija", "bhatiji", "bhanja", "bhanji",
    "chacha", "chachi", "mami", "maama", "maami",
    "tau", "tai", "fufa", "fufaji", "bua", "buaji",
    "mausi", "mausaji", "kaka", "kaki",
    "nana", "nani", "dada", "dadi", "daada", "daadi",
    "pota", "poti", "nati", "natu",
}

ROLE_CONFLICT_PHRASES = {
    "apna ghar", "ghar ka beta", "gharwalon ne", "hum ek parivaar hain",
    "hamare ghar ka", "apne ghar mein", "ghar ke sadasya",
    "apne parivaar", "ek hi parivaar", "khud ka ghar",
    "ghar ke mard", "ek achha baap banna",
    "khoon ka rishta", "apna khandaan",
}

CAROLINE_SARA_SIBLING_TERMS = {"didi", "bahen", "behen", "behan", "sister"}
MC_REF_RE = re.compile(r"\b(mc|kiraydar|tenant)\b|\[player_name\]", re.IGNORECASE)

# Hard canon overwrite: MC is NEVER Bob's employee (Zuri IS Bob's office assistant!)
_BOB_EMPLOYEE_MC_RE = re.compile(
    r"(?:"
    r"\bbob\s+(?:ka|ke|ki)\s+(?:best\s+|sabse\s+achh?[ae]\s+)?(?:employee|staff|worker|karmchari|naukar)\b"
    r"|\b(?:mere|mere\s+office\s+ke?|office\s+mein\s+mere)\s+(?:best\s+|sabse\s+achh?[ae]\s+)?(?:employee|karmchari|worker)\b"
    r"|\b(?:aapke|tumhare|unke|bob\s+ke)\s+office\s+mein\s+(?:shift|kaam\s+par|naukri|duty|job)\b"
    r"|\bbob\s+(?:mere|mera)\s+boss\b"
    r"|\bbob\s+is\s+my\s+boss\b"
    r"|\b(?:my|your)\s+(?:best\s+)?employee\b"
    r"|\bshift\s+at\s+(?:your|bob['']?s)\s+office\b"
    r")",
    re.IGNORECASE,
)

# F-P0-3: Linda/Bob calling MC 'mera ladka' / 'hamara ladka' / 'apna ladka' / 'my boy'
_PARENT_BOY_TO_MC_RE = re.compile(
    r"\b(?:mera\s+ladka|hamara\s+ladka|humara\s+ladka|apna\s+ladka|mere\s+ladke|my\s+boy)\b",
    re.IGNORECASE,
)

# Canon-breaking mis-relations:
# - Linda is Liza's biological sister (NOT mother)
# - Liza & Yazmin are life partners / wives (NEVER sisters)
# - ONLY Liza is Linda's biological sister (Yazmin is NOT Linda's sister)
_LIZA_LINDA_MOTHER_CONFLICT_RE = re.compile(
    r"(?:\btumhari\s+(?:maa|mom|mummy|mother)\s+linda\b"
    r"|\bliza\s+(?:ki|ke)\s+(?:maa|mom|mummy|mother)\s+linda\b"
    r"|\blinda\s+tumhari\s+(?:maa|mom|mummy|mother)\b)",
    re.IGNORECASE,
)
_SISTER_WORD_RE = re.compile(r"\b(?:behen|behan|bahen|sister|didi)\b", re.IGNORECASE)
_YAZMIN_LINDA_SISTER_CONFLICT_RE = re.compile(
    r"(?:\blinda\s+(?:ki|ke)\s+(?:behen|behan|sister|didi)\s+yazmin\b"
    r"|\byazmin\s+(?:ki|ke)\s+(?:behen|behan|sister|didi)\s+linda\b"
    r"|\byazmin\s+linda\s+ki\s+(?:behen|behan|sister|didi)\b"
    r"|\blinda\s+yazmin\s+ki\s+(?:behen|behan|sister|didi)\b)",
    re.IGNORECASE,
)

_LADKI_ATTRIBUTED_TO_MC_RE = re.compile(
    r"(?:\b(?:tum|tu|aap)\s+(?:ek\s+)?(?:achhi\s+|pyaari\s+|chhoti\s+)?ladki\s+(?:ho|hai|hain)\b"
    r"|(?:\[player_name\]|\bmc\b)\s+(?:ek\s+)?ladki\s+(?:hai|ho)\b)",
    re.IGNORECASE,
)
_BACHA_VERB_OR_IDIOM_RE = re.compile(
    r"\b(?:baaki\s+bacha|nazarein?\s+bacha|nazar\s+bacha|kaam\s+bacha|waqt\s+bacha|"
    r"time\s+bacha|paisa\s+bacha|paise\s+bacha|kuch\s+bacha|hi\s+bacha|"
    r"bacha\s+(?:hai|tha|thi|the|hua|hui|hue|raha|rahi|rahe|liya|lo|le|lena|sakta|sakti|paaya|paya))\b",
    re.IGNORECASE,
)
_BACHA_AS_CHILD_TO_MC_RE = re.compile(
    r"(?:\b(?:tum\s+(?:ek\s+)?(?:chhote\s+)?bachh?[ae]\s+ho|mere\s+bachh?[ae]|mera\s+bachh?a|o\s+bachh?[ae]|arre\s+bachh?[ae])\b"
    r"|^\s*bachh?ch?e\s*[,!?]|,\s*bachh?ch?e\s*[,!?])",
    re.IGNORECASE,
)

_FAMILY_MODIFIERS = r"(?:(?:badi|bade|choti|chhoti|chhote|doosri|dusri|ek\s+aur|twin|sagi|saga|hi|apni|apne|ameer|garib|naya|nayi)\s+)*"
_FAMILY_NOUNS_PAT = r"(?:dad|papa|father|pita|pitaji|mom|mummy|maa|ma|mother|mata|beta|beti|behen|behan|behenon|bahan|didi|brother|sister|family|parivaar|parents|gharwale)"

_NAMED_NON_MC_FAMILY_RE = re.compile(
    rf"\b(?!(?:mc)\b)[A-Z][a-z]{{1,20}}\s+(?:ki|ke|ka)\s+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT}\b"
)
_THIRD_PARTY_POSS_FAMILY_RE = re.compile(
    rf"\b(?:uski|uska|uske|unke|unki|unka)\s+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT}\b",
    re.IGNORECASE,
)
_THIRD_PARTY_OWN_FAMILY_RE = re.compile(
    rf"\b(?:mere\s+apne|meri\s+apni|mere|meri|apne|apni|hamari|hamare|humare|humari)\s+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT}\b",
    re.IGNORECASE,
)
_PREGNANCY_MOM_RE = re.compile(
    r"\b(?:teen\s+mom|single\s+mom|new\s+mom|young\s+mom|(?:mujhe|use|tujhe|tumhe|khud\s+ko)?\s*maa\s+ban(?:a|ne|i|aane|aa))\b",
    re.IGNORECASE,
)
_SOCIAL_CIRCLE_FAMILY_RE = re.compile(
    r"\b(?:friends\s*,?\s*family|family\s*,?\s*(?:friends|neighbours|neighbors)|dost\s*(?:aur|,)\s*family)\b",
    re.IGNORECASE,
)
_BAAP_RE_IDIOM_RE = re.compile(r"\b(?:arre\s+|are\s+|oh\s+)?baap\s+re\b", re.IGNORECASE)

# V12-35: Age-simile exemption — "Ye toh practically meri mom jitni umar ki hai" is NOT a family claim
_AGE_SIMILE_RE = re.compile(
    r"(?:meri|mere|apni|apne)?\s*(?:mom|dad)\s+(?:jitni|jitne|ki|ke)\s+(?:age|umar|umr)\b",
    re.IGNORECASE,
)

# V12-36: Third-party perception sibling exemption — "log humein aapas mein bhai-behen samajh lenge"
_PERCEPTION_SIBLING_RE = re.compile(
    r"\blog\b[^.!?]{0,40}\b(?:bhai|behen)\b[^.!?]{0,25}\b(?:samajh|soch|maan)\b",
    re.IGNORECASE,
)

_NON_MC_SPEAKER_2ND_PERSON_FAMILY_RE = re.compile(
    rf"\b(?:tumhari|tumhare|tumhara|teri|tere|tera|aapki|aapke|aapka)\s+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT}\b"
    rf"|(?:\[player_name\]|\bmc\b)\s+(?:ki|ke|ka)\s+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT}\b"
    rf"|\b(?:tum|tumne|tu|tune|aap|aapne)\s+apn[aei]\s+(?:hi\s+)?(?:behen|behan|behenon|sister|didi|maa|mummy|mom|dad|papa|family|parivaar)\b",
    re.IGNORECASE,
)

_MC_CALLS_OWN_FAMILY_RE = re.compile(
    r"(?:"
    r"\b(?:thanks|shukriya|hey|hi|bye|good\s+morning|good\s+night|sorry|please|listen|suno|haan|nahi|okay|ok),?\s+(?:mom|mummy|maa|dad|papa|didi|sis)\b"
    r"|\b(?:mom|mummy|maa|dad|papa|didi|sis)[,!?]\s"
    r"|\b(?:meri|mere)\s+(?:mom|mummy|maa|dad|papa|behen|behan|sister|didi)\b"
    r")",
    re.IGNORECASE,
)

_MC_TO_DAUGHTER_POSS_PARENT_RE = re.compile(
    r"\b(?:tumhari|tumhare|tumhara|teri|tere|tera|apni|apne|sara\s+ki|sara\s+ke|caroline\s+ki|caroline\s+ke)\s+(?:mom|mummy|maa|dad|papa)\b",
    re.IGNORECASE,
)

_LINDA_LANDLADY_TO_SARA_RE = re.compile(
    r"(?:"
    r"\blinda\s+(?:tumhare|tere|teri|aapke)\s+parents\s+ko\s+(?:call|phone|email)\b"
    r"|\blinda\s+is\s+going\s+to\s+call\s+your\s+parents\b"
    r"|\b(?:tumhare|tere|teri|aapke)\s+parents\s+ko\s+(?:call|phone|email)\b"
    r"|\b(?:tenant|beti)\s+ke\s+taur\s+par\b"
    r"|\btook\s+you\s+in\s+as\s+a\s+tenant\b"
    r"|\bscholarship\s+ka\s+paisa\b"
    r"|\brent\s+milna\s+band\b"
    r"|\bkamra\s+rent\s+karne\b"
    r"|\brent\s+par\s+reh\s+lo\b"
    r"|\btuition\s+grant\b"
    r"|\bnot\s+going\s+to\s+have\s+a\s+tenant\s+drop\s+out\b"
    r"|\btumhari\s+fees\s+(?:time\s+par|aati|mil)\b"
    r"|\bwahan\s+se\s+support\s+nahi\s+milega\b"
    r"|\bfail\s+hone\s+wal[aei]\s+student\s+afford\b"
    r"|\btum\s+kahin\s+aur\s+ja\s+sakti\s+ho\b"
    r"|\bsirf\s+tumhe\s+is\s+room\s+mein\s+rehne\s+de\s+rahi\b"
    r"|\bghar\s+mein\s+rehne\s+ki\s+(?:kuch\s+)?privileges\b"
    r"|\bkiraye\s+par\b"
    r"|\bghar\s+se\s+nikal\s+dungi\b"
    r"|\bscholarship\s+(?:band|kat|ruki|chali)\b"
    r"|\b(?:boarder|tenant|kirayedar)\s+(?:nahi\s+rakh|afford)\b"
    r"|\bagar\s+main\s+tumhari\s+(?:mother|mom|maa)\s+hoti\b"
    r"|\bif\s+i\s+were\s+your\s+(?:mother|mom)\b"
    r")",
    re.IGNORECASE,
)

_DAUGHTER_CALLS_LINDA_RE = re.compile(r"\blinda\b", re.IGNORECASE)
_DAUGHTER_CALLS_BOB_RE   = re.compile(r"\bbob\b", re.IGNORECASE)
_DAUGHTER_BRO_TO_MC_RE   = re.compile(r"\b(?:bro|dude)\b", re.IGNORECASE)

_VOCATIVE_BETA_RE = re.compile(
    r"(?:^\s*bet(?:a+|e)\s*[,!?]|,\s*bet(?:a+|e)\b|\bbet(?:a+|e)\s*[,!?])",
    re.IGNORECASE,
)

# v2.1.11: Global hard ban on chuchi/chuchiyan variants & male-only chhaati rule
_CHUCHI_BAN_RE = re.compile(r"\bch(?:u|uu|oo|un)ch(?:i|ii|iyan|iyaan|iyon)\b", re.IGNORECASE)
_CHHAATI_RE = re.compile(r"\bchha+ti\b", re.IGNORECASE)
_FEMALE_NAME_PAT = "|".join(sorted(k for k in FEMALE_SPEAKERS if " " not in k))
_MALE_NAME_PAT = "|".join(sorted(k for k in MALE_SPEAKERS if " " not in k and k not in ("mc",)))
_MALE_NAME_CHHAATI_RE = re.compile(rf"\b(?:{_MALE_NAME_PAT})\s+ki\s+(?:\w+\s+){{0,2}}$", re.IGNORECASE)
_FEMALE_NAME_CHHAATI_RE = re.compile(rf"\b(?:{_FEMALE_NAME_PAT})\s+ki\s+(?:\w+\s+){{0,2}}$", re.IGNORECASE)
_PLAYER_CHHAATI_RE = re.compile(r"\[player_name\]\s+ki\s+(?:\w+\s+){0,2}chha+ti\b", re.IGNORECASE)
_POSS_1P_CHHAATI_RE = re.compile(r"\b(?:meri|apni)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)
_POSS_2P_CHHAATI_RE = re.compile(r"\b(?:tumhari|aapki|teri)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)
_POSS_3P_CHHAATI_RE = re.compile(r"\b(?:uski|iski|unki|inki)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)

def check_chuchi_and_chhaati(
    inner_text: str,
    speaker: str | None,
    addressee: str = "unknown",
    present_speakers: list[str] | None = None,
    mentioned_characters: list[str] | None = None,
) -> list[str]:
    """Enforce global ban on chuchi/chuchiyan variants and male-only restriction on chhaati (v2.1.11)."""
    flags: list[str] = []
    if not inner_text:
        return flags
    clean = strip_renpy_tags(inner_text)
    clean_low = clean.lower()
    if _CHUCHI_BAN_RE.search(clean_low):
        flags.append("banned_chuchi_variant")
    if _CHHAATI_RE.search(clean_low):
        c_spk = canonical_character_id(speaker) if speaker else "narrator"
        c_addr = canonical_character_id(addressee)
        fem_ref = False
        for m in _CHHAATI_RE.finditer(clean_low):
            pre = clean_low[max(0, m.start() - 36):m.start()]
            if _MALE_NAME_CHHAATI_RE.search(pre) or _PLAYER_CHHAATI_RE.search(inner_text):
                continue
            if _FEMALE_NAME_CHHAATI_RE.search(pre):
                fem_ref = True
                break
            if _POSS_1P_CHHAATI_RE.search(pre):
                if c_spk in FEMALE_SPEAKERS:
                    fem_ref = True
                    break
                continue
            if _POSS_2P_CHHAATI_RE.search(pre):
                if c_addr in FEMALE_SPEAKERS:
                    fem_ref = True
                    break
                continue
            if _POSS_3P_CHHAATI_RE.search(pre):
                ment = {canonical_character_id(x) for x in (mentioned_characters or [])}
                pres = {canonical_character_id(x) for x in (present_speakers or [])}
                if not ((ment | pres) & (MALE_SPEAKERS - {"mc"})):
                    fem_ref = True
                    break
                if (ment & FEMALE_SPEAKERS) and not (ment & (MALE_SPEAKERS - {"mc"})):
                    fem_ref = True
                    break
                continue
            if c_spk in FEMALE_SPEAKERS and c_addr in FEMALE_SPEAKERS:
                fem_ref = True
                break
            if c_spk in MC_SPEAKERS and c_addr in FEMALE_SPEAKERS:
                fem_ref = True
                break
        if fem_ref:
            flags.append("female_chhaati_banned")
    return flags

def autofix_chuchi_and_chhaati(
    inner_text: str,
    speaker: str | None,
    addressee: str = "unknown",
    present_speakers: list[str] | None = None,
    mentioned_characters: list[str] | None = None,
) -> tuple[str, bool]:
    """Deterministically heal banned chuchi variants -> boobs (fixing preceding feminine possessive to masc plural)
    and female chhaati -> boobs/chest when unambiguously female."""
    flags = check_chuchi_and_chhaati(inner_text, speaker, addressee, present_speakers, mentioned_characters)
    if not flags:
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    if "banned_chuchi_variant" in flags:
        res = re.sub(r"\b(meri)\s+ch(?:u|uu|oo|un)ch(?:i|ii|iyan|iyaan|iyon)\b", lambda m: ("Mere" if m.group(1)[0].isupper() else "mere") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(tumhari)\s+ch(?:u|uu|oo|un)ch(?:i|ii|iyan|iyaan|iyon)\b", lambda m: ("Tumhare" if m.group(1)[0].isupper() else "tumhare") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(uski)\s+ch(?:u|uu|oo|un)ch(?:i|ii|iyan|iyaan|iyon)\b", lambda m: ("Uske" if m.group(1)[0].isupper() else "uske") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(iski)\s+ch(?:u|uu|oo|un)ch(?:i|ii|iyan|iyaan|iyon)\b", lambda m: ("Iske" if m.group(1)[0].isupper() else "iske") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(apni)\s+ch(?:u|uu|oo|un)ch(?:i|ii|iyan|iyaan|iyon)\b", lambda m: ("Apne" if m.group(1)[0].isupper() else "apne") + " boobs", res, flags=re.I)
        res = _CHUCHI_BAN_RE.sub("boobs", res)
    if "female_chhaati_banned" in flags:
        res = re.sub(r"\b(meri)\s+chha+ti\b", lambda m: ("Mere" if m.group(1)[0].isupper() else "mere") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(tumhari)\s+chha+ti\b", lambda m: ("Tumhare" if m.group(1)[0].isupper() else "tumhare") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(uski)\s+chha+ti\b", lambda m: ("Uske" if m.group(1)[0].isupper() else "uske") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(iski)\s+chha+ti\b", lambda m: ("Iske" if m.group(1)[0].isupper() else "iske") + " boobs", res, flags=re.I)
        res = re.sub(r"\b(apni)\s+chha+ti\b", lambda m: ("Apne" if m.group(1)[0].isupper() else "apne") + " boobs", res, flags=re.I)
        res = _CHHAATI_RE.sub("chest", res)
    res = unmask_tags(res, br, bc)
    return res, (res != inner_text)

def _is_sara_or_caroline_context(rel_path: str, clean_lower: str, addressee: str) -> bool:
    p = (rel_path or "").lower()
    return (
        addressee in LANDLORD_DAUGHTERS
        or "sara_room" in p or "/sara/" in p or "sr2_" in p or "sr3_" in p or "sr4_" in p
        or bool(re.search(r"\b(sara|caroline)\b", clean_lower))
    )

def check_linda_landlady_to_sara(inner_text: str, speaker: str | None, rel_path: str = "", addressee: str = "unknown") -> list[str]:
    clean_lower = strip_renpy_tags(inner_text).lower()
    if not _is_sara_or_caroline_context(rel_path, clean_lower, addressee):
        return []
    if speaker in {"mom", "linda", "mc", "sara", "caroline"}:
        if _LINDA_LANDLADY_TO_SARA_RE.search(clean_lower):
            return ["linda_landlady_to_sara"]
    return []

def check_daughter_calls_mom_linda(inner_text: str, speaker: str | None, addressee: str = "unknown") -> list[str]:
    if not inner_text or canonical_character_id(speaker) not in LANDLORD_DAUGHTERS:
        return []
    clean = strip_renpy_tags(inner_text)
    if _DAUGHTER_CALLS_LINDA_RE.search(clean):
        return ["daughter_calls_mom_linda"]
    return []

def autofix_daughter_calls_mom_linda(inner_text: str, speaker: str | None, addressee: str = "unknown") -> tuple[str, bool]:
    if not check_daughter_calls_mom_linda(inner_text, speaker, addressee):
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    def _repl(m: re.Match) -> str:
        tok = m.group(0)
        return "MOM" if tok.isupper() else "Mom"
    res = re.sub(r"\blinda\b", _repl, res, flags=re.IGNORECASE)
    res = unmask_tags(res, br, bc)
    return res, (res != inner_text)

def check_daughter_calls_dad_bob(inner_text: str, speaker: str | None, addressee: str = "unknown") -> list[str]:
    if not inner_text or canonical_character_id(speaker) not in LANDLORD_DAUGHTERS:
        return []
    clean = strip_renpy_tags(inner_text)
    if _DAUGHTER_CALLS_BOB_RE.search(clean):
        return ["daughter_calls_dad_bob"]
    return []

def autofix_daughter_calls_dad_bob(inner_text: str, speaker: str | None, addressee: str = "unknown") -> tuple[str, bool]:
    if not check_daughter_calls_dad_bob(inner_text, speaker, addressee):
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    def _repl(m: re.Match) -> str:
        tok = m.group(0)
        return "DAD" if tok.isupper() else "Dad"
    res = re.sub(r"\bbob\b", _repl, res, flags=re.IGNORECASE)
    res = unmask_tags(res, br, bc)
    return res, (res != inner_text)

def _is_legitimate_third_party_family_line(
    clean_text: str,
    clean_lower: str,
    raw_lower: str,
    speaker: str | None,
    hits: set[str],
    rel_path: str = "",
    addressee: str = "unknown",
) -> bool:
    c_spk = canonical_character_id(speaker) if speaker else None
    c_addr = canonical_character_id(addressee)

    strict_hits = hits & STRICT_MC_KINSHIP_TERMS
    if strict_hits:
        if c_spk in LANDLORD_DAUGHTERS and strict_hits <= {"aunt", "auntie", "aunty", "mausi"} and not MC_REF_RE.search(raw_lower):
            if hits == strict_hits:
                return True
        else:
            return False

    if "baap" in hits and _BAAP_RE_IDIOM_RE.search(clean_lower):
        no_idiom = _BAAP_RE_IDIOM_RE.sub(" ", clean_lower)
        if not (set(re.findall(r"[a-z']+", no_idiom)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True

    # V12-35: Age-simile exemption — "Ye toh practically meri mom jitni umar ki hai" is NOT a family claim
    if _AGE_SIMILE_RE.search(clean_lower):
        stripped_age = _AGE_SIMILE_RE.sub(" ", clean_lower)
        if not (set(re.findall(r"[a-z']+", stripped_age)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True

    # V12-36: Third-party perception sibling exemption — "log humein bhai-behen samajh lenge"
    if _PERCEPTION_SIBLING_RE.search(clean_lower):
        stripped_perc = _PERCEPTION_SIBLING_RE.sub(" ", clean_lower)
        if not (set(re.findall(r"[a-z']+", stripped_perc)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True

    stripped_preg = _PREGNANCY_MOM_RE.sub(" ", clean_lower)
    if stripped_preg != clean_lower:
        if not (set(re.findall(r"[a-z']+", stripped_preg)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True

    stripped_soc = _SOCIAL_CIRCLE_FAMILY_RE.sub(" ", clean_lower)
    if stripped_soc != clean_lower:
        if not (set(re.findall(r"[a-z']+", stripped_soc)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True

    if c_spk in MC_SPEAKERS:
        if _MC_CALLS_OWN_FAMILY_RE.search(clean_lower):
            if c_addr in {"linda", "bob"} or c_addr in LANDLORD_DAUGHTERS or c_addr == "unknown":
                return False
        if c_addr in LANDLORD_DAUGHTERS and hits <= {"mom", "mummy", "maa", "dad", "papa"}:
            if _MC_TO_DAUGHTER_POSS_PARENT_RE.search(clean_lower):
                tmp_mc = _MC_TO_DAUGHTER_POSS_PARENT_RE.sub(" ", clean_lower)
                if not (set(re.findall(r"[a-z']+", tmp_mc)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
                    return True
            return False
        tmp = _NAMED_NON_MC_FAMILY_RE.sub(" ", clean_text).lower()
        tmp = _THIRD_PARTY_POSS_FAMILY_RE.sub(" ", tmp)
        tmp = re.sub(
            rf"\b(?:tumhari|tumhare|tumhara|teri|tere|tera|aapki|aapke|aapka|ameer|garib)(?:[\s,.]+|(?:uh+|um+|koi|straight|single|ya|aur)\b)+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT}(?:\s+(?:ya|aur)\s+{_FAMILY_MODIFIERS}{_FAMILY_NOUNS_PAT})*\b",
            " ", tmp, flags=re.IGNORECASE,
        )
        if c_addr not in {"linda", "bob"} and c_addr not in LANDLORD_DAUGHTERS:
            tmp = re.sub(
                r"\bapne\s+baap\s+ki\s+(?:inheritance|virasat|jaydad|jaidad|jaaydaad|property|daulat|paisa|paise)\b",
                " ", tmp, flags=re.IGNORECASE,
            )
        if not (set(re.findall(r"[a-z']+", tmp)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True
        return False

    # Legal parent <-> parent talk (Bob -> Linda flashback 'tumhare papa', Linda -> Bob 'tumhari beti Sara')
    if (
        ((c_spk == "bob" and (c_addr == "linda" or "ml_and_f_bedroom" in (rel_path or "").lower()))
         or (c_spk == "linda" and c_addr == "bob"))
        and not MC_REF_RE.search(raw_lower)
        and not (hits & {"son", "beta", "brother"})
    ):
        return True

    # Legal parent <-> daughter family lines
    if c_spk in {"linda", "bob"} and c_addr in LANDLORD_DAUGHTERS and not MC_REF_RE.search(raw_lower):
        if not (hits & {"brother", "son", "beta"}):
            return True
    if c_spk in LANDLORD_DAUGHTERS and c_addr in {"linda", "bob"} and not MC_REF_RE.search(raw_lower):
        if not (hits & {"brother", "son", "beta"}):
            return True

    # F2-P0-2 FIX: Sara/Caroline referring to their own Mom/Dad/Papa to ANY listener (including MC) is LEGAL
    # unless they imply MC is family (tumhari Mom, hamari Mom to MC, [player_name] ki Mom)!
    if c_spk in LANDLORD_DAUGHTERS and hits <= {"mom", "mummy", "maa", "dad", "papa", "daddy"}:
        has_shared_our_parent = bool(re.search(r"\b(?:hamari|hamare|humari|humare)\s+(?:mom|mummy|maa|dad|papa|daddy)\b", clean_lower))
        if has_shared_our_parent and c_addr in ("mc", "unknown") and not re.search(r"\b(sara|caroline)\b", clean_lower):
            return False
        mc_poss_parent = bool(re.search(
            r"(?:\[player_name\]|\bmc\b)\s+(?:ki|ke|ka)\s+(?:mom|mummy|maa|dad|papa|daddy)\b",
            raw_lower,
        ))
        if not mc_poss_parent and not _NON_MC_SPEAKER_2ND_PERSON_FAMILY_RE.search(clean_lower):
            return True

    if (
        c_spk in {"dwayne", "violet"}
        and (c_addr in {"dwayne", "violet"} or any(k in (rel_path or "").lower() for k in ("vi_scenes", "vi_home", "vv2_as1", "cr3_vs")))
        and hits <= {"mom", "mummy", "maa", "dad", "papa", "brother", "sister", "behen", "behan"}
        and not MC_REF_RE.search(raw_lower)
    ):
        return True

    # v2.1.11 FIX: Legal biological sisters ONLY for Linda <-> Liza (NEVER Liza <-> Yazmin who are wives!)
    if {c_spk, c_addr} == {"linda", "liza"} and hits <= {"behen", "behan", "sister", "didi"} and not MC_REF_RE.search(raw_lower):
        return True
    if c_addr == "liza" and hits <= {"behen", "behan", "sister", "didi"} and not MC_REF_RE.search(raw_lower):
        if re.search(r"\blinda\b", clean_lower) and not re.search(r"\btum\s+meri\s+(?:behen|behan|sister|didi)\b", clean_lower):
            return True
    if c_addr == "linda" and hits <= {"behen", "behan", "sister", "didi"} and not MC_REF_RE.search(raw_lower):
        if re.search(r"\bliza\b", clean_lower) and not re.search(r"\btum\s+meri\s+(?:behen|behan|sister|didi)\b", clean_lower):
            return True
    # v2.1.11 FIX: Bob/Linda talking about being Dad/Mom for Sara & Caroline (even in MC's presence)
    if c_spk in {"bob", "linda"} and hits <= {"dad", "papa", "mom", "mummy", "maa"} and not MC_REF_RE.search(raw_lower):
        if re.search(r"\b(?:sara|caroline)\b", clean_lower) and not re.search(r"\b(?:son|beta|mera\s+ladka|hamara\s+ladka|tumhara\s+(?:dad|papa|mom|mummy))\b", clean_lower):
            return True
    # v2.1.11 FIX: Non-household speaker (e.g. Celia) discussing own/husband's parents (bete/beti)
    if c_spk not in {"linda", "bob", "mc", None} and hits <= {"beti", "beta", "bete", "son", "daughter", "mom", "dad", "parents", "family"}:
        if re.search(r"\b(?:hamare|humare|mere|meri|unke)\s+parents\b", clean_lower) and not MC_REF_RE.search(raw_lower) and not _NON_MC_SPEAKER_2ND_PERSON_FAMILY_RE.search(clean_lower):
            return True
    if c_addr in {"zuri", "suri"} and hits <= {"behen", "behan", "sister"} and not MC_REF_RE.search(raw_lower):
        return True

    if c_spk not in {"linda", "bob"} and c_spk not in LANDLORD_DAUGHTERS and hits <= {"mata", "pita"}:
        if not re.search(r"\b(linda|bob|caroline|sara|kiraydar|tenant)\b", clean_lower):
            return True

    # Only reject 2nd-person family references when addressing MC/unknown or explicitly referencing MC
    if _NON_MC_SPEAKER_2ND_PERSON_FAMILY_RE.search(clean_lower):
        if c_addr in ("mc", "unknown") or MC_REF_RE.search(raw_lower):
            return False

    if c_spk in LANDLORD_DAUGHTERS and hits <= CAROLINE_SARA_SIBLING_TERMS and not MC_REF_RE.search(raw_lower):
        if c_addr != "mc":
            return True
    if c_spk not in {"linda", "bob"} and c_spk is not None:
        if hits <= {"papa", "dad", "mom", "mummy", "maa"} and re.search(r"\b(mere|meri|main|mujhe)\b", clean_lower) and not MC_REF_RE.search(raw_lower):
            return True

    stripped = _NAMED_NON_MC_FAMILY_RE.sub(" ", clean_text).lower()
    stripped = _THIRD_PARTY_POSS_FAMILY_RE.sub(" ", stripped)
    if not (set(re.findall(r"[a-z']+", stripped)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
        return True
    if c_spk is not None:
        stripped_own = _THIRD_PARTY_OWN_FAMILY_RE.sub(" ", stripped)
        if not (set(re.findall(r"[a-z']+", stripped_own)) & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})):
            return True
    return False

def scan_canon(
    inner_text: str,
    speaker: str | None,
    rel_path: str = "",
    addressee: str = "unknown",
    is_intimacy: bool = False,
    present_speakers: list[str] | None = None,
    mentioned_characters: list[str] | None = None,
) -> list[str]:
    reasons = []
    c_spk = canonical_character_id(speaker) if speaker else None
    c_addr = canonical_character_id(addressee)
    raw_lower = inner_text.lower()
    clean_text = strip_renpy_tags(inner_text)
    clean_lower = clean_text.lower()

    reasons.extend(check_linda_landlady_to_sara(inner_text, c_spk, rel_path, c_addr))
    reasons.extend(check_daughter_calls_mom_linda(inner_text, c_spk, c_addr))
    reasons.extend(check_daughter_calls_dad_bob(inner_text, c_spk, c_addr))
    reasons.extend(check_chuchi_and_chhaati(inner_text, c_spk, c_addr, present_speakers=present_speakers, mentioned_characters=mentioned_characters))

    # Canon-breaking mis-relations (Linda is Liza's biological sister; Liza & Yazmin are wives/life partners)
    if _LIZA_LINDA_MOTHER_CONFLICT_RE.search(clean_lower):
        reasons.append("canon_relation_conflict:linda_is_liza_sister_not_mother")
    if _YAZMIN_LINDA_SISTER_CONFLICT_RE.search(clean_lower):
        reasons.append("canon_relation_conflict:only_liza_is_linda_sister")
    if {c_spk, c_addr} == {"liza", "yazmin"} and _SISTER_WORD_RE.search(clean_lower):
        # Flag calling each other sister ("tum meri behen ho", "meri behen Yazmin/Liza") while allowing talking about Linda ("Linda tumhari behen")
        if re.search(r"\b(?:tum\s+(?:meri|apni)\s+(?:behen|behan|sister|didi)|meri\s+(?:behen|behan|sister|didi)\s+(?:liza|yazmin)|(?:liza|yazmin)\s+meri\s+(?:behen|behan|sister|didi))\b", clean_lower):
            reasons.append("canon_relation_conflict:liza_yazmin_are_wives_not_sisters")

    # Hard canon overwrite: MC is NEVER Bob's employee (Zuri IS Bob's assistant!)
    if c_spk != "zuri" and c_addr != "zuri" and "zuri" not in clean_lower:
        if _BOB_EMPLOYEE_MC_RE.search(clean_lower):
            reasons.append("role_conflict:bob_employee")

    # F-P0-3: Linda/Bob calling MC 'mera ladka' / 'my boy'
    if c_spk in {"linda", "bob"} and c_addr in ("mc", "unknown") and _PARENT_BOY_TO_MC_RE.search(clean_lower):
        reasons.append("family_marker:mera_ladka_to_mc")

    # Caroline / Sara calling MC 'bro'/'dude' (Story Bible v1.3: first names + tum; casual bro/dude is Chad only)
    if c_spk in LANDLORD_DAUGHTERS and c_addr in ("mc", "unknown") and _DAUGHTER_BRO_TO_MC_RE.search(clean_lower):
        reasons.append("family_marker:bro_to_mc")

    _family_check_words = set(re.findall(r"[a-z']+", clean_lower))
    _basic_family_hits = _family_check_words & (FORBIDDEN_FAMILY_TERMS_MC - {"beta"})
    # v2.1.11: Mommy/mommy allowed for EVERYONE strictly inside intimacy scenes/dialogues!
    if "mommy" in _basic_family_hits:
        if bool(is_intimacy) or is_intimacy_context(text=clean_text, rel_path=rel_path):
            _basic_family_hits = _basic_family_hits - {"mommy"}
    if _basic_family_hits:
        if not _is_legitimate_third_party_family_line(clean_text, clean_lower, raw_lower, c_spk, _basic_family_hits, rel_path, c_addr):
            reasons.append(f"family_marker:{','.join(sorted(_basic_family_hits)[:4])}")

    if ("beta" in _family_check_words or "bete" in _family_check_words or "betaa" in _family_check_words) and not (
        c_spk not in {"linda", "bob", "mc", None}
        and re.search(r"\b(?:hamare|humare|mere|meri|unke)\s+parents\b", clean_lower)
        and not MC_REF_RE.search(raw_lower)
    ):
        if c_spk in MC_SPEAKERS:
            if re.search(r"\bmain\s+(?:iska|uska|inka|unka|linda\s+ka|bob\s+ka)\s+beta\s+(?:hu|hoon)\b", clean_lower):
                reasons.append("mc_self_kinship:beta")
        else:
            _mc_ref_beta = bool(MC_REF_RE.search(raw_lower))
            if speaker_role_for(c_spk).get("addresses_mc", True) and (c_addr in ("mc", "unknown") or _mc_ref_beta):
                _has_simile = bool(re.search(r"\bbete\s+jaise\b|\bapne\s+jaise\b", clean_lower))
                _has_daughters_ref = bool(re.search(r"\b(caroline|sara)\b", clean_lower))
                _is_vocative_beta = bool(_VOCATIVE_BETA_RE.search(clean_lower))
                if not (_has_simile and not re.search(r"\b(beta\s+ho|beta\s+hai|mera\s+beta)\b", clean_lower)):
                    _direct_beta_attr = bool(re.search(r"\b(?:mere\s+bet[ae]|mera\s+beta|hamara\s+beta|humara\s+beta|hamare\s+bete|apna\s+beta|beta\s+ho|beta\s+hai)\b", clean_lower))
                    if _is_vocative_beta or _direct_beta_attr or not _has_daughters_ref:
                        reasons.append("beta_to_mc")

    _lower_no_space = re.sub(r"\s+", " ", clean_lower)
    for phrase in ROLE_CONFLICT_PHRASES:
        if phrase in _lower_no_space:
            if phrase == "apne ghar mein" and c_spk in {"linda", "bob"}:
                continue
            if phrase == "apne ghar mein" and c_spk in MC_SPEAKERS and re.search(r"\b(?:woh|wo|linda|bob|liza|yazmin|uske|unke)\s+apne\s+ghar\s+mein\b", _lower_no_space):
                continue
            if phrase == "apna ghar" and c_spk in MC_SPEAKERS and re.search(r"\bapna\s+ghar\s+(?:kharid|banana|bana|lena|le|lunga|loonga)\b", _lower_no_space):
                continue
            reasons.append(f"role_conflict:{phrase}")
            break

    is_mc_directed = bool(MC_REF_RE.search(raw_lower)) or (c_spk not in MC_SPEAKERS and c_addr == "mc")
    if is_mc_directed:
        _clean_no_poss_rel = re.sub(
            r"\b(?:meri|apni|uski|iski|unki|inki|sara\s+ki|caroline\s+ki)\s+(?:dadi|daadi|nani|dada|daada|nana|chacha|chachi|mama|mami|bua|mausi)\s+(?:ka|ki|ke|ko|ne|se)\b",
            " ",
            clean_lower,
        )
        # V13-M22 FIX: Exempt 3rd-party familial possessives (e.g. "meri dadi ka") from address_term_to_mc
        _clean_no_poss_rel = re.sub(
            r"\b(?:meri|apni|uski|iski)\s+(?:dadi|nani|dada|nana)\b",
            " ",
            _clean_no_poss_rel,
        )
        _addr_words = set(re.findall(r"[a-z']+", _clean_no_poss_rel))
        _addr_hits = set(_addr_words & ADDRESS_TERMS_TO_MC)
        if _LADKI_ATTRIBUTED_TO_MC_RE.search(clean_text):
            _addr_hits.add("ladki")
        if (_family_check_words & {"bacha", "bachha", "bachche", "bacche"}) and not _BACHA_VERB_OR_IDIOM_RE.search(clean_lower):
            if _BACHA_AS_CHILD_TO_MC_RE.search(clean_lower):
                _addr_hits.add("bacha")
        if _addr_hits:
            reasons.append(f"address_term_to_mc:{','.join(sorted(_addr_hits)[:4])}")

    return reasons