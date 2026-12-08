"""Tier 2: Phase 1 initial translation triage (strips *...* cues before checking).
[v2.1.5 Forge v1.3:
 - NEVER skips short kinship/override greetings ("Thanks, Mom!", "Hi, Dad!", "Hey, Aunt Lisa!")
 - NEVER skips lines carrying English manner stage directions (*quietly*, *slowly*, etc.)
 - NEVER skips short 1-3 word English phrases ("No way!", "Why?", "Who?", "See ya!", "Nice try!", "Yes!", "No!")]
[V12-37b: in the short-line zero-hinglish early-return, also force translation when any word is neither a
 HINGLISH_MARKER nor a pure interjection token (e.g. "Hehe! Pervert!" routes to AI instead of being skipped)]"""
import re
from .canon import VOCATIVE_NAME_MAP
from .guards_structural import is_asset_or_path, strip_renpy_tags
from .guards_style import (
    AMBIGUOUS_ENG_HI_WORDS,
    ENGLISH_STRUCTURAL_STOPWORDS,
    HINGLISH_MARKERS,
    LOANWORD_WHITELIST,
    _UNIVERSAL_GREETING_WORDS,
    count_english_content_words,
    is_ui_or_universal_exempt,
)
from .vocals import (
    MANNER_CLASS_ENGLISH_INNER_RE,
    STAR_SPAN_RE,
    STRICT_STANDALONE_VOCAL_RE,
    is_pure_interjection_token,
    mask_censored_asterisks,
)

_FORCE_TRANSLATE_KINSHIP_WORDS = {
    "mom", "mum", "mummy", "mommy", "mother", "dad", "daddy", "father", "papa",
    "aunt", "auntie", "aunty", "uncle", "sis", "sister", "bro", "brother",
    "son", "nephew", "niece", "cousin", "employee",
    "lisa", "jazmin", "yasmin", "cider", "headmaster",
}

# Short English question/response/slang words that MUST trigger translation when hinglish_count == 0
_SHORT_ENGLISH_TRIGGERS = {
    "why", "who", "how", "what", "where", "when", "which", "whose",
    "yes", "no", "nope", "yep", "yeah", "way", "see", "ya", "try", "nice", "good",
    "sure", "thing", "really", "course", "never", "mind", "shut", "up", "down",
    "come", "stop", "help", "wait", "go", "let's", "lets", "ready", "done",
    "fine", "job", "right", "wrong", "true", "false", "please", "sorry", "thanks",
    "here", "there", "now", "later", "soon", "maybe", "always", "nothing", "something",
    "everything", "everyone", "nobody", "someone", "anyone", "okay", "fuck", "fucking", "shit",
}

def needs_initial_translation(text: str) -> bool:
    if not text or is_asset_or_path(text):
        return False
    has_bracket_tag = "[" in text and "]" in text
    clean = mask_censored_asterisks(strip_renpy_tags(text).strip())

    # Any untranslated English manner stage direction (*quietly*, *slowly*, etc.) MUST route to AI
    for sm in STAR_SPAN_RE.finditer(clean):
        inner = sm.group(0)[1:-1].strip()
        if MANNER_CLASS_ENGLISH_INNER_RE.fullmatch(inner):
            return True

    spoken_only = STAR_SPAN_RE.sub(" ", clean).strip()
    if not spoken_only or STRICT_STANDALONE_VOCAL_RE.fullmatch(spoken_only) or is_ui_or_universal_exempt(spoken_only):
        return False
    words = re.findall(r"[a-zA-Z']+", spoken_only.lower())
    if not words:
        return False

    hinglish_count = sum(1 for w in words if w in HINGLISH_MARKERS and w not in AMBIGUOUS_ENG_HI_WORDS)

    # Never bypass translation when short greeting contains kinship/alias/employee terms
    if any(w in _FORCE_TRANSLATE_KINSHIP_WORDS for w in words):
        if hinglish_count == 0:
            return True

    # Pure name + non-verbal interjection callouts (e.g. "Liza? Yazmin!", "Hey, Bob!", "Good afternoon, Linda!")
    name_words = [w for w in words if w in VOCATIVE_NAME_MAP and w not in _FORCE_TRANSLATE_KINSHIP_WORDS]
    non_name_words = [w for w in words if w not in VOCATIVE_NAME_MAP and not STRICT_STANDALONE_VOCAL_RE.fullmatch(w)]
    if not non_name_words and not any(w in _FORCE_TRANSLATE_KINSHIP_WORDS for w in words):
        return False
    if (
        not has_bracket_tag
        and name_words
        and not any(w in _FORCE_TRANSLATE_KINSHIP_WORDS for w in words)
        and all(w in _UNIVERSAL_GREETING_WORDS for w in non_name_words)
    ):
        return False

    eng_struct = sum(1 for w in words if w in ENGLISH_STRUCTURAL_STOPWORDS)
    eng_content = count_english_content_words(spoken_only)
    eng_short = sum(1 for w in words if w in _SHORT_ENGLISH_TRIGGERS)
    eng_any = sum(1 for w in non_name_words if w in ENGLISH_STRUCTURAL_STOPWORDS or w in LOANWORD_WHITELIST) + eng_content + eng_short

    if hinglish_count == 0:
        if len(words) <= 3 and eng_any == 0 and not has_bracket_tag:
            # V12-37b: Even in this short-line zero-hinglish path, force translation if any word is
            # neither a known Hinglish marker nor a pure vocal/interjection token.
            # Catches mixed lines like "Hehe! Pervert!" where "pervert" must be localized.
            if any(
                w not in HINGLISH_MARKERS and not is_pure_interjection_token(w)
                for w in words
            ):
                return True
            return False
        return True
    if len(words) >= 3 and (eng_struct >= 3 or eng_content >= 3) and (hinglish_count / max(1, len(words))) < 0.25:
        return True
    return False