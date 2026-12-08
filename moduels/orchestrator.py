"""Tier 5: Orchestrator connecting Tier 1 -> Tier 2 -> Wall 1 Branch Mirroring ->
Layer 1 -> Auto-Heal -> Layer 2 Critic -> Layer 3 Repair (R1=5, R2=3, R3=1 Escalation) -> Final Audit -> Rebuild.
[v2.1 Bunker Patch: Wall 1 Structural Branch Mirroring, Wall 6 Tight Repair R1/R2 + Single-Line R3 Escalation]
[V12-13: prefer_models added to bulk Translate run_phase to prevent gemini-3.8-flash leakage]
[V12-43: english_overload detection skips slots already flagged UNTRANSLATED (prevents double-counting)]
[V13-02: strip gemma from rep_prefer R1/R2 when BOZZU_GEMMA_BULK_FALLBACK=0]
[V13-37: Push-gate promotion uses failed == 0 and relationship_unfixed == 0]"""
import re
from . import config
from .ai_nodes import run_phase, run_scene_critic
from .auditor import RELATIONSHIP_FLAG_PREFIXES, apply_deterministic_healers, scan_all_priorities
from .code_unifier import strip_prior_audit_markers, unify_patch_code_vars
from .guards_structural import (
    apply_content_filters,
    detect_file_wide_shift_duplicates,
    has_non_latin_script,
    is_null_or_sentinel_translation,
    mask_tags,
    strip_renpy_tags,
    unmask_tags,
    validate_and_fix,
)
from .guards_style import MAX_ENGLISH_CONTENT_WORDS, check_english_loanword_dump, count_english_content_words
from .model_pool import KeyModelPoolManager
from .parser import extract_items
from .prompts import REPAIR_PROMPT, build_translate_prompt, get_prompts_hash
from .rebuilder import build_live_context_lines, rebuild_clean
from .storage import sha256_text
from .triage import needs_initial_translation
from .vocals import PURE_INTERJECTION_RE, preprocess_vocals

_HARD_R3_FLAG_PREFIXES = (
    # Hard structural & crash guards (ORC-02)
    "untranslated_english",
    "non_latin_script",
    "null_or_sentinel_output",
    "missing_tag",
    "added_tag",
    "unbalanced_tag",
    "missing_format_spec",
    "added_format_spec",
    "thought_speech_mismatch",
    "slot_shift_length_mismatch",
    "cross_slot_duplicate_shift",
    # Hard canon & household address guards
    "linda_landlady_to_sara",
    "daughter_calls_mom_linda",
    "family_marker",
    "beta_to_mc",
    "mc_self_kinship",
    "orphaned_religious_strip",
    "role_conflict",
    "address_term_to_mc",
    "aunty_to_elder",
    "maam_for_household_woman",
    # Hard grammar, gender & register guards
    "ergative_intransitive_clash",
    "missing_ergative_ne",
    "female_speaker_masc_verb",
    "male_speaker_fem_verb",
    "wrong_addressee_gender_agreement",
    "tu_to_mc",
    "mc_register_to_",
    "principal_register",
    "mixed_ruko_tu",
    "honorific_3p_",
    "female_male_slang",
    "male_fem_exclamation",
    # Hard vocabulary, stutter & vocal caption guards (soft style flags stay in R1/R2 only — ORC-03!)
    "literary_or_stiff_word",
    "bookish_",
    "banned_",
    "alien_grounded_calque",
    "english_stutter_leak",
    "word_repeat_stutter",
    "broken_pronoun_stutter",
    "bad_star_caption",
    "disallowed_vocal",
    "banned_bhai",
    "canon_relation_conflict",
    "daughter_calls_dad_bob",
    "daughter_register_to_parent",
    "ambiguous_group_address",
    "broken_verb_construction",
    "intransitive_hil_for_hila",
    "deixis_wahan_se_nikal",
    "harsh_nsfw_ragad_calque",
    "verbose_essay_calque",
    "unbalanced_asterisk",
    "sd1_",
    "un_hinglish_swearing",
    "literal_idiom_calque",
    "profanity_intensity_softened",
    "banned_chuchi_variant",
    "female_chhaati_banned",
    "ek_stuffing_calque",
    "raw_english_quote_leak",
)

def prepare_canonical_source(src_text: str) -> tuple[str, str, int]:
    """Single canonical pre-processing & hashing helper shared by run.py and orchestrator.py (G-RUN6-01/C-RUN7-05)."""
    clean_src = strip_prior_audit_markers(src_text)
    clean_src, vars_unified = unify_patch_code_vars(clean_src)
    return clean_src, sha256_text(clean_src), vars_unified

def _is_known_translated_output(raw_hash: str, clean_hash: str, state: dict | None) -> bool:
    if not isinstance(state, dict):
        return False
    known = state.get("known_output_hashes") or {}
    if raw_hash in known or clean_hash in known:
        return True
    for entry in (state.get("files") or {}).values():
        oh = entry.get("output_sha256")
        if oh and oh in (raw_hash, clean_hash):
            return True
    return False

def _sync_mirrored_slots(items: list[dict], by_slot: dict[str, dict]) -> int:
    """Wall 1: Propagate clean canonical translations into paired non-canonical mirror slots."""
    synced = 0
    for it in items:
        src_sk = it.get("mirror_source_slot")
        if src_sk and src_sk in by_slot:
            it["en"] = by_slot[src_sk]["en"]
            synced += 1
    return synced

def process_single_rpy_text(
    src_text: str,
    rel_path: str,
    key_pool: KeyModelPoolManager,
    state: dict,
    session_stats: dict,
    prompt_hash: str = "",
) -> tuple[str, dict]:
    p_hash = prompt_hash or get_prompts_hash()
    raw_hash = sha256_text(src_text)
    clean_src, src_hash, vars_unified = prepare_canonical_source(src_text)

    # G-RUN6-01 / I41: Strict second-pass idempotency — no-op if input is already our translated output
    if _is_known_translated_output(raw_hash, src_hash, state):
        config.log(f"[IDEMPOTENT NO-OP] {rel_path}: input matches prior translated output hash; skipping.")
        return src_text, {
            "items": 0, "failed": 0, "relationship_unfixed": 0, "english_overload": 0,
            "skipped_already_translated": True,
            "src_hash": src_hash, "output_sha256": raw_hash, "prompt_hash": p_hash,
            "phases_used": [],
            "audit": {"untranslated": [], "english_overload": [], "relationship_unfixed": []},
        }

    if vars_unified:
        session_stats["code_vars_unified"] = session_stats.get("code_vars_unified", 0) + vars_unified
        config.log(f"[CODE UNIFY] {rel_path}: unified {vars_unified} patch.rpy quest/name variable(s).")

    items = extract_items(clean_src, rel_path=rel_path)

    if not items:
        return clean_src, {
            "items": 0, "failed": 0, "relationship_unfixed": 0, "english_overload": 0,
            "src_hash": src_hash, "output_sha256": sha256_text(clean_src), "prompt_hash": p_hash,
            "phases_used": [],
            "audit": {"untranslated": [], "english_overload": [], "relationship_unfixed": []},
        }

    by_slot = {it["slot_key"]: it for it in items}
    mirrored_keys = {it["slot_key"] for it in items if it.get("mirror_source_slot") and it["mirror_source_slot"] in by_slot}
    if mirrored_keys:
        session_stats["branches_mirrored"] = session_stats.get("branches_mirrored", 0) + len(mirrored_keys)
        config.log(f"[BRANCH MIRROR] {rel_path}: structurally mirroring {len(mirrored_keys)} non-canonical branch line(s) from canonical truth.")

    src_lines = clean_src.split("\n")

    # TIER 2: Pre-AI Vocal Conditioning
    vocal_resolved_keys: set[str] = set()
    for it in items:
        if it["slot_key"] in mirrored_keys:
            continue
        cleaned_v, is_standalone = preprocess_vocals(it["en"])
        if is_standalone:
            it["en"] = cleaned_v
            vocal_resolved_keys.add(it["slot_key"])
        elif cleaned_v != it["en"]:
            it["en"] = cleaned_v
    if vocal_resolved_keys:
        session_stats["vocals_resolved_pre_ai"] = session_stats.get("vocals_resolved_pre_ai", 0) + len(vocal_resolved_keys)

    skip_ai_keys = vocal_resolved_keys | mirrored_keys

    # LAYER 1: Bulk Translation
    non_vocal_items = [it for it in items if it["slot_key"] not in skip_ai_keys]
    translate_items = [it for it in non_vocal_items if needs_initial_translation(it["en"])]

    if non_vocal_items and not translate_items:
        _sync_mirrored_slots(items, by_slot)
        if vocal_resolved_keys or vars_unified or mirrored_keys:
            quick_map = {it["slot_key"]: it["en"] for it in items}
            rebuilt_q, _ = rebuild_clean(clean_src, items, quick_map)
            config.log(f"[IDEMPOTENT-CLEAN] {rel_path}: 0 English lines; preserved {len(vocal_resolved_keys)} pre-AI vocal(s) & {vars_unified} var(s).")
            return rebuilt_q, {
                "items": len(items), "failed": 0, "relationship_unfixed": 0, "english_overload": 0,
                "skipped_already_translated": True,
                "src_hash": src_hash, "output_sha256": sha256_text(rebuilt_q), "prompt_hash": p_hash,
                "phases_used": [],
                "audit": {"untranslated": [], "english_overload": [], "relationship_unfixed": []},
            }
        config.log(f"[IDEMPOTENT NO-OP] {rel_path}: 0 English lines need translation (already Hinglish); skipping Critic/Repair.")
        return src_text, {
            "items": len(items), "failed": 0, "relationship_unfixed": 0, "english_overload": 0,
            "skipped_already_translated": True,
            "src_hash": src_hash, "output_sha256": raw_hash, "prompt_hash": p_hash,
            "phases_used": [],
            "audit": {"untranslated": [], "english_overload": [], "relationship_unfixed": []},
        }

    if translate_items:
        config.log(f"[TRANSLATE] {rel_path}: {len(translate_items)} English items.")
        # V12-13: Explicit prefer_models to prevent bulk Translate from leaking to gemini-3.8-flash.
        # Uses gemma-4-26b-a4b-it as secondary fallback only when GEMMA_BULK_FALLBACK is enabled.
        t_map = run_phase(
            rel_path, src_hash, translate_items, build_translate_prompt(rel_path),
            key_pool, "translate", state, prompt_hash=p_hash, session_stats=session_stats,
            prefer_models=(
                ["gemini-3.5-flash-lite", "gemma-4-26b-a4b-it"]
                if config.GEMMA_BULK_FALLBACK
                else ["gemini-3.5-flash-lite"]
            ),
        )
        for it in items:
            if it["slot_key"] in t_map and t_map[it["slot_key"]] is not None:
                it["en"] = t_map[it["slot_key"]]

    # DETERMINISTIC AUTO-HEAL PASS 1
    tu_fix = mc_tu_fix = g_fix = dm_fix = ph_fix = 0
    for it in items:
        if it["slot_key"] in skip_ai_keys:
            continue
        it["en"], st = apply_deterministic_healers(
            it["en"], it.get("speaker"), it.get("addressee", "unknown"),
            scene_speakers=it.get("scene_speakers"),
            present_speakers=it.get("present_speakers"),
            mentioned_characters=it.get("mentioned_characters"),
        )
        tu_fix += st["tu"]; mc_tu_fix += st.get("mc_tu", 0); g_fix += st["gender"]; dm_fix += st["daughter_mom"]; ph_fix += st.get("placeholders", 0)
    _sync_mirrored_slots(items, by_slot)

    # LAYER 2: Whole-Scene Senior-Editor Critic (CRITIC_CHUNK_SIZE=18)
    if config.ENABLE_SCENE_CRITIC:
        critic_targets = [
            it for it in items
            if it["slot_key"] not in skip_ai_keys
            and not PURE_INTERJECTION_RE.fullmatch(strip_renpy_tags(it["en"]).strip() or " ")
        ]
        if critic_targets:
            c_map, c_fixes = run_scene_critic(rel_path, src_hash, critic_targets, key_pool, state, prompt_hash=p_hash)
            for it in items:
                if it["slot_key"] in c_map and c_map[it["slot_key"]] is not None:
                    it["en"] = c_map[it["slot_key"]]
            if c_fixes:
                session_stats["critic_fixes"] = session_stats.get("critic_fixes", 0) + c_fixes
            for it in items:
                if it["slot_key"] in skip_ai_keys:
                    continue
                if not has_non_latin_script(it["en"]):
                    it["en"] = apply_content_filters(it["en"], strip_religious=False)
                it["en"], st = apply_deterministic_healers(
                    it["en"], it.get("speaker"), it.get("addressee", "unknown"),
                    scene_speakers=it.get("scene_speakers"),
                    present_speakers=it.get("present_speakers"),
                    mentioned_characters=it.get("mentioned_characters"),
                )
                tu_fix += st["tu"]; mc_tu_fix += st.get("mc_tu", 0); g_fix += st["gender"]; dm_fix += st["daughter_mom"]; ph_fix += st.get("placeholders", 0)
            _sync_mirrored_slots(items, by_slot)

    # LAYER 3: Ordered Priority 1->4 Guardrail Triple-Check & Tight Repair (R1=5, R2=3, R3=1 Escalation)
    phases_used = ["translate", "critic", "repair_r1", "repair_r2"]
    repair_schedule = [
        (1, config.REPAIR_R1_BATCH_SIZE, False),
        (2, config.REPAIR_R2_BATCH_SIZE, False),
    ]
    if config.ENABLE_REPAIR_R3_ESCALATION:
        repair_schedule.append((3, 1, True))
        phases_used.append("repair_r3")

    for round_no, max_bsize, hard_only in repair_schedule:
        _sync_mirrored_slots(items, by_slot)
        live_lines = build_live_context_lines(src_lines, items)
        dup_shifted_slots = detect_file_wide_shift_duplicates(items, skip_ai_keys)
        repair_items = []
        for it in items:
            if it["slot_key"] in skip_ai_keys:
                continue
            reasons = scan_all_priorities(
                it["en"], it["en"], it.get("speaker"), rel_path,
                it.get("addressee", "unknown"), it["orig_en"], it.get("scene_speakers"),
                multi_addressees=it.get("multi_addressees"),
                is_intimacy=bool(it.get("is_intimacy_scene", False)),
                present_speakers=it.get("present_speakers"),
                mentioned_characters=it.get("mentioned_characters"),
            )
            if it["slot_key"] in dup_shifted_slots:
                reasons.append("cross_slot_duplicate_shift:retranslate_from_orig_en")
            if hard_only:
                reasons = [r for r in reasons if any(r.startswith(p) for p in _HARD_R3_FLAG_PREFIXES)]
            if reasons:
                it.update({
                    "rel_path": rel_path,
                    "reasons": reasons,
                    "context_before": live_lines[max(0, it["line"] - config.CONTEXT_RADIUS): it["line"]],
                    "context_after": live_lines[it["line"] + 1: it["line"] + config.CONTEXT_RADIUS + 1],
                })
                repair_items.append(it)
        if not repair_items:
            break
        tag_r = f"R{round_no}{'-ESCALATION' if hard_only else ''}"
        config.log(f"[REPAIR {tag_r}] {rel_path}: {len(repair_items)} flagged items (batch<={max_bsize}).")
        # v2.1.3 Quota-Shield: Reserve gemini-3.8-flash (20 RPD/project) strictly for hard R3 escalations!
        # V13-02: Strip gemma-4-26b-a4b-it from R1/R2 when BOZZU_GEMMA_BULK_FALLBACK="0"
        if hard_only:
            rep_prefer = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
        else:
            if config.GEMMA_BULK_FALLBACK:
                rep_prefer = ["gemini-3.5-flash-lite", "gemma-4-26b-a4b-it"]
            else:
                rep_prefer = ["gemini-3.5-flash-lite"]
                
        r_map = run_phase(
            rel_path, src_hash, repair_items, REPAIR_PROMPT, key_pool,
            f"repair_r{round_no}", state, max_batch_override=max_bsize,
            prefer_models=rep_prefer, prompt_hash=p_hash, session_stats=session_stats,
        )
        for it in items:
            if it["slot_key"] in r_map and r_map[it["slot_key"]] is not None:
                it["en"] = r_map[it["slot_key"]]
        for it in items:
            if it["slot_key"] in skip_ai_keys:
                continue
            if not has_non_latin_script(it["en"]):
                it["en"] = apply_content_filters(it["en"], strip_religious=(round_no >= 2))
            it["en"], st = apply_deterministic_healers(
                it["en"], it.get("speaker"), it.get("addressee", "unknown"),
                scene_speakers=it.get("scene_speakers"),
                present_speakers=it.get("present_speakers"),
                mentioned_characters=it.get("mentioned_characters"),
            )
            tu_fix += st["tu"]; mc_tu_fix += st.get("mc_tu", 0); g_fix += st["gender"]; dm_fix += st["daughter_mom"]; ph_fix += st.get("placeholders", 0)

    session_stats["tu_autofixed"] = session_stats.get("tu_autofixed", 0) + tu_fix
    session_stats["gender_autofixed"] = session_stats.get("gender_autofixed", 0) + g_fix
    session_stats["daughter_mom_autofixed"] = session_stats.get("daughter_mom_autofixed", 0) + dm_fix
    session_stats["mc_tu_autofixed"] = session_stats.get("mc_tu_autofixed", 0) + mc_tu_fix
    session_stats["placeholders_unified"] = session_stats.get("placeholders_unified", 0) + ph_fix

    # FINAL AUDIT & CLEAN REBUILD
    file_untranslated, file_overload, file_rel_unfixed = [], [], []
    final_mapping: dict[str, str] = {}

    for it in items:
        if it["slot_key"] in mirrored_keys:
            continue
        structural_fallback = False
        fallback_reason = ""
        if it["slot_key"] not in vocal_resolved_keys:
            if is_null_or_sentinel_translation(it["en"], it["orig_en"]):
                structural_fallback = True
                fallback_reason = "NULL_SENTINEL_FALLBACK"
            elif has_non_latin_script(it["en"]):
                structural_fallback = True
                fallback_reason = "NON_LATIN_FALLBACK"
            else:
                # Tag-safe last-resort cleanup for banned Hindi snore noun if still present after R3 (ORC-04)
                _km, _kbr, _kbc = mask_tags(it["en"])
                _km = re.sub(r"\b(?:kharrate|gharrate)\s+lene\b", "snoring karne", _km, flags=re.I)
                _km = re.sub(r"\b(?:kharrat\w*|gharrat\w*)\b", "snoring", _km, flags=re.I)
                it["en"] = unmask_tags(_km, _kbr, _kbc)
                filtered_fin = apply_content_filters(it["en"], strip_religious=True)
                fixed_fin, fin_warns, tag_bad = validate_and_fix(it["orig_en"], filtered_fin, quote_char=it.get("quote_char", '"'))
                if tag_bad or not fixed_fin.strip():
                    structural_fallback = True
                    fallback_reason = f"TAG_CORRUPTED_FALLBACK({','.join(fin_warns)})"
                else:
                    it["en"] = fixed_fin

            if structural_fallback:
                config.log(f"! [Final Gate] {rel_path} line {it['line']+1}: {fallback_reason}; reverting to orig_en.")
                it["en"] = it["orig_en"]

        final_mapping[it["slot_key"]] = it["en"]
        if it["slot_key"] in vocal_resolved_keys:
            continue

        if structural_fallback:
            file_untranslated.append(
                f"{rel_path}|slot={it['slot_key']}|line={it['line']+1}|{fallback_reason}|{it.get('speaker_raw') or 'narrator'}: {it['en']}"
            )
            continue

        post_reasons = scan_all_priorities(
            it["en"], it["en"], it.get("speaker"), rel_path,
            it.get("addressee", "unknown"), it["orig_en"], it.get("scene_speakers"),
            multi_addressees=it.get("multi_addressees"),
            is_intimacy=bool(it.get("is_intimacy_scene", False)),
            present_speakers=it.get("present_speakers"),
            mentioned_characters=it.get("mentioned_characters"),
        )
        # Track whether this slot is flagged untranslated — used below to suppress double-counting
        is_untranslated = "untranslated_english" in post_reasons
        if is_untranslated:
            file_untranslated.append(f"{rel_path}|slot={it['slot_key']}|line={it['line']+1}|UNTRANSLATED|{it.get('speaker_raw') or 'narrator'}: {it['en']}")
        rel_flags = [r for r in post_reasons if any(r.startswith(pfx) for pfx in RELATIONSHIP_FLAG_PREFIXES)]
        if rel_flags:
            file_rel_unfixed.append(f"{rel_path}|slot={it['slot_key']}|line={it['line']+1}|{','.join(rel_flags)}|{it.get('speaker_raw') or 'narrator'}: {it['en']}")
        # V12-43: Skip english_overload detection entirely for slots already marked UNTRANSLATED.
        # An untranslated line will trivially exceed the content-word budget — logging it as overload
        # too inflates the overload stat with lines that are already captured under untranslated.
        if not is_untranslated:
            eng_cnt = count_english_content_words(it["en"])
            dump_flags = check_english_loanword_dump(it["en"])
            alien_flags = [r for r in post_reasons if r.startswith("copied_alien_english:")]
            if eng_cnt >= MAX_ENGLISH_CONTENT_WORDS or dump_flags or alien_flags:
                ov_tag = alien_flags[0] if alien_flags else (f"{eng_cnt}_content_words" if eng_cnt >= MAX_ENGLISH_CONTENT_WORDS else dump_flags[0])
                file_overload.append(f"{rel_path}|slot={it['slot_key']}|line={it['line']+1}|{ov_tag}|{it.get('speaker_raw') or 'narrator'}: {it['en']}")

    # Populate mirrored non-canonical slots from their final verified canonical translations (Wall 1)
    for it in items:
        if it["slot_key"] in mirrored_keys:
            src_sk = it["mirror_source_slot"]
            mirrored_text = final_mapping.get(src_sk, by_slot[src_sk]["en"])
            it["en"] = mirrored_text
            final_mapping[it["slot_key"]] = mirrored_text

    out_text, failed = rebuild_clean(clean_src, items, final_mapping)
    for fit in failed:
        file_untranslated.append(f"{rel_path}|slot={fit['slot_key']}|line={fit['line']+1}|EMPTY_FAILED|{fit.get('speaker_raw') or 'narrator'}: {fit['orig_en']}")

    # V13-37: Clean files (failed=0, relationship_unfixed=0) will be pushed to output/ by the push-gate in run.py.
    return out_text, {
        "items": len(items),
        "failed": len(file_untranslated),
        "relationship_unfixed": len(file_rel_unfixed),
        "english_overload": len(file_overload),
        "src_hash": src_hash,
        "output_sha256": sha256_text(out_text),
        "prompt_hash": p_hash,
        "phases_used": phases_used,
        "audit": {
            "untranslated": file_untranslated,
            "english_overload": file_overload,
            "relationship_unfixed": file_rel_unfixed,
        },
    }