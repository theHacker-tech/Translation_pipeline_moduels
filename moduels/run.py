"""Tier 5: Entrypoint for Kaggle 12-hour background sessions.
[Stage 1 + Stage 3 Patch: B-RUN4-07 lossless encoding/BOM/CRLF, F-06 crash-safe loop & handoff,
 G-RUN6-01..04 idempotency/non-regressive overwrite/disjoint paths/manifest, F003 staging gate,
 F007/F008/F009/F010/F011, E-RUN5-02/05/06, F-RUN5-01, H-RUN6-02/03, C-RUN7-02/05]"""
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from . import config
from .model_pool import AllKeysExhaustedError, AllPrimaryModelsDailyExhaustedError, KeyModelPoolManager
from .orchestrator import prepare_canonical_source, process_single_rpy_text
from .prompts import get_prompts_hash
from .storage import (
    aggregate_audit_from_state,
    clear_partial,
    flush_push_queue,
    is_safe_work_path,
    load_audit_details,
    load_state,
    package_outputs_safe_zips,
    push_active_partials_to_github,
    push_or_enqueue,
    push_state_and_audits_to_github,
    save_audit_details,
    save_state,
    sha256_text,
    sync_from_github,
    verify_github_repo_private,
    write_audit_reports,
)

def read_rpy_lossless(path: Path) -> tuple[str, dict]:
    """Read a .rpy file without silently dropping non-UTF-8 bytes; record BOM & line-ending style."""
    raw_bytes = path.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    encoding_used = "utf-8-sig" if has_bom else "utf-8"
    try:
        decoded = raw_bytes.decode(encoding_used)
    except UnicodeDecodeError as exc:
        config.log(f"! [Encoding] {path.name} is not strict UTF-8 ({exc}); falling back to cp1252/latin-1.")
        try:
            decoded = raw_bytes.decode("cp1252")
            encoding_used = "cp1252"
        except UnicodeDecodeError:
            decoded = raw_bytes.decode("latin-1")
            encoding_used = "latin-1"
        has_bom = False
    newline = "\r\n" if "\r\n" in decoded else "\n"
    normalized = decoded.replace("\r\n", "\n")
    return normalized, {"has_bom": has_bom, "newline": newline, "source_encoding": encoding_used}

def write_rpy_lossless(out_path: Path, text: str, fmt_meta: dict) -> None:
    """Write a .rpy file atomically while preserving original BOM and CRLF/LF line endings."""
    config.ensure_dir(out_path.parent)
    newline = fmt_meta.get("newline", "\n")
    out_serialized = text.lstrip("\ufeff").replace("\r\n", "\n")
    if newline == "\r\n":
        out_serialized = out_serialized.replace("\n", "\r\n")
    out_enc = "utf-8-sig" if fmt_meta.get("has_bom") else "utf-8"
    tmp_out = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp_out.write_bytes(out_serialized.encode(out_enc))
    tmp_out.replace(out_path)

def should_skip_file(out_path: Path, prior: dict, src_hash: str, current_prompt_hash: str) -> bool:
    """Skip gate with BOZZU_SKIP_PRIOR_COMPLETED, BOZZU_SKIP_PRIOR_STAGED & BOZZU_REAUDIT_STAGED modes
    + cross-session MAX_REAUDIT_ATTEMPTS cap for staged files (v2.1.11)."""
    # Mode A: BOZZU_REAUDIT_STAGED=1 -> Process ONLY previously tracked quarantined files (pushed_to_github != True)
    if config.REAUDIT_STAGED:
        if not prior or prior.get("status") != "completed":
            return True
        if prior.get("pushed_to_github") is True and prior.get("failed", 0) == 0 and prior.get("relationship_unfixed", 0) == 0:
            return True
        if (
            prior.get("prompt_hash") == current_prompt_hash
            and prior.get("critic_enabled") == config.ENABLE_SCENE_CRITIC
            and int(prior.get("reaudit_attempts", 0)) >= config.MAX_REAUDIT_ATTEMPTS
        ):
            return True
        return False

    if not prior:
        return False
    if prior.get("sha256") != src_hash:
        return False
    if prior.get("pipeline_version") != config.PIPELINE_VERSION:
        return False

    # Mode B: BOZZU_SKIP_PRIOR_STAGED=1 -> Skip already-tracked quarantined files so 100% quota goes to untouched files 111..445
    if config.SKIP_PRIOR_STAGED and prior.get("status") == "completed" and prior.get("pushed_to_github") is not True:
        return True

    # RUN-01b FIX: Staged files live in v2.0-hin/staging/ (NOT output/), so out_path won't exist in a fresh
    # Kaggle container! Once a staged file hits MAX_REAUDIT_ATTEMPTS under the current prompt, cap it cleanly.
    if (
        prior.get("status") == "completed"
        and prior.get("prompt_hash") == current_prompt_hash
        and prior.get("critic_enabled") == config.ENABLE_SCENE_CRITIC
        and (prior.get("failed", 0) > 0 or prior.get("relationship_unfixed", 0) > 0)
        and prior.get("pushed_to_github") is not True
        and int(prior.get("reaudit_attempts", 0)) >= config.MAX_REAUDIT_ATTEMPTS
    ):
        return True

    if not out_path.exists():
        return False

    # Fast-resume across prompt upgrades: skip files already cleanly completed & pushed in a previous run!
    if config.SKIP_PRIOR_COMPLETED:
        if (
            prior.get("status") == "completed"
            and prior.get("failed", 0) == 0
            and prior.get("relationship_unfixed", 0) == 0
            and prior.get("pushed_to_github") is True
        ):
            return True

    if prior.get("prompt_hash") != current_prompt_hash:
        return False
    if prior.get("critic_enabled") != config.ENABLE_SCENE_CRITIC:
        return False
    if prior.get("pushed_to_github") is not True:
        if (prior.get("failed", 0) > 0 or prior.get("relationship_unfixed", 0) > 0) and int(prior.get("reaudit_attempts", 0)) >= config.MAX_REAUDIT_ATTEMPTS:
            return True
        return False
    has_issues = (
        prior.get("failed", 0) > 0
        or prior.get("relationship_unfixed", 0) > 0
        or prior.get("english_overload", 0) > 0
    )
    if config.FORCE_REAUDIT_FLAGGED and has_issues:
        if int(prior.get("reaudit_attempts", 0)) < config.MAX_REAUDIT_ATTEMPTS:
            return False
    return True

def _is_staged_skip(prior: dict) -> bool:
    """V12-26: True when the skip reason is BOZZU_SKIP_PRIOR_STAGED (staged/quarantined file suppressed
    to preserve quota for untouched files), as opposed to a clean completed-output skip."""
    return (
        config.SKIP_PRIOR_STAGED
        and prior.get("status") == "completed"
        and prior.get("pushed_to_github") is not True
    )

def is_regressive_overwrite(out_path: Path, prior: dict, meta: dict) -> bool:
    """Block overwriting a previously better output with a degraded pass (failed OR relationship_unfixed regressions)."""
    if not out_path.exists() or not prior:
        return False
    new_f, old_f = int(meta.get("failed", 0)), int(prior.get("failed", 0))
    new_r, old_r = int(meta.get("relationship_unfixed", 0)), int(prior.get("relationship_unfixed", 0))
    return (new_f > old_f) or (new_f == old_f and new_r > old_r)

def _safe_copy_tree_no_symlinks(src_dir: Path, dst_dir: Path) -> None:
    """Copy source tree while rejecting symlinks & path escapes (H-RUN6-02 / I45)."""
    src_resolved = src_dir.resolve()
    config.ensure_dir(dst_dir)
    for p in src_dir.rglob("*"):
        if p.is_symlink():
            config.log(f"! [SECURITY] Skipped symlink in repo tree: {p}")
            continue
        try:
            if not p.resolve().is_relative_to(src_resolved):
                config.log(f"! [SECURITY] Skipped out-of-tree path: {p}")
                continue
        except Exception:
            continue
        rel = p.relative_to(src_dir)
        target = dst_dir / rel
        if p.is_dir():
            config.ensure_dir(target)
        elif p.is_file():
            config.ensure_dir(target.parent)
            shutil.copy2(p, target)

def _write_source_manifest_if_missing(rpy_files: list[Path]) -> None:
    """Record untouched original source SHA-256 checksums once (G-RUN6-04 / I46)."""
    if config.SOURCE_MANIFEST_PATH.exists():
        return
    manifest = {}
    for p in rpy_files:
        rel = p.relative_to(config.SRC_ROOT).as_posix()
        manifest[rel] = hashlib_sha256_bytes(p.read_bytes())
    tmp = config.SOURCE_MANIFEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(config.SOURCE_MANIFEST_PATH)

def hashlib_sha256_bytes(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()

def _merge_session_totals(state: dict, session_stats: dict, prev_snapshot: dict) -> None:
    """Accumulate per-session deltas into persistent rolling state['session_totals'] (F010)."""
    totals = state.setdefault("session_totals", {})
    for k, cur_v in session_stats.items():
        delta = int(cur_v) - int(prev_snapshot.get(k, 0))
        if delta > 0:
            totals[k] = int(totals.get(k, 0)) + delta
            prev_snapshot[k] = int(cur_v)

def main() -> None:
    config.init_session_clock()
    config.refresh_secrets()
    config.validate_repo_paths()
    for d in (config.WORK_ROOT, config.SRC_ROOT, config.DST_ROOT, config.STATE_DIR, config.PARTIAL_DIR):
        config.ensure_dir(d)

    config.log("=" * 64)
    config.log(f"BOZZU ENGINE START — v{config.PIPELINE_VERSION} [{config.ENGINE_BUILD}] (12h-safe budget={config.MAX_SESSION_SECONDS/3600:.2f}h, canary={config.CANARY_MODE}, skip_prior={config.SKIP_PRIOR_COMPLETED}, skip_staged={config.SKIP_PRIOR_STAGED}, reaudit_staged={config.REAUDIT_STAGED})")
    config.log(f"Source: {config.GH_TARGET_SUB}/  ->  Output: {config.GH_OUTPUT_SUB}/")

    if not config.API_KEYS:
        config.log("! ERROR: No GEMINI_KEY_* secrets found.")
        return

    if config.GITHUB_TOKEN and not verify_github_repo_private():
        return

    pulled = sync_from_github()
    src_dir = pulled.get("target") or pulled.get("target_fallback")
    if not src_dir or not src_dir.exists():
        config.log(f"! No .rpy inputs found in {config.GH_TARGET_SUB}/.")
        return

    if config.SRC_ROOT.exists():
        shutil.rmtree(config.SRC_ROOT)
    _safe_copy_tree_no_symlinks(src_dir, config.SRC_ROOT)

    stale_rpyc = list(config.SRC_ROOT.rglob("*.rpyc"))
    if stale_rpyc:
        config.log(f"! [RPYC WARNING] Found {len(stale_rpyc)} .rpyc file(s) in source; ensure stale .rpyc files are removed before installing translated .rpy.")

    rpy_files = sorted(
        (p for p in config.SRC_ROOT.rglob("*.rpy") if p.is_file() and not p.is_symlink()),
        key=lambda p: p.relative_to(config.SRC_ROOT).as_posix(),
    )
    config.log(f"Found {len(rpy_files)} .rpy files.")
    _write_source_manifest_if_missing(rpy_files)

    if config.CANARY_MODE:
        custom_env = os.environ.get("BOZZU_CANARY_FILES", "").strip()
        canary_names = tuple(x.strip() for x in custom_env.split(",") if x.strip()) if custom_env else config.DEFAULT_CANARY_FILES
        rpy_files = [p for p in rpy_files if any(p.name == cn or p.relative_to(config.SRC_ROOT).as_posix().endswith(cn) for cn in canary_names)]
        config.log(f"[CANARY MODE] Restricted run to {len(rpy_files)} files: {[p.name for p in rpy_files]}")

    current_prompt_hash = get_prompts_hash()

    pulled_state = pulled.get("state")
    if pulled_state:
        for fname, dst_p in [
            ("checkpoint_state.json", config.STATE_PATH),
            ("audit_details_v2_0.json", config.AUDIT_DETAILS_PATH),
            ("source_checksums.json", config.SOURCE_MANIFEST_PATH),
        ]:
            sp = pulled_state / fname
            if sp.exists() and not sp.is_symlink():
                shutil.copy2(sp, dst_p)

    state = load_state()
    audit_details = load_audit_details()
    flush_push_queue(state=state)

    # E-RUN5-05: Copy ONLY active partials (skip zombie partials belonging to already-completed files)
    if pulled_state:
        pp = pulled_state / "partial_batches"
        if pp.is_dir():
            for pf in pp.glob("*.json"):
                if pf.is_symlink():
                    continue
                try:
                    pdata = json.loads(pf.read_text(encoding="utf-8"))
                    p_rel = pdata.get("rel_path", "")
                    prior_e = state["files"].get(p_rel, {})
                    if (
                        prior_e.get("status") == "completed"
                        and prior_e.get("sha256") == pdata.get("sha256")
                        and (config.SKIP_PRIOR_COMPLETED or prior_e.get("prompt_hash") == current_prompt_hash)
                    ):
                        continue
                except Exception:
                    pass
                shutil.copy2(pf, config.PARTIAL_DIR / pf.name)

    pulled_output = pulled.get("output")
    if pulled_output:
        for out_file in pulled_output.rglob("*.rpy"):
            if out_file.is_symlink():
                continue
            target = config.DST_ROOT / out_file.relative_to(pulled_output)
            if not is_safe_work_path(target, config.DST_ROOT):
                continue
            config.ensure_dir(target.parent)
            shutil.copy2(out_file, target)

    key_pool = KeyModelPoolManager(config.API_KEYS, config.MODEL_SPECS, state)
    session_stats: dict = {}
    stats_snapshot: dict = {}
    files_processed = 0
    # V12-26: split skipped counter into clean (already-good output/) vs staged (quarantined, suppressed by SKIP_PRIOR_STAGED)
    files_skipped_clean = 0
    files_skipped_staged = 0
    timed_out_gracefully = False
    crashed_files = 0
    consecutive_crashed = 0
    allowed_rel_paths = {p.relative_to(config.SRC_ROOT).as_posix() for p in rpy_files}

    try:
        for f_idx, src_path in enumerate(rpy_files, 1):
            rel_path = src_path.relative_to(config.SRC_ROOT).as_posix()
            gh_out_path = f"{config.GH_OUTPUT_SUB}/{rel_path}"
            gh_staging_path = f"{config.GH_STAGING_SUB}/{rel_path}"
            raw_src, fmt_meta = read_rpy_lossless(src_path)
            _, src_hash, _ = prepare_canonical_source(raw_src)
            out_path = config.DST_ROOT / rel_path

            prior = state["files"].get(rel_path, {})
            if should_skip_file(out_path, prior, src_hash, current_prompt_hash):
                # V12-26: attribute skip to the right bucket
                if _is_staged_skip(prior):
                    files_skipped_staged += 1
                else:
                    files_skipped_clean += 1
                continue

            try:
                config.check_session_time_budget(margin_sec=120)
            except config.SessionTimeLimitReached as e:
                config.log(f"[12H GUARD] {e}")
                timed_out_gracefully = True
                break

            config.log(f"--- File {f_idx}/{len(rpy_files)}: {rel_path} ---")
            try:
                out_text, meta = process_single_rpy_text(
                    raw_src, rel_path, key_pool, state, session_stats, prompt_hash=current_prompt_hash
                )
            except config.SessionTimeLimitReached as e:
                config.log(f"[12H GUARD — MID-FILE PAUSE] {rel_path}: {e}")
                timed_out_gracefully = True
                break
            except AllPrimaryModelsDailyExhaustedError as e:
                config.log(f"[QUOTA-SHIELD DAILY RPD EXIT] {rel_path}: {e} — exiting cleanly & syncing GitHub (zero idle wait).")
                timed_out_gracefully = True
                break
            except AllKeysExhaustedError as e:
                config.log(f"! [KEYS EXHAUSTED] {rel_path}: {e} — stopping cleanly for handoff.")
                timed_out_gracefully = True
                break
            except Exception as e:
                # F-06 & F-113: Catch per-file errors and HALT shift cleanly if consecutive errors hit threshold
                crashed_files += 1
                consecutive_crashed += 1
                config.log(f"! [FILE ERROR] {rel_path}: {type(e).__name__}: {e} (consecutive={consecutive_crashed}/{config.MAX_CONSECUTIVE_FILE_ERRORS}).")
                if consecutive_crashed >= config.MAX_CONSECUTIVE_FILE_ERRORS:
                    config.log(f"! [CIRCUIT BREAKER HALT] {consecutive_crashed} consecutive file failures — halting shift cleanly.")
                    timed_out_gracefully = True
                    break
                continue

            # G-RUN6-02: Non-regressive overwrite gate
            if is_regressive_overwrite(out_path, prior, meta):
                config.log(
                    f"! [REGRESSION GUARD] {rel_path}: new failed={meta['failed']} > prior failed={prior.get('failed', 0)}; "
                    "preserving prior translated file."
                )
                prior["reaudit_attempts"] = int(prior.get("reaudit_attempts", 0)) + 1
                save_state(state)
                continue

            # Write output safely first, then persist compact state + decoupled audit details, then clear partials (C-RUN7-02)
            write_rpy_lossless(out_path, out_text, fmt_meta)
            audit_details[rel_path] = meta["audit"]
            save_audit_details(audit_details)

            reaudit_n = (int(prior.get("reaudit_attempts", 0)) + 1) if (prior and prior.get("prompt_hash") == current_prompt_hash) else (1 if prior else 0)
            # B-02 / F-116: Production push gate requires 0 failed AND 0 relationship/SD-1 unfixed (plus canary gate if enabled)
            canary_blocked = (
                config.REQUIRE_CANARY_GATE
                and not config.CANARY_MODE
                and not bool(state.get("canary_passed", False))
            )
            if meta["failed"] == 0 and meta["relationship_unfixed"] == 0 and not canary_blocked:
                pushed_ok = push_or_enqueue(out_path, gh_out_path, f"v{config.PIPELINE_VERSION} {gh_out_path}", rel_path=rel_path)
            else:
                reason_gate = (
                    "canary_passed=False"
                    if canary_blocked
                    else f"failed={meta['failed']}, relationship_unfixed={meta['relationship_unfixed']}"
                )
                config.log(f"! [PUSH GATE] {rel_path}: blocked from production ({reason_gate}); pushing to staging/.")
                push_or_enqueue(out_path, gh_staging_path, f"v{config.PIPELINE_VERSION} STAGING {gh_staging_path}")
                pushed_ok = False

            state["files"][rel_path] = {
                "status": "completed",
                "pipeline_version": config.PIPELINE_VERSION,
                "prompt_hash": current_prompt_hash,
                "critic_enabled": config.ENABLE_SCENE_CRITIC,
                "sha256": src_hash,
                "output_sha256": meta.get("output_sha256") or sha256_text(out_text),
                "items": meta["items"],
                "failed": meta["failed"],
                "relationship_unfixed": meta["relationship_unfixed"],
                "english_overload": meta["english_overload"],
                "reaudit_attempts": reaudit_n,
                "pushed_to_github": pushed_ok,
                "completed_at": config.now_ist(),
            }
            if meta.get("output_sha256"):
                state.setdefault("known_output_hashes", {})[meta["output_sha256"]] = rel_path

            _merge_session_totals(state, session_stats, stats_snapshot)
            consecutive_crashed = 0
            files_processed += 1
            save_state(state)

            # C-RUN7-02 / F009: Clear partials ONLY AFTER out_path & checkpoint_state.json are durably saved!
            for ph in meta.get("phases_used", ("translate", "critic", "repair_r1", "repair_r2")):
                clear_partial(rel_path, ph, prompt_hash=current_prompt_hash)

            aud = aggregate_audit_from_state(
                state, len(rpy_files), files_processed, files_skipped_clean, session_stats, audit_details,
                files_skipped_staged=files_skipped_staged,
            )
            write_audit_reports(aud)
            if files_processed % config.LIVE_SYNC_EVERY_N_FILES == 0:
                push_state_and_audits_to_github(tag=f"LiveSync {files_processed + files_skipped_clean + files_skipped_staged}/{len(rpy_files)}")
            flush_push_queue(state=state, min_retry_interval_sec=30.0)
    finally:
        # F-06 & E-RUN5-05: Always persist audits and execute time-bounded handoff even on unexpected exit
        _merge_session_totals(state, session_stats, stats_snapshot)
        save_state(state)
        save_audit_details(audit_details)
        aud = aggregate_audit_from_state(
            state, len(rpy_files), files_processed, files_skipped_clean, session_stats, audit_details,
            files_skipped_staged=files_skipped_staged,
        )
        write_audit_reports(aud)

        handoff_deadline = time.time() + config.HANDOFF_BUDGET_SECONDS
        if timed_out_gracefully or crashed_files > 0:
            push_active_partials_to_github(deadline_ts=handoff_deadline)
            push_state_and_audits_to_github(tag="SessionHandoff", deadline_ts=handoff_deadline)
            flush_push_queue(state=state, deadline_ts=handoff_deadline)
            save_state(state)
            config.log(
                f"GRACEFUL HANDOFF COMPLETE — {files_processed + files_skipped_clean + files_skipped_staged}/{len(rpy_files)} done "
                f"(errors={crashed_files})."
            )

    if timed_out_gracefully or crashed_files > 0:
        return

    # Record canary gate pass when CANARY_MODE finishes cleanly (F-116)
    if config.CANARY_MODE:
        if aud["summary"]["untranslated_count"] == 0 and aud["summary"]["relationship_unfixed_count"] == 0:
            state["canary_passed"] = True
            config.log("[CANARY GATE] Passed cleanly (0 failed, 0 relationship/SD-1 unfixed) -> canary_passed=True.")
        else:
            state["canary_passed"] = False
            config.log("[CANARY GATE] FAILED -> canary_passed=False.")

    # E-RUN5-06 & F2-P1-7: Skip production release ZIP packaging during CANARY_MODE or when canary gate blocks prod!
    canary_zip_blocked = config.REQUIRE_CANARY_GATE and not bool(state.get("canary_passed", False))
    all_clean_for_zip = all(
        state.get("files", {}).get(rp, {}).get("pushed_to_github") is True
        for rp in allowed_rel_paths
    )
    if not config.CANARY_MODE and not canary_zip_blocked and (not (config.REAUDIT_STAGED or config.SKIP_PRIOR_STAGED) or all_clean_for_zip):
        stamp = datetime.now(config.IST).strftime("%Y-%m-%d_%H%M%S_IST")
        for zp in package_outputs_safe_zips(
            config.DST_ROOT, config.WORK_ROOT, f"bozzu_processed_v2_0_{stamp}",
            allowed_rel_paths=allowed_rel_paths,
        ):
            push_or_enqueue(zp, f"{config.GH_ZIP_SUB}/{zp.name}", f"Upload {config.GH_ZIP_SUB}/{zp.name}")
    push_state_and_audits_to_github(tag="Final")
    flush_push_queue(state=state)
    save_state(state)
    config.log(f"DONE v{config.PIPELINE_VERSION} — ALL {len(rpy_files)} FILES COMPLETED! Summary: {json.dumps(aud['summary'])}")

if __name__ == "__main__":
    main()