"""Tier 3 Aggregator: Runs Priority 1 (Structural) -> Priority 2 (Canon) ->
Priority 3 (Grammar) -> Priority 4 (Style / SD-1) in strict sequence + tag-safe deterministic healers.
[v2.1.4 Forge v1.3]
[V12-40a: pussy ko -> pussy mein healer added]
[V12-40d: chahu/chahau -> chaahu normalization healer added]"""
import re
from .canon import resolve_canonical_placeholders
from .guards_canon import (
    autofix_chuchi_and_chhaati,
    autofix_daughter_calls_dad_bob,
    autofix_daughter_calls_mom_linda,
    scan_canon,
)
from .guards_grammar import (
    autofix_addressee_gender,
    autofix_broken_verb,
    autofix_intransitive_hil,
    autofix_mc_honorific_3p,
    autofix_mc_tu_register,
    autofix_missing_ergative_ne,
    autofix_self_gender,
    autofix_tu_to_mc,
    scan_grammar,
)
from .guards_structural import is_asset_or_path, mask_tags, scan_structural, unmask_tags
from .guards_style import (
    autofix_deixis_wahan_se,
    autofix_sense_nahi_banata,
    autofix_spelled_time_numbers,
    autofix_tareeqa,
    scan_style,
)

RELATIONSHIP_FLAG_PREFIXES = {
    "family_marker",
    "beta_to_mc",
    "mc_self_kinship",
    "orphaned_religious_strip",
    "role_conflict",
    "canon_relation_conflict",
    "address_term_to_mc",
    "tu_to_mc",
    "mc_register_to_",
    "daughter_register_to_parent",
    "ambiguous_group_address",
    "aunty_to_elder",
    "maam_for_household_woman",
    "honorific_3p_",
    "banned_bhai",
    "wrong_addressee_gender_agreement",
    "female_speaker_masc_verb",
    "male_speaker_fem_verb",
    "broken_verb_construction",
    "intransitive_hil_for_hila",
    "deixis_wahan_se_nikal",
    "banned_dhakel_verb",
    "principal_register",
    "mixed_ruko_tu",
    "linda_landlady_to_sara",
    "daughter_calls_mom_linda",
    "daughter_calls_dad_bob",
    "missing_tag",
    "added_tag",
    "unbalanced_tag",
    "missing_format_spec",
    "added_format_spec",
    "non_latin_script",
    "null_or_sentinel_output",
    "ergative_intransitive_clash",
    "missing_ergative_ne",
    "female_male_slang",
    "male_fem_exclamation",
    "banned_chuchi_variant",
    "female_chhaati_banned",
    "ek_stuffing_calque",
}

# V12-19: mapping masculine possessive -> feminine for `iska/uska/mera/tumhara + poori/puri` healer
_MASC_POSS_TO_FEM: dict[str, str] = {
    "iska": "iski",
    "uska": "uski",
    "mera": "meri",
    "tumhara": "tumhari",
}

def scan_all_priorities(
    inner_text: str,
    raw_line: str,
    speaker: str | None,
    rel_path: str = "",
    addressee: str = "unknown",
    orig_en: str = "",
    scene_speakers: list[str] | None = None,
    multi_addressees: list[str] | None = None,
    is_intimacy: bool = False,
    present_speakers: list[str] | None = None,
    mentioned_characters: list[str] | None = None,
) -> list[str]:
    if is_asset_or_path(inner_text):
        return []
    reasons = []
    reasons.extend(scan_structural(inner_text, raw_line, orig_en))
    reasons.extend(scan_canon(
        inner_text, speaker, rel_path, addressee,
        is_intimacy=is_intimacy,
        present_speakers=present_speakers or scene_speakers,
        mentioned_characters=mentioned_characters,
    ))
    reasons.extend(scan_grammar(inner_text, speaker, rel_path, addressee, present_speakers or scene_speakers, multi_addressees=multi_addressees))

style_reasons = scan_style(inner_text, orig_en, speaker=speaker, rel_path=rel_path, addressee=addressee, scene_speakers=present_speakers or scene_speakers)

# V13-28: Exempt pure vocal/SFX lines from untranslated_english flag
from .vocals import preprocess_vocals
_, is_vocal = preprocess_vocals(inner_text)
if is_vocal:
    style_reasons = [r for r in style_reasons if r != "untranslated_english"]
    
reasons.extend(style_reasons)

seen, out = set(), []
for r in reasons:
    if r not in seen:
        seen.add(r); out.append(r)
return out

def _case_match(src: str, repl: str) -> str:
    if src.isupper():
        return repl.upper()
    if src and src[0].isupper():
        return repl[0].upper() + repl[1:]
    return repl

def apply_deterministic_healers(
    text: str,
    speaker: str | None,
    addressee: str = "unknown",
    scene_speakers: list[str] | None = None,
    present_speakers: list[str] | None = None,
    mentioned_characters: list[str] | None = None,
) -> tuple[str, dict]:
    """Run all safe zero-API deterministic healers with strict Ren'Py tag masking & case preservation."""
stats = {
    "tu": 0, "mc_tu": 0, "gender": 0, "daughter_mom": 0, "daughter_dad": 0, 
    "broken_verb": 0, "placeholders": 0, "hil_hila": 0, "deixis": 0, 
    "chuchi_chhaati": 0, "tareeqa": 0, "spelled_time": 0, "sense_nahi_banata": 0, 
    "honorific_3p": 0, "ergative": 0
}
t_ph, ph_cnt = resolve_canonical_placeholders(text, speaker=speaker)
if ph_cnt:
    stats["placeholders"] += ph_cnt
# V13-31: Protect escaped quotes from regex healers
t_ph = t_ph.replace('\\"', '~ESQ~')
t, br, bc = mask_tags(t_ph)
t = re.sub(r"\bHaah\.{0,3}\s*\?!", "Huh?!", t)
    t = re.sub(r"\bhaah\.{0,3}\s*\?!", "huh?!", t)
    t = re.sub(r"\b(mere)\s+(gaand|gand|chut|pussy)\b", lambda m: f"{_case_match(m.group(1), 'meri')} {m.group(2)}", t, flags=re.I)
    t = re.sub(r"\b(meri)\s+(lund|cock|dick)\b", lambda m: f"{_case_match(m.group(1), 'mera')} {m.group(2)}", t, flags=re.I)
    t = re.sub(r"\b(ghatiye)\b", lambda m: _case_match(m.group(1), "ghatiya"), t, flags=re.I)
    t = re.sub(r"\bY-Yes\b", "H-Haan", t)
    t = re.sub(r"\bD-Kya\b", "K-Kya", t)
    t = re.sub(r"\bKya-Kya\b", "K-Kya", t)
    t = re.sub(r"\bkya-kya\b", "k-kya", t)
    t = re.sub(r"\b(paanv|panv)\b", lambda m: _case_match(m.group(1), "pair"), t, flags=re.I)
    t = re.sub(r"\b(shuka?r)\s+hai\b", lambda m: _case_match(m.group(1), "achha") + " hua", t, flags=re.I)
    t = re.sub(r"\bunne\b", lambda m: _case_match(m.group(0), "unhone"), t, flags=re.I)
    t = re.sub(r"\*(dhoor)(\s+se)\*", lambda m: f"*{_case_match(m.group(1), 'door')}{m.group(2)}*", t, flags=re.I)
    t = re.sub(r"\bpauungi\b", lambda m: _case_match(m.group(0), "paungi"), t, flags=re.I)
    t = re.sub(r"\bgaare\b(?=\s*,?\s*(?:garam|hot|semen|cum|maal))", lambda m: _case_match(m.group(0), "gaadhe"), t, flags=re.I)
    t = re.sub(r"\b(chhote\s+se|bekaar)\s+(kede)\b", lambda m: f"{m.group(1)} {_case_match(m.group(2), 'keede')}", t, flags=re.I)
    t = re.sub(r"\bzyadah\b", lambda m: _case_match(m.group(0), "zyada"), t, flags=re.I)
    # V12-19b: Extended to cover both isakia and isaki typo variants -> iski
    t = re.sub(r"\b(isakia|isaki)\b", lambda m: _case_match(m.group(0), "iski"), t, flags=re.I)
    t = re.sub(r"\bcame\s+hua\s+hu\b", lambda m: _case_match(m.group(0)[:4], "cum") + " kiya hai", t, flags=re.I)
    # V12-19: Fix masculine possessive + feminine "poori/puri" clashes (iska poori -> iski poori, etc.)
    t = re.sub(
        r"\b(iska|uska|mera|tumhara)\s+(poori|puri)\b",
        lambda m: f"{_case_match(m.group(1), _MASC_POSS_TO_FEM[m.group(1).lower()])} {m.group(2)}",
        t,
        flags=re.I,
    )
    # V12-21a: Remove duplicate adjacent function words (ye ye, woh woh, ki ki, ko ko, etc.)
    t = re.sub(r"\b(ye|yeh|woh|wo|ki|ko|se|mein|ne)\s+\1\b", r"\1", t, flags=re.I)
    # V12-21b: Fix faydemands -> faydemand
    t = re.sub(r"\bfaydemands\b", "faydemand", t, flags=re.I)
    # V12-40a: Fix "pussy ko" -> "pussy mein" (corrects incorrect postposition in insertion contexts)
    t = re.sub(r"\bpussy\s+ko\b", lambda m: "Pussy mein" if m.group(0)[0].isupper() else "pussy mein", t, flags=re.I)
    # V12-40d: Normalize chahu/chahau -> chaahu (incorrect short-form contraction)
    t = re.sub(r"\bcha(?:hu|hau)\b", lambda m: _case_match(m.group(0), "chaahu"), t, flags=re.I)
    t = unmask_tags(t, br, bc)

    t, c_dm = autofix_daughter_calls_mom_linda(t, speaker, addressee)
    if c_dm: stats["daughter_mom"] += 1
    t, c_dd = autofix_daughter_calls_dad_bob(t, speaker, addressee)
    if c_dd: stats["daughter_dad"] += 1
    t, c_bv = autofix_broken_verb(t)
    if c_bv: stats["broken_verb"] += 1
    t, c_hil = autofix_intransitive_hil(t)
    if c_hil: stats["hil_hila"] = stats.get("hil_hila", 0) + 1
    t, c_dx = autofix_deixis_wahan_se(t)
    if c_dx: stats["deixis"] = stats.get("deixis", 0) + 1
    t, c_ch = autofix_chuchi_and_chhaati(
        t, speaker, addressee,
        present_speakers=present_speakers or scene_speakers,
        mentioned_characters=mentioned_characters,
    )
    if c_ch: stats["chuchi_chhaati"] = stats.get("chuchi_chhaati", 0) + 1
    t, c_tq = autofix_tareeqa(t)
    if c_tq: stats["tareeqa"] = stats.get("tareeqa", 0) + 1
    t, c_tn = autofix_spelled_time_numbers(t)
    if c_tn: stats["spelled_time"] = stats.get("spelled_time", 0) + 1
    # V12-23: Fix "sense nahi banata" -> "sense nahi banta"
    t, c_snb = autofix_sense_nahi_banata(t)
    if c_snb: stats["sense_nahi_banata"] = stats.get("sense_nahi_banata", 0) + 1
    t, c_tu = autofix_tu_to_mc(t, speaker, addressee)
    if c_tu: stats["tu"] += 1
    t, c_mctu = autofix_mc_tu_register(t, speaker, addressee)
    if c_mctu:
        stats["mc_tu"] += 1
        stats["tu"] += 1
    t, c_sg = autofix_self_gender(t, speaker)
    if c_sg: stats["gender"] += 1
    t, c_g = autofix_addressee_gender(t, speaker, addressee)
    if c_g: stats["gender"] += 1
    t, c_h3 = autofix_mc_honorific_3p(t, speaker, addressee, scene_speakers=present_speakers or scene_speakers)
    if c_h3: stats["honorific_3p"] = stats.get("honorific_3p", 0) + 1
    t, c_erg = autofix_missing_ergative_ne(t, speaker)
if c_erg: stats["ergative"] = stats.get("ergative", 0) + 1
# V13-31: Restore escaped quotes
t = t.replace('~ESQ~', '\\"')
return t, stats
