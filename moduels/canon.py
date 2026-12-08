"""Tier 0: Canonical 39-character graph, gender/register rules, homoglyph-safe alias normalization,
and directional branch truth (Story Bible v1.3 LOCKED MASTER CANON).
[v2.1.4 Forge v1.3]"""
import re
import unicodedata

# Homoglyph confusable table for speaker & alias normalization (Cyrillic / Greek -> Latin)
_HOMOGLYPH_TABLE = str.maketrans({
    "Ѕ": "S", "ѕ": "s",  # Cyrillic Dze (Ѕara)
    "А": "A", "а": "a",
    "В": "B", "в": "b",
    "С": "C", "с": "c",
    "Е": "E", "е": "e",
    "Н": "H", "н": "h",
    "І": "I", "і": "i",
    "Ј": "J", "ј": "j",
    "К": "K", "к": "k",
    "М": "M", "м": "m",
    "О": "O", "о": "o",
    "Р": "P", "р": "p",
    "Т": "T", "т": "t",
    "Х": "X", "х": "x",
    "У": "Y", "у": "y",
    "Α": "A", "α": "a",
    "Ε": "E", "ε": "e",
    "Ο": "O", "ο": "o",
})
_INVIS_RE = re.compile(r"[​-‏‪-‮⁠﻿]")

SPEAKER_ROLE_MAP = {
    # --- MAIN & HOUSEHOLD (1-7) ---
    "mc":        {"role": "student_and_tenant/protagonist",              "gender": "male",   "register": "peer",  "addresses_mc": False, "mc_register_to": "self"},
    "linda":     {"role": "mc_landlady_and_sara_caroline_mom/elder",     "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "mom":       {"role": "mc_landlady_and_sara_caroline_mom/elder",     "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "bob":       {"role": "mc_landlord_and_sara_caroline_dad/elder",     "gender": "male",   "register": "elder", "addresses_mc": True,  "mc_register_to": "aap"},
    "dad":       {"role": "mc_landlord_and_sara_caroline_dad/elder",     "gender": "male",   "register": "elder", "addresses_mc": True,  "mc_register_to": "aap"},
    "caroline":  {"role": "linda_bob_elder_daughter/mc_peer",            "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "sara":      {"role": "linda_bob_younger_daughter/mc_peer",          "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "liza":      {"role": "linda_sister_yazmin_wife/mc_elder",           "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "yazmin":    {"role": "liza_wife_model_pr/mc_elder",                 "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    # --- SCHOOL, WORK & NEIGHBOURS (8-19) ---
    "celia":     {"role": "teacher_professor/elder",                     "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "judy":      {"role": "school_therapist_psychologist/elder",         "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "principal": {"role": "school_headmaster/authority",                 "gender": "male",   "register": "elder", "addresses_mc": True,  "mc_register_to": "aap"},
    "delilah":   {"role": "classmate_swim_team/peer",                    "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "lily":      {"role": "classmate_sara_best_friend/peer",             "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "macy":      {"role": "classmate/peer",                              "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "zuri":      {"role": "bob_office_assistant_suri_twin/peer",         "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "suri":      {"role": "zuri_twin_sister/peer",                       "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "violet":    {"role": "caroline_friend_spa_alley/peer",              "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "cindy":     {"role": "tattooed_girl_nightclub/peer",                "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "sidra":     {"role": "next_door_neighbour_isla_partner/elder_peer", "gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "isla":      {"role": "next_door_neighbour_sidra_partner/elder_peer","gender": "female", "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    # --- MINOR & SUPPORTING (20-28) ---
    "chad":      {"role": "gym_guy_classmate/peer",                      "gender": "male",   "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "jake":      {"role": "school_security_guard/adult",                 "gender": "male",   "register": "elder", "addresses_mc": True,  "mc_register_to": "aap_or_tum"},
    "charles":   {"role": "side_character_nightclub_home/adult",         "gender": "male",   "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "dwayne":    {"role": "side_character_violet_alley/peer",            "gender": "male",   "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "gustav":    {"role": "older_side_character/elder",                  "gender": "male",   "register": "elder", "addresses_mc": True,  "mc_register_to": "tum"},
    "juliett":   {"role": "minor_dark_alley_cameo/peer",                 "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "simon":     {"role": "minor_male_peer/peer",                        "gender": "male",   "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "george":    {"role": "male_peer_comic_relief/peer",                 "gender": "male",   "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "nelly":     {"role": "minor_classmate_neighbour/peer",              "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    "ne":        {"role": "minor_classmate_neighbour/peer",              "gender": "female", "register": "peer",  "addresses_mc": True,  "mc_register_to": "tum"},
    # --- UNNAMED & UNKNOWN NPCs (29-36) ---
    "saleswoman":         {"role": "sex_shop_clerk/npc",                 "gender": "female",  "register": "adult", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
    "woman":              {"role": "unnamed_background_npc",             "gender": "female",  "register": "adult", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
    "nightclub boss":     {"role": "nightclub_owner/authority",          "gender": "male",    "register": "elder", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
    "nightclub security": {"role": "nightclub_bouncer/authority",        "gender": "male",    "register": "adult", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
    "ebony girl":         {"role": "unnamed_nightclub_npc",              "gender": "female",  "register": "peer",  "addresses_mc": True, "mc_register_to": "tum"},
    "girl with blue top": {"role": "unnamed_nightclub_npc",              "gender": "female",  "register": "peer",  "addresses_mc": True, "mc_register_to": "tum"},
    "shopkeeper":         {"role": "general_beach_shop_staff/npc",       "gender": "unknown", "register": "adult", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
    "clerk":              {"role": "general_beach_shop_staff/npc",       "gender": "unknown", "register": "adult", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
    "stranger":           {"role": "unidentified_speaker/npc",           "gender": "unknown", "register": "adult", "addresses_mc": True, "mc_register_to": "aap_or_tum"},
}

SPEAKER_ALIAS_MAP = {
    "lisa": "liza",
    "jazmin": "yazmin",
    "yasmin": "yazmin",
    "headmaster": "principal",
    "dee": "delilah",
    "cider": "sidra",
    "chad bigkokski": "chad",
    "bigkokski": "chad",
    "big jake": "jake",
    "ne": "nelly",
    "bouncer": "nightclub security",
    "security": "nightclub security",
    "club boss": "nightclub boss",
    "player": "mc",
}

FEMALE_SPEAKERS    = {k for k, v in SPEAKER_ROLE_MAP.items() if v["gender"] == "female"}
MALE_SPEAKERS      = {k for k, v in SPEAKER_ROLE_MAP.items() if v["gender"] == "male"}
MC_SPEAKERS        = {"mc"}
HOUSEHOLD_PARENTS  = {"linda", "mom", "bob", "dad"}
LANDLORD_DAUGHTERS = {"caroline", "sara"}
HOUSEHOLD_NO_MAAM  = {"linda", "mom", "liza", "yazmin", "caroline", "sara"}
NO_AUNTY_CHARACTERS = {"liza", "yazmin", "sidra", "isla"}
CASUAL_BRO_PEERS   = {"chad", "simon", "george", "dwayne"}

# Single-source register sets derived directly from SPEAKER_ROLE_MAP (Story Bible v1.3)
MC_STRICT_AAP = {k for k, v in SPEAKER_ROLE_MAP.items() if v["mc_register_to"] == "aap"}
MC_AAP_OR_TUM = {k for k, v in SPEAKER_ROLE_MAP.items() if v["mc_register_to"] == "aap_or_tum"}
MC_AAP_ALLOWED = MC_STRICT_AAP | MC_AAP_OR_TUM
MC_TU_ALLOWED  = {k for k, v in SPEAKER_ROLE_MAP.items() if v["mc_register_to"] == "tum_or_tu"}  # Empty in v1.3
MC_STRICT_TUM  = {k for k, v in SPEAKER_ROLE_MAP.items() if v["mc_register_to"] == "tum"}

# Complete vocative map derived from SPEAKER_ROLE_MAP + SPEAKER_ALIAS_MAP (excluding short Hindi particle "ne")
VOCATIVE_NAME_MAP = {
    k: {"mom": "linda", "dad": "bob", "ne": "nelly"}.get(k, k)
    for k in SPEAKER_ROLE_MAP
    if k not in ("mc", "ne") and " " not in k
}
for _al, _canon_k in SPEAKER_ALIAS_MAP.items():
    if _al not in ("ne", "player") and " " not in _al:
        VOCATIVE_NAME_MAP[_al] = _canon_k
VOCATIVE_NAME_MAP["papa"] = "bob"
VOCATIVE_NAME_MAP["daddy"] = "bob"
VOCATIVE_NAME_MAP["mummy"] = "linda"
VOCATIVE_NAME_MAP["maa"] = "linda"
VOCATIVE_NAME_MAP["headmaster"] = "principal"

_DYNAMIC_VAR_SPK_MAP = {
    "mom_name": "linda",
    "linda_name": "linda",
    "dad_name": "bob",
    "bob_name": "bob",
    "liza_name": "liza",
    "lisa_name": "liza",
    "yazmin_name": "yazmin",
    "jazmin_name": "yazmin",
    "yasmin_name": "yazmin",
    "sara_name": "sara",
    "caroline_name": "caroline",
    "celia_name": "celia",
    "judy_name": "judy",
    "sidra_name": "sidra",
    "cider_name": "sidra",
    "isla_name": "isla",
    "zuri_name": "zuri",
    "suri_name": "suri",
    "player_name": "mc",
    "mc_name": "mc",
    "sis_name": "caroline",
    "sister_name": "caroline",
    "bro_name": "mc",
    "brother_name": "mc",
    "aunt_name": "liza",
    "auntie_name": "liza",
    "aunty_name": "liza",
    "nephew_name": "mc",
    "son_name": "mc",
    "delilah_name": "delilah",
    "lily_name": "lily",
    "macy_name": "macy",
    "violet_name": "violet",
    "cindy_name": "cindy",
    "chad_name": "chad",
    "simon_name": "simon",
    "george_name": "george",
    "gustav_name": "gustav",
    "charles_name": "charles",
    "dwayne_name": "dwayne",
    "nelly_name": "nelly",
    "principal_name": "principal",
    "jake_name": "jake",
}

# v2.1.11: Speaker-aware canonical placeholder resolution (NEVER alters [player_name]!)
CANONICAL_PLACEHOLDER_DEFAULT_MAP = {
    "mom_name": "Linda",
    "linda_name": "Linda",
    "dad_name": "Bob",
    "bob_name": "Bob",
    "liza_name": "Liza",
    "lisa_name": "Liza",
    "yazmin_name": "Yazmin",
    "jazmin_name": "Yazmin",
    "yasmin_name": "Yazmin",
    "sara_name": "Sara",
    "caroline_name": "Caroline",
    "celia_name": "Celia",
    "judy_name": "Judy",
    "sidra_name": "Sidra",
    "cider_name": "Sidra",
    "isla_name": "Isla",
    "zuri_name": "Zuri",
    "suri_name": "Suri",
    "aunt_name": "Liza",
    "auntie_name": "Liza",
    "aunty_name": "Liza",
    "sis_name": "Caroline",
    "sister_name": "Caroline",
    "delilah_name": "Delilah",
    "lily_name": "Lily",
    "macy_name": "Macy",
    "violet_name": "Violet",
    "cindy_name": "Cindy",
    "chad_name": "Chad",
    "simon_name": "Simon",
    "george_name": "George",
    "gustav_name": "Gustav",
    "charles_name": "Charles",
    "dwayne_name": "Dwayne",
    "nelly_name": "Nelly",
    "principal_name": "Principal",
    "jake_name": "Jake",
}
PLAYER_ALIAS_PLACEHOLDER_KEYS = {"bro_name", "brother_name", "nephew_name", "son_name"}
CANONICAL_PLACEHOLDER_VAR_KEYS = set(CANONICAL_PLACEHOLDER_DEFAULT_MAP.keys()) | PLAYER_ALIAS_PLACEHOLDER_KEYS

_CANON_PLACEHOLDER_RE = re.compile(r"\[([A-Za-z_][A-Za-z0-9_]*)\]")

def resolve_canonical_placeholders(text: str, speaker: str | None = None, allow_player_subst: bool = True) -> tuple[str, int]:
    """Deterministically resolve canonical character name placeholders ([Dad_name]->Bob, [Mom_name]->Linda,
    while Sara & Caroline keep Dad/Mom; [bro_name]/[nephew_name]/[son_name]->[player_name]). Never alters [player_name]."""
    if not text or "[" not in text:
        return text, 0
    c_spk = canonical_character_id(speaker) if speaker else "narrator"
    is_daughter = c_spk in LANDLORD_DAUGHTERS
    count = 0

    def _repl(m: re.Match) -> str:
        nonlocal count
        vlow = m.group(1).lower()
        if vlow in ("player_name", "mc_name"):
            return m.group(0)
        if vlow in PLAYER_ALIAS_PLACEHOLDER_KEYS:
            if allow_player_subst:
                count += 1
                return "[player_name]"
            return m.group(0)
        if vlow in ("mom_name", "linda_name"):
            count += 1
            return "Mom" if is_daughter else "Linda"
        if vlow in ("dad_name", "bob_name"):
            count += 1
            return "Dad" if is_daughter else "Bob"
        if vlow in CANONICAL_PLACEHOLDER_DEFAULT_MAP:
            count += 1
            return CANONICAL_PLACEHOLDER_DEFAULT_MAP[vlow]
        return m.group(0)

    out = _CANON_PLACEHOLDER_RE.sub(_repl, text)
    return out, count

_INTIMACY_CUE_RE = re.compile(
    r"\b(?:"
    r"cock|dick|lund|pussy|chut|clit|boobs|tits|nipples?|ass|gaand|gand|cum|cumming|precum|semen|load|"
    r"fuck(?:ing|ed|s|toy)?|chod(?:na|ne|o|a|i|e|raha|rahi|unga|ungi)?|blowjob|handjob|boobjob|titjob|"
    r"footjob|deepthroat|doggy|threesome|cowgirl|dildo|vibrator|orgasm|climax|horny|nangi|nanga|naked|nude|"
    r"panties|lingerie|lacy|cleavage|leash|blindfold|choking|spank(?:ing)?|stroke|stroking|finger(?:ing)?|"
    r"suck(?:ing|ed)?|chus(?:na|ne|o|raha|rahi)?|lick(?:ing|ed)?|chaat(?:na|ne|o|raha|rahi)?|"
    r"masturbat\w*|ejaculat\w*|penetrat\w*|ravage|shlurp|moan(?:ing|s)?|bed\s+mein|intimacy|roleplay|"
    r"goodnight\s+mommy|kiss(?:ing|ed)?|make\s+love|seduce|strip(?:ping)?|undress|turned\s+on|geeli"
    r")\b",
    re.IGNORECASE,
)
_INTIMACY_PATH_LABEL_RE = re.compile(
    r"(?:horny_call|sex_shop|_hc\b|_ns\d|_ns_|_es[345]|_s[69]\b|swim_s3|mas[56789]|nsfw|blowjob|handjob|sex|threesome)",
    re.IGNORECASE,
)

def is_intimacy_context(text: str = "", rel_path: str = "", scene_label: str = "", context_window: str = "") -> bool:
    """Detect whether a dialogue line belongs to an intimacy/sexual/roleplay scene (scopes Mommy/mommy)."""
    if text and _INTIMACY_CUE_RE.search(text):
        return True
    if context_window and _INTIMACY_CUE_RE.search(context_window):
        return True
    meta = f"{rel_path or ''} {scene_label or ''}"
    if meta.strip() and _INTIMACY_PATH_LABEL_RE.search(meta):
        return True
    return False

def normalize_speaker_name(raw_name: str | None) -> str | None:
    """Normalize speaker tag with Unicode NFKC + combining-mark strip + Cyrillic/Greek homoglyph folding,
    dynamic Ren'Py [X_name] variable resolution, and longest multi-word prefix lookup (handles
    `Big Jake serious` -> `jake`, `Nightclub Boss smirk` -> `nightclub boss`, `"[Mom_name]"` -> `linda`)."""
    if raw_name is None:
        return None
    s = str(raw_name).strip().strip('"').strip("'")
    if not s:
        return None
    s = _INVIS_RE.sub("", s)
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(_HOMOGLYPH_TABLE)
    low = re.sub(r"\s+", " ", s).strip().lower()

    # Resolve dynamic Ren'Py interpolation speakers like "[Liza_name]", "[Mom_name]", "[Dad_name]"
    m_var = re.fullmatch(r"\[([a-z_][a-z0-9_]*)\]", low)
    if m_var:
        vkey = m_var.group(1)
        if vkey in _DYNAMIC_VAR_SPK_MAP:
            return _DYNAMIC_VAR_SPK_MAP[vkey]
        stripped_v = re.sub(r"_(?:name|title|rel(?:ation)?)$", "", vkey)
        if stripped_v in SPEAKER_ALIAS_MAP:
            return SPEAKER_ALIAS_MAP[stripped_v]
        if stripped_v in SPEAKER_ROLE_MAP:
            return {"mom": "linda", "dad": "bob"}.get(stripped_v, stripped_v)

    if low in SPEAKER_ALIAS_MAP:
        return SPEAKER_ALIAS_MAP[low]
    if low in SPEAKER_ROLE_MAP:
        return low

    # Longest multi-word prefix match so Ren'Py expression attributes (`Big Jake serious`, `Nightclub Boss smirk`,
    # `Girl with Blue Top happy`, `Lisa happy`) resolve to the canonical speaker instead of `big`/`nightclub`!
    tokens = low.split()
    for k in range(len(tokens), 0, -1):
        cand = " ".join(tokens[:k])
        if cand in SPEAKER_ALIAS_MAP:
            return SPEAKER_ALIAS_MAP[cand]
        if cand in SPEAKER_ROLE_MAP:
            return cand
    return tokens[0]

def canonical_character_id(name: str | None) -> str:
    """Resolve any speaker/alias/mom/dad variant to its canonical entity ID."""
    norm = normalize_speaker_name(name)
    if not norm:
        return "unknown"
    return {"mom": "linda", "dad": "bob", "ne": "nelly"}.get(norm, norm)

def speaker_role_for(speaker: str | None) -> dict:
    if speaker is None:
        return {"role": "narrator", "gender": "unknown", "register": "narrator", "addresses_mc": False, "mc_register_to": "none"}
    sp = normalize_speaker_name(speaker)
    if sp and sp in SPEAKER_ROLE_MAP:
        return SPEAKER_ROLE_MAP[sp]
    return {"role": "unknown", "gender": "unknown", "register": "peer", "addresses_mc": True, "mc_register_to": "tum"}

def is_daughter_parent_interaction(speaker: str | None, addressee: str) -> bool:
    """True when Sara/Caroline and Linda/Bob interact directly (no MC family link).
    In these interactions, `patch_family` (Mom/Dad) is the canonical truth, NOT `else_unpatched` (landlady)!"""
    sp = canonical_character_id(speaker)
    ad = canonical_character_id(addressee)
    return (
        (sp in LANDLORD_DAUGHTERS and ad in {"linda", "bob"})
        or (sp in {"linda", "bob"} and ad in LANDLORD_DAUGHTERS)
    )

def is_mc_daughter_parent_conflict_line(speaker: str | None, addressee: str, orig_en: str = "", rel_path: str = "") -> bool:
    """True when MC speaks to Sara/Caroline about Linda/Bob/parents/grounding in a dual-poison branch:
    patch_family may poison MC as family ('Mom'), while else_unpatched poisons Linda as Sara's landlady ('call your parents')."""
    sp = canonical_character_id(speaker)
    ad = canonical_character_id(addressee)
    if not ((sp in MC_SPEAKERS and ad in LANDLORD_DAUGHTERS) or (sp in LANDLORD_DAUGHTERS and ad in MC_SPEAKERS)):
        return False
    low = (orig_en or "").lower()
    rp = (rel_path or "").lower()
    has_parent_or_landlady = any(
        tok in low for tok in ("linda", "mom", "dad", "bob", "parent", "ground", "tenant", "rent", "fees", "scholarship", "neet", "kick")
    )
    return has_parent_or_landlady or any(tok in rp for tok in ("sara_room", "sr2_", "sr3_", "sr4_"))

def canonical_branch_for(speaker: str | None, addressee: str, orig_en: str = "", rel_path: str = "") -> str:
    """Return which Ren'Py branch holds the canonical truth for this speaker/addressee pair:
    - Sara/Caroline <-> Linda/Bob -> 'patch_family' (biological Mom/Dad!)
    - MC <-> Sara/Caroline talking about Linda/parents -> 'hybrid_rewrite'
    - Everything else (MC scenes, Liza/Yazmin <-> MC) -> 'else_unpatched' (MC is tenant!)"""
    if is_daughter_parent_interaction(speaker, addressee):
        return "patch_family"
    if (orig_en or rel_path) and is_mc_daughter_parent_conflict_line(speaker, addressee, orig_en, rel_path):
        return "hybrid_rewrite"
    return "else_unpatched"

def build_household_rule_for(
    spk: str | None,
    addressee: str,
    branch_tag: str,
    present_speakers: list[str] | None = None,
    absent_mentioned: list[str] | None = None,
    is_intimacy: bool = False,
) -> str:
    meta_parts = [f"branch={branch_tag}", f"talking_to={addressee}"]
    if present_speakers:
        meta_parts.append(f"present={','.join(present_speakers[:6])}")
    if absent_mentioned:
        meta_parts.append(f"absent_mentioned={','.join(absent_mentioned[:5])}")
    if is_intimacy:
        meta_parts.append("intimacy_scene=true")
    base_branch = "[" + ", ".join(meta_parts) + "] "
    if spk is None:
        return base_branch + "narrator: MC is strictly student & tenant (never family, never Bob's employee); Linda/Bob are Sara & Caroline's Mom/Dad."
    c_spk = canonical_character_id(spk)
    rules = {
        "mc":        "MC (male student & tenant, NEVER family, NEVER Bob's employee): mandatory 'aap' to Bob & Principal; 'aap' or 'tum' to Big Jake/Nightclub Boss/Security/Saleswoman/Shopkeeper/Stranger; strictly 'tum' (NEVER tu, NEVER aap) to Linda, Liza, Yazmin, Sara, Caroline, Celia, Judy, Lily, Sidra, Isla, Gustav & peers. NEVER call Linda Mom, Bob Dad, Caroline/Sara sister/didi/behen, or Liza/Sidra/Isla Aunty. NEVER use Ma'am or honorific inke/unki/wali hain/chahti hain for household women.",
        "linda":     "Linda (MC's landlady, Bob's wife, Sara & Caroline's biological MOM): address MC as '[player_name]' + 'tum' (never tu/beta/son/inhone). To Sara/Caroline: strictly their biological MOM — NEVER mention rent, tenant, scholarship/tuition grant, or calling their parents!",
        "bob":       "Bob (MC's landlord, Linda's husband, Sara & Caroline's biological DAD): address MC as '[player_name]' or 'champ' + 'tum' (NEVER son/beta, NEVER call MC your employee — MC is strictly tenant/student). Flashback 3rd-person 'tumhare papa' to Linda about Linda's father is legal.",
        "caroline":  "Caroline (Linda & Bob's elder daughter): ALWAYS call Linda 'Mom' + 'aap' and Bob 'Dad'/'Papa' + 'aap' (NEVER 'Linda' or 'Bob'). With MC: first name + 'tum' (NEVER sister/brother/didi/bhai/bro); self-talk stays feminine.",
        "sara":      "Sara (Linda & Bob's younger daughter): ALWAYS call Linda 'Mom' + 'aap' and Bob 'Dad'/'Papa' + 'aap' (NEVER 'Linda' or 'Bob'). With MC: first name + 'tum' (NEVER sister/brother/behen/bhai/bro); self-talk stays feminine.",
        "liza":      "Liza (Linda's biological sister; Yazmin's wife): MC is Linda's tenant, NEVER Liza's nephew/bhanja/bhatija. Address MC with 'tum'; MC calls her 'Liza' + 'tum' (NEVER Aunty/Ma'am). With Yazmin: 'tum' + 'Yazmin' (wife).",
        "yazmin":    "Yazmin (Liza's wife; model/PR): MC is Linda's tenant, NEVER nephew/bhanja/bhatija. Address MC with 'tum'; MC calls her 'Yazmin' + 'tum' (NEVER tu, NEVER aap, NEVER Aunty/Ma'am).",
        "celia":     "Celia (MC's teacher/professor): MC calls her 'Celia'/'Miss Celia' + 'tum'; Celia uses '[player_name]' + 'tum'. 3rd-person 'mera/Celia ka husband' is legal.",
        "judy":      "Judy (school therapist/psychologist): MC calls her 'Judy'/'Dr. Judy' + strictly 'tum' (NOT aap); Judy uses '[player_name]' + 'tum'. NEVER call Sara/Caroline MC's sisters.",
        "principal": "Principal (school headmaster): MC uses 'Sir'/'Principal' + mandatory 'aap'; Principal uses '[player_name]' + 'tum'.",
        "zuri":      "Zuri (Bob's office assistant; Suri's twin): with MC uses first name + 'tum'; to Bob uses 'Boss'/'Bob' + 'aap'/'tum'; twin sister Suri is legal.",
        "sidra":     "Sidra (next-door neighbour; Isla's partner): MC <-> Sidra first names + 'tum' (NEVER Aunty); Sidra <-> Isla partners.",
        "isla":      "Isla (next-door neighbour; Sidra's partner): MC <-> Isla first names + 'tum' (NEVER Aunty).",
        "chad":      "Chad (gym guy/classmate): MC <-> Chad first names + 'tum' (casual 'bro'/'dude' allowed).",
        "jake":      "Big Jake (school security guard): MC -> 'Jake' + 'tum'/'aap' (no tu); Jake -> '[player_name]' + 'tum'.",
    }
    extra = " [v2.1.11: ZERO-BYPASS no tu/tera/tujhe to MC even when angry; Mommy/mommy allowed ONLY in intimacy scenes (never Mom/mum/mummy/maa); ban chuchi/chuchiyan; chhaati male-only.]"
    return base_branch + rules.get(c_spk, f"{c_spk}: address MC as '[player_name]' + 'tum' with masculine verbs (never tu, never beta/son/bhai/nephew).") + extra
