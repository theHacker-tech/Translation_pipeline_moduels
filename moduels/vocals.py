r"""Tier 2: Deterministic Pre-AI vocal & Rule SD-1 stage-direction handler.
[v2.1.4 Forge v1.3:
 - Rule SD-1 split: whisper-class (*whisper*, *whispering*, *whispers*, *whispered*) PRESERVED verbatim (case & asterisks exact)
 - Manner/temporal class (*quietly*, *silently*, *slowly*, *softly*, *gently*, *calmly*) translated to context-fit Hinglish
 - Deterministic zero-API SD-1 verifier (check_sd1_stage_direction) catching stripped/unbalanced asterisks,
   whisper over-translation, untranslated manner cues, verb phrases, and spoken-dialogue leakage
 - Standalone pure vocal / ellipsis lines cleanly resolved in Tier 2 (is_standalone=True)]
[V12-01: reverted Fix-15's \s* in CENSORED_ASTERISK_RE; added _SPACED_PROFANITY_ASTERISK_RE for f *ing / sh *t etc.]
[V12-10: added g+u+l+p+ to _SINGLE_INTERJ_CORE and _STRICT_NONVERBAL_CORE for standalone (Gulp! Gulp!) resolution]
[V12-37a: added y+a+w+n+ to _SINGLE_INTERJ_CORE and _STRICT_NONVERBAL_CORE for standalone (Yaaaawn...) resolution]
[V13-01: Changed docstring to raw string r\"\"\" to fix Python 3.13 syntax warning]
[V13-07, V13-17, V13-23, V13-24, V13-43: Added _sanitize_pre_guard for mojibake, homoglyphs, unescaped quotes,
 hallucinated tags, shortened hex codes, and broken thought parentheses]"""
import re

_VOCAL_BRACKET_RE = re.compile(r"\[\[|\]\]|\[[^\[\]]+\]")
_VOCAL_BRACE_RE   = re.compile(r"\{\{|\}\}|\{[^{}]+\}")
# V12-01: tight pattern — mid-word only (no \s* before *), so stage-direction opening * is never masked
CENSORED_ASTERISK_RE = re.compile(r"(?<=[A-Za-z0-9])\*(?=[A-Za-z0-9])")
# V12-01: narrow spaced-profanity pattern — only fires on explicit profanity stems + spaced *
_SPACED_PROFANITY_ASTERISK_RE = re.compile(
    r"(?:\b(?:f|sh|b|c|d|p)\s*\*(?=(?:ing|ck|it|tch|um|ss)\b)"
    r"|\bsh\s*\*(?=t\b))",
    re.IGNORECASE,
)

# V13-43: Mojibake normalizations
_MOJIBAKE_RE = re.compile(r"[â€œâ€\x9dâ€Ÿâ€]")
# V13-23: Cyrillic homoglyphs
_CYRILLIC_MAP = str.maketrans("АВЕКМНОРСТХаеорсух", "ABEKMHOPCTXaeopcyx")
# V13-07: Hallucinated tags
_HALLUCINATED_TAG_RE = re.compile(r"\[(?:Linda|Bob|Dad|Mom)\]|\{image=[^}]+\}")

def _sanitize_pre_guard(text: str) -> str:
    """V13-07/17/23/24/43: Pre-clean text before structure/vocal checks."""
    if not text:
        return text
    # Mojibake
    text = _MOJIBAKE_RE.sub('"', text)
    # Cyrillic homoglyphs
    text = text.translate(_CYRILLIC_MAP)
    # Unescaped inner quotes
    text = text.replace('\\"', '"')
    # Hallucinated tags
    text = _HALLUCINATED_TAG_RE.sub('', text)
    # Shortened hex
    text = re.sub(r"\{color=#([0-9a-fA-F])([0-9a-fA-F])([0-9a-fA-F])\}", r"{color=#\1\1\2\2\3\3}", text)
    # Thought parentheses parity
    if text.count("(") > text.count(")"):
        text += ")"
    elif text.count(")") > text.count("("):
        text = "(" + text
    return text

def mask_censored_asterisks(text: str) -> str:
    """Neutralize mid-word censored profanity asterisks (f*cking, sh*t, c*m) and
    spaced variants (f *ing, sh *t) without touching stage directions or *star-spans* (V12-01)."""
    if not text or "*" not in text:
        return text
    text = CENSORED_ASTERISK_RE.sub("_", text)
    text = _SPACED_PROFANITY_ASTERISK_RE.sub(lambda m: m.group(0).replace("*", "_"), text)
    return text

def _mask_renpy_tags_local(text: str) -> tuple[str, list[str], list[str]]:
    brackets = _VOCAL_BRACKET_RE.findall(text)
    res = text
    for i, m in enumerate(brackets):
        res = res.replace(m, f"__VBR_{i}__", 1)
    braces = _VOCAL_BRACE_RE.findall(res)
    for i, m in enumerate(braces):
        res = res.replace(m, f"__VBC_{i}__", 1)
    return res, brackets, braces

def _unmask_renpy_tags_local(text: str, brackets: list[str], braces: list[str]) -> str:
    res = text
    for i, m in enumerate(braces):
        res = res.replace(f"__VBC_{i}__", m)
    for i, m in enumerate(brackets):
        res = res.replace(f"__VBR_{i}__", m)
    return res

def collapse_stretched_letters(text: str, keep: int = 1) -> str:
    """Collapse runs of 3+ identical ASCII letters (e.g. 'Snooore' -> 'Snore', 'Shluuuurrrrrp' -> 'Shlurp')."""
    if keep == 2:
        return re.sub(r"([a-zA-Z])\1{2,}", r"\1\1", text)
    return re.sub(r"([a-zA-Z])\1{2,}", r"\1", text)

SILENT_VISUAL_EMOTES = {
    "blush", "blushes", "blushed", "blushing",
    "smirk", "smirks", "smirked", "smirking",
    "frown", "frowns", "frowned", "frowning",
    "pout", "pouts", "pouted", "pouting",
    "nod", "nods", "nodded", "nodding",
    "shrug", "shrugs", "shrugged", "shrugging",
}

BLOCKED_VOCAL_SOUND_MAP = {
    "sigh":       "haah...",
    "sighs":      "haah...",
    "sighed":     "haah...",
    "sighing":    "haah...",
    "pant":       "huff...",
    "pants":      "huff...",
    "panted":     "huff...",
    "panting":    "huff...",
    "gasp":       "aah!",
    "gasps":      "aah!",
    "gasped":     "aah!",
    "gasping":    "aah!",
    "yawn":       "uhh...",
    "yawns":      "uhh...",
    "yawned":     "uhh...",
    "yawning":    "uhh...",
    "angdai":     "uhh...",
    "jamayi":     "uhh...",
    "jamaai":     "uhh...",
    "jambhai":    "uhh...",
    "gag":        "khkh...",
    "gags":       "khkh...",
    "gagged":     "khkh...",
    "gagging":    "khkh...",
    "hic":        "uh!",
    "hiccup":     "uh!",
    "hiccups":    "uh!",
    "hiccuped":   "uh!",
    "snore":      "Zzz...",
    "snores":     "Zzz...",
    "snored":     "Zzz...",
    "snoring":    "Zzz...",
    "shlurp":     "*Shlurp...*",
    "slurp":      "*Shlurp...*",
    "slurps":     "*Shlurp...*",
    "slurping":   "*Shlurp...*",
    "glompf":     "*Mppf...*",
    "glomp":      "*Mppf...*",
    "cough":      "khkh...",
    "coughs":     "khkh...",
    "coughed":    "khkh...",
    "groan":      "ugh...",
    "groans":     "ugh...",
    "whimper":    "mmm...",
    "whimpers":   "mmm...",
    "sniff":      "snff...",
    "sniffle":    "snff...",
    "sneeze":     "aachoo!",
    "chuckle":    "hehe...",
    "chuckles":   "hehe...",
    "giggle":     "hehe...",
    "giggles":    "hehe...",
    "sob":        "uhh...",
    "sobs":       "uhh...",
    "shudder":    "uhh...",
    "shudders":   "uhh...",
    "shuddering": "uhh...",
    "shiver":     "uhh...",
    "shivers":    "uhh...",
    "tremble":    "uhh...",
    "trembles":   "uhh...",
    "flinch":     "uh!",
    "flinches":   "uh!",
    "wince":      "ugh...",
    "winces":     "ugh...",
    "blush":      "",
    "blushes":    "",
    "smirk":      "",
    "smirks":     "",
    "frown":      "",
    "frowns":     "",
    "pout":       "",
    "pouts":      "",
    "nod":        "",
    "nods":       "",
    "shrug":      "",
    "shrugs":     "",
}

DISALLOWED_VOCAL_SOUNDS = set(BLOCKED_VOCAL_SOUND_MAP.keys()) - {"shlurp", "snoring", "gag"}

_MULTIWORD_STAR_VOCALS = [
    (re.compile(r"\*\s*(?:deep|heavy|loud|soft|ragged|fast|shallow|slow)\s+breath(?:ing|s)?[.!?~]*\s*\*", re.I), "Haah... huff..."),
    (re.compile(r"\*\s*breath(?:ing|s)?\s+(?:deeply|heavily|hard|fast|loudly|softly)[.!?~]*\s*\*", re.I),        "Haah... huff..."),
    (re.compile(r"\*\s*(?:heavy|loud|soft|fast)\s+(?:panting|moaning|gasping|groaning)[.!?~]*\s*\*", re.I),      "Huff... aah..."),
    (re.compile(r"\*\s*(?:panting|moaning|gasping|groaning)\s+(?:heavily|loudly|softly|fast)[.!?~]*\s*\*", re.I),"Huff... aah..."),
    (re.compile(r"\*\s*(?:pant|huff)(?:[.!?,\s]+(?:pant|huff))+[.!?~]*\s*\*", re.I),                             "Huff... huff..."),
    (re.compile(r"\*\s*(?:cough|khkh)(?:[.!?,\s]+(?:cough|khkh))+[.!?~]*\s*\*", re.I),                           "khkh..."),
    (re.compile(r"\*\s*(?:gulp|gulps|gulped)(?:[.!?,\s]+(?:gulp|gulps|gulped))*[.!?~]*\s*\*", re.I),             "*Gulp*"),
    (re.compile(r"\*\s*(?:suck|slurp|shlurp|lick)(?:[.!?,\s]+(?:suck|slurp|shlurp|lick))+[.!?~]*\s*\*", re.I),   "*Shlurp...*"),
    (re.compile(r"\*\s*(?:suck(?:ing|s)?|slurp(?:ing|s)?|shlurp(?:ing|s)?|lick(?:ing|s)?)[.!?~]*\s*\*", re.I),   "*Shlurp...*"),
    (re.compile(r"\*\s*kiss(?:ing|es)?[.!?~]*\s*\*", re.I),                                                      "*Mwah...*"),
    (re.compile(r"\*\s*snore(?:[.!?,\s]+snore)+[.!?~]*\s*\*", re.I),                                             "Zzz..."),
    (re.compile(r"\*\s*snor(?:e|es|ing)[.!?~]*\s*\*", re.I),                                                     "Zzz..."),
    (re.compile(r"\*\s*glompf+[.!?~]*\s*\*", re.I),                                                              "*Mppf...*"),
    (re.compile(r"\*\s*(?:chos|choos|chaat)(?:[.!?,\s]+(?:chos|choos|chaat))+[.!?~]*\s*\*", re.I),               "*Shlurp...*"),
    (re.compile(r"\*\s*(?:siskari\w*|aahein|karah\w*)[.!?~]*\s*\*", re.I),                                       "Aah... mmm..."),
    (re.compile(r"\*\s*(?:gharrat\w*|kharrat\w*|gharr(?:\.{2,3}\s*gharr)?|kharr(?:\.{2,3}\s*kharr)?)[.!?~]*\s*\*", re.I), "Zzz..."),
]

_BARE_LEADING_VOCAL_RE = re.compile(
    r"^(\s*(?:__V(?:BR|BC)_\d+__\s*)*)(sigh|gasp|yawn|groan|pant|cough|sniff|chuckle|giggle)(?:\.{2,3}|!+)(?=\s+)",
    re.IGNORECASE,
)

_BLOCKED_VOCAL_WORDS_PATTERN = "|".join(sorted(BLOCKED_VOCAL_SOUND_MAP.keys(), key=len, reverse=True))
_STAR_BLOCKED_VOCAL_RE = re.compile(rf"\*\s*({_BLOCKED_VOCAL_WORDS_PATTERN})[.!?,;~]*\s*\*", re.IGNORECASE)
_BARE_BLOCKED_VOCAL_RE = re.compile(rf"\b({_BLOCKED_VOCAL_WORDS_PATTERN})\b", re.IGNORECASE)
_INLINE_ACTION_VOCAL_RE = re.compile(
    rf"\*\s*({_BLOCKED_VOCAL_WORDS_PATTERN}|gulp|gulps|gulped)[.!?,;~]*\s*\*",
    re.IGNORECASE,
)
_TAG_PLACEHOLDER_RE = re.compile(r"__V(?:BR|BC)_\d+__")

STAR_SPAN_RE = re.compile(r"\*[^*\n]{1,120}\*")

# Rule SD-1 patterns (Story Bible v1.3)
LEADING_STAR_RE = re.compile(r"^\s*(?:\{[^{}]+\}\s*)*(\*[^*\n]{1,80}\*)")
WHISPER_CLASS_INNER_RE = re.compile(r"^whisper(?:ing|s|ed)?(?:\.{0,3})$", re.IGNORECASE)
MANNER_CLASS_ENGLISH_INNER_RE = re.compile(r"^(?:quietly|silently|slowly|softly|gently|calmly)(?:\.{0,3})$", re.IGNORECASE)
_SD1_VERB_PHRASE_INNER_RE = re.compile(
    r"\b(?:bola|boli|bole|kaha|kahi|karke|bolte|bolti|kehte|kehti|fusfusa\w*)\b",
    re.IGNORECASE,
)
_SD1_SPOKEN_LEAKAGE_RE = re.compile(
    r"(?:^\s*(?:whisper(?:ing|s|ed)?|dheere\s+se|chupke\s+se|fusfusate\s+hue)\s+(?=[a-zA-Z\[])"
    r"|\b(?:whisper\s+karke\s+bol\w*|dheere\s+se\s+bol(?:a|i|e|kar)|fusfusate\s+hue\s+bol\w*)\b)",
    re.IGNORECASE,
)

_SINGLE_INTERJ_CORE = (
    r"(?:[a-zA-Z]-)?"
    r"(?:"
    r"h+u+h+|h+m+|h+e+h+|o+h+!h*|o+h+|a+h+|a+y+a+h*|u+h+|u+h+g+h*|m+m+|m+n+m+|u+m+|h+f+|h+a+h+|h+u+f+|k+h+k+h+|u+g+h+|"
    r"(?:h+e+){2,}|a*(?:h+a+){2,}h*|h+a+h*|m+w+a+h+(?:a+h*)*|h+i+|h+e+y+|m+w+a+h+|n*m+p+f+|h+m+p+f+|"
    r"s+h+l+u+r+p+|z+z+|a+r+g+h+|g+a+h+|e+k+|a+h+e+m+|o+w+|m+e+h+|h+i+-y+a+h+|t+a+-d+a+|h\.+n\.+g|"
    r"w+o+a+h+|w+h+o+a+|w+o+w+|h+n+g+h*|s+n+f+|a+c+h+o+|p+s+t+|u+f+|s+h+|o+o+p+s+|a+w+|"
    r"y+u+c+k+|y+e+a+h+|y+e+s+|n+o+|o+k+a*y*|f+u+c+k+|s+h+i+t+|d+a+m+n+|g+o+s+h+|o+o+f+|e+h+|"
    r"n+m+|a+h+m+|o+w+i+e+|o+u+c+h+|h+o{2,}|o+i+h+|l+a+(?:[\s,!-]+l+a+)+|w+o+o+h+o+|g+l+m+p+f+|(?:a+y+){2,}a*h*|"
    r"e+a+y+a+h+|h+g+h+|y+e{2,}|m+f+|g+u+l+p+|y+a+w+n+"
    r")"
)
PURE_INTERJECTION_RE = re.compile(
    rf"^(?:{_SINGLE_INTERJ_CORE}|[\W_\d]+|\s)+$",
    re.IGNORECASE,
)

_STRICT_NONVERBAL_CORE = (
    r"(?:[a-zA-Z]-)?"
    r"(?:"
    r"h+u+h+|h+m+|h+e+h+|o+h+!h*|o+h+|a+h+|a+y+a+h*|u+h+|u+h+g+h*|m+m+|m+n+m+|u+m+|h+f+|h+a+h+|h+u+f+|k+h+k+h+|u+g+h+|"
    r"(?:h+e+){2,}|a*(?:h+a+){2,}h*|h+a+h*|m+w+a+h+(?:a+h*)*|m+w+a+h+|n*m+p+f+|h+m+p+f+|"
    r"s+h+l+u+r+p+|z+z+|a+r+g+h+|g+a+h+|e+k+|a+h+e+m+|o+w+|m+e+h+|h+i+-y+a+h+|t+a+-d+a+|h\.+n\.+g|"
    r"w+o+a+h+|w+h+o+a+|w+o+w+|h+n+g+h*|s+n+f+|a+c+h+o+|p+s+t+|u+f+|s+h+|o+o+p+s+|a+w+|"
    r"y+u+c+k+|o+o+f+|e+h+|"
    r"n+m+|a+h+m+|o+w+i+e+|o+u+c+h+|h+o{2,}|o+i+h+|l+a+(?:[\s,!-]+l+a+)+|w+o+o+h+o+|g+l+m+p+f+|(?:a+y+){2,}a*h*|"
    r"e+a+y+a+h+|h+g+h+|y+e{2,}|m+f+|g+u+l+p+|y+a+w+n+"
    r")"
)
STRICT_STANDALONE_VOCAL_RE = re.compile(
    rf"^(?:{_STRICT_NONVERBAL_CORE}|[\W_\d]+|\s)+$",
    re.IGNORECASE,
)

ALLOWED_STAR_CAPTION_RE = re.compile(
    r"^\*\s*(?:"
    r"whisper(?:ing|s|ed)?\.{0,3}"
    r"|(?:dheere\s+se|chupke\s+se|aaram\s+se|chup\s*chaap|bina\s+awaaz|shanti\s+se|sukoon\s+se"
    r"|halke\s+se|naram\s+awaaz\s+mein|narmi\s+se|sust\s+tareeke\s+se)\.{0,3}"
    r"|(?:gulp|shlurp|shlick|slurp|mppf|mmmpf|mwah|moan|zzz|kiss|smack|thud)\.{0,3}(?:\s+(?:gulp|shlurp|shlick|slurp|mppf|mmmpf|mwah|moan|zzz|kiss|smack|thud)\.{0,3}){0,2}"
    r")\s*\*$",
    re.IGNORECASE,
)

_SD1_EXPLICIT_WHISPER_LEAK_RE = re.compile(
    r"\b(?:whisper\s+karke\s+bol\w*|fusfusate\s+hue\s+bol\w*)\b",
    re.IGNORECASE,
)

def check_sd1_stage_direction(inner_text: str, orig_en: str = "") -> list[str]:
    flags: list[str] = []
    if not inner_text:
        return flags

    hi_clean = mask_censored_asterisks(_VOCAL_BRACE_RE.sub(" ", _VOCAL_BRACKET_RE.sub(" ", inner_text)).strip())
    en_clean = mask_censored_asterisks(_VOCAL_BRACE_RE.sub(" ", _VOCAL_BRACKET_RE.sub(" ", orig_en or "")).strip())

    if hi_clean.count("*") % 2 == 1:
        flags.append("sd1_unbalanced_asterisk")

    src_spans = [m.group(0).strip() for m in STAR_SPAN_RE.finditer(en_clean)] if en_clean else []
    hi_spans = [m.group(0).strip() for m in STAR_SPAN_RE.finditer(hi_clean)]
    hi_inners = [sp[1:-1].strip() for sp in hi_spans]

    if src_spans:
        src_whisper_inners = [sp[1:-1].strip() for sp in src_spans if WHISPER_CLASS_INNER_RE.fullmatch(sp[1:-1].strip())]
        src_manner_inners = [sp[1:-1].strip() for sp in src_spans if MANNER_CLASS_ENGLISH_INNER_RE.fullmatch(sp[1:-1].strip())]

        remaining_hi = list(hi_inners)
        for w_in in src_whisper_inners:
            if w_in in remaining_hi:
                remaining_hi.remove(w_in)
            else:
                matched_eng_wh = next((cand for cand in remaining_hi if WHISPER_CLASS_INNER_RE.fullmatch(cand)), None)
                if matched_eng_wh is not None:
                    remaining_hi.remove(matched_eng_wh)
                elif not hi_spans:
                    if "sd1_unbalanced_asterisk" not in flags:
                        flags.append("sd1_asterisks_stripped")
                else:
                    bad_cand = remaining_hi[0] if remaining_hi else hi_inners[0]
                    flags.append(f"sd1_whisper_overtranslated:*{bad_cand[:22]}*")

        if src_manner_inners:
            if len(hi_spans) < len(src_whisper_inners) + len(src_manner_inners):
                if "sd1_unbalanced_asterisk" not in flags and "sd1_asterisks_stripped" not in flags:
                    flags.append("sd1_asterisks_stripped")
            for sp, hi_in in zip(hi_spans, hi_inners):
                if MANNER_CLASS_ENGLISH_INNER_RE.fullmatch(hi_in):
                    flags.append(f"sd1_manner_untranslated:{sp[:24]}")
                elif WHISPER_CLASS_INNER_RE.fullmatch(hi_in) and hi_in not in src_whisper_inners:
                    flags.append(f"sd1_manner_swapped_to_whisper:{sp[:24]}")
                elif _SD1_VERB_PHRASE_INNER_RE.search(hi_in):
                    flags.append(f"sd1_verb_phrase:{sp[:24]}")
                elif not ALLOWED_STAR_CAPTION_RE.fullmatch(sp):
                    flags.append(f"bad_star_caption:{sp[:24]}")

        if len(hi_spans) > len(src_spans):
            flags.append(f"sd1_extra_stage_direction:{len(src_spans)}_to_{len(hi_spans)}")

        spoken_rest = STAR_SPAN_RE.sub(" ", hi_clean).strip()
        if spoken_rest and _SD1_SPOKEN_LEAKAGE_RE.search(spoken_rest):
            flags.append("sd1_spoken_leakage")
    else:
        for sp, hi_in in zip(hi_spans, hi_inners):
            if _SD1_VERB_PHRASE_INNER_RE.search(hi_in):
                flags.append(f"sd1_verb_phrase:{sp[:24]}")
        if _SD1_EXPLICIT_WHISPER_LEAK_RE.search(hi_clean):
            flags.append("sd1_spoken_leakage")

    return flags

def is_pure_interjection_token(tok: str) -> bool:
    t = (tok or "").strip(".,!?;:\"'()[]* ")
    if not t:
        return True
    if PURE_INTERJECTION_RE.fullmatch(t):
        return True
    c1 = collapse_stretched_letters(t, keep=1)
    c2 = collapse_stretched_letters(t, keep=2)
    return bool(PURE_INTERJECTION_RE.fullmatch(c1) or PURE_INTERJECTION_RE.fullmatch(c2))

def _normalize_stretched_star_spans(text: str) -> str:
    def _norm_span(m: re.Match) -> str:
        full = m.group(0)
        if ALLOWED_STAR_CAPTION_RE.fullmatch(full):
            return full
        inner = full[1:-1].strip()
        collapsed = collapse_stretched_letters(inner, keep=1)
        if collapsed.lower() != inner.lower():
            test_span = f"*{collapsed}*"
            if _STAR_BLOCKED_VOCAL_RE.fullmatch(test_span) or any(p.search(test_span) for p, _ in _MULTIWORD_STAR_VOCALS):
                return test_span
        return full
    return STAR_SPAN_RE.sub(_norm_span, text)

def preprocess_vocals(text: str) -> tuple[str, bool]:
    if not text or not text.strip():
        return text, False

    # V13-07/17/23/24/43: Pre-sanitize before any vocal/structure matching
    text = _sanitize_pre_guard(text)

    masked, brackets, braces = _mask_renpy_tags_local(text.strip())
    raw = _normalize_stretched_star_spans(masked)

    raw_plain = mask_censored_asterisks(_TAG_PLACEHOLDER_RE.sub(" ", raw).strip())
    if raw_plain:
        star_sps = STAR_SPAN_RE.findall(raw_plain)
        if not star_sps:
            if STRICT_STANDALONE_VOCAL_RE.fullmatch(raw_plain):
                return _unmask_renpy_tags_local(raw, brackets, braces), True
        elif all(ALLOWED_STAR_CAPTION_RE.fullmatch(sp.strip()) for sp in star_sps):
            outside_stars = STAR_SPAN_RE.sub(" ", raw_plain).strip()
            if not outside_stars or STRICT_STANDALONE_VOCAL_RE.fullmatch(outside_stars):
                return _unmask_renpy_tags_local(raw, brackets, braces), True

    def _lead_repl(m: re.Match) -> str:
        snd = BLOCKED_VOCAL_SOUND_MAP.get(m.group(2).lower(), "haah...")
        if snd and m.group(2)[0].isupper():
            snd = snd[0].upper() + snd[1:]
        return f"{m.group(1)}{snd}"
    raw = _BARE_LEADING_VOCAL_RE.sub(_lead_repl, raw)

    replaced_multi = raw
    multi_hit = False
    for pat, repl in _MULTIWORD_STAR_VOCALS:
        new_s = pat.sub(repl, replaced_multi)
        if new_s != replaced_multi:
            multi_hit = True
            replaced_multi = new_s
    if multi_hit:
        replaced_multi = re.sub(r"\s{2,}", " ", replaced_multi).strip()
        check_no_tags = _TAG_PLACEHOLDER_RE.sub(" ", replaced_multi).strip()
        if check_no_tags and (
            PURE_INTERJECTION_RE.fullmatch(check_no_tags)
            or ALLOWED_STAR_CAPTION_RE.fullmatch(check_no_tags)
            or (
                all(ALLOWED_STAR_CAPTION_RE.fullmatch(sp.strip()) for sp in STAR_SPAN_RE.findall(check_no_tags))
                and not STAR_SPAN_RE.sub("", check_no_tags).strip()
            )
        ):
            return _unmask_renpy_tags_local(replaced_multi, brackets, braces), True
        raw = replaced_multi

    raw_no_tags = _TAG_PLACEHOLDER_RE.sub(" ", raw).strip()
    star_matches = _STAR_BLOCKED_VOCAL_RE.findall(raw_no_tags)
    remainder_after_star = _STAR_BLOCKED_VOCAL_RE.sub("", raw_no_tags)
    remainder_after_bare = _BARE_BLOCKED_VOCAL_RE.sub("", remainder_after_star)

    if (star_matches or _BARE_BLOCKED_VOCAL_RE.search(raw_no_tags)) and re.fullmatch(
        r"[\s.,!?;:\-~*\(\)\[\]]*", remainder_after_bare
    ):
        tokens = _BARE_BLOCKED_VOCAL_RE.findall(raw_no_tags)
        all_silent_emotes = bool(tokens) and all(tok.lower() in SILENT_VISUAL_EMOTES for tok in tokens)
        if all_silent_emotes:
            out_inner = "..."
        else:
            mapped = []
            for tok in tokens:
                snd = BLOCKED_VOCAL_SOUND_MAP.get(tok.lower(), "uhh...")
                if not snd:
                    continue
                if len(mapped) >= 2 and mapped[-1] == snd and mapped[-2] == snd:
                    continue
                mapped.append(snd)
            out_inner = " ".join(mapped) if mapped else "..."

        def _replace_first_vocal(s: str, replacement: str) -> str:
            done = [False]
            def _sub_fn(_m: re.Match) -> str:
                if not done[0]:
                    done[0] = True
                    return replacement
                return ""
            s2 = _STAR_BLOCKED_VOCAL_RE.sub(_sub_fn, s)
            if not done[0]:
                s2 = _BARE_BLOCKED_VOCAL_RE.sub(_sub_fn, s2)
            else:
                s2 = _BARE_BLOCKED_VOCAL_RE.sub("", s2)
            return re.sub(r"\s{2,}", " ", s2).strip()

        out_masked = _replace_first_vocal(raw, out_inner)
        return _unmask_renpy_tags_local(out_masked, brackets, braces), True

    def _replace_inline_star(m: re.Match) -> str:
        full = m.group(0)
        if ALLOWED_STAR_CAPTION_RE.fullmatch(full):
            return full
        word = m.group(1).lower()
        mapped_snd = BLOCKED_VOCAL_SOUND_MAP.get(word, "")
        return f" {mapped_snd} " if mapped_snd else " "

    cleaned = _INLINE_ACTION_VOCAL_RE.sub(_replace_inline_star, raw)
    cleaned = re.sub(r"\*\s*[.,!?\-~]*\s*\*", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned).strip()

    cleaned_no_tags = _TAG_PLACEHOLDER_RE.sub(" ", cleaned).strip()
    if not cleaned_no_tags:
        return _unmask_renpy_tags_local(raw, brackets, braces), False
    return _unmask_renpy_tags_local(cleaned, brackets, braces), False

def unwrap_plain_vocal_stars(text: str) -> str:
    def _fn(m: re.Match) -> str:
        full = m.group(0)
        if ALLOWED_STAR_CAPTION_RE.fullmatch(full):
            return full
        inner = full[1:-1].strip()
        if inner and PURE_INTERJECTION_RE.fullmatch(inner):
            return inner
        return full
    text = STAR_SPAN_RE.sub(_fn, text)
    text = re.sub(r"\*\s*[.,!?\-~]*\s*\*", " ", text)
    return text