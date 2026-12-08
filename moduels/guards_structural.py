"""Tier 3 (Priority 1): Hard Structural Gatekeeper.
Enforces tag integrity (missing + added + multiplicity + nesting + %s/{{ escapes),
null/sentinel rejection, pre-filter non-Latin script check, colon-gated speaker strip,
tone-safe content filtering, and widened duplicate shift detection.
[Stage 1 + Stage 2 Patch: F-01, F001, F-02, F005, D-RUN2-01, D-RUN2-02, D-RUN2-08, D-RUN2-09,
 F-08, B-RUN4-01, B-RUN4-02, B-RUN4-04, B-RUN4-08]
[V13-07: Added _normalize_hex_colors to fix dropped/shortened hex codes before tag parity checks]
[M02: Added strict \brab\b check to scan_structural]"""
from collections import Counter
import re
import unicodedata
from .canon import CANONICAL_PLACEHOLDER_VAR_KEYS, PLAYER_ALIAS_PLACEHOLDER_KEYS
from .vocals import STAR_SPAN_RE, mask_censored_asterisks, preprocess_vocals, unwrap_plain_vocal_stars

BRACKET_TAG_RE = re.compile(r"\[\[|\]\]|\[[^\[\]]+\]")
BRACE_TAG_RE   = re.compile(r"\{\{|\}\}|\{[^{}]+\}")
INVISIBLE_FORMAT_RE = re.compile(r"[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
NON_LATIN_SCRIPT_RE = re.compile(
    r"[\u0370-\u03FF\u0400-\u04FF\u0600-\u06FF\u0900-\u0D7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]"
)

# Printf-style placeholders (%s, %d, %(name)s, %.2f, %%) — never false-matches "100% ruko"
FORMAT_SPEC_RE = re.compile(
    r"%(?:\([A-Za-z_]\w*\)[#0\-+]?(?:\d+|\*)?(?:\.(?:\d+|\*))?[diouxXeEfFgGcrs]"
    r"|[#0\-+]?(?:\d+(?:\.\d+)?|\.\d+)?[diouxXeEfFgGcrs](?![A-Za-z])"
    r"|%)"
)

_PAIRED_BRACE_TAGS = {
    "i", "b", "u", "s", "a", "color", "size", "font", "alpha", "outlinecolor",
    "k", "cps", "plain", "alt", "noalt", "rb", "rt", "shader", "art", "sc",
}

_SENTINEL_NULL_STRINGS = {"none", "null", "nan", "undefined"}

# LLM translator commentary leaks (D-RUN2-09)
_TRANSLATOR_NOTE_RE = re.compile(
    r"\s*\(\s*(?:(?:translator(?:'s)?\s+)?note\s*:[^)]*"
    r"|(?:t/?n|lit\.?|literal)\s*:[^)]*"
    r"|(?:fem|masc)\.)\s*\)",
    re.IGNORECASE,
)

ASSET_DIR_PREFIX_RE = re.compile(
    r"^/?(?:images|sfx|audio|music|voice|fonts|gui|movies|video)/",
    re.IGNORECASE,
)
ASSET_PATH_RE = re.compile(
    r"^(?:/?(?:images|sfx|audio|music|voice|fonts|gui|movies|video)/[^\r\n]+"
    r"|\S+\.(?:png|jpg|jpeg|webp|gif|svg|webm|mp4|mkv|ogg|mp3|wav|opus|ttf|otf|woff2?)"
    r"|#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{1}|[0-9a-fA-F]{3}|[0-9a-fA-F]{5})?)$",
    re.IGNORECASE,
)

def has_non_latin_script(text: str) -> bool:
    """Detect Devanagari or Arabic characters on raw output BEFORE stripping (F-02/D-RUN2-02)."""
    return bool(text and NON_LATIN_SCRIPT_RE.search(text))

def is_null_or_sentinel_translation(raw_val, orig_en: str = "") -> bool:
    """Reject JSON null / None / non-string containers / sentinel 'None' strings (D-RUN2-01 / I13)."""
    if raw_val is None or isinstance(raw_val, (bool, list, dict)):
        return True
    s = str(raw_val).strip()
    if not s:
        return True
    norm_val = s.lower().strip(".!?\"' ")
    norm_en = (orig_en or "").strip().lower().strip(".!?\"' ")
    if norm_val in _SENTINEL_NULL_STRINGS and norm_en not in _SENTINEL_NULL_STRINGS:
        return True
    return False

def is_asset_or_path(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return False
    if ASSET_DIR_PREFIX_RE.match(s):
        return True
    if any(ch.isspace() for ch in s):
        return False
    return bool(ASSET_PATH_RE.fullmatch(s))


_GUARD_HOMOGLYPHS = str.maketrans({
    "\u0405": "S", "\u0455": "s",
    "\u0410": "A", "\u0430": "a",
    "\u0412": "B", "\u0432": "b",
    "\u0421": "C", "\u0441": "c",
    "\u0415": "E", "\u0435": "e",
    "\u041d": "H", "\u043d": "h",
    "\u0406": "I", "\u0456": "i",
    "\u0408": "J", "\u0458": "j",
    "\u041a": "K", "\u043a": "k",
    "\u041c": "M", "\u043c": "m",
    "\u041e": "O", "\u043e": "o",
    "\u0420": "P", "\u0440": "p",
    "\u0422": "T", "\u0442": "t",
    "\u0425": "X", "\u0445": "x",
    "\u0423": "Y", "\u0443": "y",
    "\u0391": "A", "\u03b1": "a",
    "\u0395": "E", "\u03b5": "e",
    "\u039f": "O", "\u03bf": "o",
})

def normalize_for_guard_scan(text: str) -> str:
    """Story Bible v1.3 §5 normalization for adversarial guard scanning:
    NFD -> strip combining marks (Mn) + invisible/bidi -> NFKC (folds fullwidth Latin) -> fold confusables."""
    if not text:
        return ""
    s = unicodedata.normalize("NFD", text)
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Mn", "Cf"))
    s = INVISIBLE_FORMAT_RE.sub("", s)
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(_GUARD_HOMOGLYPHS)
    return s

def strip_invisible_chars(text: str) -> str:
    """Remove all Unicode Cf format characters (soft hyphen, zero-width, BiDi, word joiner) so invisible tokens cannot evade any guard."""
    if not text:
        return ""
    s = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return INVISIBLE_FORMAT_RE.sub("", s)

def strip_renpy_tags(text: str) -> str:
    return BRACE_TAG_RE.sub(" ", BRACKET_TAG_RE.sub(" ", normalize_for_guard_scan(text)))

def mask_tags(text: str) -> tuple[str, list[str], list[str]]:
    brackets = BRACKET_TAG_RE.findall(text)
    res = text
    for i, m in enumerate(brackets):
        res = res.replace(m, f"__BR_{i}__", 1)
    braces = BRACE_TAG_RE.findall(res)
    for i, m in enumerate(braces):
        res = res.replace(m, f"__BC_{i}__", 1)
    return res, brackets, braces

def unmask_tags(text: str, brackets: list[str], braces: list[str]) -> str:
    res = text
    for i, m in enumerate(braces):
        res = res.replace(f"__BC_{i}__", m)
    for i, m in enumerate(brackets):
        res = res.replace(f"__BR_{i}__", m)
    return res

def _has_internal_unescaped_quote(inner: str) -> bool:
    i = 0
    n = len(inner)
    while i < n:
        if inner[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if inner[i] == '"':
            return True
        i += 1
    return False

def strip_accidental_prefix_and_quotes(val: str, speaker: str | None) -> str:
    """Strip accidental AI speaker labels (colon REQUIRED so Hindi 'Sara ...' is never cut),
    strip translator meta-notes like '(Note: ...)', and unwrap outer quotes only if whole-string."""
    s = (val or "").strip()
    if speaker:
        spk_base = speaker.strip().split()[0]
        for candidate in (speaker.strip(), spk_base):
            if candidate:
                s = re.sub(rf"^{re.escape(candidate)}\s*:\s+", "", s, flags=re.IGNORECASE).strip()
    s = _TRANSLATOR_NOTE_RE.sub("", s).strip()
    if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
        inner = s[1:-1]
        if not _has_internal_unescaped_quote(inner):
            s = inner
    return s

def _check_brace_tag_balance(brace_tokens: list[str]) -> list[str]:
    """Verify open/close nesting for paired Ren'Py formatting tags (B-RUN4-02)."""
    stack: list[str] = []
    errors: list[str] = []
    for tok in brace_tokens:
        if tok in ("{{", "}}"):
            continue
        inner = tok[1:-1].strip()
        if not inner:
            continue
        if inner.startswith("/"):
            tname = inner[1:].strip().lower()
            if not tname:
                if stack:
                    stack.pop()
                else:
                    errors.append(f"stray_close:{tok}")
            elif tname in _PAIRED_BRACE_TAGS:
                if stack and stack[-1] == tname:
                    stack.pop()
                elif tname in stack:
                    errors.append(f"misnested_close:{tok}")
                    stack.remove(tname)
                else:
                    errors.append(f"stray_close:{tok}")
        else:
            tname = re.split(r"[=\s]", inner, maxsplit=1)[0].lower()
            if tname in _PAIRED_BRACE_TAGS:
                stack.append(tname)
    if stack:
        errors.append(f"unclosed_tags:{','.join(stack)}")
    return errors

def _normalize_hex_colors(text: str) -> str:
    """V13-07: Fix dropped/shortened hex codes before tag parity checks (e.g. {color=#0f0} -> {color=#00ff00})."""
    if not text:
        return text
    return re.sub(r"\{color=#([0-9a-fA-F])([0-9a-fA-F])([0-9a-fA-F])\}", r"{color=#\1\1\2\2\3\3}", text)

def _extract_structural_tokens(text: str) -> tuple[Counter, Counter, Counter, list[str]]:
    brackets = BRACKET_TAG_RE.findall(text)
    no_brackets = BRACKET_TAG_RE.sub(" ", text)
    braces = BRACE_TAG_RE.findall(no_brackets)
    plain = BRACE_TAG_RE.sub(" ", no_brackets)
    fmt_specs = FORMAT_SPEC_RE.findall(plain)
    unbal = _check_brace_tag_balance(braces)
    return Counter(brackets), Counter(braces), Counter(fmt_specs), unbal

def _is_whitelisted_canonical_placeholder(tag: str) -> bool:
    """Allow deterministic canonical placeholder resolution ([Dad_name]->Bob, [Mom_name]->Linda/Mom, etc.)
    without triggering missing_tag parity errors (NEVER whitelists [player_name]!)."""
    if not tag or len(tag) < 3 or not (tag.startswith("[") and tag.endswith("]")):
        return False
    inner = tag[1:-1].strip().lower()
    if inner in ("player_name", "mc_name"):
        return False
    return inner in CANONICAL_PLACEHOLDER_VAR_KEYS

# V12-29 PATCH: expanded to include endearment terms (sweetie|honey|baby|dear|darling|boy|kid|champ)
# so [player_name] added in hi when orig_en carried these is not rejected as added_tags.
_PLAIN_MC_KINSHIP_IN_EN_RE = re.compile(
    r"\b(?:bro(?:o+)?|brother|son|nephew(?:s|'s)?|sweetie|honey|baby|dear|darling|boy|kid|champ)\b",
    re.IGNORECASE,
)

def _is_whitelisted_player_alias_addition(tag: str, en_tags: Counter, orig_en: str = "") -> bool:
    """Allow [player_name] in hi when orig_en carried a player-alias placeholder OR plain-text MC kinship leak."""
    if tag.lower() != "[player_name]":
        return False
    if any(
        t.startswith("[") and t.endswith("]") and t[1:-1].strip().lower() in PLAYER_ALIAS_PLACEHOLDER_KEYS
        for t in en_tags
    ):
        return True
    if orig_en and _PLAIN_MC_KINSHIP_IN_EN_RE.search(strip_renpy_tags(orig_en)):
        return True
    return False

def apply_content_filters(text: str, strip_religious: bool = False) -> str:
    if text is None:
        return ""
    if text == "" or is_asset_or_path(text):
        return text
    orig_len = len(text)

    text = text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", " ")
    pre_text, is_standalone_vocal = preprocess_vocals(text)
    if is_standalone_vocal:
        return pre_text
    text = unwrap_plain_vocal_stars(pre_text)

    text, brackets, braces = mask_tags(text)

    if strip_religious:
        phrase_subs = [
            (r"\bthank\s+(?:god|goodness|heavens?)\b", "achha hua"),
            (r"\bfor\s+(?:god(?:'s)?|heaven(?:'s)?|christ(?:'s)?)\s+sake\b", "yaar"),
            (r"\b(?:oh\s+)?my\s+(?:god|lord)\b", "arre yaar"),
            (r"\b(?:oh\s+god|good\s+lord|jesus\s+christ)\b", "arre yaar"),
            (r"\bswear\s+to\s+god\b", "sach mein"),
            (r"\b(?:god|lord)\s+knows\b", "pata nahi"),
            (r"\bgod\s*damn(?:it)?\b", "bakwas"),
            (r"\bomg\b", "arre"),
            (r"\bbless\s+you\b", "take care"),
            (r"\b(?:god|bhagw?a+n|rab|khuda|allah)\s+se\s+dua\s+hai\b", "bas ummeed hai"),
            (r"\brab\s+na\s+kare\b", "aisa na ho"),
            (r"\b(?:oye|arre|hey)\s+rabba\b", "arre yaar"),
        ]
        for pat, repl in phrase_subs:
            text = re.sub(pat, repl, text, flags=re.IGNORECASE)
        for pat in [
            r"\bbhagw?a+n\b", r"\ballah\b", r"\bkhuda\b", r"\bishwar\b", r"\bprabhu\b",
            r"\brab\b", r"\brabba\b",
            r"\bjesus\b", r"\bchrist\b", r"\bgod\s*sake\b", r"\bgod(?:'s)?\b",
            r"\blord(?:'s)?\b", r"\bdevil\b", r"\bsatan\b",
            r"\bheavens?\b", r"\bbless(?:ing|ed)?\b", r"\bprayer?s?\b",
        ]:
            text = re.sub(pat, "", text, flags=re.IGNORECASE)
        text = re.sub(r"\(\s+", "(", text)
        # V12-02b: fix orphaned `(, ` / `(; ` / `(: ` artifacts left after religious stripping
        text = re.sub(r"\(\s*[,;:]+\s*", "(", text)
        text = re.sub(r"\s+([,!?.;:])", r"\1", text)
        text = re.sub(r"([,!?])\s*,+", r"\1", text)
        text = re.sub(r"^\s*[,;:]\s*", "", text)

    text = re.sub(r"[\u0900-\u097F]+", "", text)
    text = re.sub(r"[\u0600-\u06FF]+", "", text)
    text = strip_invisible_chars(text)
    text = (text.replace("\u2018", "'").replace("\u2019", "'")
                .replace("\u201c", '"').replace("\u201d", '"')
                .replace("\u2014", "-").replace("\u2013", "-")
                .replace("\u00a0", " ").replace("\u2026", "..."))
    # Preserve expressive AVN tone markers `--` and `~~`; only collapse duplicate `,` or `:` (B-RUN4-08)
    text = re.sub(r"\s*([,:])\1+\s*", r"\1 ", text)
    text = re.sub(r"\s{2,}", " ", text)

    text = unmask_tags(text, brackets, braces)
    cleaned = text.strip()
    if orig_len == 1 and not cleaned:
        return text
    return cleaned

def validate_and_fix(en: str, hi: str, quote_char: str = '"') -> tuple[str, list[str], bool]:
    """Validate tag parity (missing + added + multiplicity + nesting + printf format specs)
    and reject null/sentinel outputs (F-01, F001, B-RUN4-02, D-RUN2-01)."""
    if is_null_or_sentinel_translation(hi, en):
        return (en if len(en or "") == 1 and not hi else ""), ["empty_or_null_output"], True
    if is_asset_or_path(en) or is_asset_or_path(hi):
        return en, [], False

    # V13-07: Normalize hex colors before tag parity check
    en = _normalize_hex_colors(en)
    hi = _normalize_hex_colors(hi)

    warns, fixed, i = [], [], 0
    q_target = quote_char if quote_char in ('"', "'") else '"'
    while i < len(hi):
        if hi[i] == "\\" and i + 1 < len(hi):
            fixed.append(hi[i:i+2]); i += 2; continue
        if hi[i] == q_target:
            fixed.append("\\" + q_target); warns.append(f"unescaped {q_target} at {i}")
        else:
            fixed.append(hi[i])
        i += 1
    hi = "".join(fixed)
    hi = hi.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", " ")

    en_br, en_bc, en_fmt, en_unbal = _extract_structural_tokens(en)
    hi_br, hi_bc, hi_fmt, hi_unbal = _extract_structural_tokens(hi)

    en_tags = en_br + en_bc
    hi_tags = hi_br + hi_bc

    missing_tags = [t for t in (en_tags - hi_tags).elements() if not _is_whitelisted_canonical_placeholder(t)]
    added_tags = [t for t in (hi_tags - en_tags).elements() if not _is_whitelisted_player_alias_addition(t, en_tags, en)]
    missing_fmt = list((en_fmt - hi_fmt).elements())
    added_fmt = list((hi_fmt - en_fmt).elements())

    if missing_tags:
        warns.append(f"missing_tags:{','.join(missing_tags)}")
    if added_tags:
        warns.append(f"added_tags:{','.join(added_tags)}")
    if missing_fmt:
        warns.append(f"missing_format_specs:{','.join(missing_fmt)}")
    if added_fmt:
        warns.append(f"added_format_specs:{','.join(added_fmt)}")
    new_unbal = hi_unbal if (hi_unbal and not en_unbal) else []
    if new_unbal:
        warns.append(f"unbalanced_tags:{','.join(new_unbal)}")

    corrupted = bool(missing_tags or added_tags or missing_fmt or added_fmt or new_unbal)
    return re.sub(r"\s{2,}", " ", hi).strip(), warns, corrupted

def is_valid_branch_convergence(grp: list[dict]) -> bool:
    if len(grp) != 2:
        return False
    a, b = grp[0], grp[1]
    return (
        a.get("branch_pair_id", 0) > 0
        and a.get("branch_pair_id") == b.get("branch_pair_id")
        and {a.get("branch_tag"), b.get("branch_tag")} == {"patch_family", "else_unpatched"}
        and (a.get("speaker") or "") == (b.get("speaker") or "")
    )

def check_slot_shift_structural(orig_en: str, hi: str) -> list[str]:
    if not orig_en or not hi:
        return []
    flags = []
    en_s, hi_s = orig_en.strip(), hi.strip()

    en_is_thought = len(en_s) >= 4 and en_s.startswith("(") and en_s.endswith(")") and en_s.count("(") == 1
    hi_is_thought = len(hi_s) >= 4 and hi_s.startswith("(") and hi_s.endswith(")") and hi_s.count("(") == 1
    if en_is_thought and not hi_is_thought and "(" not in hi_s:
        flags.append("thought_speech_mismatch:dropped_parens")
    elif (not en_is_thought) and hi_is_thought and "(" not in en_s:
        flags.append("thought_speech_mismatch:added_parens")

    en_clean = STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(en_s))).strip()
    hi_clean = STAR_SPAN_RE.sub(" ", mask_censored_asterisks(strip_renpy_tags(hi_s))).strip()
    en_w = re.findall(r"[a-zA-Z0-9']+", en_clean)
    hi_w = re.findall(r"[a-zA-Z0-9']+", hi_clean)
    if len(en_w) <= 2 and len(hi_w) >= 9:
        flags.append(f"slot_shift_length_mismatch:{len(en_w)}_to_{len(hi_w)}")
    elif len(en_w) >= 12 and len(hi_w) <= 2:
        flags.append(f"slot_shift_length_mismatch:{len(en_w)}_to_{len(hi_w)}")
    elif len(en_w) >= 3 and len(hi_w) >= 1 and (len(hi_w) >= len(en_w) * 4.5 and len(hi_w) >= 14):
        flags.append(f"slot_shift_length_mismatch:{len(en_w)}_to_{len(hi_w)}")
    elif len(en_w) >= 16 and len(hi_w) <= max(3, int(len(en_w) * 0.22)):
        flags.append(f"slot_shift_length_mismatch:{len(en_w)}_to_{len(hi_w)}")
    return flags

def detect_file_wide_shift_duplicates(items: list[dict], vocal_resolved_keys: set[str]) -> set[str]:
    """Detect duplicated/swapped translations across widened 40-item scene window AND full-scene exact duplicates (F-08)."""
    flagged_slots: set[str] = set()
    by_scene: dict[str, list[dict]] = {}
    for it in items:
        if it["slot_key"] in vocal_resolved_keys:
            continue
        by_scene.setdefault(it.get("scene_label") or "", []).append(it)

    for sc_items in by_scene.values():
        n = len(sc_items)
        seen_exact: dict[str, list[dict]] = {}
        for it in sc_items:
            norm_hi = re.sub(r"\s+", " ", strip_renpy_tags(it["en"]).strip().lower())
            if len(re.findall(r"[a-z]{2,}", norm_hi)) >= 4:
                seen_exact.setdefault(norm_hi, []).append(it)
        for grp in seen_exact.values():
            if len(grp) > 1:
                if len(grp) == 2 and is_valid_branch_convergence(grp):
                    continue
                if len({g["orig_en"].strip().lower() for g in grp}) > 1:
                    for g in grp[1:]:
                        flagged_slots.add(g["slot_key"])

        for i in range(n):
            a = sc_items[i]
            hi_a = set(re.findall(r"[a-z]{2,}", strip_renpy_tags(a["en"]).lower()))
            if len(hi_a) < 4:
                continue
            en_a = set(re.findall(r"[a-z]{2,}", strip_renpy_tags(a["orig_en"]).lower()))
            for j in range(i + 1, min(n, i + 40)):
                b = sc_items[j]
                if is_valid_branch_convergence([a, b]):
                    continue
                en_b = set(re.findall(r"[a-z]{2,}", strip_renpy_tags(b["orig_en"]).lower()))
                if en_a and en_b and (len(en_a & en_b) / len(en_a | en_b)) >= 0.65:
                    continue
                hi_b = set(re.findall(r"[a-z]{2,}", strip_renpy_tags(b["en"]).lower()))
                if len(hi_b) < 4:
                    continue
                if (len(hi_a & hi_b) / len(hi_a | hi_b)) >= 0.72:
                    flagged_slots.add(b["slot_key"])
    return flagged_slots

def scan_structural(inner_text: str, raw_line: str, orig_en: str = "") -> list[str]:
    reasons = []
    if is_null_or_sentinel_translation(inner_text, orig_en):
        reasons.append("null_or_sentinel_output")
        return reasons
    if has_non_latin_script(inner_text):
        reasons.append("non_latin_script")
    if any(ch in raw_line for ch in ["\u201c", "\u201d", "\u2018", "\u2019"]):
        reasons.append("smart_quotes")
    if mask_censored_asterisks(strip_renpy_tags(inner_text)).count("*") % 2 == 1:
        reasons.append("unbalanced_asterisk")

    # V13-07: Normalize hex colors before tag structural scan
    inner_text = _normalize_hex_colors(inner_text)
    orig_en = _normalize_hex_colors(orig_en)

    # M02: strict religious guard on \brab\b
    if re.search(r"\brab\b", inner_text, re.IGNORECASE):
        reasons.append("banned_religious:rab")

    if orig_en:
        en_br, en_bc, en_fmt, en_unbal = _extract_structural_tokens(orig_en)
        hi_br, hi_bc, hi_fmt, hi_unbal = _extract_structural_tokens(inner_text)
        en_tags = en_br + en_bc
        hi_tags = hi_br + hi_bc
        for tag in (en_tags - hi_tags).elements():
            if not _is_whitelisted_canonical_placeholder(tag):
                reasons.append(f"missing_tag:{tag}")
        for tag in (hi_tags - en_tags).elements():
            if not _is_whitelisted_player_alias_addition(tag, en_tags, orig_en):
                reasons.append(f"added_tag:{tag}")
        for fmt in (en_fmt - hi_fmt).elements():
            reasons.append(f"missing_format_spec:{fmt}")
        for fmt in (hi_fmt - en_fmt).elements():
            reasons.append(f"added_format_spec:{fmt}")
        if hi_unbal and not en_unbal:
            reasons.append(f"unbalanced_tag:{','.join(hi_unbal)}")
        reasons.extend(check_slot_shift_structural(orig_en, inner_text))
    return reasons