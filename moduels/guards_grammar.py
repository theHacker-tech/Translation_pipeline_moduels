"""Tier 3 (Priority 3): Story Bible v1.3 Grammar, Gender & Respect Hierarchy Guard.
[v2.1.4 Forge v1.3:
 - MC -> Bob & Principal: mandatory 'aap' (no tum/tu)
 - MC -> Linda, Liza, Yazmin, Sara, Caroline, Celia, Judy, Lily, Sidra, Isla & peers: mandatory 'tum' (no tu, no aap)
 - MC -> Big Jake / Nightclub Boss / Nightclub Security / Saleswoman / Shopkeeper / Stranger: 'aap' or 'tum' (no tu)
 - Sara / Caroline -> Linda & Bob: mandatory 'aap' (no tum/tu)
 - No Aunty for Liza, Yazmin, Sidra, Isla
 - Self-gender adjective+thi/tha detection & deterministic autofix (MC '(Main bahut khush thi.)' -> 'khush tha')
 - Broken infinitive construction ('Main jaana hai.' -> 'Mujhe jaana hai.')
 - Female speakers restricted to gender-neutral swearing (blocks male street slang including behenchod/bhenchod)
 - Mixed-group ambiguous address flagging (F-19)]"""
import re
from .canon import (
    FEMALE_SPEAKERS,
    HOUSEHOLD_NO_MAAM,
    LANDLORD_DAUGHTERS,
    MALE_SPEAKERS,
    MC_AAP_OR_TUM,
    MC_SPEAKERS,
    MC_STRICT_AAP,
    MC_STRICT_TUM,
    MC_TU_ALLOWED,
    NO_AUNTY_CHARACTERS,
    canonical_character_id,
    speaker_role_for,
)
from .guards_structural import mask_tags, strip_renpy_tags, unmask_tags

_TU_RE    = re.compile(r"\b(tu|tera|teri|tere|tujhe|tujhko|tujhse|tujhpe|tujhpar|tune|tujhme|tujhmein)\b", re.IGNORECASE)
_TUM_RE   = re.compile(r"\b(tum|tumhe|tumhein|tumhara|tumhari|tumhare|tumne|tumse|tumpe|tumpar|tummein)\b", re.IGNORECASE)
_AAP_RE   = re.compile(r"\b(aap|aapko|aapka|aapki|aapke|aapne|aapse|aapmein)\b", re.IGNORECASE)
_REFLEXIVE_APNE_AAP_RE = re.compile(r"\b(?:khud\s+)?apne\s+aap\b", re.IGNORECASE)

# V12-18: Bare tum-tier imperatives that must not be used to MC_STRICT_AAP addressees (Bob, Principal)
_TUM_TIER_IMPERATIVE_RE = re.compile(
    r"\b(batao|suno|dekho|karo|jao|aao|bolo)\b",
    re.IGNORECASE,
)

def _mask_reflexive_aap(text: str) -> str:
    """Prevent reflexive 'apne aap' from triggering formal 'aap' register flags."""
    return _REFLEXIVE_APNE_AAP_RE.sub("apne_khud", text or "")
_AUNTY_RE = re.compile(r"\b(aunty|auntie|aunt)\b", re.IGNORECASE)
_MAAM_RE  = re.compile(r"\b(ma['']?am|madam)\b", re.IGNORECASE)

_TU_OBLIQUE_AUTOFIX = [
    (re.compile(r"\btune\b",     re.I), "tumne"),
    (re.compile(r"\btujhe\b",    re.I), "tumhe"),
    (re.compile(r"\btujhko\b",   re.I), "tumhe"),
    (re.compile(r"\btujhse\b",   re.I), "tumse"),
    (re.compile(r"\btujhpe\b",   re.I), "tumpe"),
    (re.compile(r"\btujhpar\b",  re.I), "tumpar"),
    (re.compile(r"\btujhmein\b", re.I), "tummein"),
    (re.compile(r"\btujhme\b",   re.I), "tummein"),
    (re.compile(r"\btera\b",     re.I), "tumhara"),
    (re.compile(r"\bteri\b",     re.I), "tumhari"),
    (re.compile(r"\btere\b",     re.I), "tumhare"),
]
_TU_TO_AAP_AUTOFIX = [
    (re.compile(r"\btune\b",     re.I), "aapne"),
    (re.compile(r"\btujhe\b",    re.I), "aapko"),
    (re.compile(r"\btujhko\b",   re.I), "aapko"),
    (re.compile(r"\btujhse\b",   re.I), "aapse"),
    (re.compile(r"\btujhpe\b",   re.I), "aap par"),
    (re.compile(r"\btujhpar\b",  re.I), "aap par"),
    (re.compile(r"\btujhmein\b", re.I), "aapmein"),
    (re.compile(r"\btujhme\b",   re.I), "aapmein"),
    (re.compile(r"\btera\b",     re.I), "aapka"),
    (re.compile(r"\bteri\b",     re.I), "aapki"),
    (re.compile(r"\btere\b",     re.I), "aapke"),
]
# FIX micro-1: \\s+ -> \s+ in all four verb-to-register lists
_TU_VERB_TO_TUM_MASC = [
    (re.compile(r"\b(samajhta|karta|bolta|dekhta|sochta|lagta|sakta|chahta|jaanta|rehta|aata|jaata|sunta|maanta|rakhta|deta|leta|puchta|batata|raha|gaya|aaya|hua|baitha|khada|thaka|akela|soya)\s+hai\b", re.I),
     lambda m: m.group(1)[:-1] + "e ho"),
    (re.compile(r"\b(karega|jaayega|jayega|aayega|bolega|dekhega|sochega|samjhega|rahega|dega|lega)\b", re.I),
     lambda m: re.sub(r"ega$", "oge", m.group(1), flags=re.I)),
    (re.compile(r"\bmat\s+kar\b", re.I), "mat karo"),
    (re.compile(r"\bmat\s+bol\b", re.I), "mat bolo"),
    (re.compile(r"\bmat\s+ja\b", re.I), "mat jao"),
    (re.compile(r"\bmat\s+aa\b", re.I), "mat aao"),
]
_TU_VERB_TO_TUM_FEM = [
    (re.compile(r"\b(samajhti|karti|bolti|dekhti|sochti|lagti|sakti|chahti|jaanti|rehti|aati|jaati|sunti|maanti|rakhti|deti|leti|puchti|batati|rahi|gayi|aayi|hui|baithi|khadi|thaki|akeli|soyi)\s+hai\b", re.I),
     r"\1 ho"),
    (re.compile(r"\b(samajhta|karta|bolta|dekhta|sochta|lagta|sakta|chahta|jaanta|rehta|aata|jaata)\s+hai\b", re.I),
     lambda m: m.group(1)[:-1] + "i ho"),
    (re.compile(r"\b(karegi|jaayegi|jayegi|aayegi|bolegi|dekhegi|sochegi|samjhegi|rahegi|degi|legi)\b", re.I),
     lambda m: re.sub(r"egi$", "ogi", m.group(1), flags=re.I)),
    (re.compile(r"\bmat\s+kar\b", re.I), "mat karo"),
    (re.compile(r"\bmat\s+bol\b", re.I), "mat bolo"),
    (re.compile(r"\bmat\s+ja\b", re.I), "mat jao"),
    (re.compile(r"\bmat\s+aa\b", re.I), "mat aao"),
]
_TU_VERB_TO_AAP_MASC = [
    (re.compile(r"\b(samajhta|karta|bolta|dekhta|sochta|lagta|sakta|chahta|jaanta|rehta|aata|jaata|raha|gaya|aaya|hua)\s+hai\b", re.I),
     lambda m: m.group(1)[:-1] + "e hain"),
    (re.compile(r"\b(karega|jaayega|jayega|aayega|bolega|dekhega|sochega|samjhega|rahega)\b", re.I),
     lambda m: re.sub(r"ega$", "enge", m.group(1), flags=re.I)),
]

_SECOND_PERSON_MARKER = re.compile(
    r"\b(tum|tumhe|tumhein|tumhara|tumhari|tumhare|tu|tujhe|tera|teri|tere|"
    r"aap|aapko|aapka|aapki|aapke|aapne|tumse|tujhse)\b",
    re.IGNORECASE,
)
_DIRECT_2P_SUBJECT_RE = re.compile(r"\b(?:tum|aap|tu)\b", re.IGNORECASE)
_AAP_SUBJ_RE = re.compile(r"\baap\b", re.IGNORECASE)
_TU_SUBJ_RE  = re.compile(r"\btu\b", re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(r"[.!?,;:]+|\b(?:jo|ki|aur|lekin|par|magar|kyunki|jab|tab|toh)\b", re.IGNORECASE)
_THIRD_PERSON_SUBJECT_RE = re.compile(
    r"\b(?:woh|wo|unhone|log|dost|parents|papa|mom|maa|dad|ladka|ladki|sab|"
    r"sara|caroline|linda|bob|celia|lily|macy|delilah|zuri|suri|judy|simon|chad|gustav|george|nelly|sidra|isla|jake|charles|dwayne|juliett)\b",
    re.IGNORECASE,
)

_FEM_2P_STRICT_RE = re.compile(
    r"\b("
    r"gayi ho|aayi ho|hui ho|dikhi ho|lagi ho|bani ho|"
    r"sochi ho|samjhi ho|jaani ho|mili ho|padi ho|likhi ho|boli ho|suni ho|dekhi ho|"
    r"karti ho|bolti ho|dekhti ho|sochti ho|lagti ho|sakti ho|chahti ho|jaanti ho|"
    r"rehti ho|karogi|jaogi|aaogi|bologi|dekhogi|kaisi ho|pyaari ho|"
    r"nangi ho|khadi ho|leti ho|soyi ho|akeli ho|thaki ho|geeli ho|gandi ho|"
    r"badi ho|chhoti ho|seedhi ho|pakki ho|sachchi ho|jhoothi ho|achhi ho|buri ho"
    r")\b",
    re.IGNORECASE,
)
_MASC_2P_STRICT_RE = re.compile(
    r"\b("
    r"rahe ho|gaye ho|aaye ho|hue ho|baithe ho|dikhe ho|lage ho|bane ho|"
    r"soche ho|samjhe ho|mile ho|pade ho|likhe ho|bole ho|sune ho|dekhe ho|"
    r"karte ho|bolte ho|dekhte ho|sochte ho|lagte ho|sakte ho|chahte ho|jaante ho|"
    r"rehte ho|karoge|jaoge|aaoge|bologe|dekhoge|kaise ho|pyaare ho|"
    r"nange ho|nanga ho|khade ho|khada ho|lete ho|leta ho|soye ho|soya ho|"
    r"akele ho|akela ho|thake ho|thaka ho|geele ho|geela ho|gande ho|ganda ho|"
    r"bade ho|chhote ho|seedhe ho|pakke ho|sachche ho|jhoote ho|achhe ho|bure ho|"
    r"horny ho gaya tha|geela ho gaya|ready ho gaya"
    r")\b",
    re.IGNORECASE,
)

_FEM_AAP_2P_RE  = re.compile(r"\b(rahi hain|gayi hain|aayi hain|hui hain|karti hain|bolti hain|sochti hain|chahti hain|sakti hain|jaanti hain|kaisi hain|thaki hain|baithi hain|khadi hain)\b", re.I)
_MASC_AAP_2P_RE = re.compile(r"\b(rahe hain|gaye hain|aaye hain|hue hain|karte hain|bolte hain|sochte hain|chahte hain|sakte hain|jaante hain|kaise hain|thake hain|baithe hain|khade hain)\b", re.I)
_FEM_TU_2P_RE   = re.compile(r"\b(rahi hai|gayi hai|aayi hai|hui hai|karti hai|bolti hai|sochti hai|chahti hai|sakti hai|jaanti hai|kaisi hai|thaki hai|baithi hai|khadi hai|(?:lagati|karati|jaati|aati|deti|leti|khelti|peeti|khati|bhaagti|milti|sunti|dekhti)(?:\s+hai|\s*[?!.]|\s*$))", re.I)
_MASC_TU_2P_RE  = re.compile(r"\b(raha hai|gaya hai|aaya hai|hua hai|karta hai|bolta hai|sochta hai|chahta hai|sakta hai|jaanta hai|kaisa hai|thaka hai|baitha hai|khada hai|(?:lagata|karata|jaata|aata|deta|leta|khelta|peeta|khata|bhaagta|milta|sunta|dekhta)(?:\s+hai|\s*[?!.]|\s*$))", re.I)

_FEM_PAST_AMBIG_RE  = re.compile(r"\b(rahi thi|gayi thi|aayi thi|hui thi|baithi thi|karti thi|rahi ho|baithi ho)\b", re.IGNORECASE)
_MASC_PAST_AMBIG_RE = re.compile(r"\b(rahe the|gaye the|aaye the|hue the|baithe the|karte the)\b", re.IGNORECASE)

# B-14 FIX: Expanded 1st-person self-gender patterns covering predicate adjectives (khush/busy/ready/nervous/upset/excited/fine/safe/shocked/happy/angry/free/late/tired)
_PRED_ADJ_PAT = r"(?:khush|udaas|pareshan|naraaz|gussa|theek|thik|busy|ready|free|safe|fine|late|nervous|upset|shocked|surprised|excited|happy|sad|angry|scared|tired|alone|horny|confused|guilty|proud|okay|ok|sure|serious|quiet|calm|yahan|wahan|ghar|andar|bahar)"
_FEMALE_SPK_MASC_1P_RE = re.compile(
    r"\b(?:karta|aata|jaata|bolta|dekhta|sochta|lagta|chahta|sakta|rehta|samajhta|jaanta)\s+(?:hoon|hu)\b"
    r"|\b(?:karunga|jaunga|aaunga|bolunga|dekhunga|sochunga|rahunga|dunga|lunga)\b"
    r"|\braha\s+(?:hoon|hu)\b"
    rf"|\bmain\s+(?:[a-z']+\s+){{0,4}}(?:gaya|aaya|hua|thaka|akela|khada|baitha|leta|soya|raha|{_PRED_ADJ_PAT})\s+tha\b"
    r"|\bmain\s+(?:[a-z']+\s+){0,4}(?:gaya|aaya|hua|thaka|akela|khada|baitha|leta|soya|raha)\s+(?:hoon|hu)\b",
    re.IGNORECASE,
)
_MALE_SPK_FEM_1P_RE = re.compile(
    r"\b(?:karti|aati|jaati|bolti|dekhti|sochti|lagti|chahti|sakti|rehti|samajhti|jaanti)\s+(?:hoon|hu)\b"
    r"|\b(?:karungi|jaungi|aaungi|bolungi|dekhungi|sochungi|rahungi|dungi|lungi)\b"
    r"|\brahi\s+(?:hoon|hu)\b"
    rf"|\bmain\s+(?:[a-z']+\s+){{0,4}}(?:gayi|aayi|hui|thaki|akeli|khadi|baithi|leti|soyi|rahi|{_PRED_ADJ_PAT})\s+thi\b"
    r"|\bmain\s+(?:[a-z']+\s+){0,4}(?:gayi|aayi|hui|thaki|akeli|khadi|baithi|leti|soyi|rahi)\s+(?:hoon|hu)\b",
    re.IGNORECASE,
)

# B-14 & F2-P1-6 FIX: Broken subject-case infinitive ('Main jaana hai.' -> 'Mujhe jaana hai.')
# Guards against English adjective 'main' ('Yahi main cheez jaana hai', 'sabse main baat', 'ek main point')!
# FIX micro-1: \\s* -> \s* in _BROKEN_MAIN_VERB_RE
_BROKEN_MAIN_VERB_RE = re.compile(
    r"(?:^|[.!?,;:(\[]\s*|\b(?:kya|ki|aur|lekin|par|magar|toh|ab|aaj|kal|yaar|bhai|arre|haan|nahi)\s+)"
    r"(main)\s+"
    r"(?!(?:cheez|baat|point|reason|thing|issue|problem|room|door|gate|road|part|focus|goal|plan|cause|topic)\b)"
    r"((?:[a-z']+\s+){0,4}(?:jaana|jana|aana|karna|bolna|dekhna|sona|khana|khaana|peena|lena|dena|milna|padhna|likhna|rukna|nikalna|batana|puchna|samajhna)\s+hai)\b",
    re.IGNORECASE,
)

_FEM_TO_MASC_AUTOFIX = [
    (re.compile(r"\brahi ho\b",   re.I), "rahe ho"),
    (re.compile(r"\bgayi ho\b",   re.I), "gaye ho"),
    (re.compile(r"\baayi ho\b",   re.I), "aaye ho"),
    (re.compile(r"\bhui ho\b",    re.I), "hue ho"),
    (re.compile(r"\bbaithi ho\b", re.I), "baithe ho"),
    (re.compile(r"\bdikhi ho\b",  re.I), "dikhe ho"),
    (re.compile(r"\blagi ho\b",   re.I), "lage ho"),
    (re.compile(r"\bbani ho\b",   re.I), "bane ho"),
    (re.compile(r"\bsochi ho\b",  re.I), "soche ho"),
    (re.compile(r"\bsamjhi ho\b", re.I), "samjhe ho"),
    (re.compile(r"\bmili ho\b",   re.I), "mile ho"),
    (re.compile(r"\bpadi ho\b",   re.I), "pade ho"),
    (re.compile(r"\blikhi ho\b",  re.I), "likhe ho"),
    (re.compile(r"\bboli ho\b",   re.I), "bole ho"),
    (re.compile(r"\bsuni ho\b",   re.I), "sune ho"),
    (re.compile(r"\bdekhi ho\b",  re.I), "dekhe ho"),
    (re.compile(r"\bkarti ho\b",  re.I), "karte ho"),
    (re.compile(r"\bbolti ho\b",  re.I), "bolte ho"),
    (re.compile(r"\bdekhti ho\b", re.I), "dekhte ho"),
    (re.compile(r"\bsochti ho\b", re.I), "sochte ho"),
    (re.compile(r"\blagti ho\b",  re.I), "lagte ho"),
    (re.compile(r"\bsakti ho\b",  re.I), "sakte ho"),
    (re.compile(r"\bchahti ho\b", re.I), "chahte ho"),
    (re.compile(r"\bjaanti ho\b", re.I), "jaante ho"),
    (re.compile(r"\brehti ho\b",  re.I), "rehte ho"),
    (re.compile(r"\bkarogi\b",    re.I), "karoge"),
    (re.compile(r"\bjaogi\b",     re.I), "jaoge"),
    (re.compile(r"\baaogi\b",     re.I), "aaoge"),
    (re.compile(r"\bbologi\b",    re.I), "bologe"),
    (re.compile(r"\bdekhogi\b",   re.I), "dekhoge"),
    (re.compile(r"\bkaisi ho\b",  re.I), "kaise ho"),
    (re.compile(r"\bpyaari ho\b", re.I), "pyaare ho"),
    (re.compile(r"\bnangi ho\b",  re.I), "nange ho"),
    (re.compile(r"\bkhadi ho\b",  re.I), "khade ho"),
    (re.compile(r"\bleti ho\b",   re.I), "lete ho"),
    (re.compile(r"\bsoyi ho\b",   re.I), "soye ho"),
    (re.compile(r"\bakeli ho\b",  re.I), "akele ho"),
    (re.compile(r"\bthaki ho\b",  re.I), "thake ho"),
    (re.compile(r"\bgeeli ho\b",  re.I), "geele ho"),
    (re.compile(r"\bgandi ho\b",  re.I), "gande ho"),
    (re.compile(r"\bbadi ho\b",   re.I), "bade ho"),
    (re.compile(r"\bchhoti ho\b", re.I), "chhote ho"),
    (re.compile(r"\bseedhi ho\b", re.I), "seedhe ho"),
    (re.compile(r"\bpakki ho\b",  re.I), "pakke ho"),
    (re.compile(r"\bsachchi ho\b",re.I), "sachche ho"),
    (re.compile(r"\bjhoothi ho\b",re.I), "jhoote ho"),
    (re.compile(r"\bachhi ho\b",  re.I), "achhe ho"),
    (re.compile(r"\bburi ho\b",   re.I), "bure ho"),
    # B-12 FIX: aap ... hain feminine -> masculine
    (re.compile(r"\bkaisi hain\b",  re.I), "kaise hain"),
    (re.compile(r"\brahi hain\b",   re.I), "rahe hain"),
    (re.compile(r"\bgayi hain\b",   re.I), "gaye hain"),
    (re.compile(r"\baayi hain\b",   re.I), "aaye hain"),
    (re.compile(r"\bhui hain\b",    re.I), "hue hain"),
    (re.compile(r"\bkarti hain\b",  re.I), "karte hain"),
    (re.compile(r"\bbolti hain\b",  re.I), "bolte hain"),
    (re.compile(r"\bsochti hain\b", re.I), "sochte hain"),
    (re.compile(r"\bchahti hain\b", re.I), "chahte hain"),
    (re.compile(r"\bsakti hain\b",  re.I), "sakte hain"),
    (re.compile(r"\bjaanti hain\b", re.I), "jaanti hain"),
    (re.compile(r"\bthaki hain\b",  re.I), "thake hain"),
    (re.compile(r"\bbaithi hain\b", re.I), "baithe hain"),
    (re.compile(r"\bkhadi hain\b",  re.I), "khade hain"),
]

_MASC_TO_FEM_AUTOFIX = [
    (re.compile(r"\brahe ho\b",           re.I), "rahi ho"),
    (re.compile(r"\bgaye ho\b",           re.I), "gayi ho"),
    (re.compile(r"\baaye ho\b",           re.I), "aayi ho"),
    (re.compile(r"\bhue ho\b",            re.I), "hui ho"),
    (re.compile(r"\bbaithe ho\b",         re.I), "baithi ho"),
    (re.compile(r"\bdikhe ho\b",          re.I), "dikhi ho"),
    (re.compile(r"\blage ho\b",           re.I), "lagi ho"),
    (re.compile(r"\bbane ho\b",           re.I), "bani ho"),
    (re.compile(r"\bsoche ho\b",          re.I), "sochi ho"),
    (re.compile(r"\bsamjhe ho\b",         re.I), "samjhi ho"),
    (re.compile(r"\bmile ho\b",           re.I), "mili ho"),
    (re.compile(r"\bpade ho\b",           re.I), "padi ho"),
    (re.compile(r"\blikhe ho\b",          re.I), "likhi ho"),
    (re.compile(r"\bbole ho\b",           re.I), "boli ho"),
    (re.compile(r"\bsune ho\b",           re.I), "suni ho"),
    (re.compile(r"\bdekhe ho\b",          re.I), "dekhi ho"),
    (re.compile(r"\bkarte ho\b",          re.I), "karti ho"),
    (re.compile(r"\bbolte ho\b",          re.I), "bolti ho"),
    (re.compile(r"\bdekhte ho\b",         re.I), "dekhti ho"),
    (re.compile(r"\bsochte ho\b",         re.I), "sochti ho"),
    (re.compile(r"\blagte ho\b",          re.I), "lagti ho"),
    (re.compile(r"\bsakte ho\b",          re.I), "sakti ho"),
    (re.compile(r"\bchahte ho\b",         re.I), "chahti ho"),
    (re.compile(r"\bjaante ho\b",         re.I), "jaanti ho"),
    (re.compile(r"\brehte ho\b",          re.I), "rehti ho"),
    (re.compile(r"\bkaroge\b",            re.I), "karogi"),
    (re.compile(r"\bjaoge\b",             re.I), "jaogi"),
    (re.compile(r"\baaoge\b",             re.I), "aaogi"),
    (re.compile(r"\bbologe\b",            re.I), "bologi"),
    (re.compile(r"\bdekhoge\b",           re.I), "dekhogi"),
    (re.compile(r"\bkaise ho\b",          re.I), "kaisi ho"),
    (re.compile(r"\bpyaare ho\b",         re.I), "pyaari ho"),
    (re.compile(r"\bnange ho\b",          re.I), "nangi ho"),
    (re.compile(r"\bnanga ho\b",          re.I), "nangi ho"),
    (re.compile(r"\bkhade ho\b",          re.I), "khadi ho"),
    (re.compile(r"\bkhada ho\b",          re.I), "khadi ho"),
    (re.compile(r"\blete ho\b",           re.I), "leti ho"),
    (re.compile(r"\bleta ho\b",           re.I), "leti ho"),
    (re.compile(r"\bsoye ho\b",           re.I), "soyi ho"),
    (re.compile(r"\bsoya ho\b",           re.I), "soyi ho"),
    (re.compile(r"\bakele ho\b",          re.I), "akeli ho"),
    (re.compile(r"\bakela ho\b",          re.I), "akeli ho"),
    (re.compile(r"\bthake ho\b",          re.I), "thaki ho"),
    (re.compile(r"\bthaka ho\b",          re.I), "thaki ho"),
    (re.compile(r"\bgeele ho\b",          re.I), "geeli ho"),
    (re.compile(r"\bgeela ho\b",          re.I), "geeli ho"),
    (re.compile(r"\bgeela ho gaya\b",     re.I), "geeli ho gayi"),
    (re.compile(r"\bready ho gaya\b",     re.I), "ready ho gayi"),
    (re.compile(r"\bgande ho\b",          re.I), "gandi ho"),
    (re.compile(r"\bganda ho\b",          re.I), "gandi ho"),
    (re.compile(r"\bbade ho\b",           re.I), "badi ho"),
    (re.compile(r"\bchhote ho\b",         re.I), "chhoti ho"),
    (re.compile(r"\bseedhe ho\b",         re.I), "seedhi ho"),
    (re.compile(r"\bpakke ho\b",          re.I), "pakki ho"),
    (re.compile(r"\bsachche ho\b",        re.I), "sachchi ho"),
    (re.compile(r"\bjhoote ho\b",         re.I), "jhoothi ho"),
    (re.compile(r"\bachhe ho\b",          re.I), "achhi ho"),
    (re.compile(r"\bbure ho\b",           re.I), "buri ho"),
    (re.compile(r"\bhorny ho gaya tha\b", re.I), "horny ho gayi thi"),
    # B-12 FIX: aap ... hain masculine -> feminine
    (re.compile(r"\bkaise hain\b",  re.I), "kaisi hain"),
    (re.compile(r"\brahe hain\b",   re.I), "rahi hain"),
    (re.compile(r"\bgaye hain\b",   re.I), "gayi hain"),
    (re.compile(r"\baaye hain\b",   re.I), "aayi hain"),
    (re.compile(r"\bhue hain\b",    re.I), "hui hain"),
    (re.compile(r"\bkarte hain\b",  re.I), "karti hain"),
    (re.compile(r"\bbolte hain\b",  re.I), "bolti hain"),
    (re.compile(r"\bsochte hain\b", re.I), "sochti hain"),
    (re.compile(r"\bchahte hain\b", re.I), "chahti hain"),
    (re.compile(r"\bsakte hain\b",  re.I), "sakti hain"),
    (re.compile(r"\bjaante hain\b", re.I), "jaanti hain"),
    (re.compile(r"\bthake hain\b",  re.I), "thaki hain"),
    (re.compile(r"\bbaithe hain\b", re.I), "baithi hain"),
    (re.compile(r"\bkhade hain\b",  re.I), "khadi hain"),
]

_FIRST_PERSON_PLURAL_LETS_RE = re.compile(
    r"\b(?:yeh|ye)\s+(?:sab|plan|kaam|baat|scene|game|roleplay)\s+(?:\w+\s+){0,2}(?:khatam|shuru|start|try|check|fix|sort)\s+karte\s+hain\b",
    re.I,
)
_NON_MC_HONORIFIC_TO_MC_RE = re.compile(
    r"(?:\b(?:inhone|unhone)\b"
    r"|\b(?:woh|wo|\[player_name\])\s+(?:\w+\s+){0,6}(?:wale\s+hain|rahe\s+hain|gaye\s+hain|aaye\s+hain|karte\s+hain|sakte\s+hain|chahte\s+hain|jaante\s+hain)\b"
    r"|\b(?:yeh|ye)\s+(?:\w+\s+){0,4}(?:wale\s+hain|rahe\s+hain|gaye\s+hain|aaye\s+hain|sakte\s+hain|chahte\s+hain|jaante\s+hain)\b"
    r"|\b(?:inke|inki|inka)\s+(?:lund|cock|dick|haath|badan|body|sa?th|paas|room|kamre)\b)",
    re.I,
)
_MC_HONORIFIC_DIRECT_TUM_WOMAN_RE = re.compile(
    r"(?:\b(?:inke|inki|inka|unke|unki|unka)\s+(?:paanv|panv|pao|paon|pair\w*|pairo|ediyon|gaand|gand|ass|butt|cheeks|badan|body|muh|boobs|tits|pussy|kamar|hoth|lips|thighs|chin|aankh\w*|baal\w*|room|kamra|kamre|bed|ghar)\b"
    r"|\b(?:liza|yazmin|linda|sara|caroline|ma['']?am|woh|wo|yeh|ye)\s+(?:\w+\s+){0,8}(?:wali\s+hain|rahi\s+hain|karti\s+hain|chahti\s+hain|gayi\s+hain|aayi\s+hain|so\s+rahi\s+hain|jaag\s+gayi\s+hain|karengi|bolengi|aayengi|jayengi|dengi|lengi|rakhengi|hongi)\b"
    r"|\b(?:rakhna|karna|jaana|bolna|khelna|sona|dena|lena)\s+chahti\s+hain\b)",
    re.I,
)
_MC_HONORIFIC_COMITATIVE_RE = re.compile(
    r"\b(?:inke|unke)\s+(?:sa?th|paas|upar|niche)\b",
    re.I,
)
_PLURAL_BODY_PART_RE = re.compile(
    r"\b(?:cheeks|boobs|tits|thighs|lips|hoth|pair|pairo|pairon|paanv|panv|ediyon|soles|toes|legs|feet|eyes|aankh\w*|baal\w*|nipples|buttocks|curves|breasts)\b",
    re.I,
)

_ERGATIVE_SUBJ_RE = re.compile(r"\b(?:isne|usne|maine|tumne|unhone|inhone)\b", re.I)
_INTRANSITIVE_GAYA_RE = re.compile(
    r"\b(?:ruk|aa|jaa?|chala|chali|so|baith|khada|khadi|gir|bhaag|nikal|uth|pohonch|pahunch|darr?|thak|mar|ro|hans|has|jaag|let|phas|bach|bheeg)\s+(?:kyun?\s+|nahi\s+|hi\s+|toh\s+)?(?:gaya|gayi|gaye)\b",
    re.I,
)
_MAIN_MISSING_NE_RE = re.compile(
    r"(?:\bmain\b(?![\s,]*ne\b)(?:\s+[a-z']+){0,7}\s+"
    r"(?:kaat|tod|chhod|pakad|dekh|sun|samajh|khol|daal|bhej|bula|puchh?|bata|likh|padh|kha|pee|pehen|utaar|rok|bol|kar|keh|de|le|cum)\s+"
    r"(?:liya|diya|kiya|liye|diye|kiye)\b"
    r"|\bmain\b(?![\s,]*ne\b)(?:\s+[a-z']+){0,6}\s+(?:dekha|suna|bola|kiya|khaya|piya|bheja|likha|padha)\s+tha\b)",
    re.I,
)

# B-15 LOCKED: Female speakers restricted to gender-neutral swearing (fuck, shit, damn, bakwas, kamina, harami);
# male street slang (including BOTH behenchod & bhenchod) is blocked for female speakers!
_FEMALE_MALE_SLANG_RE = re.compile(
    r"\b(?:saala|saale|saali|sala|behenchod|bhenchod|madarchod|chutiya|bkl|bsdk|bhosdike|laude)\b",
    re.I,
)
_MALE_FEM_EXCLAMATION_RE = re.compile(
    r"(?:^\s*\(?\s*haaye\b|\bhaaye\s*\?)",
    re.I,
)

def _preserve_case_sub(pat: re.Pattern, repl: str, text: str) -> str:
    def _fn(m: re.Match) -> str:
        src = m.group(0)
        if src.isupper():
            return repl.upper()
        if src[0].isupper():
            return repl[0].upper() + repl[1:]
        return repl
    return pat.sub(_fn, text)

# Explicitly whitelisted speakers allowed to use 'tu' to MC (EMPTY by default — zero bypass!)
NON_MC_TU_TO_MC_ALLOWED: set[str] = set()

def _heal_tu_in_clauses(text: str, mode: str = "tum_masc") -> str:
    """Clause-scoped healer replacing tu/oblique pronouns and tu-conjugated verbs cleanly without touching 3rd-person clauses."""
    parts = re.split(r"([.!?,;:]+)", text)
    out = []
    obl_rules = _TU_TO_AAP_AUTOFIX if mode == "aap_masc" else _TU_OBLIQUE_AUTOFIX
    subj_repl = "aap" if mode == "aap_masc" else "tum"
    verb_rules = (
        _TU_VERB_TO_AAP_MASC if mode == "aap_masc"
        else (_TU_VERB_TO_TUM_FEM if mode == "tum_fem" else _TU_VERB_TO_TUM_MASC)
    )
    for seg in parts:
        if not seg or re.fullmatch(r"[.!?,;:]+", seg):
            out.append(seg)
            continue
        mod = seg
        for pat, repl in obl_rules:
            mod = _preserve_case_sub(pat, repl, mod)
        if _TU_SUBJ_RE.search(mod):
            mod = _preserve_case_sub(re.compile(r"\btu\b", re.I), subj_repl, mod)
            for vpat, vrepl in verb_rules:
                mod = vpat.sub(vrepl, mod)
            if not _THIRD_PERSON_SUBJECT_RE.search(mod):
                if mode == "aap_masc":
                    mod = re.sub(r"\bhai\b(?=\s*[?!.]*\s*$)", "hain", mod, flags=re.I)
                else:
                    mod = re.sub(r"\bhai\b(?=\s*[?!.]*\s*$)", "ho", mod, flags=re.I)
        elif _TU_RE.search(seg) and mode != "aap_masc":
            mod = re.sub(r"\bmat\s+kar\b", "mat karo", mod, flags=re.I)
        out.append(mod)
    return "".join(out)

def check_tu_to_mc(inner_text: str, speaker: str | None, addressee: str = "mc") -> list[str]:
    """Zero-bypass tu_to_mc enforcement: NO character may use tu/tera/tujhe/connected verbs to MC
    regardless of anger, affection, teasing, or emotion unless explicitly whitelisted (v2.1.11)."""
    if not inner_text or not speaker:
        return []
    c_spk = canonical_character_id(speaker)
    if c_spk in MC_SPEAKERS or c_spk in NON_MC_TU_TO_MC_ALLOWED:
        return []
    if not speaker_role_for(c_spk).get("addresses_mc", True):
        return []
    c_addr = canonical_character_id(addressee)
    if c_addr not in ("mc", "unknown") and not re.search(r"\[player_name\]", inner_text, re.I):
        return []
    if _TU_RE.search(strip_renpy_tags(inner_text)):
        return ["tu_to_mc"]
    return []

_SPANISH_LYRIC_RE = re.compile(r"\b(?:despacito|quiero\s+respirar|cuello)\b", re.IGNORECASE)

def autofix_missing_ergative_ne(inner_text: str, speaker: str | None = None) -> tuple[str, bool]:
    """Deterministically heal missing ergative 'ne' on transitive past clauses ('Main kya kar diya' -> 'Maine kya kar diya')."""
    if not inner_text:
        return inner_text, False
    clean_low = strip_renpy_tags(inner_text).lower()
    if not _MAIN_MISSING_NE_RE.search(clean_low):
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    parts = re.split(r"([.!?,;:]+)", res)
    rebuilt = []
    for seg in parts:
        if not seg or re.fullmatch(r"[.!?,;:]+", seg):
            rebuilt.append(seg)
            continue
        seg_low = seg.lower()
        if _MAIN_MISSING_NE_RE.search(seg_low) and not re.search(r"\b(?:hoon|hu|ho|raha|rahi|sakta|sakti|karunga|karungi|jaunga|jaungi)\b", seg_low):
            seg = re.sub(
                r"\b(main)\b(?![\s,]*ne\b)",
                lambda m: "MAINE" if m.group(1).isupper() else ("Maine" if m.group(1)[0].isupper() else "maine"),
                seg,
                count=1,
                flags=re.IGNORECASE,
            )
        rebuilt.append(seg)
    res = unmask_tags("".join(rebuilt), br, bc)
    return res, (res != inner_text)

def autofix_tu_to_mc(inner_text: str, speaker: str | None, addressee: str = "mc") -> tuple[str, bool]:
    if _SPANISH_LYRIC_RE.search(strip_renpy_tags(inner_text)):
        return inner_text, False
    if not check_tu_to_mc(inner_text, speaker, addressee):
        return inner_text, False
    result, brackets, braces = mask_tags(inner_text)
    result = _heal_tu_in_clauses(result, mode="tum_masc")
    result = unmask_tags(result, brackets, braces)
    return result, (result != inner_text)

def autofix_mc_tu_register(inner_text: str, speaker: str | None, addressee: str = "unknown") -> tuple[str, bool]:
    """Zero-API deterministic healer fixing MC's accidental tu/tera/tujhe/tu-verbs into tum/aap (v2.1.11)."""
    if not inner_text or canonical_character_id(speaker) not in MC_SPEAKERS:
        return inner_text, False
    addr = canonical_character_id(addressee)
    if addr in ("mc", "unknown") or addr in MC_TU_ALLOWED:
        return inner_text, False
    if not _TU_RE.search(strip_renpy_tags(inner_text)):
        return inner_text, False
    result, brackets, braces = mask_tags(inner_text)
    if addr in MC_STRICT_AAP:
        mode = "aap_masc"
    elif addr in FEMALE_SPEAKERS:
        mode = "tum_fem"
    else:
        mode = "tum_masc"
    result = _heal_tu_in_clauses(result, mode=mode)
    result = unmask_tags(result, brackets, braces)
    return result, (result != inner_text)

def autofix_broken_verb(inner_text: str) -> tuple[str, bool]:
    """Deterministically fix 'Main jaana hai.' -> 'Mujhe jaana hai.' with tag masking."""
    clean_low = strip_renpy_tags(inner_text).lower()
    if not _BROKEN_MAIN_VERB_RE.search(clean_low):
        return inner_text, False
    result, br, bc = mask_tags(inner_text)
    def _sub(m: re.Match) -> str:
        full = m.group(0)
        lead = m.group(1)
        prefix = full[: m.start(1) - m.start(0)]
        repl_lead = "MUJHE" if lead.isupper() else ("Mujhe" if lead[0].isupper() else "mujhe")
        return f"{prefix}{repl_lead} {m.group(2)}"
    result = _BROKEN_MAIN_VERB_RE.sub(_sub, result)
    result = unmask_tags(result, br, bc)
    return result, (result != inner_text)

def autofix_self_gender(inner_text: str, speaker: str | None) -> tuple[str, bool]:
    """Safely auto-fix unambiguous 1st-person gender slips (e.g. MC 'Main kal aayi thi.' -> 'Main kal aaya tha.',
    MC '(Main bahut khush thi.)' -> '(Main bahut khush tha.)')."""
    if not inner_text or not speaker:
        return inner_text, False
    c_spk = canonical_character_id(speaker)
    clean_low = strip_renpy_tags(inner_text).lower()
    if _THIRD_PERSON_SUBJECT_RE.search(clean_low):
        return inner_text, False
    result, br, bc = mask_tags(inner_text)
    if c_spk in MALE_SPEAKERS and _MALE_SPK_FEM_1P_RE.search(clean_low):
        subs = [
            (re.compile(r"\baayi\s+thi\b", re.I), "aaya tha"),
            (re.compile(r"\bgayi\s+thi\b", re.I), "gaya tha"),
            (re.compile(r"\bhui\s+thi\b", re.I), "hua tha"),
            (re.compile(r"\brahi\s+thi\b", re.I), "raha tha"),
            (re.compile(r"\bthaki\s+thi\b", re.I), "thaka tha"),
            (re.compile(r"\bakeli\s+thi\b", re.I), "akela tha"),
            (re.compile(r"\bkhadi\s+thi\b", re.I), "khada tha"),
            (re.compile(r"\bbaithi\s+thi\b", re.I), "baitha tha"),
            (re.compile(rf"\b({_PRED_ADJ_PAT})\s+thi\b", re.I), r"\1 tha"),
        ]
        for pat, repl in subs:
            result = pat.sub(repl, result)
    elif c_spk in FEMALE_SPEAKERS and _FEMALE_SPK_MASC_1P_RE.search(clean_low):
        subs = [
            (re.compile(r"\baaya\s+tha\b", re.I), "aayi thi"),
            (re.compile(r"\bgaya\s+tha\b", re.I), "gayi thi"),
            (re.compile(r"\bhua\s+tha\b", re.I), "hui thi"),
            (re.compile(r"\braha\s+tha\b", re.I), "rahi thi"),
            (re.compile(r"\bthaka\s+tha\b", re.I), "thaki thi"),
            (re.compile(r"\bakela\s+tha\b", re.I), "akeli thi"),
            (re.compile(r"\bkhada\s+tha\b", re.I), "khadi thi"),
            (re.compile(r"\bbaitha\s+tha\b", re.I), "baithi thi"),
            (re.compile(rf"\b({_PRED_ADJ_PAT})\s+tha\b", re.I), r"\1 thi"),
        ]
        for pat, repl in subs:
            result = pat.sub(repl, result)
    result = unmask_tags(result, br, bc)
    return result, (result != inner_text)

_FEM_NOUN_HUI_THI_RE = re.compile(
    r"\b(?:intimacy|baat|baatein|mulakaat|mulaqat|galti|shuru|shuruat|khatam|fight|ladai|koshish|problem|feelings|chemistry|tension|chot|baarish|subah|raat|shaam|der|session)\s+(?:hi\s+)?hui\s+thi\b",
    re.IGNORECASE,
)
_MIXED_GROUP_2P_RE = re.compile(
    r"\b(?:tum|aap)\s+(?:aur|and)\s+[A-Z][a-z]+\b|\b[A-Z][a-z]+\s+(?:aur|and)\s+(?:tum|aap)\b|\b(?:tum|aap)\s+dono\b",
    re.IGNORECASE,
)
_SPEAKER_1P_CLAUSE_RE = re.compile(r"\b(?:main|maine)\b", re.IGNORECASE)

# V12-06 FIX: Require SOV ordering — subject must precede verb in clause (sm.start() < vm.start())
def _clause_has_direct_2p_match(clean: str, subj_re: re.Pattern, verb_re: re.Pattern) -> bool:
    for clause in _CLAUSE_SPLIT_RE.split(clean):
        vm = verb_re.search(clause)
        if not vm:
            continue
        sm = subj_re.search(clause)
        if not sm:
            continue
        # SOV order: subject position must precede verb position
        if sm.start() >= vm.start():
            continue
        if _THIRD_PERSON_SUBJECT_RE.search(clause):
            continue
        if _FEM_NOUN_HUI_THI_RE.search(clause):
            continue
        if _MIXED_GROUP_2P_RE.search(clause):
            continue
        if _SPEAKER_1P_CLAUSE_RE.search(clause) and re.search(r"\b(?:hu|hoon)\b", clause, re.I):
            continue
        return True
    return False

def check_addressee_gender(inner_text: str, speaker: str | None, addressee: str = "mc") -> list[str]:
    if not inner_text or not speaker:
        return []
    clean = strip_renpy_tags(inner_text)
    if not _SECOND_PERSON_MARKER.search(clean):
        return []
    if _MIXED_GROUP_2P_RE.search(clean):
        return []
    sp = canonical_character_id(speaker)
    addr = canonical_character_id(addressee)

    if addr in FEMALE_SPEAKERS:
        if (
            _MASC_2P_STRICT_RE.search(clean)
            or _clause_has_direct_2p_match(clean, _DIRECT_2P_SUBJECT_RE, _MASC_PAST_AMBIG_RE)
            or _clause_has_direct_2p_match(clean, _AAP_SUBJ_RE, _MASC_AAP_2P_RE)
            or _clause_has_direct_2p_match(clean, _TU_SUBJ_RE, _MASC_TU_2P_RE)
        ):
            return ["wrong_addressee_gender_agreement:masc_to_female"]
        return []

    if addr in MALE_SPEAKERS or (sp not in MC_SPEAKERS and addr == "unknown"):
        clean_no_fem_noun = _FEM_NOUN_HUI_THI_RE.sub(" ", clean)
        if (
            _FEM_2P_STRICT_RE.search(clean_no_fem_noun)
            or _clause_has_direct_2p_match(clean_no_fem_noun, _DIRECT_2P_SUBJECT_RE, _FEM_PAST_AMBIG_RE)
            or _clause_has_direct_2p_match(clean_no_fem_noun, _AAP_SUBJ_RE, _FEM_AAP_2P_RE)
            or _clause_has_direct_2p_match(clean_no_fem_noun, _TU_SUBJ_RE, _FEM_TU_2P_RE)
        ):
            return ["wrong_addressee_gender_agreement:fem_to_male"]
    return []

def autofix_addressee_gender(inner_text: str, speaker: str | None, addressee: str = "mc") -> tuple[str, bool]:
    flags = check_addressee_gender(inner_text, speaker, addressee)
    if not flags:
        return inner_text, False
    rules = _MASC_TO_FEM_AUTOFIX if "wrong_addressee_gender_agreement:masc_to_female" in flags else _FEM_TO_MASC_AUTOFIX
    result, brackets, braces = mask_tags(inner_text)
    parts = re.split(r"([.!?,;:]+)", result)
    rebuilt = []
    for seg in parts:
        if not seg or re.fullmatch(r"[.!?,;:]+", seg):
            rebuilt.append(seg)
            continue
        if _THIRD_PERSON_SUBJECT_RE.search(seg) and not _DIRECT_2P_SUBJECT_RE.search(seg):
            rebuilt.append(seg)
            continue
        mod = seg
        for pat, repl in rules:
            mod = _preserve_case_sub(pat, repl, mod)
        rebuilt.append(mod)
    result = unmask_tags("".join(rebuilt), brackets, braces)
    return result, (result != inner_text)

def check_daughter_parent_register(inner_text: str, speaker: str | None, addressee: str = "unknown") -> list[str]:
    """Story Bible v1.3: Sara & Caroline MUST use 'aap' (never tum/tu) with BOTH Linda (Mom) and Bob (Dad/Papa)."""
    if not inner_text or not speaker:
        return []
    c_spk = canonical_character_id(speaker)
    c_addr = canonical_character_id(addressee)
    if c_spk in LANDLORD_DAUGHTERS and c_addr in {"linda", "bob"}:
        clean = strip_renpy_tags(inner_text)
        if _TUM_RE.search(clean) or _TU_RE.search(clean):
            return [f"daughter_register_to_parent:{c_addr}_must_use_aap"]
    return []

def check_mc_register(
    inner_text: str,
    speaker: str | None,
    addressee: str = "unknown",
    rel_path: str = "",
    scene_speakers: list[str] | None = None,
    multi_addressees: list[str] | None = None,
) -> list[str]:
    if not inner_text or canonical_character_id(speaker) not in MC_SPEAKERS:
        return []
    clean = strip_renpy_tags(inner_text)
    flags = []
    addr = canonical_character_id(addressee)
    sc_spks = {canonical_character_id(x) for x in (scene_speakers or [])}
    rp_low = (rel_path or "").lower()

    # B-12 FIX: No Aunty for Liza, Yazmin, Sidra, Isla
    if addr in NO_AUNTY_CHARACTERS or (sc_spks & NO_AUNTY_CHARACTERS) or re.search(r"\b(liza|lisa|yazmin|jazmin|sidra|cider|isla)\b", clean, re.I):
        if _AUNTY_RE.search(clean):
            flags.append("aunty_to_elder")

    if _MAAM_RE.search(clean):
        in_school_ctx = (
            addr in {"celia", "judy", "principal"}
            or bool(sc_spks & {"celia", "judy", "principal"})
            or bool(re.search(r"\b(celia|judy|teacher|school|classroom|clinic)\b", rp_low + " " + clean, re.I))
        )
        in_household_ctx = (
            addr in HOUSEHOLD_NO_MAAM
            or bool(sc_spks & HOUSEHOLD_NO_MAAM)
            or bool(re.search(r"(?:liza|yazmin|linda|a_home|lir1|li_ns|li_r2|mlr|sara|caroline)", rp_low + " " + clean, re.I))
        )
        if in_household_ctx and not in_school_ctx:
            flags.append("maam_for_household_woman")

    clean_no_refl = _mask_reflexive_aap(clean)
    is_single_greeting = bool(re.match(r"^\s*(?:hi+|hey+|hello)\s+[A-Z][a-z]+\b", clean))
    is_contact_list = bool(re.search(r"\bcontacts\b", clean, re.I) and clean.count("...") >= 2)

    has_mixed_group_pronouns = bool(_AAP_RE.search(clean_no_refl) and _TUM_RE.search(clean) and re.search(r"\b(dono|sab|both)\b", clean, re.I))
    if has_mixed_group_pronouns:
        flags.append("ambiguous_group_address")
    elif multi_addressees and len(multi_addressees) >= 2 and not is_single_greeting and not is_contact_list:
        regs = {speaker_role_for(m)["mc_register_to"] for m in multi_addressees}
        if len(regs) > 1:
            flags.append("ambiguous_group_address")

    if addr == "mc":
        return flags
    if addr in MC_STRICT_AAP:
        # V12-18: also catch bare tum-tier imperatives (batao/suno/dekho/karo/jao/aao/bolo) to strict-aap addressees
        if _TUM_RE.search(clean) or _TU_RE.search(clean) or _TUM_TIER_IMPERATIVE_RE.search(clean):
            flags.append(f"mc_register_to_{addr}:must_use_aap")
    elif addr in MC_AAP_OR_TUM:
        if _TU_RE.search(clean):
            flags.append(f"mc_register_to_{addr}:no_tu")
    elif addr in MC_TU_ALLOWED:
        if _AAP_RE.search(clean_no_refl):
            flags.append(f"mc_register_to_{addr}:no_aap")
    elif addr in MC_STRICT_TUM:
        if _AAP_RE.search(clean_no_refl):
            flags.append(f"mc_register_to_{addr}:must_use_tum_not_aap")
        if _TU_RE.search(clean):
            flags.append(f"mc_register_to_{addr}:must_use_tum_not_tu")
    return flags


_MC_HONORIFIC_3P_BODY_SUBS = [
    (re.compile(r"\b(inke)\s+(pair\w*|pairo|ediyon|gaand|gand|ass|butt|badan|body|muh|boobs|tits|pussy|kamar|hoth|lips|thighs|chin|aankh\w*|baal\w*|room|kamra|kamre|bed|ghar)\b", re.I), ("iske",)),
    (re.compile(r"\b(inki)\s+(gaand|gand|ass|butt|badan|body|pussy|kamar|thighs|aankh\w*)\b", re.I), ("iski",)),
    (re.compile(r"\b(inka)\s+(badan|body|muh|room|kamra|bed|ghar)\b", re.I), ("iska",)),
    (re.compile(r"\b(unke)\s+(pair\w*|pairo|ediyon|gaand|gand|ass|butt|badan|body|muh|boobs|tits|pussy|kamar|hoth|lips|thighs|chin|aankh\w*|baal\w*|room|kamra|kamre|bed|ghar)\b", re.I), ("uske",)),
    (re.compile(r"\b(unki)\s+(gaand|gand|ass|butt|badan|body|pussy|kamar|thighs|aankh\w*)\b", re.I), ("uski",)),
    (re.compile(r"\b(unka)\s+(badan|body|muh|room|kamra|bed|ghar)\b", re.I), ("uska",)),
]

def autofix_mc_honorific_3p(inner_text: str, speaker: str | None, addressee: str = "unknown", scene_speakers: list[str] | None = None) -> tuple[str, bool]:
    """Zero-API deterministic healer fixing MC's formal `Inke pair` -> `Iske pair` / `Unka room` -> `Iska room`
    for a single tum-tier household woman (skipped when 2+ women or Bob/Dad/Principal/parents are referenced)."""
    if not inner_text or canonical_character_id(speaker) not in MC_SPEAKERS:
        return inner_text, False
    clean_low = strip_renpy_tags(inner_text).lower()
    if re.search(r"\b(bob|dad|principal|judy|tumhari\s+mom|tumhare\s+papa|dono|parents|gustav)\b", clean_low):
        return inner_text, False
    sc_spks = {canonical_character_id(x) for x in (scene_speakers or [])}
    addr = canonical_character_id(addressee)
    if len(sc_spks & HOUSEHOLD_NO_MAAM) >= 2:
        return inner_text, False
    if not ((sc_spks & HOUSEHOLD_NO_MAAM) or addr in HOUSEHOLD_NO_MAAM or re.search(r"\b(liza|yazmin|linda|sara|caroline)\b", clean_low)):
        return inner_text, False
    result, br, bc = mask_tags(inner_text)
    for pat, (repl_pron,) in _MC_HONORIFIC_3P_BODY_SUBS:
        def _rep(m: re.Match, rp=repl_pron) -> str:
            src = m.group(1)
            out_p = rp.upper() if src.isupper() else (rp[0].upper() + rp[1:] if src[0].isupper() else rp)
            return f"{out_p} {m.group(2)}"
        result = pat.sub(_rep, result)
    result = unmask_tags(result, br, bc)
    return result, (result != inner_text)

def check_third_person_honorifics(
    inner_text: str,
    speaker: str | None,
    addressee: str = "unknown",
    scene_speakers: list[str] | None = None,
    rel_path: str = "",
) -> list[str]:
    if not inner_text or not speaker:
        return []
    sp = canonical_character_id(speaker)
    clean_low = strip_renpy_tags(inner_text).lower()
    sc_spks = {canonical_character_id(x) for x in (scene_speakers or [])}
    addr = canonical_character_id(addressee)

    if sp not in MC_SPEAKERS:
        if _FIRST_PERSON_PLURAL_LETS_RE.search(clean_low):
            return []
        if re.search(r"\bhum(?:\s+sab|\s+dono|\s+log)?\b", clean_low):
            return []
        if sp == "zuri" and (
            "bob" in sc_spks
            or "boss" in clean_low
            or "misaal" in clean_low
            or "office" in clean_low
            or "bob_work" in (rel_path or "").lower()
            or "zv2" in (rel_path or "").lower()
        ):
            return []
        # V12-07 FIX: Expanded has_other list with chemicals|hormones|emotions|feelings|thoughts|aurtein
        has_other = bool(re.search(
            r"\b(bob|dad|principal|parents|maa|papa|mom|celia|linda|gustav|dono|woh\s+log|log|dost|friends|family|gharwale|teachers|doctors|nerds|pathfinder|team|players|students|classmates|guys|practice|haraya|haraye|unmein\s+se|unhe|unhein|clients|kapde|kapdon|outfits|clothes|pahad|straps|bikne|dikh\s+rahe|pasand\s+aane|beech\s+mein|chemicals|hormones|emotions|feelings|thoughts|aurtein)\b",
            clean_low,
        ))
        is_plural_obj_with_tum_mc = bool(re.search(r"\binke\s+sath\s+khelna\b", clean_low))
        if not has_other and not is_plural_obj_with_tum_mc and _NON_MC_HONORIFIC_TO_MC_RE.search(inner_text):
            return ["honorific_3p_for_mc"]
        return []

    if re.search(r"\b(bob|dad|principal|judy|tumhari\s+mom|tumhare\s+papa|dono|parents|gustav)\b", clean_low):
        return []
    two_woman_scene = len(sc_spks & HOUSEHOLD_NO_MAAM) >= 2
    raw_tag_low = re.sub(r"[\[\]]", "", inner_text).lower()
    _conjoined_two_women = bool(re.search(
        r"\b(?:liza|liza_name|yazmin|yazmin_name|linda|linda_name|sara|sara_name|caroline|caroline_name)\s+(?:aur|and)\s+(?:ye|yeh|woh|wo|liza|liza_name|yazmin|yazmin_name|linda|sara|caroline)\b",
        raw_tag_low,
    ))
    _is_two_woman_action = bool(two_woman_scene or _conjoined_two_women or re.search(r"\b(?:aapas\s+mein|lesbians|dono)\b", clean_low))
    # V12-04 FIX: Expanded _is_plural_inanimate with saansein|saanson|dhadkanein|nigahein|aankhein
    _is_plural_inanimate = bool(re.search(
        r"\b(?:cheezein|cheezon|socks|stockings|kapde|kapdon|heels|shoes|photos|pics|tasveerein|baatein|pahad|waves|lehrein|chamak\s+rahi\s+hain|lag\s+rahi\s+hain|saansein|saanson|dhadkanein|nigahein|aankhein)\b",
        clean_low,
    ))
    if (sc_spks & HOUSEHOLD_NO_MAAM) or addr in HOUSEHOLD_NO_MAAM or re.search(r"\b(liza|yazmin|linda|sara|caroline)\b", clean_low):
        if not _is_two_woman_action and not _is_plural_inanimate and _MC_HONORIFIC_DIRECT_TUM_WOMAN_RE.search(clean_low):
            return ["honorific_3p_for_tum_woman"]
        m_com = _MC_HONORIFIC_COMITATIVE_RE.search(clean_low)
        if m_com:
            before_text = clean_low[:m_com.start()]
            if not _is_two_woman_action and not _PLURAL_BODY_PART_RE.search(before_text):
                return ["honorific_3p_for_tum_woman"]
    return []


_INTRANSITIVE_HIL_FOR_HILA_RE = re.compile(
    r"\b(?:iske|uske|apne|apna|pair\w*|pairo|ediyon|haath|hath|boobs|tits|gaand|gand|ass|chut|pussy|lund|cock|dick)\s+(?:se|pe|par|ko)\s+hil\s+(?:raha|rahi|rahe|kar|ke|lu|le|du|de|sakta|sakti)\b",
    re.I,
)
_AUTOFIX_HIL_SUB_RE = re.compile(
    r"\b((?:pair\w*|pairo|ediyon|haath|hath|boobs|tits|gaand|gand|ass|chut|pussy|lund|cock|dick)\s+(?:se|pe|par|ko)\s+)(hil)(\s+(?:raha|rahi|rahe|kar|ke|lu|le|du|de|sakta|sakti))\b",
    re.I,
)

def autofix_intransitive_hil(inner_text: str) -> tuple[str, bool]:
    """Deterministically heal 'iske pairon se hil raha hu' -> 'iske pairon se hila raha hu' with tag masking."""
    if not inner_text:
        return inner_text, False
    clean_low = strip_renpy_tags(inner_text).lower()
    if not _AUTOFIX_HIL_SUB_RE.search(clean_low):
        return inner_text, False
    result, br, bc = mask_tags(inner_text)
    def _rep(m: re.Match) -> str:
        w = m.group(2)
        hila = "HILA" if w.isupper() else ("Hila" if w[0].isupper() else "hila")
        return f"{m.group(1)}{hila}{m.group(3)}"
    result = _AUTOFIX_HIL_SUB_RE.sub(_rep, result)
    result = unmask_tags(result, br, bc)
    return result, (result != inner_text)

def scan_grammar(
    inner_text: str,
    speaker: str | None,
    rel_path: str = "",
    addressee: str = "unknown",
    scene_speakers: list[str] | None = None,
    multi_addressees: list[str] | None = None,
) -> list[str]:
    reasons = []
    sp = canonical_character_id(speaker) if speaker else None
    addr = canonical_character_id(addressee)
    clean_lower = strip_renpy_tags(inner_text).lower()
    word_set = set(re.findall(r"[a-zA-Z']+", clean_lower))

    if sp == "principal":
        buddy = sorted(word_set & {"wassup", "bhai", "yaar", "dost", "bro", "tere", "tera", "tu", "tune"})
        if buddy:
            reasons.append(f"principal_register:{','.join(buddy)}")
    if "ruko" in word_set and ("tu" in word_set or "tera" in word_set or "tere" in word_set):
        reasons.append("mixed_ruko_tu")
    if sp in FEMALE_SPEAKERS and _FEMALE_SPK_MASC_1P_RE.search(clean_lower):
        reasons.append("female_speaker_masc_verb")
    if sp in MALE_SPEAKERS and _MALE_SPK_FEM_1P_RE.search(clean_lower):
        reasons.append("male_speaker_fem_verb")

    for clause in _CLAUSE_SPLIT_RE.split(clean_lower):
        if _ERGATIVE_SUBJ_RE.search(clause) and _INTRANSITIVE_GAYA_RE.search(clause):
            reasons.append("ergative_intransitive_clash")
            break
    for clause in _CLAUSE_SPLIT_RE.split(clean_lower):
        if _MAIN_MISSING_NE_RE.search(clause) and not re.search(r"\b(?:hoon|ho|raha|rahi|sakta|sakti|karunga|karungi|jaunga|jaungi)\b", clause):
            reasons.append("missing_ergative_ne")
            break
    if _BROKEN_MAIN_VERB_RE.search(clean_lower):
        reasons.append("broken_verb_construction")

    if sp in FEMALE_SPEAKERS and _FEMALE_MALE_SLANG_RE.search(clean_lower):
        reasons.append("female_male_slang")
    if sp in MALE_SPEAKERS and _MALE_FEM_EXCLAMATION_RE.search(clean_lower):
        reasons.append("male_fem_exclamation")

    reasons.extend(check_tu_to_mc(inner_text, sp, addr))
    reasons.extend(check_daughter_parent_register(inner_text, sp, addr))
    reasons.extend(check_mc_register(inner_text, sp, addr, rel_path, scene_speakers, multi_addressees=multi_addressees))
    reasons.extend(check_third_person_honorifics(inner_text, sp, addr, scene_speakers, rel_path=rel_path))
    reasons.extend(check_addressee_gender(inner_text, sp, addr))
    if _INTRANSITIVE_HIL_FOR_HILA_RE.search(clean_lower):
        reasons.append("intransitive_hil_for_hila")
    return reasons