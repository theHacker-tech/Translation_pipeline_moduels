"""Tier 1: Ren'Py .rpy structural extractor with bidirectional patch.rpy pairing,
39-character alias + homoglyph + multi-word/quoted speaker normalization, fixed vocative/menu
addressee inference, mixed-group address tracking, self-talk gender lock, and Bob->MC branch safety.
[v2.1.4 Forge v1.3]
[V12-05: Expanded group-address guard to catch "any/all of you" and "mein se"]
[V12-08: Added `beech` and `between you and X` to menu_choice partner-retention]
[V12-09: Added `between` to BEFORE_NAME_RE and `beech` to AFTER_NAME_RE]
[V13-31: Verified escaped quotes (\\") and _rep.rpy / patch.rpy branches are natively supported]"""
import hashlib
import re
from . import config
from .canon import (
    HOUSEHOLD_PARENTS,
    LANDLORD_DAUGHTERS,
    MC_SPEAKERS,
    SPEAKER_ALIAS_MAP,
    SPEAKER_ROLE_MAP,
    VOCATIVE_NAME_MAP,
    canonical_branch_for,
    canonical_character_id,
    is_intimacy_context,
    normalize_speaker_name,
    resolve_canonical_placeholders,
    speaker_role_for,
)
from .code_unifier import ELSE_LINE_RE, PATCH_IF_RE
from .guards_structural import BRACE_TAG_RE, BRACKET_TAG_RE, FORMAT_SPEC_RE, is_asset_or_path, strip_renpy_tags

SKIP_LINE_RE = re.compile(
    r"^\ufeff?\s*(#|image\s|define\s|default\s|transform\s|init\s|style\s|scene\s|show\s|hide\s|"
    r"play\s|stop\s|queue\s|with\s|pause\s|\$\s|jump\s|call\s|return\b|pass\b|"
    r"window\s|nvl\s|menu\s*:|label\s|if\s|elif\s|else\s*:|python\b|screen\s|"
    r"voice\s|renpy\.|add\s|key\s|timer\s|frame\b|vbox\b|hbox\b|fixed\b|textbutton\s|"
    r"layeredimage\s|camera\b)"
)

_SKIP_BLOCK_HEADER_RE = re.compile(
    r"^\ufeff?(\s*)(?:"
    r"(?:init(?:\s+[+-]?\d+)?\s+)?python(?:\s+(?:early|hide|in\s+[A-Za-z_]\w*))*"
    r"|translate\s+[A-Za-z_]\w*\s+python"
    r"|screen\s+[A-Za-z_]\w*.*"
    r"|style\s+[A-Za-z_]\w*.*"
    r"|transform\s+[A-Za-z_]\w*.*"
    r"|layeredimage\s+[A-Za-z_]\w*.*"
    r"|(?:image|show|scene|camera)\s+.*"
    r")\s*:\s*(?:#.*)?$"
)

_RENPY_NON_SPEAKER_KEYWORDS = {
    "if", "elif", "else", "return", "pass", "show", "scene", "hide", "play",
    "stop", "queue", "call", "jump", "define", "default", "image", "label",
    "screen", "style", "transform", "with", "voice", "python", "init", "window",
    "nvl", "menu", "pause", "add", "key", "timer", "text", "textbutton",
    "style_prefix", "color", "font", "background", "foreground", "hover_background",
    "idle_background", "selected_background", "insensitive_background", "tag",
    "action", "hovered", "unhovered", "tooltip", "at", "as", "behind", "onlayer",
    "zorder", "layeredimage", "camera", "use", "has", "viewport", "grid", "side",
}

_SAY_SUFFIX = r'(\s*(?:(?:with\s+\w+|nointeract|id\s+[A-Za-z_]\w*|\([^)]*\))\s*)*(?:#.*)?)$'

LABEL_RE = re.compile(r"^\ufeff?\s*label\s+([A-Za-z_]\w*)\s*:(?:\s*#.*)?$")
_SHOW_SPRITE_RE = re.compile(r"^\ufeff?\s*show\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)?)\b", re.IGNORECASE)
_HIDE_SPRITE_RE = re.compile(r"^\ufeff?\s*hide\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)?)\b", re.IGNORECASE)
_SCENE_BG_RE    = re.compile(r"^\ufeff?\s*scene\s+", re.IGNORECASE)
_NON_CHAR_SPRITE_PREFIXES = {"bg", "black", "white", "screen", "expression", "text", "image", "cg", "ui", "gui", "overlay", "effect", "room", "house", "school", "home"}

# Unicode-aware speaker identifier (captures Cyrillic homoglyphs like Ѕara AND multi-word NPC tags up to 4 words)
_SPK_TOKEN = r"[^\W\d_]\w*"
DIALOGUE_RE = re.compile(
    rf'^(\s*)({_SPK_TOKEN}(?:\s+{_SPK_TOKEN}){{0,4}})\s+"((?:[^"\\]|\\.)*)"{_SAY_SUFFIX}'
)
DIALOGUE_SQ_RE = re.compile(
    rf"^(\s*)({_SPK_TOKEN}(?:\s+{_SPK_TOKEN}){{0,4}})\s+'((?:[^'\\]|\\.)*)'{_SAY_SUFFIX}"
)

QUOTED_DIALOGUE_RE = re.compile(
    rf'^(\s*)("(?:[^"\\]|\\.)*")\s+"((?:[^"\\]|\\.)*)"{_SAY_SUFFIX}'
)
QUOTED_DIALOGUE_SQ_RE = re.compile(
    rf"^(\s*)('(?:[^'\\]|\\.)*')\s+'((?:[^'\\]|\\.)*)'{_SAY_SUFFIX}"
)
QUOTED_DIALOGUE_MIX1_RE = re.compile(
    r'^(\s*)(\'(?:[^\'\\]|\\.)*\')\s+"((?:[^"\\]|\\.)*)"' + _SAY_SUFFIX
)
QUOTED_DIALOGUE_MIX2_RE = re.compile(
    r'^(\s*)("(?:[^"\\]|\\.)*")\s+\'((?:[^\'\\]|\\.)*)\'' + _SAY_SUFFIX
)

NARRATOR_RE = re.compile(
    rf'^(\s*)"((?:[^"\\]|\\.)*)"{_SAY_SUFFIX}'
)
NARRATOR_SQ_RE = re.compile(
    rf"^(\s*)'((?:[^'\\]|\\.)*)'{_SAY_SUFFIX}"
)

MENU_CHOICE_RE = re.compile(
    r'^(\s*)"((?:[^"\\]|\\.)*)"(\s*(?:if\s+.+?)?\s*:\s*(?:#.*)?)$'
)
MENU_CHOICE_SQ_RE = re.compile(
    r"^(\s*)'((?:[^'\\]|\\.)*)'(\s*(?:if\s+.+?)?\s*:\s*(?:#.*)?)$"
)

_TRIPLE_QUOTE_OPEN_RE = re.compile(
    rf'^(\s*)(?:(?:{_SPK_TOKEN}(?:\s+{_SPK_TOKEN}){{0,4}}|"(?:[^"\\]|\\.)*")\s+)?("""|\'\'\')'
)

# Expanded vocative recognizer: handles titles (Aunt/Miss/Dr./Sis/Bro) and discourse leads (And/Wait/Yes/No/Okay/Oh/Yo)
_VOCATIVE_LEAD = (
    r"(?:^|[.,!?\-]\s+"
    r"|\b(?:and|aur|or|but|so|well|wait|ruko|yes|haan|no|nahi|okay|ok|oh|arre|yo|"
    r"hey|hi+|hello|afternoon|morning|evening|thanks|shukriya|sorry|please|listen|suno|"
    r"come\s+on|c['']mon)[,!]?\s+)"
)
_VOCATIVE_TITLE = r"(?:(?:aunt(?:ie|y)?|miss|ms\.?|mrs\.?|mr\.?|dr\.?|sis(?:ter)?|bro(?:ther)?)\s+)?"
_VOCATIVE_RE = re.compile(
    rf"{_VOCATIVE_LEAD}{_VOCATIVE_TITLE}([A-Za-z]+)(?=\s*[,!?.]|\s+(?:and|aur)\s+[A-Za-z]+|$)",
    re.IGNORECASE,
)

# Catch paired vocatives like "Linda and Sara?" or "Bob aur Linda"
_PAIRED_VOCATIVE_RE = re.compile(
    r"\b([A-Za-z]+)\s+(?:and|aur)\s+([A-Za-z]+)\b",
    re.IGNORECASE,
)

# Catch Zuri/MC addressing Boss/Sir directly
_BOSS_VOCATIVE_RE = re.compile(r"(?:^|[,!?]\s*)boss(?:\s*[,!?.]|$)", re.IGNORECASE)

# Detect Bob's employee/office-shift lines so they ALWAYS trigger canonical_rewrite_required=True
_EMPLOYEE_REWRITE_RE = re.compile(
    r"\b(?:best\s+employee|my\s+employee|office\s+employee|shift\s+at\s+(?:your|my|bob['']?s)\s+office)\b",
    re.IGNORECASE,
)

def is_inner_monologue(text: str) -> bool:
    s = (text or "").strip()
    return len(s) >= 4 and s.startswith("(") and s.endswith(")")

def has_translatable(s: str) -> bool:
    if s is None or s == "" or is_asset_or_path(s):
        return False
    return len(s.strip()) >= 1

def _make_slot_key(rel_path: str, occ_idx: int, kind: str, speaker_raw: str | None, en: str) -> str:
    raw = f"{rel_path}|{occ_idx}|{kind}|{speaker_raw or 'narrator'}|{en.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]

def _make_batch_uid(slot_key: str, speaker_raw: str | None) -> str:
    spk_tag = re.sub(r"[^A-Za-z0-9]", "", (speaker_raw or "NARR").upper())[:8] or "NARR"
    return f"S{slot_key[:6].upper()}_{spk_tag}"

def _infer_quoted_speaker(spk_literal: str) -> str | None:
    norm = normalize_speaker_name(spk_literal)
    if not norm:
        return None
    if norm in SPEAKER_ROLE_MAP:
        return norm
    if norm in VOCATIVE_NAME_MAP:
        return VOCATIVE_NAME_MAP[norm]
    return None

def collect_scene_speakers(items: list[dict], idx: int) -> list[str]:
    scene_label = items[idx].get("scene_label")
    found = []
    for j in range(max(0, idx - 8), min(len(items), idx + 9)):
        other = items[j]
        if scene_label and other.get("scene_label") != scene_label:
            continue
        osp = (other.get("speaker") or "").lower()
        if osp and osp not in MC_SPEAKERS and osp != "extend":
            norm = canonical_character_id(osp)
            if norm not in ("unknown", "") and norm not in found:
                found.append(norm)
    return found

# V12-09 PATCH: added `between` to prevent false vocative on "X and Y ke beech" / "between X and Y"
_THIRD_PERSON_BEFORE_NAME_RE = re.compile(
    r"(?:\b(?:between|with|about|of|from|for|than|like|front\s+of|met|meet|see|seeing|told|telling|called|calling|landlord|landlady|boss|teacher|therapist|friend|sister|wife|husband|partner|apne\s+landlord|apni\s+landlady|meri\s+landlady|mere\s+landlord)[, ]+)$",
    re.IGNORECASE,
)
# V12-09 PATCH: added `beech` to ke\s+ group
_THIRD_PERSON_AFTER_NAME_RE = re.compile(
    r"^(?:['']s\b|\s+(?:ke\s+(?:saamne|samne|saath|sath|liye|baare|bare|paas|ghar|room|office|beech)|ki\s+|ka\s+|ne\s+|ko\s+|se\s+(?:milne|baat|pucho|poochho|puch|mile|mili|mila)|is\s+|was\s+|has\s+|had\s+|will\s+|would\s+|did\s+|does\s+|(?:aur|and)\s+[A-Za-z]+\s+(?:ke\s+liye|ne\b|ko\b|ki\b|ka\b|ke\b)))",
    re.IGNORECASE,
)
_GREETING_LEAD_BEFORE_NAME_RE = re.compile(
    r"(?:^|[.!?]\s+|\b(?:hi+|hey+|hello|good\s+(?:morning|afternoon|evening|night)|goodnight|morning|afternoon|evening|thanks|thank\s+you|shukriya|sorry|please|wait|ruko|listen|suno|yo|cheers|bye|goodbye)[,!]?\s+)$",
    re.IGNORECASE,
)
_ELLIPSIS_LIST_RE = re.compile(r"(?:[A-Za-z]+\s*\.{3,}\s*){2,}")

def _resolve_sprite_char(token_phrase: str) -> str | None:
    toks = (token_phrase or "").strip().lower().split()
    if not toks or toks[0] in _NON_CHAR_SPRITE_PREFIXES:
        return None
    for k in (min(2, len(toks)), 1):
        cand = " ".join(toks[:k])
        if cand in SPEAKER_ALIAS_MAP:
            return canonical_character_id(SPEAKER_ALIAS_MAP[cand])
        if cand in SPEAKER_ROLE_MAP:
            return canonical_character_id(cand)
    return None

def _expand_text_for_vocative(text: str, speaker_norm: str) -> str:
    resolved, _ = resolve_canonical_placeholders(text or "", speaker=speaker_norm, allow_player_subst=False)
    return strip_renpy_tags(resolved)

def _extract_mentioned_characters(text: str, speaker_norm: str) -> list[str]:
    """Return all canonical character IDs referenced anywhere in text (names or [X_name] placeholders)."""
    found: list[str] = []
    for bm in re.finditer(r"\[([A-Za-z_][A-Za-z0-9_]*)\]", text or ""):
        cand_v = normalize_speaker_name(f"[{bm.group(1)}]")
        if cand_v and cand_v in SPEAKER_ROLE_MAP:
            cid = canonical_character_id(cand_v)
            if cid != speaker_norm and cid not in found:
                found.append(cid)
    clean = _expand_text_for_vocative(text, speaker_norm)
    for tok in re.findall(r"[A-Za-z]+", clean):
        low = tok.lower()
        if low in ("mom", "mummy", "maa", "dad", "papa", "daddy"):
            continue
        cand = VOCATIVE_NAME_MAP.get(low)
        if cand and cand != speaker_norm and cand not in found:
            found.append(cand)
    return found

def _extract_vocative_targets(text: str, speaker_norm: str) -> list[str]:
    """Extract directly addressed characters, prioritizing genuine vocatives over 3rd-person mentions
    and expanding dynamic [Dad_name]/[Mom_name] placeholders first (v2.1.11)."""
    clean = _expand_text_for_vocative(text, speaker_norm)
    if _ELLIPSIS_LIST_RE.search(clean) and re.search(r"\bcontacts\b", clean, re.I):
        return []

    direct_vocs: list[str] = []
    fallback_vocs: list[str] = []

    for m in _VOCATIVE_RE.finditer(clean):
        tok = m.group(1).lower()
        cand = VOCATIVE_NAME_MAP.get(tok)
        if not cand or cand == speaker_norm:
            continue
        if speaker_norm in MC_SPEAKERS and cand == "linda" and re.search(r"\bmom['']s\b", clean, re.I):
            continue
        before = clean[:m.start(1)]
        after = clean[m.end(1):]
        if _THIRD_PERSON_AFTER_NAME_RE.match(after) or _THIRD_PERSON_BEFORE_NAME_RE.search(before):
            continue
        if re.match(r"^\s*\.{3,}", after) and _ELLIPSIS_LIST_RE.search(clean):
            continue
        is_greeting = bool(_GREETING_LEAD_BEFORE_NAME_RE.search(before))
        is_end_voc = bool(re.search(r",\s*$", before) and re.match(r"^\s*(?:[.!?]+|\)?\s*$)", after))
        is_start_voc = bool(re.match(r"^\s*\(?\s*$", before) and re.match(r"^\s*[,!?]", after))
        if is_greeting or is_end_voc or is_start_voc:
            if cand not in direct_vocs:
                direct_vocs.append(cand)
        else:
            if cand not in fallback_vocs:
                fallback_vocs.append(cand)

    for pm in _PAIRED_VOCATIVE_RE.finditer(clean):
        after_p = clean[pm.end():]
        before_p = clean[:pm.start()]
        if _THIRD_PERSON_AFTER_NAME_RE.match(after_p) or _THIRD_PERSON_BEFORE_NAME_RE.search(before_p):
            continue
        c1 = VOCATIVE_NAME_MAP.get(pm.group(1).lower())
        c2 = VOCATIVE_NAME_MAP.get(pm.group(2).lower())
        if c1 and c2 and c1 != speaker_norm and c2 != speaker_norm:
            if re.match(r"^\s*[,!?]", after_p) or _GREETING_LEAD_BEFORE_NAME_RE.search(before_p) or re.match(r"^\s*$", before_p):
                for c in (c1, c2):
                    if c not in direct_vocs:
                        direct_vocs.append(c)

    if speaker_norm == "zuri" and _BOSS_VOCATIVE_RE.search(clean):
        if "bob" not in direct_vocs:
            direct_vocs.append("bob")

    # V12-05 PATCH: expanded group-address guard to also catch "any/all of you"
    if re.search(r"\b(?:ya|or)\s+(?:(?:tum|aap)\s+(?:sabhi|sab|dono|mein\s+se)|(?:any|all)\s+of\s+you)\b", clean, re.IGNORECASE):
        return []
    if direct_vocs:
        return direct_vocs
    return fallback_vocs

def _line_vocatively_addresses(text: str, target_norm: str) -> bool:
    if not text or not target_norm:
        return False
    aliases = {"linda": ("linda", "mom"), "bob": ("bob", "dad", "papa")}.get(target_norm, (target_norm,))
    clean = _expand_text_for_vocative(text, "")
    for m in _VOCATIVE_RE.finditer(clean):
        before = clean[:m.start(1)]
        after = clean[m.end(1):]
        if _THIRD_PERSON_AFTER_NAME_RE.match(after) or _THIRD_PERSON_BEFORE_NAME_RE.search(before):
            continue
        cand = VOCATIVE_NAME_MAP.get(m.group(1).lower())
        if cand == target_norm or m.group(1).lower() in aliases:
            return True
    return False

def _nearest_scene_partner(items: list[dict], idx: int, speaker: str, scene_label: str | None) -> str | None:
    for dist in range(1, 7):
        for step in (-dist, dist):
            j = idx + step
            if 0 <= j < len(items):
                other = items[j]
                if scene_label and other.get("scene_label") != scene_label:
                    continue
                if other.get("kind") == "menu_choice":
                    continue
                osp = (other.get("speaker") or "").lower()
                if not osp or osp == speaker:
                    continue
                norm_osp = canonical_character_id(osp)
                if norm_osp not in ("unknown", "", "mc"):
                    return norm_osp
    return None

def infer_addressee(items: list[dict], idx: int) -> tuple[str, list[str]]:
    """Return (primary_addressee, multi_addressees_list)."""
    it = items[idx]
    speaker = (it.get("speaker") or "").lower()
    norm_spk = canonical_character_id(speaker) if speaker else ""
    text = it.get("en", "")
    scene_label = it.get("scene_label")

    # Menu choices: prioritize direct vocative, else active scene partner when mentioned name is 3rd-person
    if it.get("kind") == "menu_choice":
        vocs_m = _extract_vocative_targets(text, "mc")
        if vocs_m:
            return vocs_m[0], (vocs_m if len(vocs_m) > 1 else [])
        partner = _nearest_scene_partner(items, idx, "mc", scene_label)
        clean_exp = _expand_text_for_vocative(text, "mc")
        # V12-08 PATCH: added `beech` and `between you and X` to partner-retention guard
        if partner and re.search(
            r"\b(?:with|about|for|from)\s+[A-Z][a-z]+\b"
            r"|\b[A-Z][a-z]+\s+ke\s+(?:saath|sath|baare|bare|beech)\b"
            r"|[Bb]etween\s+you\s+and\s+[A-Z][a-z]+",
            clean_exp,
        ):
            return partner, []
        found_m = _extract_mentioned_characters(text, "mc")
        if found_m:
            return found_m[0], []
        return (partner or "unknown"), []

    # 0. Parenthesized inner monologue self-talk lock
    if speaker and is_inner_monologue(text):
        has_player_voc = bool(re.search(r"(?:^|[,!?]\s*|\bhey\s+)\[player_name\]|\[player_name\]\s*[,!?]", text, re.I))
        if has_player_voc and speaker not in MC_SPEAKERS:
            return "mc", []
        vocs = _extract_vocative_targets(text, norm_spk)
        if vocs:
            return vocs[0], (vocs if len(vocs) > 1 else [])
        return norm_spk, []

    # 1. Explicit [player_name] vocative when non-MC speaks
    if speaker not in MC_SPEAKERS and re.search(r"\[player_name\]", text, re.IGNORECASE):
        if re.search(r"(?:^|[,!?]\s*|\bhey\s+|\bhi+\s+|\byo\s+|\bafternoon,?\s+|\bmorning,?\s+)\[player_name\]|\[player_name\]\s*[,!?]", text, re.IGNORECASE):
            return "mc", []

    # 2. Explicit vocative character name(s) in the line itself (direct vocatives prioritized over 3p mentions!)
    vocs = _extract_vocative_targets(text, norm_spk)
    if vocs:
        return vocs[0], (vocs if len(vocs) > 1 else [])

    # 3. Nearest different dialogue speaker within +-6 items in the same label
    role_info = speaker_role_for(speaker)
    prefers_mc = bool(speaker and speaker not in MC_SPEAKERS and role_info.get("addresses_mc", True))

    nearest_non_mc: tuple[int, str, str] | None = None
    nearest_mc_dist: int | None = None

    for dist in range(1, 7):
        mc_at_dist = False
        non_mc_at_dist: tuple[str, str] | None = None
        for step in (-dist, dist):
            j = idx + step
            if 0 <= j < len(items):
                other = items[j]
                if scene_label and other.get("scene_label") != scene_label:
                    continue
                if other.get("kind") == "menu_choice":
                    continue
                osp = (other.get("speaker") or "").lower()
                if not osp or osp == speaker:
                    continue
                otxt = other.get("en", "").strip()
                if otxt.startswith("(") and otxt.endswith(")"):
                    continue
                norm_osp = canonical_character_id(osp)
                if norm_osp in MC_SPEAKERS:
                    mc_at_dist = True
                    if nearest_mc_dist is None:
                        nearest_mc_dist = dist
                elif non_mc_at_dist is None and norm_osp != "unknown":
                    non_mc_at_dist = (norm_osp, otxt)
        if prefers_mc and mc_at_dist:
            if nearest_non_mc is not None and _line_vocatively_addresses(nearest_non_mc[2], norm_spk):
                return nearest_non_mc[1], []
            return "mc", []
        if nearest_non_mc is None and non_mc_at_dist is not None:
            nearest_non_mc = (dist, non_mc_at_dist[0], non_mc_at_dist[1])
            if not prefers_mc or _line_vocatively_addresses(non_mc_at_dist[1], norm_spk):
                return non_mc_at_dist[0], []

    if nearest_non_mc is not None:
        _, n_osp, n_txt = nearest_non_mc
        if prefers_mc:
            if re.search(r"\[player_name\]", n_txt, re.I) and not _line_vocatively_addresses(n_txt, norm_spk):
                return "mc", []
            if nearest_mc_dist is not None and nearest_mc_dist <= 3 and not _line_vocatively_addresses(n_txt, norm_spk):
                return "mc", []
        return n_osp, []

    return ("mc" if speaker and speaker not in MC_SPEAKERS else "unknown"), []

def extract_items(text: str, rel_path: str = "") -> list[dict]:
    lines = text.split("\n")
    items: list[dict] = []
    in_menu, menu_indent = False, -1
    skip_block_indent: int | None = None
    in_triple_quote: str | None = None
    current_label = None
    shown_sprites: list[str] = []
    patch_branch_indent = None
    patch_inverted = False
    branch_tag = "main"
    branch_pair_id = 0
    occ_counter: dict[tuple, int] = {}

    for i, raw in enumerate(lines):
        raw_clean = raw.lstrip("\ufeff") if i == 0 else raw
        stripped = raw_clean.lstrip()
        if not stripped:
            continue

        if in_triple_quote is not None:
            if in_triple_quote in raw_clean:
                in_triple_quote = None
            continue

        indent = len(raw_clean) - len(stripped)

        if skip_block_indent is not None:
            if not stripped.startswith("#") and indent <= skip_block_indent:
                skip_block_indent = None
            else:
                continue

        sbm = _SKIP_BLOCK_HEADER_RE.match(raw_clean)
        if sbm:
            skip_block_indent = len(sbm.group(1))
            continue

        lm = LABEL_RE.match(raw_clean)
        if lm:
            current_label = lm.group(1)
            shown_sprites = []
            patch_branch_indent = None
            patch_inverted = False
            branch_tag = "main"
            continue

        if _SCENE_BG_RE.match(raw_clean):
            shown_sprites = []
        else:
            sm_show = _SHOW_SPRITE_RE.match(raw_clean)
            if sm_show:
                ch = _resolve_sprite_char(sm_show.group(1))
                if ch and ch not in shown_sprites:
                    shown_sprites.append(ch)
            else:
                sm_hide = _HIDE_SPRITE_RE.match(raw_clean)
                if sm_hide:
                    ch = _resolve_sprite_char(sm_hide.group(1))
                    if ch and ch in shown_sprites:
                        shown_sprites.remove(ch)

        pm = PATCH_IF_RE.match(raw_clean)
        if pm:
            patch_branch_indent = len(pm.group(1))
            patch_inverted = bool(pm.group(2))
            branch_tag = "else_unpatched" if patch_inverted else "patch_family"
            branch_pair_id += 1
            continue
        em = ELSE_LINE_RE.match(raw_clean)
        if em and patch_branch_indent is not None and len(em.group(1)) == patch_branch_indent:
            branch_tag = "patch_family" if patch_inverted else "else_unpatched"
            continue
        elif_m = re.match(r"^(\s*)elif\s+", raw_clean)
        if elif_m and patch_branch_indent is not None and len(elif_m.group(1)) == patch_branch_indent:
            branch_tag = "elif_other"
            continue
        if patch_branch_indent is not None and not stripped.startswith("#") and indent <= patch_branch_indent:
            patch_branch_indent = None
            patch_inverted = False
            branch_tag = "main"

        mh = re.match(r"^(\s*)menu\s*:(?:\s*#.*)?$", raw_clean)
        if mh:
            in_menu, menu_indent = True, len(mh.group(1))
            continue
        if in_menu and indent <= menu_indent and not stripped.startswith(('"', "'")):
            in_menu = False

        if SKIP_LINE_RE.match(raw_clean) or re.match(r"^\s*[A-Za-z_]\w*\s*=", raw_clean):
            continue

        tqm = _TRIPLE_QUOTE_OPEN_RE.match(raw_clean)
        if tqm:
            delim = tqm.group(2)
            rest_after_open = raw_clean[tqm.end():]
            config.log(f"! [SKIPPED_TRIPLE_QUOTE] {rel_path or '<mem>'} line {i+1}: {stripped[:72]}")
            if delim not in rest_after_open:
                in_triple_quote = delim
            continue

        cur_pair_id = branch_pair_id if branch_tag != "main" else 0

        # Menu choices (MC acts as speaker; speaker_raw=None keeps rebuilder menu format intact!)
        matched_m = False
        for m_re, qchar in ((MENU_CHOICE_RE, '"'), (MENU_CHOICE_SQ_RE, "'")):
            mm = m_re.match(raw_clean)
            if mm and has_translatable(mm.group(2)):
                en = mm.group(2)
                sig = ("menu_choice", None, en)
                occ = occ_counter.get(sig, 0); occ_counter[sig] = occ + 1
                skey = _make_slot_key(rel_path, occ, "menu_choice", None, en)
                items.append({
                    "id": len(items), "slot_key": skey, "uid": _make_batch_uid(skey, "MC"),
                    "line": i, "kind": "menu_choice", "en": en, "orig_en": en,
                    "indent": mm.group(1), "suffix": mm.group(3), "quote_char": qchar,
                    "speaker": "mc", "speaker_raw": None,
                    "scene_label": current_label, "branch_tag": branch_tag, "branch_pair_id": cur_pair_id, "shown_sprites": list(shown_sprites),
                })
                matched_m = True
                break
        if matched_m:
            continue

        # Ad-hoc quoted speakers: "Stranger" "Hey!" / "Saleswoman" "Hi!"
        matched_q = False
        for q_re, qchar in ((QUOTED_DIALOGUE_RE, '"'), (QUOTED_DIALOGUE_SQ_RE, "'"), (QUOTED_DIALOGUE_MIX1_RE, '"'), (QUOTED_DIALOGUE_MIX2_RE, "'")):
            qm = q_re.match(raw_clean)
            if qm and has_translatable(qm.group(3)):
                spk_full = qm.group(2)
                spk_base = _infer_quoted_speaker(spk_full)
                en = qm.group(3)
                sig = ("dialogue", spk_full, en)
                occ = occ_counter.get(sig, 0); occ_counter[sig] = occ + 1
                skey = _make_slot_key(rel_path, occ, "dialogue", spk_full, en)
                items.append({
                    "id": len(items), "slot_key": skey, "uid": _make_batch_uid(skey, spk_base or spk_full),
                    "line": i, "kind": "dialogue", "en": en, "orig_en": en,
                    "indent": qm.group(1), "suffix": qm.group(4), "quote_char": qchar,
                    "speaker": spk_base, "speaker_raw": spk_full,
                    "scene_label": current_label, "branch_tag": branch_tag, "branch_pair_id": cur_pair_id, "shown_sprites": list(shown_sprites),
                })
                matched_q = True
                break
        if matched_q:
            continue

        # Standard dialogue lines (supports multi-word NPCs, aliases & homoglyphs via normalize_speaker_name)
        matched_d = False
        for d_re, qchar in ((DIALOGUE_RE, '"'), (DIALOGUE_SQ_RE, "'")):
            dm = d_re.match(raw_clean)
            if dm and has_translatable(dm.group(3)):
                spk_full = dm.group(2)
                first_tok = spk_full.split()[0].lower()
                if first_tok in _RENPY_NON_SPEAKER_KEYWORDS:
                    matched_d = True
                    break
                spk_base = normalize_speaker_name(spk_full)
                en = dm.group(3)
                sig = ("dialogue", spk_full, en)
                occ = occ_counter.get(sig, 0); occ_counter[sig] = occ + 1
                skey = _make_slot_key(rel_path, occ, "dialogue", spk_full, en)
                items.append({
                    "id": len(items), "slot_key": skey, "uid": _make_batch_uid(skey, spk_base),
                    "line": i, "kind": "dialogue", "en": en, "orig_en": en,
                    "indent": dm.group(1), "suffix": dm.group(4), "quote_char": qchar,
                    "speaker": spk_base, "speaker_raw": spk_full,
                    "is_extend": (spk_base == "extend"),
                    "scene_label": current_label, "branch_tag": branch_tag, "branch_pair_id": cur_pair_id, "shown_sprites": list(shown_sprites),
                })
                matched_d = True
                break
        if matched_d:
            continue

        # Narrator lines
        for n_re, qchar in ((NARRATOR_RE, '"'), (NARRATOR_SQ_RE, "'")):
            nm = n_re.match(raw_clean)
            if nm and has_translatable(nm.group(2)):
                en = nm.group(2)
                sig = ("narrator", None, en)
                occ = occ_counter.get(sig, 0); occ_counter[sig] = occ + 1
                skey = _make_slot_key(rel_path, occ, "narrator", None, en)
                items.append({
                    "id": len(items), "slot_key": skey, "uid": _make_batch_uid(skey, None),
                    "line": i, "kind": "narrator", "en": en, "orig_en": en,
                    "indent": nm.group(1), "suffix": nm.group(3), "quote_char": qchar,
                    "speaker": None, "speaker_raw": None,
                    "scene_label": current_label, "branch_tag": branch_tag, "branch_pair_id": cur_pair_id, "shown_sprites": list(shown_sprites),
                })
                break

    # Inherit speaker for Ren'Py `extend` continuations from immediately preceding say statement
    # (if preceded by narrator, keep speaker=None so narrator continuations never inherit an earlier character!)
    for idx, it in enumerate(items):
        if it.get("is_extend") or it.get("speaker") == "extend":
            inherited = None
            for prev_i in range(idx - 1, -1, -1):
                prev = items[prev_i]
                if it.get("scene_label") and prev.get("scene_label") != it.get("scene_label"):
                    break
                if prev.get("kind") == "narrator":
                    inherited = None
                    break
                if prev.get("kind") == "dialogue":
                    if prev.get("is_extend"):
                        inherited = prev.get("speaker")
                        break
                    if prev.get("speaker") != "extend":
                        inherited = prev.get("speaker")
                        break
            it["speaker"] = inherited

    # Populate addressee, multi_addressees, scene_speakers, gender & self-talk FIRST
    for idx, it in enumerate(items):
        if it.get("is_extend") and idx > 0:
            prev = items[idx - 1]
            same_scene = (not it.get("scene_label")) or (prev.get("scene_label") == it.get("scene_label"))
            if same_scene:
                addr, multi_a = prev.get("addressee", "unknown"), list(prev.get("multi_addressees") or [])
            else:
                addr, multi_a = infer_addressee(items, idx)
        else:
            addr, multi_a = infer_addressee(items, idx)
        it["addressee"] = addr
        it["multi_addressees"] = multi_a
        sc_spks = collect_scene_speakers(items, idx)
        present = list(sc_spks)
        for sp_vis in (it.get("shown_sprites") or []):
            if sp_vis not in ("mc", "unknown", "") and sp_vis not in present:
                present.append(sp_vis)
        it["scene_speakers"] = sc_spks
        it["present_speakers"] = present
        spk_for_m = canonical_character_id(it.get("speaker")) if it.get("speaker") else "narrator"
        mentioned = _extract_mentioned_characters(it["orig_en"], spk_for_m)
        it["mentioned_characters"] = mentioned
        present_all = set(present) | ({spk_for_m} if spk_for_m not in ("narrator", "unknown", "") else set())
        if addr not in ("unknown", ""):
            present_all.add(canonical_character_id(addr))
        it["absent_mentioned"] = [c for c in mentioned if c not in present_all]
        win_txt = " ".join(
            items[j]["orig_en"]
            for j in range(max(0, idx - 6), min(len(items), idx + 7))
            if (not it.get("scene_label")) or items[j].get("scene_label") == it.get("scene_label")
        )
        it["is_intimacy_scene"] = is_intimacy_context(
            text=it["orig_en"],
            rel_path=rel_path,
            scene_label=it.get("scene_label") or "",
            context_window=win_txt,
        )

        spk = (it.get("speaker") or "").lower()
        norm_spk = canonical_character_id(spk) if spk else ""
        it["speaker_gender"] = speaker_role_for(spk)["gender"] if spk else "narrator"
        it["addressee_gender"] = speaker_role_for(addr)["gender"] if addr not in ("unknown", "") else "unknown"
        it["is_self_talk"] = bool(spk and is_inner_monologue(it["orig_en"]) and addr == norm_spk)
        it["clean_branch_hint"] = ""
        it["mirror_source_slot"] = ""
        it["canonical_rewrite_required"] = bool(_EMPLOYEE_REWRITE_RE.search(it["orig_en"]))

    # WALL 1: Structural 1-to-1 Branch Mirroring & Canonical Override
    def _tag_sig(s: str) -> tuple:
        br = tuple(sorted(BRACKET_TAG_RE.findall(s)))
        no_br = BRACKET_TAG_RE.sub(" ", s)
        bc = tuple(sorted(BRACE_TAG_RE.findall(no_br)))
        plain = BRACE_TAG_RE.sub(" ", no_br)
        fm = tuple(sorted(FORMAT_SPEC_RE.findall(plain)))
        return (br, bc, fm, is_inner_monologue(s))

    rp_low = (rel_path or "").lower()
    is_daughter_scene_file = any(tok in rp_low for tok in ("sara_room", "/sara/", "sr2_", "sr3_", "sr4_", "caroline"))
    _MC_DIRECT_CUE_RE = re.compile(r"\[player_name\]|\b(?:son|beta|employee|champ|boy|sweetie|tenant)\b", re.I)
    _DAUGHTER_LANDLADY_BRANCH_CUE_RE = re.compile(
        r"\b(?:scholarship|tuition|grant|your\s+parents|call\s+your\s+parents|drop\s+out|dropout|"
        r"privileges|young\s+lady|under\s+my\s+roof|grounded)\b",
        re.I,
    )
    _DAUGHTER_PRESENT_CUE_RE = re.compile(r"\b(?:sara|caroline)\b", re.I)

    by_pair_branch_items: dict[tuple[int, str, str], list[dict]] = {}
    pair_has_daughter_parent: dict[int, bool] = {}
    for it in items:
        pid = it.get("branch_pair_id", 0)
        btag = it.get("branch_tag", "main")
        if pid > 0 and btag in ("patch_family", "else_unpatched"):
            spk_i = (it.get("speaker") or "").lower()
            spk_norm = canonical_character_id(spk_i)
            addr_i = (it.get("addressee") or "unknown").lower()
            by_pair_branch_items.setdefault((pid, btag, spk_norm), []).append(it)
            if (
                (spk_i in HOUSEHOLD_PARENTS and addr_i in LANDLORD_DAUGHTERS)
                or (spk_i in LANDLORD_DAUGHTERS and addr_i in HOUSEHOLD_PARENTS)
            ):
                pair_has_daughter_parent[pid] = True
            elif spk_i in HOUSEHOLD_PARENTS and not _MC_DIRECT_CUE_RE.search(it["orig_en"]):
                sc_spks_i = set(it.get("scene_speakers") or [])
                has_daughter_here = bool(sc_spks_i & LANDLORD_DAUGHTERS) or is_daughter_scene_file or bool(_DAUGHTER_PRESENT_CUE_RE.search(it["orig_en"]))
                if has_daughter_here and _DAUGHTER_LANDLADY_BRANCH_CUE_RE.search(it["orig_en"]):
                    pair_has_daughter_parent[pid] = True

    pos_counter: dict[tuple[int, str, str], int] = {}
    for it in items:
        pid = it.get("branch_pair_id", 0)
        btag = it.get("branch_tag", "main")
        if pid <= 0 or btag not in ("patch_family", "else_unpatched"):
            continue
        spk = (it.get("speaker") or "").lower()
        spk_norm = canonical_character_id(spk)
        addr = it.get("addressee", "unknown")

        # B-03 FIX: Never overwrite a parent line addressing MC (son/employee/champ/[player_name]) to Sara!
        if pair_has_daughter_parent.get(pid) and spk in HOUSEHOLD_PARENTS:
            other_b = "else_unpatched" if btag == "patch_family" else "patch_family"
            other_sibs = by_pair_branch_items.get((pid, other_b, spk_norm), [])
            other_has_mc_cue = any(_MC_DIRECT_CUE_RE.search(x["orig_en"]) for x in other_sibs)
            if _MC_DIRECT_CUE_RE.search(it["orig_en"]) or other_has_mc_cue:
                addr = "mc"
                it["addressee"] = "mc"
                it["addressee_gender"] = "male"
            elif addr in ("unknown", "mc"):
                addr = "sara" if ("sara" in rp_low or any("sara" in (x.get("orig_en") or "").lower() for x in items if x.get("branch_pair_id") == pid)) else "caroline"
                it["addressee"] = addr
                it["addressee_gender"] = "female"

        key_cur = (pid, btag, spk_norm)
        pos = pos_counter.get(key_cur, 0)
        pos_counter[key_cur] = pos + 1

        canon_b = canonical_branch_for(spk, addr, orig_en=it["orig_en"], rel_path=rel_path)
        if canon_b == "hybrid_rewrite":
            other_b = "else_unpatched" if btag == "patch_family" else "patch_family"
            sibs = by_pair_branch_items.get((pid, other_b, spk_norm), [])
            if sibs:
                it["clean_branch_hint"] = " | ".join(c["orig_en"] for c in sibs[:2])
            it["canonical_rewrite_required"] = True
            continue
        if btag == canon_b:
            continue

        cur_list = by_pair_branch_items.get(key_cur, [])
        canon_list = by_pair_branch_items.get((pid, canon_b, spk_norm), [])
        if canon_list:
            if len(cur_list) == len(canon_list) and pos < len(canon_list):
                src_canon = canon_list[pos]
                it["clean_branch_hint"] = src_canon["orig_en"]
                if _tag_sig(src_canon["orig_en"]) == _tag_sig(it["orig_en"]):
                    it["mirror_source_slot"] = src_canon["slot_key"]
                else:
                    it["canonical_rewrite_required"] = True
            else:
                it["clean_branch_hint"] = " | ".join(c["orig_en"] for c in canon_list[:3])
                it["canonical_rewrite_required"] = True
        else:
            it["canonical_rewrite_required"] = True

    return items