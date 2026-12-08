"""Tier 3 (Priority 4): Urban Hinglish voice, normalized book/dictionary/shayari Hindi/Urdu/Sanskrit bans,
religious bans, scene-aware numeral policy (digits for counts/large numbers, words for idioms),
prose Zzz... guard, false-friend guard, verbatim short-English rejection, and dual loanword budget.
[Stage 4 Patch: A-RUN3-01 / I19, A-RUN3-05 / I24, A-RUN3-06 / I25]
[V12-02b: orphaned_religious_strip detection extended to catch (,/;/: artifacts]
[V12-11: ring(?:\\s+ring)+!? added to _UI_OR_UNIVERSAL_EXEMPT_RE for phone SFX]
[V12-12: hello again sweetie / oh right added to _UI_OR_UNIVERSAL_EXEMPT_RE]
[V12-14: detect_copied_alien_english() tries extra candidate stems before flagging]
[V12-15: mommy added to EVERYDAY_URBAN_ALLOWLIST]
[V12-16: gag exempted when matched as gag reflex in detect_copied_alien_english()]
[V12-17: mid-sentence TitleCase tokens harvested from clean_hi as proper nouns]
[V12-39: CamelCase and alphanumeric brand tokens exempted in detect_copied_alien_english()]
[V12-40b: bahut+great/amazing/awesome/perfect flagged as style violation]
[V12-40c: ejaculation added to LITERARY_AND_STIFF_WORDS]
[V12-40e: sick sense of humour literal idiom calque added to BANNED_STEM_PATTERNS]
[V12-42: -ies->-y stemming in _simple_en_stem(); 54 tokens added to EVERYDAY_URBAN_ALLOWLIST]
[V13-43/44: Mojibake quote normalization, moahn->moan, f *ing->fucking, vibrations allowlist]
[M04, M05, M06: Added zahmat, haq, jamana, lad, vamanos to blocklists]
[V13-40: Added missing ergative regex to BANNED_STEM_PATTERNS]"""
import re
from .canon import VOCATIVE_NAME_MAP
from .guards_structural import mask_tags, strip_renpy_tags, unmask_tags
from .vocals import (
    ALLOWED_STAR_CAPTION_RE,
    check_sd1_stage_direction,
    DISALLOWED_VOCAL_SOUNDS,
    PURE_INTERJECTION_RE,
    STAR_SPAN_RE,
    collapse_stretched_letters,
    is_pure_interjection_token,
    mask_censored_asterisks,
)

# V13-43/44: Mojibake & Garbled token normalizations
_MOJIBAKE_RE = re.compile(r"[â€œâ€\x9dâ€Ÿâ€]")
_GARBLED_FIX_RE = re.compile(r"\bmoahn\b", re.I)
_SPACED_PROFANITY_FIX_RE = re.compile(r"\bf\s*\*ing\b", re.I)

LITERARY_AND_STIFF_WORDS = {
    "meticulously", "constitutes", "coincidental", "portrayed", "numerous", "endeavor",
    "commence", "subsequently", "nevertheless", "consequently", "whereby", "wherein",
    "utmost", "paramount", "plethora", "myriad", "exacerbate", "alleviate", "elucidate",
    "scrutinize", "pertinent", "reluctant", "apprehensive", "indignant", "audacity",
    "demeanor", "countenance", "visage", "garrulous", "loquacious", "cojones", "warfare",
    "conscientious", "procrastinate", "procrastinating", "underestimate", "phenomenal",
    "irresistible", "inexperienced", "eloquent", "articulate", "benevolent", "malevolent",
    "melancholy", "nostalgic", "serene", "tranquil", "ephemeral", "ubiquitous",
    "ostentatious", "fastidious", "pragmatic", "stoic", "indolent", "zealous",
    "fooking",
    "kintu", "parantu", "tathapi", "athva", "yadyapi", "avashya", "nishchit",
    "pratikriya", "avyavastha", "paristithi", "paristhiti", "vyavastha", "sthiti", "kshama",
    "kripaya", "kripya", "obtain", "fiddlesticks", "anurodh", "bhavishya", "atithi", "swami", "sevak", "sahayata",
    "nirdesh", "pratibandh", "ashcharya", "aashcharya", "krodh", "bhay", "prem", "hriday",
    "netra", "adhikari", "vidyalaya", "mahavidyalaya", "mohabbat", "ishq",
    "dilruba", "mehboob", "raqeeb", "wafa", "bewafa", "fasaana", "daastan",
    "intezaar", "khamoshi", "khamosh", "tanhai", "tanha", "shab", "sahar", "guzarish", "iltija", "randi",
    "taqdeer", "qismat", "jhad", "jhado", "rand", "bayaan", "ghuroor", "tamanna", "hasrat",
    "junoon", "lab", "rukhsat", "mehfil", "chaahat",
    "shukrguzaar", "shukarguzar", "shukraguzar", "badkismati", "simit", "chakravyuh", "keemti", "fida", "tareeqa", "jaasoosi", "gehraai", "gehrai", "qadar",
    "keval", "matra", "atyant", "utkrisht", "manohar",
    "madhur", "vaani", "katha", "prarthana", "sandesh", "samvad", "parichay",
    "parivartan", "mahatva", "avashyak", "asatya", "mithya", "peera", "vedna",
    "harsha", "ullas", "nirasha", "glani", "abhimaan", "ahankar",
    "dwesh", "ghrina", "karuna", "vatsalya", "sneha", "mitrata", "shatru",
    "mukti", "moksha", "punya", "dharma", "adharma", "niyati", "muqaddar",
    "mrityu", "mritu", "jeevan", "sansar", "jagat", "samaj", "rashtra",
    "nagrik", "shasan", "nyay", "kartavya", "aitbaar", "khwab", "tasawwur",
    "faramoshi", "aagaz", "ikhtitam", "anjam", "parinam", "laabh", "hani",
    "munafa", "sampatti", "garibi", "ameeri",
    "bantai", "chapri", "chhapri", "tapori",
    # Archaic/Sanskritized/Urdu/rural-body/cringe classes
    "virya", "veerya", "shukranu", "sambhog", "maithun", "kamvasna", "kaamvasna",
    "uttejna", "uttejit", "kamuk", "kaamuk", "yoni", "ling", "shishn",
    "nitamb", "koolha", "koolhe", "kulha", "kulhe", "stan", "stano", "vaksha",
    "chuchi", "chuchiyan", "thuddi", "pindli", "pindliyan", "jangha", "janghon",
    "naabhi", "nabhi", "talwa", "talwe", "talwo", "talwon", "takhna", "takhne",
    "buttocks", "genitals", "phallus", "orifice", "bosom",
    "pravesh", "sparsh", "chumban", "aalingan", "vastra", "sharir", "shareer",
    "chichki", "fadu", "faadu", "shukar", "shukr",
    "imtihaan", "imtehaan", "imtehan", "aazmaish", "azmaish", "guftagu",
    "shiddat", "izhaar", "iqraar", "qayamat", "bekarar", "beqarar",
    "ruhani", "aagosh", "nigahein", "nigaahein", "nigaah", "madhosh", "madhoshi",
    "kaifiyat", "dastoor", "gustaakhi", "gustakhi", "reham",
    "glompf", "glomp", "chos", "choos", "siskari", "siskariyan",
    "gharrata", "kharrata", "kharrate", "gharrate", "gharr", "kharr",
    "hichki", "jamai", "chheenk", "khaansi", "pichwada", "pichwade",
    # v2.0 Canary + Stage 4 expanded intentional textbook/shayari/Sanskrit catches (A-RUN3-06)
    "qatal", "qatl", "katal", "katl", "qatil", "kaatil", "khudkushi",
    "laagu", "bartav", "behad", "bawajood", "wakai", "filhal", "ghatiye",
    "samasya", "anubhav", "vishwas", "vyavahar", "spasht", "prayas", "dhanyavaad",
    "ehsaas", "jazbaat", "khwahish", "afsos", "ijazat", "fariyaad", "arzoo",
    "mukammal", "tashreef", "sambhavna", "prashna", "pratiksha", "apmaan",
    "anumati", "praman", "nishkarsh", "uddeshya", "mahatvapurna", "beinteha",
    "humsafar", "darmiyan", "iztiraab", "mutabiq", "bekhabar", "paanv", "panv", "jamayi", "jamaai", "jambhai",
    # V12-40c: clinical/formal synonym for cum/jhadna — bookish register
    "ejaculation",
    # M04, M21: Literary/Shayari Urdu & awkward calques
    "zahmat", "haq", "jamana", "jamane", "vamanos",
}

def _normalize_roman_hi(word: str) -> str:
    """Normalize common Romanized Hindi/Urdu spelling variants (aa->a, ee->i, oo->u, q->k) (A-RUN3-06/I25)."""
    w = word.lower()
    w = w.replace("q", "k")
    w = re.sub(r"aa+", "a", w)
    w = re.sub(r"ee+", "i", w)
    w = re.sub(r"oo+", "u", w)
    return w

# Only apply normalized lookup to Hindi/Urdu/Sanskrit words (len>=4) so short English tokens never collide
_NORM_LITERARY_MAP: dict[str, str] = {}
for _lw in sorted(LITERARY_AND_STIFF_WORDS):
    if len(_lw) >= 4 and _lw not in ("tareeqa", "tareeka"):
        _NORM_LITERARY_MAP.setdefault(_normalize_roman_hi(_lw), _lw)

BANNED_STEM_PATTERNS = [
    ("banned_jhad_verb",         re.compile(r"\bjhad\w*\b", re.I)),
    ("banned_pichwada",          re.compile(r"\bpichwad\w*\b", re.I)),
    ("banned_snore_hindi",       re.compile(r"\b(?:kharrat|gharrat)\w*\b", re.I)),
    ("banned_dhakel_verb",       re.compile(r"\bdhakel\w*\b|\bdhakk(?:ne|na|ni|ta|ti|te|kar|raha|rahi|laga|lagi)\b", re.I)),
    ("banned_thoos_verb",        re.compile(r"\b(?:thoos|thus)(?:na|ne|ta|ti|te|unga|ungi|kar|raha|rahi|diya|deta|deti)\b", re.I)),
    ("banned_glompf",            re.compile(r"\bglompf\w*\b", re.I)),
    ("shocked_haah_use_huh",     re.compile(r"\bhaah\.{0,3}\s*\?!", re.I)),
    ("clunky_stem_repeat",       re.compile(r"\b(?:(?:maze|maza)\s+(?:\w+\s+){0,3}(?:maza|maze)|khelne\s+ka\s+khel|baat\s+karne\s+ki\s+baat)\b", re.I)),
    ("clunky_body_kase_hue",     re.compile(r"\b(?:kase\s+hue|kasa\s+hua|kasi\s+hui)\b", re.I)),
    ("clunky_haath_saaf",        re.compile(r"\bhaath\s+saaf\s+kar\w*\b", re.I)),
    ("clunky_hounga_past",       re.compile(r"\b[a-z]{1,}(?:ya|la|da|ta|ka|na|ra|ga)\s+ho+u?ng[ai]\b", re.I)),
    ("clunky_english_calque",    re.compile(
        r"\b[a-z]{2,}(?:na|ne)\s+(?:pretend|avoid|refuse|insist|hesitate|resist|attempt|struggle|deserve|prefer|regret)\b"
        r"|\b(?:pretend|stimulate|penetrate|ejaculate|masturbate|arouse|caress|fondle|grope|thrust|hesitate|resist|attempt|scrutinize|contemplate|anticipate)\s+kar\w*\b",
        re.I,
    )),
    ("wrong_anatomy_gender",     re.compile(r"\b(?:mere\s+(?:gaand|gand|chut|pussy)|meri\s+(?:lund|cock|dick))\b", re.I)),
    ("female_pair_dono_ke",      re.compile(r"\bdono\s+ke\s+dono\s+(?:\w+\s+){0,4}(?:rahi|gayi|aayi|hui|baithi|khadi|leti|soyi)\b", re.I)),
    ("dropped_decide_verb",      re.compile(r"\bpehle\s+hi\s+kar\s+liya\s+tha\s+ki\b", re.I)),
    ("suggestive_mazak_body",    re.compile(r"\b(?:pair\w*|pairo|badan|body|cheeks|gaand|gand|ass|butt|boobs|tits|thighs|lips|hoth|kamar|pussy|lund)\s+ke\s+sa?th\s+(?:thoda\s+|thodi\s+)?mazaa?k\b", re.I)),
    ("textbook_foot_soles",      re.compile(r"\b(?:pair|pairo|pairon)\s+ke\s+(?:talon|talwe|talwo|talwon)\b", re.I)),
    ("bizarre_chew_body_verb",   re.compile(r"\b(?:gaand|gand|ass|butt|boobs|tits|cheeks|thighs|badan|body)\s+(?:\w+\s+){0,4}chaba\w*\b|\bchaba(?:ta|ti|te|na|ne)\s+(?:reh\s+sakta|raha|rahi)\b", re.I)),
    ("archaic_bistar",           re.compile(r"\bbistar\b", re.I)),
    ("clunky_better_hai",        re.compile(r"\b(?:better|behtar)\s+hai\s+ki\b", re.I)),
    ("bookish_urdu_phrase",      re.compile(r"\b(?:ird[\-\s]gird|pathar\s+dil|pesh\s+aa\w*)\b", re.I)),
    ("prose_zzz_leak",           re.compile(r"\bzzz\.{0,3}\s+(?:lena|karna|band|kar)\b", re.I)),
    # Widened case-insensitive English stutter detector (A-RUN3-06)
    ("english_stutter_leak",     re.compile(
        r"\b(?:y-yes|n-no|w-wait|w-what|p-please|d-don['']?t|b-but|t-that|s-stop|d-kya|w-kya|i-main)\b",
        re.IGNORECASE,
    )),
    ("false_friend_door_se",     re.compile(r"\bzara\s+door\s+se[-–—]", re.I)),
    ("broken_ruk_kyun_diya",     re.compile(r"\bruk\s+kyun?\s+diya\b", re.I)),
    # Wall 4 & Wall 5: Structural calques, anti-essay wrappers, and broken stutters
    ("bookish_urdu_bekhabar",    re.compile(r"\bbe[\-\s.]{0,4}khabar\b", re.I)),
    ("word_repeat_stutter",      re.compile(r"\b(kya|haan|ha|nahi|nhi|tum|main|huh|ah|aah|oh|uh|ruko|bas|ab|yeh|ye|woh|wo|bol|sun)-\1\b", re.I)),
    ("un_hinglish_swearing",     re.compile(r"\b(?:goodness\s+gracious|fiddlesticks|gosh\s+darn|oh\s+dear|oh\s+my\s+word|by\s+golly|quite\s+bothersome|quite\s+unfortunate)\b", re.I)),
    ("literal_idiom_calque",     re.compile(r"\b(?:gale\s+mein\s+mendhak|billi\s+bag\s+se\s+bahar|barf\s+todna|apni\s+taang\s+todna)\b", re.I)),
    ("broken_pronoun_stutter",   re.compile(r"\b(?:maini|tumi|merei|terai|usnei|isnei)-", re.I)),
    ("literal_nsfw_eat_calque",  re.compile(r"\b(?:pussy|chut|ass|gaand|gand|lund|cock|dick|boobs|tits)\s+(?:ko\s+)?kha(?:na|ne|ta|ti|te|unga|ungi|raha|rahi|\s+(?:raha|rahi|rahe|liya|lo|le))\b", re.I)),
    ("literal_how_far_calque",   re.compile(r"\bkitna\s+door\s+tak\s+(?:le\s+sakti|jaa?\s+sakti|jaa?na\s+chahti)\b", re.I)),
    ("literal_sochna_calque",    re.compile(r"\btumhara\s+kya\s+sochna\s+hai\b", re.I)),
    ("literal_theek_bol_calque", re.compile(r"\btum\s+(?:theek|thik|sahi)\s+bol\s+rahe\s+ho\b", re.I)),
    ("deixis_wahan_se_nikal",    re.compile(r"\bmain\s+wahan\s+se\s+(?:jaldi\s+|fatafat\s+|turant\s+)?(?:nikal|bhaag|hat|chala|chal|khisak|ja|utar|baahar)\b", re.I)),
    ("alien_grounded_calque",    re.compile(r"\b(?:tum\s+ground\s+ho|ground\s+kar\s+(?:dungi|dunga|diya|raha|rahi|dena)|grounded\s+(?:ho|rahogi|rahegi|kar\s+diya|kar\s+rahi))\b", re.I)),
    ("verbose_essay_calque",     re.compile(
        r"\bwoh\s+jagah\s+hai\s+jahan\b"
        r"|\b(?:lene|karne|khelne|jaane|aane)\s+start\s+kar\w*\b"
        r"|\bki\s+try\s+karni\s+padegi\b"
        r"|\b(?:panties|panty|bra|shirt|skirt)\s+ke\s+kapde\s+ke\b"
        r"|\bjaisa\s+maine\s+socha\s+tha\s+(?:yeh|ye|woh|wo)\s+hoga\b"
        r"|\b(?:asli\s+fun|maza)\s+start\s+karne\s+ka\s+time\s+hai\b"
        r"|\b(?:cum|maal\s+nikaal\w*)\s+karne\s+ka\s+time\b",
        re.I,
    )),
    ("harsh_nsfw_ragad_calque",  re.compile(
        r"(?:\b(?:lund|cock|dick|heels?|chut|pussy|clit|boobs|tits|gaand|gand|ass)\b.{0,40}\bragad\w*\b"
        r"|\bragad\w*\b.{0,40}\b(?:lund|cock|dick|heels?|chut|pussy|clit|boobs|tits|gaand|gand|ass)\b)",
        re.I,
    )),
    # V12-40b: flag "bahut great/amazing/awesome/perfect" as a style violation (lazy Hinglish calque)
    ("bahut_english_intensifier", re.compile(r"\bbahut\s+(?:great|amazing|awesome|perfect)\b", re.I)),
    # V12-40e: literal idiom calque "sick sense of humour"
    ("sick_sense_of_humour_calque", re.compile(
        r"\b(?:sick\s+sense\s+of\s+humou?r|sense\s+of\s+humou?r\s+\w*\s*\bsick\b)\b",
        re.I,
    )),
    # M04: literary Urdu "zahmat" and "haq jamana"
    ("banned_urdu_zahmat", re.compile(r"\bzahmat\b", re.I)),
    ("literal_haq_jamana_calque", re.compile(r"\bhaq\s+jam\w*\b", re.I)),
    # M05, M06: alien slang "lad" and "vamanos"
    ("banned_slang_lad", re.compile(r"\b(?:lad|vamanos)\b", re.I)),
    # V13-40: missing ergative 'ne' (e.g. "Main kya kar diya" instead of "Maine kya kar diya")
    ("missing_ergative_ne", re.compile(r"\bmain\s+(?:kya|kyun|kyu|kaise|kab|kahan)\s+\w+\s+(?:diya|liya|khaya|piya|bola|dekha)\b", re.I)),
]

_NSFW_ANATOMY_CTX_RE = re.compile(
    r"\b(ghis\w*|sehla\w*|stimulate|hips|lund|cock|dick|cum|maal|pair\w*|ungliyon|ediyon|muh|chut|pussy|gaand|gand|ass|butt|boobs|tits|chod\w*|ghusa\w*|push)\b",
    re.I,
)
_NSFW_BAD_ANATOMY_WORD_RE = re.compile(
    r"\b(?:(?:apni|apna|meri|mera)\s+(?:topi|topa|cap|hat|danda|kela)|mera\s+sir\s+(?:seedha|unke|uske|inke|iske|andar|bahar)|(?:chhed|gufa)\s+mein|cum\s+ka\s+swaa?d|maal\s+ka\s+swaa?d|virya)\b",
    re.I,
)

BANNED_RELIGIOUS_WORDS = {
    "god", "omg", "jesus", "christ", "lord", "devil", "satan",
    "heavens", "bless", "blessing", "pray", "prayer", "praying",
    "bhagwan", "bhagwaan", "allah", "ishwar", "prabhu", "khuda", "rab", "rabba",
}

_BHAI_RE = re.compile(r"\b(bhai|bhaiya|bhaiyya|bhaisahab|bhaai)\b", re.IGNORECASE)

# A-RUN3-05 / I24: Scene-aware numeral guards!
_HI_COUNT_NUMS = (
    r"do|teen|chaar|char|paanch|panch|chhe|chheh|saat|aath|nau|das|"
    r"gyarah|barah|terah|chaudah|pandrah|solah|satrah|atharah|unnis|bees|tees|chaalis|pachaas|saath|sattar|assi|nabbe"
)
_EN_COUNT_NUMS = r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty"
_CONCRETE_COUNT_UNITS = (
    r"minute|minutes|second|seconds|ghante|ghanta|din|hafte|hafta|mahine|mahina|saal|"
    r"dollar|dollars|bucks|rupee|rupees|rupaye|rupaiye|baaje|baje|"
    r"burger|burgers|pizza|pizzas|coffee|coffees|drink|drinks|beer|beers|shot|shots|cup|cups|bottle|bottles|"
    r"room|rooms|kamre|kamra|floor|floors|step|steps|photo|photos|pic|pics|video|videos|page|pages|"
    r"ticket|tickets|round|rounds|inch|inches|feet|foot|kilo|kg|km|meter|meters|percent|marks|points|"
    r"ladke|ladkiyan|boys|girls|people|dost|friends"
)

_SPELLED_NUMBER_RE = re.compile(
    r"\b(?:"
    rf"(?:ek|{_HI_COUNT_NUMS})\s+(?:sau|hazaar|hazar|lakh|laakh|crore)\b"
    r"|sixty[\-\s]nine\b"
    rf"|ek\s+(?:minute|second|ghanta|hafta|mahina|saal|dollar|rupee|burger|pizza|cup|bottle|round|room|kamra)\b"
    rf"|(?:{_HI_COUNT_NUMS})\s+(?:{_CONCRETE_COUNT_UNITS})\b"
    rf"|(?:{_EN_COUNT_NUMS})\s+(?:minutes?|seconds?|hours?|days?|weeks?|months?|years?|dollars?|bucks|burgers?|pizzas?|cups?|bottles?|rooms?|rounds?|times)\b"
    r"|twenty[\-\s](?:one|two|three|four|five|six|seven|eight|nine)\b"
    r"|thirty[\-\s](?:one|two|three|four|five|six|seven|eight|nine)\b"
    r"|(?:hundred|thousand)\s+(?:dollars?|bucks|rupees?)\b"
    r"|(?:thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)\s+(?:ki|ke|ka|saal|years?)\b"
    r")",
    re.IGNORECASE,
)

_ROBOTIC_DIGIT_IDIOM_RE = re.compile(
    r"\b(?:1\s+(?:pal|baar|bar|taraf|dum|dam|saath|sath|doosre|dusre|hi\s+baar)"
    r"|2\s+(?:pal|baar|bar|chaar|char))\b",
    re.IGNORECASE,
)

AMBIGUOUS_ENG_HI_WORDS = {"the", "main", "mat", "log", "par", "do", "are", "band", "door", "gala", "sun", "hum", "din", "jab", "tab", "lo", "le", "de"}

HINGLISH_MARKERS = {
    "hai", "hain", "hoon", "ho", "tha", "thi", "the", "main", "mein", "tum",
    "tu", "aap", "mera", "meri", "mere", "tera", "teri", "tere", "aur", "lekin",
    "par", "kya", "kyun", "kyu", "kyunki", "nahi", "nhi", "mat", "toh", "bhi", "se",
    "ka", "ki", "ke", "ko", "kar", "karo", "karna", "chahiye", "abhi", "yeh",
    "ye", "woh", "wo", "yaar", "baba", "acha", "achha", "theek", "thik",
    "bilkul", "zyada", "kam", "kuch", "sab", "gaya", "gayi", "gaye", "karunga",
    "karungi", "bol", "bola", "boli", "dekho", "dekh", "sun", "suno", "chalo",
    "mujhe", "tumhe", "tumhein", "aapko", "usne", "unhone", "inhone", "maine",
    "tumne", "humne", "hum", "humein", "yahan", "wahan", "kahan", "kab", "kaise",
    "diya", "liya", "kiya", "hua", "hui", "hue", "raha", "rahi", "rahe",
    "sakta", "sakti", "sakte", "pata", "baat", "ghar", "kaam", "log", "sabse",
    "pehle", "baad", "saath", "sath", "bina", "sirf", "bas", "phir", "fir", "agar", "jab",
    "tab", "waqt", "der", "din", "raat", "subah", "shaam", "aaj", "kal", "zaroor",
    "shukriya", "accha", "acchi", "achhi", "bura", "buri", "pyaar", "haan", "lo", "le",
    "naam", "hazir", "madad", "badiya", "badhiya", "ruko", "chhodna", "aao", "jao",
    "hu", "tumhara", "tumhari", "tumhare", "hamara", "hamari", "hamare", "humara", "humari", "humare",
    "apna", "apni", "apne", "hamesha", "yehi", "yahi", "wohi", "wahi", "kehte", "kehta", "kehti", "kaha",
    "rakh", "rakho", "rakha", "rakhi", "do", "de", "dena", "karne", "karta", "karti", "karte",
    "bahut", "bohot", "thoda", "thodi", "itna", "itni", "kitna", "kitni", "kaisa", "kaisi",
    "chup", "dheere", "shanti", "chupke", "chaap", "halke", "aaram", "idhar", "udhar", "andar", "bahar",
    "upar", "niche", "paas", "door", "jaldi", "saaf", "ganda", "gandi", "khush", "dukh", "darr", "gussa",
    "samajh", "jaanta", "jaanti", "jaante", "lagta", "lagti", "lagte", "mil", "mila", "mili", "mile",
    "baith", "baitho", "khada", "khadi", "chal", "chalta", "chalti", "aaya", "aayi", "aaye",
    "jaana", "jana", "aana", "sona", "khana", "khaana", "peena", "pina", "hona", "lena",
    "bulao", "bulaya", "pucho", "batao", "bataya", "dekha", "suna", "likha", "padha", "socha", "maana",
    "padega", "padegi", "hoga", "hogi", "honge", "jaunga", "jaungi", "aaunga", "aaungi",
    "dunga", "dungi", "lunga", "lungi", "tujhe", "tujhse", "tune", "aapka", "aapki", "aapke", "aapne", "aapse",
    "uske", "uska", "uski", "iske", "iska", "iski", "unke", "unka", "unki", "inke", "inka", "inki",
    "mujhse", "humse", "tumse", "kisi", "koi", "sabhi", "saare", "saari", "wala", "wali", "wale",
    "kamina", "kamine", "harami", "bakwas", "gala", "kharaab", "kharab", "pichhle", "dikhao", "muskura",
    "arre", "are", "zara", "kapde", "kapda", "utaro", "utaar", "pehno", "pehen", "darwaza", "band",
    "kholo", "khol", "pakdo", "pakad", "chhodo", "chhod", "saans", "gehri", "kinare", "chala", "chali",
    "utho", "dekhti", "dekhta", "sunta", "sunti", "bolta", "bolti", "khushboo", "kamaal", "zaahir",
    "taareef", "padhai", "dimaag", "galti", "virasat", "jaydad", "jaidad", "jaaydaad", "tang", "kamre", "kamra", "hafte", "shehar", "padh", "lagega", "lagenge", "chai", "tarika", "tarike",
}

LOANWORD_WHITELIST = {
    "feel", "feeling", "time", "timing", "rent", "safe", "college", "therapist", "focus", "cheat",
    "fine", "thanks", "sorry", "wait", "plan", "planning", "mood", "relax", "serious",
    "funny", "idea", "check", "call", "okay", "right", "cool", "work", "job",
    "class", "school", "campus", "phone", "app", "chat", "text", "post", "online",
    "stress", "chill", "vibe", "type", "point", "side", "fact", "deal", "risk",
    "move", "step", "help", "care", "real", "sure", "ready", "need", "love",
    "life", "place", "house", "room", "bedroom", "bathroom", "kitchen", "shower",
    "money", "dollar", "dollars", "mortgage", "back", "next", "last", "even",
    "just", "also", "else", "ever", "once", "both", "each", "much", "many",
    "more", "less", "most", "long", "hard", "easy", "big", "small", "good",
    "bad", "new", "old", "own", "best", "again", "yet", "till", "meet",
    "done", "seem", "happen", "mean", "morning", "afternoon", "evening", "night",
    "different", "important", "normal", "possible", "difficult", "clear",
    "happy", "sad", "angry", "scared", "excited", "tired", "busy", "free",
    "open", "close", "early", "late", "fast", "slow", "hot", "cold", "full",
    "empty", "clean", "simple", "extra", "special", "local", "direct", "total",
    "personal", "mental", "physical", "social", "medical", "official", "private",
    "privacy", "pressure", "problem", "perfect", "nervous", "boring", "interesting",
    "comfortable", "professional", "romantic", "romance", "sexy", "naughty", "primal",
    "horny", "pussy", "handjob", "blowjob", "hatefuck", "raw", "tight", "boobs", "tits",
    "business", "businessman", "office", "shop", "camera", "documents", "books",
    "massage", "training", "gym", "student", "teacher", "exam", "exams", "grade",
    "grades", "marks", "maths", "history", "report", "card", "tuition", "grant",
    "parents", "friends", "family", "neighbours", "neighbors", "birthday", "party",
    "photographer", "hire", "research", "chapter", "career", "video", "games", "game",
    "clan", "raid", "grinding", "guard", "down", "random", "athletic", "blond", "foot",
    "tenant", "landlady", "landlord", "housemate", "teen", "single", "twin", "sister",
    "mom", "dad", "dinner", "lunch", "breakfast", "coffee", "porch", "city", "list",
    "already", "almost", "actually", "basically", "probably", "definitely",
    "literally", "seriously", "honestly", "clearly", "finally", "suddenly",
    "usually", "always", "never", "still", "anyway", "maybe", "bro", "yaar",
    "please", "hello", "hey", "hi", "bye", "yes", "no", "ok", "hmm", "oh", "ah",
    "uhh", "haah", "huff", "aah", "khkh", "ugh", "mmm", "umm", "huh", "hfff", "ohh",
    "hehe", "haha", "mwah", "mppf", "shlurp", "moan", "zzz", "argh", "suck", "lick",
    "preparation", "punishment", "punishments", "secure", "act", "failing", "neet",
    "chin", "soles", "toes", "cheeks", "lips", "tongue", "tip", "head", "hips", "angle",
    "ass", "butt", "cum", "taste", "push", "play", "stroke", "kiss", "bed", "test",
    "control", "position", "model", "body", "figure", "exciting", "finish", "roleplay",
    "basic", "rules", "follow", "confirm", "solid", "decide", "snoring", "rub", "tease",
}

MAX_LOANWORDS_SHORT_SENTENCE = 4
MAX_ENGLISH_CONTENT_WORDS = 4

_EXEMPT_INTERJ_AND_NAMES = set(VOCATIVE_NAME_MAP.keys()) | {
    "oh", "ah", "aah", "uh", "uhh", "hmm", "mmm", "umm", "huh", "hey", "hi", "hii",
    "hello", "bye", "goodbye", "goodnight", "ok", "okay", "yes", "no", "please", "sorry",
    "thanks", "thank", "bro", "yaar", "haha", "hehe", "heh", "hfff", "haah", "huff",
    "khkh", "ugh", "ohh", "mwah", "mppf", "mmmpf", "shlurp", "zzz", "argh", "ahem",
    "hnnng", "hnng", "hnngg", "phew", "shit", "fuck", "fucking", "yuck", "yeah", "wow",
    "damn", "uff", "psst", "ohhh", "ohhhh", "ooh", "oohh", "oohhh", "oops", "aww",
    "dear", "honey", "sweetie", "baby", "babe", "cancel", "great", "holy", "mwahaha",
}
_UNIVERSAL_GREETING_WORDS = _EXEMPT_INTERJ_AND_NAMES | {
    "good", "morning", "afternoon", "evening", "night", "nice", "cool", "you", "so", "much",
    "cheers", "sir", "mrs", "ms", "mr", "miss", "dr", "hell", "loser", "ayy", "lmao",
}

ENGLISH_STRUCTURAL_STOPWORDS = {
    "the", "and", "you", "your", "with", "that", "this", "have", "will", "are",
    "for", "from", "into", "what", "when", "where", "did", "know", "never",
    "before", "cannot", "can't", "cant", "i'm", "im", "don't", "dont",
    "it's", "its", "could", "would", "should", "honestly", "remember",
    "explain", "looking", "wrong", "sorted", "yesterday", "brilliant", "course",
    "devil", "speak", "talking", "finished", "things", "hope", "take", "here",
    "read", "going", "think", "mean", "were", "just", "they", "them", "their",
}

_ENGLISH_CONTENT_WORDS = {
    "think", "thought", "believe", "understand", "remember", "forget", "forgot",
    "wonder", "suppose", "imagine", "realize", "realized", "notice", "noticed",
    "decide", "decided", "expect", "expected", "explain", "explained", "promise",
    "promised", "pretend", "refuse", "agree", "agreed", "admit", "admitted",
    "accept", "accepted", "allow", "allowed", "avoid", "become", "became",
    "begin", "began", "bring", "brought", "build", "built", "catch", "caught",
    "choose", "chose", "come", "came", "continue", "could", "would", "should",
    "might", "must", "create", "destroy", "discover", "enjoy", "escape", "exist",
    "follow", "found", "give", "gave", "given", "going", "gone", "grow", "grew",
    "hear", "heard", "hide", "hidden", "hold", "held", "hope", "hurt", "keep",
    "kept", "know", "knew", "known", "laugh", "learn", "leave", "left", "listen",
    "live", "look", "looked", "lose", "lost", "make", "made", "matter",
    "offer", "prefer", "prepare", "protect", "prove", "pull", "push", "reach",
    "read", "receive", "remain", "repeat", "reply", "return", "scream", "search",
    "send", "sent", "share", "show", "shown", "shut", "sleep", "slept", "smile",
    "speak", "spoke", "spend", "spent", "stand", "stood", "start", "stay",
    "steal", "stole", "stop", "stopped", "suffer", "suggest", "take", "took",
    "taken", "talk", "teach", "taught", "tell", "told", "thank", "throw", "threw",
    "touch", "travel", "treat", "trust", "turn", "wake", "woke", "walk", "want",
    "wanted", "watch", "wear", "wore", "wish", "worry", "write", "wrote",
    "about", "above", "across", "afraid", "against", "alone", "along",
    "amazing", "another", "answer", "anyone", "anything", "anywhere",
    "around", "asleep", "attention", "awful", "beautiful", "because",
    "before", "behind", "below", "beside", "better", "between", "beyond",
    "bitter", "blanket", "blood", "bottle", "bottom", "boyfriend",
    "breath", "breathe", "bright", "broken", "building", "brilliant",
    "careful", "ceiling", "certain", "chance", "change", "chest", "children",
    "choice", "clothes", "clueless", "completely",
    "confused", "corner", "couch", "counter", "country", "couple", "course",
    "crazy", "curious", "curtain", "customer", "damage", "danger", "dangerous",
    "darkness", "daughter", "deeply", "delicious",
    "deserve", "direction", "dirty", "disappear", "distance", "doctor",
    "doorway", "downstairs", "drawer", "dream", "dressed", "drink", "drinking",
    "driving", "during", "earlier", "easily", "eating", "effort", "either",
    "elsewhere", "embarrassed", "emotion", "ending", "energy", "enough", "entire",
    "everyone", "everything", "everywhere", "exactly", "example",
    "excellent", "except", "excuse", "experience", "expression",
    "eyes", "face", "falling", "familiar", "famous", "favorite",
    "female", "finger", "fingers", "finish", "finished", "floor", "flower",
    "forever", "forgive", "forward", "frightened", "front",
    "future", "garden", "gentle", "getting", "glass", "glasses", "goodbye",
    "gorgeous", "ground", "guess", "guilty", "hallway", "handle", "handsome",
    "hanging", "happened", "happening", "harder", "hardly", "having", "headache",
    "health", "heart", "heavy", "herself", "himself", "holding",
    "holiday", "homework", "honest", "horrible", "hospital", "however", "hungry",
    "hurry", "husband", "ignore", "immediately", "impossible", "indeed", "inside",
    "instead", "interest", "interested", "interrupt", "involved",
    "jacket", "jealous", "journey", "keeping", "knees", "knock",
    "knowing", "knowledge", "language", "larger", "lately", "later", "laughing",
    "laundry", "leaving", "lesson", "letter", "library", "likely", "listening",
    "little", "living", "locked", "lonely", "longer", "looking", "lovely",
    "loving", "lucky", "machine", "making", "manage", "manner", "married",
    "master", "meaning", "meant", "measure", "medicine", "meeting",
    "member", "memory", "mention", "message", "middle", "midnight", "minute",
    "minutes", "mirror", "missing", "mistake", "moment", "mostly",
    "mouth", "moving", "muscle", "myself", "naked", "narrow", "natural", "nearly",
    "necessary", "neither", "nobody", "noise", "nothing",
    "nowhere", "number", "obviously", "occasion", "often", "older",
    "opening", "opinion", "opposite", "order", "ordinary", "other", "others",
    "otherwise", "ourselves", "outside", "overall", "owner", "painful", "pajamas",
    "panties", "paper", "particular", "partner", "passage",
    "passing", "patient", "pattern", "paying", "peace", "peaceful", "people",
    "perfectly", "perhaps", "period", "permission", "person", "picture",
    "piece", "pillow", "plastic", "plate", "playing", "pleasant", "pleasure",
    "plenty", "pocket", "polite", "popular", "position", "positive", "possibly",
    "pound", "power", "powerful", "practice", "present", "pretty",
    "prevent", "previous", "price", "process", "produce",
    "program", "project", "proper", "properly", "property", "proud", "provide",
    "public", "pulling", "punish", "purpose", "pushing", "putting", "quality",
    "quarter", "question", "quick", "quickly", "quiet", "quietly", "quite",
    "rather", "reaching", "reading", "really", "reason", "recent", "recently",
    "recognize", "record", "recover", "regular", "relation", "relationship",
    "release", "relief", "relieved", "remaining", "remind", "remove",
    "repair", "replace", "report", "request", "require", "respect", "respond",
    "response", "responsible", "result", "reveal", "reward", "rhythm",
    "ridiculous", "rising", "river", "rough", "round", "routine", "rubbing",
    "running", "rushing", "safety", "saying", "scary", "scene", "schedule",
    "science", "screen", "season", "second", "secret", "section",
    "seeing", "seldom", "selfish", "selling", "sending", "sense",
    "sensitive", "sentence", "separate", "service", "session", "setting", "settle",
    "several", "severe", "shadow", "shaking", "shall", "shame", "shape", "sharp",
    "sheet", "sheets", "shelf", "shirt", "shock", "shocked", "shoes", "shooting",
    "shopping", "short", "shorts", "shoulder", "shoulders", "shouting",
    "showing", "shudder", "shyly", "sight", "silence", "silent", "silly", "similar",
    "simply", "since", "sitting", "situation", "skirt",
    "sleeping", "sleepy", "sleeve", "slightly", "slipping", "slowly", "smaller",
    "smell", "smiling", "smoke", "smooth", "sneak", "sneaking", "softly", "solid",
    "solution", "somebody", "somehow", "someone", "something", "sometimes",
    "somewhat", "somewhere", "sooner", "sound", "sounds", "source", "space",
    "speaking", "speech", "speed", "spending", "spirit", "spite", "spread",
    "spring", "square", "squeeze", "stairs", "standing", "staring", "starting",
    "state", "statement", "station", "staying", "steady", "stealing", "stiff",
    "stomach", "stone", "stopping", "store", "storm", "story", "straight",
    "strange", "stranger", "street", "strength", "stretch", "strict", "strike",
    "string", "strip", "strong", "stronger", "struggle", "study",
    "studying", "stuff", "stupid", "style", "subject", "succeed", "success",
    "sudden", "sugar", "summer", "sunday", "sunlight",
    "super", "supply", "support", "surface", "surprise", "surprised",
    "surround", "suspect", "swallow", "sweat", "sweating", "sweater", "sweet",
    "sweetheart", "swimming", "swing", "switch", "system", "table", "taking",
    "talking", "taller", "taste", "tasting", "teaching", "tears",
    "tease", "teasing", "telling", "temper", "temple", "temporary", "tender",
    "tense", "tension", "terrible", "terrified", "testing", "thankful", "theater",
    "themselves", "therefore", "thick", "thigh", "thighs", "thing", "things",
    "thinking", "third", "thirsty", "thirty", "though", "thoughts",
    "thousand", "threat", "three", "throat", "through", "throughout", "throwing",
    "thumb", "tighter", "tightly", "tissue", "title", "today",
    "together", "toilet", "tomorrow", "tongue", "tonight", "tooth", "topic",
    "totally", "touching", "tough", "toward", "towards", "towel", "tower", "track",
    "trade", "traffic", "train", "translate", "trash",
    "treasure", "treatment", "tremble", "trembling", "trick", "tried",
    "trigger", "triple", "trouble", "truck", "truly", "truth", "trying",
    "tuesday", "tummy", "turning", "twelve", "twenty", "twice", "twist", "typical",
    "ugly", "unable", "uncle", "under", "underwear", "undress",
    "unexpected", "unfair", "unfortunate", "unhappy", "uniform", "unique", "unit",
    "united", "universe", "university", "unknown", "unless", "unlike", "unlikely",
    "unlock", "unpleasant", "until", "unusual", "upper", "upset", "upstairs",
    "urgent", "useful", "useless", "using", "usual", "vacation", "valid", "valley",
    "valuable", "value", "various", "version", "victim", "victory",
    "view", "village", "violent", "virgin", "virtual", "vision", "visit", "visiting",
    "visitor", "voice", "volume", "waist", "waiting", "waking", "walking", "wallet",
    "wander", "wanting", "warmth", "warning", "washing", "waste", "watching",
    "water", "wearing", "weather", "wedding", "wednesday", "weekend", "weekly",
    "weight", "weird", "welcome", "western", "whatever", "wheel", "whenever",
    "whereas", "wherever", "whether", "which", "while", "whisper", "whispered",
    "whispering", "whistle", "white", "whoever", "whole", "whose", "wicked",
    "wider", "widow", "width", "willing", "window", "winter", "wiping", "wisdom",
    "wishing", "within", "without", "witness", "woman", "women",
    "wonderful", "wondering", "wooden", "words", "working", "world", "worried",
    "worrying", "worse", "worst", "worth", "worthy", "wound",
    "wrapped", "wreck", "wrist", "writer", "writing", "written", "wrong",
    "yesterday", "young", "younger", "yourself", "youth", "sorted", "devil",
    "don't", "can't", "won't", "didn't", "doesn't", "isn't", "aren't", "wasn't",
    "weren't", "haven't", "hasn't", "hadn't", "wouldn't", "couldn't", "shouldn't",
    "i'm", "you're", "he's", "she's", "it's", "we're", "they're", "i've", "you've",
    "we've", "they've", "i'll", "you'll", "he'll", "she'll", "we'll", "they'll",
    "i'd", "you'd", "he'd", "she'd", "we'd", "they'd", "let's", "that's", "there's",
    "what's", "who's", "where's", "here's",
}

_ENGLISH_MORPH_RE = re.compile(
    r"^(?:[a-z]{5,}(?:tion|sion|ment|ness|able|ible|less|ious|eous|ically|ingly|edly)|"
    r"[a-z]{6,}(?:ful|ive|ous|ity|ize|ise))$",
    re.IGNORECASE,
)

def count_english_content_words(text: str) -> int:
    clean = strip_renpy_tags(text)
    words = re.findall(r"[a-zA-Z']+", clean.lower())
    return sum(
        1 for w in words
        if w not in HINGLISH_MARKERS and w not in LOANWORD_WHITELIST and w not in EVERYDAY_URBAN_ALLOWLIST
        and (w in _ENGLISH_CONTENT_WORDS or _ENGLISH_MORPH_RE.match(w))
    )

def check_english_loanword_dump(text: str) -> list[str]:
    clean = strip_renpy_tags(text)
    if not clean.strip() or PURE_INTERJECTION_RE.fullmatch(clean.strip()):
        return []
    for sent in [s.strip() for s in re.split(r"[.!?]+", clean) if s.strip()]:
        words = re.findall(r"[a-zA-Z']+", sent.lower())
        if len(words) < 6:
            continue
        non_allow_eng = [
            w for w in words
            if w not in HINGLISH_MARKERS
            and w not in EVERYDAY_URBAN_ALLOWLIST
            and w not in _EXEMPT_INTERJ_AND_NAMES
            and (w in _ENGLISH_CONTENT_WORDS or w in ENGLISH_STRUCTURAL_STOPWORDS or _ENGLISH_MORPH_RE.match(w))
        ]
        if len(non_allow_eng) >= 6 and (len(words) <= 22 or (len(non_allow_eng) / len(words)) >= 0.35):
            return [f"english_loanword_dump:{len(non_allow_eng)}_eng_words"]
        if len(words) >= 7 and (len(non_allow_eng) / len(words)) >= 0.50 and len(non_allow_eng) >= 5:
            return [f"english_loanword_dump:{len(non_allow_eng)}_of_{len(words)}_words"]
    return []

def _find_literary_hits(word_set: set[str]) -> list[str]:
    """Match exact AND Romanization-normalized bookish Hindi/Urdu/Sanskrit words (A-RUN3-06 / I25)."""
    hits = set(word_set & LITERARY_AND_STIFF_WORDS)
    for w in word_set:
        if len(w) >= 4 and w not in HINGLISH_MARKERS and w not in LOANWORD_WHITELIST and w not in _EXEMPT_INTERJ_AND_NAMES:
            nw = _normalize_roman_hi(w)
            if nw in _NORM_LITERARY_MAP:
                hits.add(w)
    return sorted(hits)


# WALL 2 (v2.1.1 Iron-Hammer): Realistic Everyday Urban Indian Allowlist
EVERYDAY_URBAN_ALLOWLIST = set(LOANWORD_WHITELIST) | {
    "awesome", "amazing", "cute", "pretty", "beautiful", "handsome", "gorgeous", "sweetie", "honey",
    "baby", "babe", "dear", "dude", "cool", "nice", "smart", "tough", "fair", "unfair", "strict", "weird",
    "stupid", "crazy", "wild", "nasty", "gross", "creepy", "innocent", "shy", "bold", "awkward",
    "confident", "calm", "quiet", "loud", "strong", "weak", "heavy", "thick", "thin", "tall",
    "short", "huge", "tiny", "smooth", "soft", "firm", "deep", "warm", "fresh", "sweet", "dry",
    "half", "double", "triple", "couple", "pair", "group", "team", "partner", "boyfriend",
    "girlfriend", "husband", "wife", "crush", "date", "dating", "flirt", "flirting", "kissing",
    "hugging", "cuddling", "teasing", "joke", "prank", "truth", "dare", "challenge", "mission",
    "quest", "reward", "mistake", "fault", "reason", "case", "matter", "issue", "situation",
    "scene", "drama", "fight", "argument", "talk", "meeting", "visit", "guest", "stranger",
    "public", "media", "comment", "like", "share", "profile", "account", "password", "number",
    "contact", "address", "location", "route", "direction", "left", "straight", "front", "bottom",
    "middle", "center", "corner", "line", "spot", "mark", "smell", "sound", "noise", "voice",
    "tone", "energy", "power", "force", "speed", "pace", "rhythm", "breath", "sweat", "heat",
    "fire", "rain", "storm", "wind", "star", "stars", "smoke", "dust", "blood", "pain", "pleasure",
    "comfort", "relief", "tension", "magic", "luck", "karma", "choice", "decision", "option",
    "goal", "target", "dream", "wish", "hope", "fear", "doubt", "secret", "clue", "hint", "proof",
    "sign", "signal", "warning", "danger", "dangerous", "safety", "risky", "security", "protect",
    "save", "escape", "hide", "sneak", "trick", "trap", "liar", "fake", "true", "false", "wrong",
    "super", "mini", "boss", "king", "queen", "hero", "shoot", "pose", "makeup", "outfit",
    "fashion", "brand", "trend", "look", "looks", "kind", "polite", "rude", "mean", "insane",
    "savage", "intense", "extreme", "casual", "formal", "honest", "loyal", "toxic", "dramatic",
    "emotional", "sensitive", "clever", "genius", "dumb", "idiot", "fool", "loser", "nerd",
    "geek", "freak", "pervert", "perv", "pervs", "creep", "jerk", "asshole", "bastard", "psycho",
    "monster", "beast", "animal", "puppy", "kitten", "bunny", "panties", "panty", "bra", "bikini",
    "lingerie", "underwear", "pants", "briefs", "boxer", "trunks", "jacket", "coat", "hanger",
    "naked", "nude", "nipple", "nipples", "clit", "orgasm", "moaning", "rough", "gentle", "dirty",
    "kinky", "kinks", "fetish", "dominant", "submissive", "dick", "cock", "slut", "whore", "bitch",
    "damn", "hell", "shit", "fuck", "fucking", "lesbian", "bisexual", "bisexuals", "straight",
    "neck", "chest", "shoulders", "waist", "waistband", "knees", "legs", "feet", "skin", "hair",
    "face", "eyes", "mouth", "thighs", "nerves", "hand", "hands", "finger", "fingers", "balls",
    "oral", "anal", "virgin", "condom", "condoms", "dildo", "dildos", "vibrator", "vibrators",
    "strap", "threesome", "porn", "fantasy", "fantasies", "cowgirl", "ride", "climax", "birth",
    "pregnant", "sperm", "donor", "vagina", "lovebite", "silicone", "mouthwash", "lace",
    "experience", "workout", "doctor", "clinic", "hospital", "medicine", "garden", "pool", "beach",
    "street", "home", "apartment", "flat", "bungalow", "building", "garage", "hallway", "stairs",
    "upstairs", "downstairs", "closet", "drawer", "shelf", "lock", "keys", "keycard", "light",
    "lights", "dark", "drink", "drinks", "water", "juice", "beer", "wine", "champagne", "alcohol",
    "pizza", "pizzas", "burger", "burgers", "pasta", "barbeque", "roast", "snack", "snacks",
    "chocolate", "cake", "food", "lime", "lemon", "strawberry", "lolly", "tray", "style", "level",
    "stage", "round", "rounds", "score", "points", "percent", "note", "notes", "page", "pages",
    "book", "project", "store", "market", "mall", "club", "hotel", "park", "bike", "drive", "trip",
    "vacation", "holiday", "schedule", "alarm", "clock", "watch", "timer", "screen", "laptop",
    "computer", "keyboard", "mouse", "controller", "allowance", "budget", "bill", "bills", "cash",
    "bank", "loan", "price", "cost", "cheap", "expensive", "rich", "poor", "lucky", "jealous",
    "upset", "shocked", "surprised", "surprise", "gift", "gifts", "confused", "embarrassed",
    "guilty", "proud", "table", "chair", "couch", "sofa", "floor", "pillow", "blanket", "towel",
    "shirt", "skirt", "shorts", "dress", "jeans", "shoes", "belt", "ring", "glasses", "mirror",
    "wallet", "ticket", "tickets", "music", "movie", "film", "films", "mail", "email", "message",
    "subject", "science", "fail", "pass", "practice", "trust", "respect", "excuse", "chance",
    "handle", "manage", "explain", "promise", "enjoy", "start", "stop", "hate", "miss", "want",
    "ignore", "distract", "improve", "support", "acting", "sleep", "wake", "bucks", "hour", "hours",
    "minute", "minutes", "second", "seconds", "weekend", "today", "tomorrow", "yesterday",
    "window", "windows", "door", "classmate", "classmates", "teacher", "teachers", "student",
    "students", "professor", "obviously", "especially", "totally", "completely", "exactly",
    "maybe", "almost", "already", "finally", "suddenly", "seriously", "honestly", "probably",
    "definitely", "literally", "actually", "basically", "anyway", "never", "always", "still",
    "usually", "normally", "clearly", "simply", "regularly", "catch", "waste", "spend", "record",
    "photo", "photos", "pic", "pics", "videos", "photoshoot", "photography",
    # Session 1 verified everyday urban Hinglish nouns/colors/work/school terms
    "company", "companies", "code", "cancel", "interview", "conference", "staff", "bonus",
    "painting", "swimming", "swimmer", "dive", "diving", "float", "skiing", "slopes", "snorkeling",
    "white", "grey", "gray", "black", "blue", "red", "green", "pink", "yellow", "purple",
    "oops", "goodnight", "relationship", "size", "word", "words", "offer", "country", "course",
    "internet", "artist", "artists", "story", "character", "natural", "thank", "thankful",
    "better", "inch", "inches", "show", "live", "turn", "drop", "lift", "plastic", "paper",
    "papers", "glass", "statue", "marble", "switch", "walk", "pack", "burn", "calories", "sense",
    "proper", "loose", "agree", "adult", "skills", "skill", "degree", "relations", "opinions",
    "crash", "profits", "contract", "contracts", "network", "trade", "investors", "investing",
    "secretary", "assistant", "million", "millions", "names", "asset", "puzzles", "solve",
    "tools", "hurt", "stalls", "jobs", "well", "result", "process", "financially", "phase",
    "details", "repeat", "scale", "zero", "opposite", "fall", "attractive", "supermodel",
    "events", "youth", "hostels", "major", "exclusive", "portfolio", "exposure", "carry", "hold",
    "picture", "lifestyle", "frustration", "silly", "forest", "camping", "tent", "holy", "guess",
    "realistic", "boundaries", "reactions", "technique", "national", "championships", "qualifiers",
    "elastic", "oxygen", "tanks", "champ", "cigar", "restructuring", "handyman", "exist", "part",
    "bright", "shine", "panther", "vulnerable", "resist", "freshman", "sorority", "cleanup",
    "paint", "volunteer", "assign", "hook", "sort", "stretch", "anniversary", "gown", "wipe",
    "come", "sticks", "multi", "rail", "projections", "secretarial", "classical", "bust", "jade",
    "dressing", "cosplay", "files", "file", "question", "questions", "sink", "race", "shift", "shifts",
    "levels", "instructions", "instruction", "debug", "mode", "variables", "variable", "system",
    "great", "yeah", "damn", "dammit", "kamina", "harami", "bakwas", "assignment", "assignments",
    "edge", "flattery", "champ", "principal", "boss", "miss", "sir", "dude", "bro", "smile", "smiling", "hug", "laugh", "laughing", "tears", "locker", "lockers", "tiring", "stunning", "tennis", "racket", "handle", "crap", "headphones", "earphones", "colleges", "admission", "education", "allow", "apply", "nighters", "nighter", "treat", "touch", "touched", "touching", "heels", "heel", "desk", "electricity", "electric",
    # v2.1.11 verified everyday urban Hinglish, in-game apps & user-approved adult genre terms
    "therapy", "session", "swim", "bottle", "reaction", "blackmail", "blackmailer", "blackmailing",
    "restaurant", "future", "interest", "role", "rematch", "change", "changing", "friend", "rule",
    "join", "girl", "toilet", "webcam", "living", "event", "view", "popular", "popularity", "bets",
    "connection", "roommate", "roommates", "married", "final", "publish", "guys", "swimsuit",
    "match", "pill", "break", "police", "order", "permission", "reject", "dork", "psychology",
    "stamina", "apron", "blindfold", "attack", "fridge", "exercise", "access", "depression",
    "moment", "progress", "footage", "embarrassing", "heart", "twist", "human", "desperate",
    "divorce", "guilt", "reputation", "weakness", "death", "bell", "bench", "illusion", "town",
    "confidential", "patient", "patients", "topic", "data", "spin", "attraction", "successful",
    "whiskey", "maid", "wedding", "expect", "famous", "twenties", "expression", "strip", "arts",
    "theory", "breakthrough", "pocket", "captain", "formula", "print", "orbit", "employee",
    "advertisement", "sexuality", "onlysimps", "dikdok",
    "hole", "slave", "fucktoy", "taboo", "virginity", "boobjob", "lube", "doggy", "cleavage",
    "sexual", "semen", "precum", "leash", "deepthroat", "glory", "load", "pussies", "lacy", "choking",
    "disabled", "high", "stockings", "pant", "seat", "tissue", "make", "bath", "shock",
    "lake", "cabin", "drugs", "cream", "ending", "football", "oven", "jump", "sales",
    "cruise", "cocaine", "necklace", "manager", "lawyer", "gaming", "mature", "slums",
    "success", "shares", "average", "young", "voicemail", "cliff", "sunscreen", "costume",
    "costumes", "customer", "customers", "uniform", "stock", "accountant", "excitement",
    "brandy", "toast", "vacuum", "profit", "princess", "tutor", "client", "bedsheets",
    "gang", "gold", "credit", "buddy", "confidence", "corporate", "clitoris", "footjob",
    "hymen", "creampie", "cervix", "unprotected", "slutty", "spanking", "facial", "titjob",
    "vibrating", "masturbate", "masseuse", "grateful", "literature", "erotica", "darling",
    "metabolism", "harmless", "nerdy", "stuff", "term", "piece", "criminal", "liquid",
    "season", "writers", "rate", "majority", "pinch",
    "investments", "salary", "hockey", "blame", "first", "phones", "fruits", "balance",
    "expert", "fishing", "banana", "incident", "nail", "polish", "catalog", "ladies",
    "couples", "superhero", "translation", "website", "basement", "ankles", "flexible",
    "shipping", "review", "cover", "jail", "charge", "search", "muscles", "juices",
    "returns", "spray", "knock", "slide", "teaching", "reflex", "cups", "bodies",
    "salty", "same", "flowers", "chocolates", "notice", "shape", "overtime", "denim",
    "magazines", "blog", "board", "male", "block", "potential", "novel",
    "rainbow", "algebra", "calculate", "twenty", "vest", "schedules", "guns", "detail",
    "nightclubs", "bouncers", "dancefloor", "bartender", "suit", "brown", "lollipop",
    "expectations", "pictures", "bathtub", "corridor", "socks", "modules", "satisfy",
    "quick", "cheater", "logic", "react", "compare", "moody", "contraceptive", "milk",
    "exercises", "satisfaction", "negative", "protection", "wall", "worth", "dominate",
    "limit", "inside", "moral", "bowling", "detention", "complex", "attendance", "freckles",
    "impress", "thrilling", "action", "accident", "chances", "junior", "charming", "common",
    "occasion", "salons", "deserve", "recycling", "bins",
    "absent", "accept", "achieve", "adjust", "adrenaline", "advanced", "advertising", "advice",
    "affair", "aggressive", "amateur", "angles", "anime", "approval", "approve", "apps",
    "area", "armlock", "attention", "attract", "bags", "bankrupt", "base", "battery",
    "biology", "blackout", "blank", "blast", "bodysuit", "booth", "borrow", "bottles",
    "boutique", "bowl", "brake", "browsing", "bulge", "businesswomen", "calculus", "candidates",
    "caramel", "censorship", "cheerleader", "cheers", "clamps", "clasp", "clicks", "cliffs",
    "climbing", "coffins", "cognac", "coloured", "compensate", "compliment", "count", "court",
    "creativity", "credits", "crime", "crimes", "crisp", "cubicle", "cuddle", "current",
    "days", "debt", "delivery", "describe", "designer", "desktop", "disappoint", "disgusting",
    "dish", "distributor", "disturb", "doll", "drinkers", "driver", "earthquake", "economy",
    "emotionless", "empathy", "ensuite", "episode", "episodes", "exact", "example", "exception",
    "experiences", "experimentation", "explore", "factory", "fancy", "favourite", "finale", "financial",
    "five", "flavour", "flavours", "floorboards", "floral", "flow", "folders", "footsteps",
    "forums", "foundation", "freezer", "fruit", "gate", "gates", "generation", "gentleman",
    "global", "glove", "gloves", "golden", "government", "grand", "grape", "grief",
    "hangover", "hiking", "illegal", "implants", "impossible", "income", "incredible", "indecency",
    "insurance", "intelligence", "interrogation", "invest", "investment", "item", "jacuzzi", "jets",
    "jewelry", "kettle", "lady", "leggings", "lens", "letter", "lifeguard", "loss",
    "lovebirds", "luggage", "lust", "machine", "magical", "maintain", "margin", "martial",
    "mattress", "maturity", "maze", "meaningful", "medium", "mesh", "messages", "military",
    "modelling", "modern", "monsoon", "mountain", "multiplayer", "muscular", "neighbor", "nightie",
    "nightmare", "nurse", "obsession", "ocean", "onion", "organ", "outlast", "overthinking",
    "owner", "oysters", "parlour", "passport", "pasties", "peak", "pension", "performance",
    "pesto", "pick", "poetry", "pollution", "pour", "prefer", "pregnancy", "promo",
    "psychological", "quote", "radioactive", "receipt", "recharge", "reflection", "remote", "retail",
    "return", "revealing", "reversal", "robbery", "roof", "salad", "sand", "scalene",
    "scent", "scratchcard", "scrub", "scumbags", "seafood", "seatbelt", "senses", "service",
    "sets", "shame", "shampoo", "shed", "shelves", "shins", "ship", "shipment",
    "shipments", "silky", "skip", "slippers", "slippery", "slot", "soap", "sports",
    "squeeze", "stories", "straw", "stylish", "suite", "superheroine", "supervisor", "surprises",
    "talent", "teammates", "techniques", "technology", "teenage", "texture", "three", "throbbing",
    "tidy", "tips", "tipsy", "tourists", "toys", "trailer", "trailers", "triangle",
    "tricky", "trousers", "university", "unknown", "upload", "upper", "value", "variety",
    "vodka", "voting", "waiter", "warn", "waves", "weight", "weirdo", "wetness",
    "winner", "women", "workplace", "years", "zone", "vibrations",
    # V12-15: mommy added for intimacy-scene usage
    "mommy",
    # V12-42: verified everyday urban Hinglish / in-game / adult-genre additions
    "homework", "library", "ambulance", "virus", "cable", "quality", "miniskirt",
    "parties", "stores", "users", "monthly", "subscription", "creator", "content",
    "series", "milf", "hentai", "femdom", "display", "clothing", "design", "chain",
    "tense", "suspect", "tank", "writing", "creative", "module", "daily", "loot",
    "crate", "flag", "capture", "employer", "lazy", "worker", "custom", "silk",
    "rock", "shaft", "sole", "pause", "heartbeat", "latte", "lattes",
}
# Explicitly alien/rare words are NEVER allowed in urban allowlist
EVERYDAY_URBAN_ALLOWLIST -= {
    "ravishing", "haggard", "sheer", "grounded", "ground", "mosquito", "mosquitoes",
    "privileges", "privilege", "afford", "unbelievable", "buckle", "fabric", "intelligent",
    "prepare", "prep", "preparation", "tuition", "grant", "scholarship", "nephew",
    "inheritance", "gag", "pantyhose", "pigsty", "paralegal", "tribadism", "electrostimulation", "freeuse",
    "frenulum", "cunnilingus", "quicksand", "lilo", "decanter", "fertilize", "came", "grader", "brother",
}

_RARE_ALIEN_FALLBACK_WORDS = {
    "ravishing", "haggard", "sheer", "grounded", "mosquito", "mosquitoes",
    "privileges", "afford", "unbelievable", "alluring", "disheveled", "exquisite",
    "peculiar", "fetching", "splendid", "dreadful", "groggy", "scrumptious",
    "voluptuous", "lascivious", "bewitching", "enticing", "resplendent", "pretentious",
    "obstinate", "languid", "salacious", "sumptuous", "delectable", "unprecedented",
    "astonishing", "astounding", "marvelous", "marvellous", "obtain", "commence", "fiddlesticks",
    "inheritance", "gag", "pantyhose", "pigsty", "paralegal", "tribadism", "electrostimulation", "freeuse",
    "frenulum", "cunnilingus", "quicksand", "lilo", "decanter", "fertilize",
    # M05, M06: 3-letter alien slang and foreign words
    "lad", "vamanos", "favours", "puck", "nebula", "sandbox", "hypothetical",
}

_ALLOWED_HINDI_STUTTER_ROOTS = {
    "haan", "ha", "kya", "tum", "tumhe", "tumhein", "tumhara", "tumhari", "tumhare",
    "main", "maine", "mujhe", "mera", "meri", "mere", "nahi", "nhi", "ruko", "ruk",
    "bas", "bol", "bolo", "par", "woh", "wo", "yeh", "ye", "sab", "sun", "suno",
    "chalo", "theek", "thik", "kyun", "kyu", "kaise", "kahan", "abhi", "achha", "acha",
    "kuch", "khatam", "phir", "shayad", "bhaag", "chup", "chhod", "khud", "sach",
    "mom", "dad", "sara", "linda", "liza", "yazmin", "caroline", "bob", "celia", "judy",
    "lily", "macy", "zuri", "nelly", "chad", "simon", "gustav",
    # Valid stretched vocal interjection stutters
    "oooh", "ooh", "oh", "ohh", "ah", "aah", "huh", "uh", "uhh", "hmm", "hmmm", "hm", "yes", "yess", "yeeessss", "okay", "ok", "sorry",
}

_GENERIC_STUTTER_RE = re.compile(r"\b([a-zA-Z]{1,2})-\1([a-zA-Z']{1,12})\b")
_TRIPLE_STUTTER_RE  = re.compile(r"\b([b-df-hj-np-tv-zB-DF-HJ-NP-TV-Z])-\1-\1-[a-zA-Z']+\b")

def _simple_en_stem(w: str) -> str:
    w = w.lower()
    # V12-42: -ies -> -y stemming (parties->party, stories->story, etc.)
    if len(w) >= 5 and w.endswith("ies"):
        return w[:-3] + "y"
    for suf in ("ing", "ed", "es", "ly", "s"):
        if len(w) >= len(suf) + 4 and w.endswith(suf):
            return w[:-len(suf)]
    return w

# V12-16: pre-compiled pattern for gag reflex exemption
_GAG_REFLEX_RE = re.compile(r"\bgag\s+reflex\b", re.IGNORECASE)

# V12-39: pre-compiled patterns for CamelCase and alphanumeric brand token exemption
_CAMELCASE_RE = re.compile(r"^[A-Za-z]+[A-Z][a-z]")
_ALPHANUM_BRAND_RE = re.compile(r"^[A-Za-z]+\d+")

def detect_copied_alien_english(inner_text: str, orig_en: str = "") -> list[str]:
    """Wall 2: Detect non-everyday English words copied from orig_en into hi without false-flagging
    stretched vocals or capitalized places/names."""
    clean_hi = STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(inner_text)))
    
    # V13-43/44: Pre-clean mojibake and garbled tokens before analysis
    clean_hi = _MOJIBAKE_RE.sub('"', clean_hi)
    clean_hi = _GARBLED_FIX_RE.sub("moan", clean_hi)
    clean_hi = _SPACED_PROFANITY_FIX_RE.sub("fucking", clean_hi)
    
    raw_hi_tokens = re.findall(r"[A-Za-z']+", clean_hi)
    hi_words = [t.lower().strip("'") for t in raw_hi_tokens if t.strip("'")]
    hi_set = set(hi_words)

    rare_hits = sorted(hi_set & _RARE_ALIEN_FALLBACK_WORDS)
    if not orig_en:
        return [f"copied_alien_english:{','.join(rare_hits[:4])}"] if rare_hits else []

    clean_en = STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(orig_en)))
    en_tokens_raw = [t.strip("'") for t in re.findall(r"[A-Za-z']+", clean_en) if t.strip("'")]
    en_lower_set = {w.lower() for w in en_tokens_raw if len(w) >= 4}
    en_stem_set = {_simple_en_stem(w) for w in en_lower_set}

    # Exempt proper nouns from clean_en: mid-sentence TitleCase, ALLCAPS, sentence-initial
    proper_nouns: set[str] = set()
    for idx, m in enumerate(re.finditer(r"[A-Za-z']+", clean_en)):
        tok = m.group(0).strip("'")
        if len(tok) < 3:
            continue
        low = tok.lower()
        if tok.isupper() and len(tok) >= 3 and low not in _RARE_ALIEN_FALLBACK_WORDS:
            proper_nouns.add(low)
        elif tok[0].isupper() and tok[1:].islower():
            prefix = clean_en[:m.start()].rstrip()
            if idx > 0 and prefix and prefix[-1] not in ".!?(\":;-":
                proper_nouns.add(low)
            elif low not in _ENGLISH_CONTENT_WORDS and low not in _RARE_ALIEN_FALLBACK_WORDS:
                proper_nouns.add(low)

    # V12-17: Also harvest mid-sentence TitleCase tokens from clean_hi to exempt proper nouns like "Cadillac"
    for _v17_idx, _v17_m in enumerate(re.finditer(r"[A-Za-z']+", clean_hi)):
        _v17_tok = _v17_m.group(0).strip("'")
        if len(_v17_tok) < 3:
            continue
        _v17_low = _v17_tok.lower()
        if _v17_tok[0].isupper() and _v17_tok[1:].islower():
            _v17_prefix = clean_hi[:_v17_m.start()].rstrip()
            if _v17_idx > 0 and _v17_prefix and _v17_prefix[-1] not in ".!?(\":;-":
                if _v17_low not in _RARE_ALIEN_FALLBACK_WORDS and _v17_low not in _ENGLISH_CONTENT_WORDS:
                    proper_nouns.add(_v17_low)

    # V12-39: Also exempt CamelCase tokens (e.g. "OnlyFans", "TikTok") and
    # alphanumeric brand tokens (e.g. "PS5", "iPhone13") appearing in clean_hi
    for _v39_m in re.finditer(r"[A-Za-z][A-Za-z0-9]+", clean_hi):
        _v39_tok = _v39_m.group(0)
        _v39_low = _v39_tok.lower()
        if _CAMELCASE_RE.match(_v39_tok) or _ALPHANUM_BRAND_RE.match(_v39_tok):
            proper_nouns.add(_v39_low)

    alien_hits: list[str] = list(rare_hits)
    for w in hi_words:
        if len(w) < 4:
            continue
        if is_pure_interjection_token(w):
            continue
        if (
            w in HINGLISH_MARKERS
            or w in EVERYDAY_URBAN_ALLOWLIST
            or w in _EXEMPT_INTERJ_AND_NAMES
            or w in proper_nouns
        ):
            continue
        # V12-16: Exempt "gag" when it appears as part of "gag reflex"
        if w == "gag" and _GAG_REFLEX_RE.search(clean_hi):
            continue
        stem = _simple_en_stem(w)
        if stem in EVERYDAY_URBAN_ALLOWLIST or stem in HINGLISH_MARKERS:
            continue
        # V12-14: Try additional candidate stems for inflected allowlisted words
        # (movies->movie, issues->issue, experienced->experience, conferences->conference)
        _cand_stems: set[str] = set()
        if len(w) >= 4:
            _cand_stems.add(w[:-1])
        if len(w) >= 5:
            _cand_stems.add(w[:-2])
            _cand_stems.add(w[:-2] + "e")
        if len(w) >= 6:
            _cand_stems.add(w[:-3] + "y")
        if any(len(s) >= 3 and (s in EVERYDAY_URBAN_ALLOWLIST or s in HINGLISH_MARKERS) for s in _cand_stems):
            continue
        if w in en_lower_set or (len(stem) >= 4 and stem in en_stem_set):
            if w not in alien_hits:
                alien_hits.append(w)

    if alien_hits:
        return [f"copied_alien_english:{','.join(alien_hits[:4])}"]
    return []

def detect_generalized_english_stutter(clean_text: str) -> list[str]:
    """Wall 4: Catch 1-letter, 2-letter, and triple stutters while permitting natural Hindi stutters."""
    tm = _TRIPLE_STUTTER_RE.search(clean_text)
    if tm:
        return [f"english_stutter_leak:{tm.group(0)}"]
    for m in _GENERIC_STUTTER_RE.finditer(clean_text):
        full_tok = m.group(0)
        root = (m.group(1) + m.group(2)).lower().strip("'")
        if root in _ALLOWED_HINDI_STUTTER_ROOTS or is_pure_interjection_token(root):
            continue
        return [f"english_stutter_leak:{full_tok}"]
    return []

def detect_verbose_word_bloat(inner_text: str, orig_en: str = "") -> list[str]:
    """Wall 5: Flag essay-style verbosity when a >=10-word English line balloons past 1.75x + 3 words."""
    if not orig_en:
        return []
    en_w = re.findall(r"[a-zA-Z0-9']+", STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(orig_en))))
    hi_w = re.findall(r"[a-zA-Z0-9']+", STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(inner_text))))
    if len(en_w) >= 10 and len(hi_w) > int(len(en_w) * 1.75) + 3:
        return [f"verbose_word_bloat:{len(en_w)}_to_{len(hi_w)}"]
    if 4 <= len(en_w) < 10 and len(hi_w) >= max(18, int(len(en_w) * 2.5) + 4):
        return [f"verbose_word_bloat:{len(en_w)}_to_{len(hi_w)}"]
    return []


_REMOTE_PLACE_RE = re.compile(r"\b(?:office|school|college|hospital|club|nightclub|shop|mall|store|uske\s+ghar|unke\s+ghar|wahan\s+par|wahan\s+pe)\b", re.I)
_DEIXIS_WAHAN_SUB_RE = re.compile(
    r"\b(main)\s+(wahan)\s+(se\s+(?:jaldi\s+|fatafat\s+|turant\s+)?(?:nikal|bhaag|hat|chala|chal|khisak|ja|utar|baahar))\b",
    re.I,
)

def autofix_deixis_wahan_se(inner_text: str) -> tuple[str, bool]:
    """Deterministically heal wrong deixis 'Main wahan se hat/nikal jaun' -> 'Main yahan se hat/nikal jaun'."""
    if not inner_text:
        return inner_text, False
    clean_low = strip_renpy_tags(inner_text).lower()
    if _REMOTE_PLACE_RE.search(clean_low) or not _DEIXIS_WAHAN_SUB_RE.search(clean_low):
        return inner_text, False
    result, br, bc = mask_tags(inner_text)
    def _rep(m: re.Match) -> str:
        w = m.group(2)
        y = "YAHAN" if w.isupper() else ("Yahan" if w[0].isupper() else "yahan")
        return f"{m.group(1)} {y} {m.group(3)}"
    result = _DEIXIS_WAHAN_SUB_RE.sub(_rep, result)
    result = unmask_tags(result, br, bc)
    return result, (result != inner_text)

# v2.1.11: Deterministic healers for tareeqa -> tarika & spelled English time numbers
_TAREEQA_FIX_RE = re.compile(r"\b(taree[qk])([ae])\b", re.IGNORECASE)
_EN_NUM_WORD_TO_DIGIT = {
    "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
}
_SPELLED_EN_TIME_FIX_RE = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty)\s+(seconds?|minutes?|hours?)\b",
    re.IGNORECASE,
)

def autofix_tareeqa(inner_text: str) -> tuple[str, bool]:
    if not inner_text or not _TAREEQA_FIX_RE.search(strip_renpy_tags(inner_text)):
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    def _rep(m: re.Match) -> str:
        stem, end = m.group(1), m.group(2).lower()
        base = "tarik" + end
        return base.upper() if stem.isupper() else (base[0].upper() + base[1:] if stem[0].isupper() else base)
    res = _TAREEQA_FIX_RE.sub(_rep, res)
    res = unmask_tags(res, br, bc)
    return res, (res != inner_text)

def autofix_spelled_time_numbers(inner_text: str) -> tuple[str, bool]:
    if not inner_text or not _SPELLED_EN_TIME_FIX_RE.search(strip_renpy_tags(inner_text)):
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    res = _SPELLED_EN_TIME_FIX_RE.sub(lambda m: f"{_EN_NUM_WORD_TO_DIGIT[m.group(1).lower()]} {m.group(2)}", res)
    res = unmask_tags(res, br, bc)
    return res, (res != inner_text)

_EK_STUFFING_CALQUE_RE = re.compile(
    r"\bek\s+(?:gag|handheld\s+vibrator|pantyhose|pigsty|paralegal|tribadism|electrostimulation|freeuse)\b",
    re.IGNORECASE,
)
_QUOTED_SPAN_RE = re.compile(r'\\?"([^"\n]{12,})\\?"')
_PROPER_NOUN_STUTTER_LINE_RE = re.compile(r"^\s*(?:[A-Za-z]-)?[A-Z][a-z]{2,}(?:\s*[?!.…]+)?\s*$")
_GADGET_PROPER_NOUN_RE = re.compile(r"^\s*(?:the\s+)?(?:[A-Z][a-z]+\s+){2,}\d+[?!.]*\s*$")

def _has_raw_english_quote_leak(clean_text: str) -> bool:
    for qm in _QUOTED_SPAN_RE.finditer(clean_text):
        qtxt = qm.group(1).strip()
        qwords = re.findall(r"[a-zA-Z']+", qtxt.lower())
        if len(qwords) >= 4:
            q_hi = sum(1 for w in qwords if w in HINGLISH_MARKERS and w not in AMBIGUOUS_ENG_HI_WORDS)
            q_en = sum(1 for w in qwords if w in ENGLISH_STRUCTURAL_STOPWORDS or w in _ENGLISH_CONTENT_WORDS)
            if q_hi == 0 and q_en >= 2:
                return True
    return False

# V12-11: Added ring(?:\s+ring)+!? for phone SFX exemption
# V12-12: Added hello again sweetie and oh right variants
_UI_OR_UNIVERSAL_EXEMPT_RE = re.compile(
    r"^(?:"
    r"doggy\s+style|cowgirl(?:\s*\(disabled\))?|vibrator\s+event|"
    r"ready!\s*set!\s*fight!|round\s+\d+!\s*fight!|c-c-combo\s+breaker!|"
    r"(?:heh,\s*)?(?:ugh\.{2,3}\s*fuck\.{2,3}\s*)?(?:i\s+)?love\s+you(?:,?\s+(?:too,?\s*)?(?:mommy|linda|sweetie|baby))?[.!?]*|"
    r"(?:goodnight,?\s*\.?\s*)?sweet\s+dreams[.!?]*|"
    r"excuse\s+me\?!|coffee\s+please\.?|what\s+the\s+fuck\?!|round\s+two\?!|"
    r"s-sexy\?|i\.\.\.\s*i\.\.\.|mmm!\s*uh\s+huh!\s*s-sure!\s*ahh\.{2,3}|"
    r"hmm\.{2,3}\s*medal\s+of\s+duty\?\s*call\s+of\s+honour\?|princess\.{2,3}\s*white\s+lady\?|"
    r"electroshock\s+vibrating\s+dildo\.?|umm\.{2,3}\s*beach\s+house\?|"
    r"la\s+la,?\s+oh\s+no\s+no\s+no!\s*despacito!|"
    r"ring(?:\s+ring)+!?|"
    r"hello\s+again,?\s+sweetie\.?|"
    r"oh,?\s+right\.{0,3}"
    r")$",
    re.IGNORECASE,
)

def is_ui_or_universal_exempt(spoken_only: str) -> bool:
    s = re.sub(r"\s{2,}", " ", (spoken_only or "")).strip()
    return bool(s and _UI_OR_UNIVERSAL_EXEMPT_RE.fullmatch(s))

def _is_narrow_universal_or_stutter_line(spoken_only: str) -> bool:
    s = (spoken_only or "").strip()
    if not s:
        return True
    if _GADGET_PROPER_NOUN_RE.fullmatch(s) or is_ui_or_universal_exempt(s):
        return True
    norm_s = re.sub(r"\b[A-Za-z]-([A-Za-z]{2,})", r"\1", s)
    norm_s = re.sub(r"\b[A-Za-z]-\s*", "", norm_s).strip()
    if _PROPER_NOUN_STUTTER_LINE_RE.fullmatch(s):
        tok = re.sub(r"^[A-Za-z]-", "", re.sub(r"[?!.…\s]+$", "", s)).lower()
        if tok in VOCATIVE_NAME_MAP or tok in _UNIVERSAL_GREETING_WORDS:
            return True
    toks = re.findall(r"[a-zA-Z']+", norm_s.lower())
    if toks and len(toks) <= 4 and all(w in _UNIVERSAL_GREETING_WORDS or is_pure_interjection_token(w) for w in toks):
        return True
    return False

_SPANISH_LYRIC_LINE_RE = re.compile(r"\b(?:despacito|quiero\s+respirar|cuello)\b", re.IGNORECASE)

def _is_violet_dwayne_brother_context(
    clean_lower: str,
    speaker: str | None = None,
    addressee: str = "unknown",
    rel_path: str = "",
    scene_speakers: list[str] | None = None,
) -> bool:
    sp = (speaker or "").strip().lower()
    ad = (addressee or "").strip().lower()
    if sp in {"caroline", "sara"} and ad in {"mc", "unknown"}:
        return False
    if re.search(r"(?:\[player_name\]|\bmc\b)\s+(?:ka|ke|ki)\s+bhai\b|\btum\s+mere\s+bhai\b", clean_lower):
        return False
    rp = (rel_path or "").lower()
    sc = {str(x).strip().lower() for x in (scene_speakers or [])}
    return bool(
        sp in {"violet", "dwayne"}
        or ad in {"violet", "dwayne"}
        or bool(sc & {"violet", "dwayne"})
        or re.search(r"\b(?:violet|dwayne)\b", clean_lower)
        or any(k in rp for k in ("vi_scenes", "vi_home", "cr3_vs", "vv2_as1"))
    )

def scan_style(
    inner_text: str,
    orig_en: str = "",
    speaker: str | None = None,
    rel_path: str = "",
    addressee: str = "unknown",
    scene_speakers: list[str] | None = None,
) -> list[str]:
    reasons = []
    clean_text = strip_renpy_tags(inner_text)
    
    # V13-43/44: Pre-clean mojibake and garbled tokens before analysis
    clean_text = _MOJIBAKE_RE.sub('"', clean_text)
    clean_text = _GARBLED_FIX_RE.sub("moan", clean_text)
    clean_text = _SPACED_PROFANITY_FIX_RE.sub("fucking", clean_text)
    
    clean_lower = clean_text.lower()
    if _SPANISH_LYRIC_LINE_RE.search(clean_lower):
        return []
    words = re.findall(r"[a-zA-Z']+", clean_lower)
    word_set = set(words)

    clean_no_cens = mask_censored_asterisks(clean_text)
    spoken_only = STAR_SPAN_RE.sub(" ", clean_no_cens).strip()
    spoken_words = re.findall(r"[a-zA-Z']+", spoken_only.lower())
    hinglish_count = sum(1 for w in spoken_words if w in HINGLISH_MARKERS and w not in AMBIGUOUS_ENG_HI_WORDS)
    has_hinglish = hinglish_count > 0
    eng_struct = sum(1 for w in spoken_words if w in ENGLISH_STRUCTURAL_STOPWORDS)
    eng_count = count_english_content_words(inner_text)

    all_universal_or_vocal = (
        (bool(spoken_words) and all(w in _UNIVERSAL_GREETING_WORDS or is_pure_interjection_token(w) for w in spoken_words))
        or _is_narrow_universal_or_stutter_line(spoken_only)
    )
    if spoken_only and not PURE_INTERJECTION_RE.fullmatch(spoken_only) and not all_universal_or_vocal:
        non_exempt_spoken = [w for w in spoken_words if w not in _EXEMPT_INTERJ_AND_NAMES and not is_pure_interjection_token(w)]
        orig_spoken = STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(orig_en))).strip().lower() if orig_en else ""
        orig_spoken_words = re.findall(r"[a-zA-Z']+", orig_spoken) if orig_spoken else []
        if (
            orig_en
            and len(spoken_words) >= 3
            and non_exempt_spoken
            and spoken_words == orig_spoken_words
            and (hinglish_count == 0 or ((eng_struct >= 2 or eng_count >= 2) and (hinglish_count / max(1, len(spoken_words))) < 0.25))
        ):
            reasons.append("untranslated_english")
        elif len(spoken_words) >= 2 and not has_hinglish and count_english_content_words(spoken_only) >= 2:
            reasons.append("untranslated_english")
        elif len(spoken_words) >= 3 and (
            (not has_hinglish and (eng_struct >= 2 or eng_count >= 2))
            or ((eng_struct >= 3 or eng_count >= 3) and (hinglish_count / max(1, len(spoken_words))) < 0.20)
        ):
            reasons.append("untranslated_english")
        elif orig_en and len(spoken_words) >= 2 and not has_hinglish and non_exempt_spoken:
            if spoken_words == orig_spoken_words:
                reasons.append("untranslated_english")
            elif len(words) >= 3:
                en_w = set(re.findall(r"[a-z]{3,}", orig_spoken))
                hi_w = set(re.findall(r"[a-z]{3,}", clean_lower))
                if len(en_w) >= 3 and (len(en_w & hi_w) / len(en_w)) >= 0.75:
                    reasons.append("untranslated_english")

    hit_lit = _find_literary_hits(word_set)
    if hit_lit: reasons.append(f"literary_or_stiff_word:{','.join(hit_lit[:4])}")
    hit_rel = sorted(word_set & BANNED_RELIGIOUS_WORDS)
    if hit_rel: reasons.append(f"banned_religious:{','.join(hit_rel)}")
    hit_voc = sorted(word_set & DISALLOWED_VOCAL_SOUNDS)
    if hit_voc: reasons.append(f"disallowed_vocal:{','.join(hit_voc)}")
    if _BHAI_RE.search(clean_lower) and not _is_violet_dwayne_brother_context(
        clean_lower, speaker=speaker, addressee=addressee, rel_path=rel_path, scene_speakers=scene_speakers
    ):
        reasons.append("banned_bhai")
    # V12-02b: extended orphaned_religious_strip to also catch (,/;/: artifacts from stripped religious text
    if re.search(r"(?:^|\(\s*)se\s+dua\b", clean_lower) or re.search(r"\(\s*[,;:]", clean_lower):
        reasons.append("orphaned_religious_strip")
    if _SPELLED_NUMBER_RE.search(clean_lower):
        reasons.append("spelled_number_words")
    if _ROBOTIC_DIGIT_IDIOM_RE.search(clean_lower):
        reasons.append("robotic_digit_idiom")

    if eng_count >= MAX_ENGLISH_CONTENT_WORDS:
        reasons.append(f"english_word_overload:{eng_count}_content_words")
    reasons.extend(check_english_loanword_dump(inner_text))

    reasons.extend(detect_copied_alien_english(inner_text, orig_en))
    reasons.extend(detect_generalized_english_stutter(clean_text))
    reasons.extend(detect_verbose_word_bloat(inner_text, orig_en))

    for flag_name, pat in BANNED_STEM_PATTERNS:
        if flag_name == "deixis_wahan_se_nikal" and _REMOTE_PLACE_RE.search(clean_lower):
            continue
        if pat.search(clean_lower):
            reasons.append(flag_name)
    if _NSFW_ANATOMY_CTX_RE.search(clean_lower) and _NSFW_BAD_ANATOMY_WORD_RE.search(clean_lower):
        reasons.append("nsfw_anatomy_cringe")
    # Rule SD-1 (Story Bible v1.3 §14): deterministic stage-direction check
    reasons.extend(check_sd1_stage_direction(inner_text, orig_en))

    # Intensity softening check when source has strong profanity (F-45)
    if orig_en:
        en_low = strip_renpy_tags(orig_en).lower()
        has_strong_src_prof = bool(re.search(r"\b(?:fuck\w*|shit\w*|damn\w*|bastard|asshole|bitch)\b", en_low))
        has_mild_soft_out = bool(re.search(r"\b(?:arre\s+baap\s+re|oh\s+dear|thoda\s+bura|quite\s+unfortunate|afsos)\b", clean_lower))
        has_real_prof_out = bool(re.search(r"\b(?:fuck\w*|shit\w*|damn\w*|bakwas|kamin[ae]|harami|saal[aei]|bhenchod|behenchod|chutiya|madarchod|bastard|asshole|bitch|ghatiya|kutta)\b", clean_lower))
        if has_strong_src_prof and has_mild_soft_out and not has_real_prof_out:
            reasons.append("profanity_intensity_softened")

    if _EK_STUFFING_CALQUE_RE.search(clean_lower):
        reasons.append("ek_stuffing_calque")
    if _has_raw_english_quote_leak(clean_text):
        reasons.append("raw_english_quote_leak")

    for sm in STAR_SPAN_RE.finditer(clean_no_cens):
        span = sm.group(0).strip()
        if not ALLOWED_STAR_CAPTION_RE.fullmatch(span):
            reasons.append(f"bad_star_caption:{span[:24]}")
            break

    if len(words) >= 4 and not has_hinglish and not all_universal_or_vocal and not PURE_INTERJECTION_RE.fullmatch(spoken_only or " "):
        reasons.append("semantic_hinglish_audit")

    return reasons

# V12-23: sense nahi banata -> sense nahi banta healer
_SENSE_NAHI_BANATA_RE = re.compile(r"\bsense\s+nahi\s+banata\b", re.IGNORECASE)

def autofix_sense_nahi_banata(inner_text: str) -> tuple[str, bool]:
    if not inner_text or not _SENSE_NAHI_BANATA_RE.search(strip_renpy_tags(inner_text)):
        return inner_text, False
    res, br, bc = mask_tags(inner_text)
    res = _SENSE_NAHI_BANATA_RE.sub(
        lambda m: "Sense nahi banta" if m.group(0)[0].isupper() else "sense nahi banta",
        res,
    )
    res = unmask_tags(res, br, bc)
    return res, (res != inner_text)