"""Tier 5: Atomic checkpointing, prompt-hashed partial caches, atomic decoupled audit reports,
URL-encoded GitHub Contents API, path-contained time-gated retry queue, zero-token-in-git-config
sparse clone, private-repo guard, and compressed-size-verified orphan-free ZIP packaging.
[Stage 3 Patch: F007, F010, F011, E-RUN5-02..06, F-RUN5-01, G-RUN6-03, H-RUN6-01..03, H-RUN7-04, H-RUN7-06]
[V13-38: Clear resolved entries from json_parse_failed in save_state]
[V13-39: Prune superseded output_sha256 entries per .rpy path in known_output_hashes]"""
import base64
from email.utils import parsedate_to_datetime
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from . import config

class StateCorruptionError(RuntimeError):
    """Raised when checkpoint_state.json is corrupt so we fail closed instead of wiping GitHub state."""
    pass

class StoryBibleDriftError(RuntimeError):
    """Raised fail-closed when checkpoint_state.json belongs to a different Story Bible version (F-111)."""
    pass

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def _atomic_write_text(path: Path, text: str) -> None:
    config.ensure_dir(path.parent)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)

def is_safe_work_path(p: Path, allowed_root: Path | None = None) -> bool:
    """Verify path is not a symlink and resolves strictly inside allowed_root (H-RUN6-02 / H-RUN7-06)."""
    root = (allowed_root or config.WORK_ROOT).resolve()
    try:
        if p.is_symlink():
            return False
        resolved = p.resolve()
        return resolved.is_relative_to(root)
    except Exception:
        return False

def load_state() -> dict:
    """Fail-closed state loader (E-RUN5-03 / I35): backs up corrupt state and raises instead of wiping."""
    if config.STATE_PATH.exists():
        try:
            data = json.loads(config.STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
                raise ValueError("checkpoint_state.json missing required 'files' mapping.")
            data.setdefault("session_totals", {})
            data.setdefault("known_output_hashes", {})
            prev_bible = data.get("story_bible_version")
            if prev_bible and prev_bible != config.STORY_BIBLE_VERSION and data.get("files") and not config.ALLOW_BIBLE_UPGRADE:
                msg = (
                    f"Story Bible version drift detected: checkpoint={prev_bible!r} vs active={config.STORY_BIBLE_VERSION!r}. "
                    "Set BOZZU_ALLOW_BIBLE_UPGRADE=1 to explicitly migrate or use a clean state directory."
                )
                config.log(f"! [BIBLE DRIFT HALT] {msg}")
                raise StoryBibleDriftError(msg)
            data["story_bible_version"] = config.STORY_BIBLE_VERSION
            return data
        except StoryBibleDriftError:
            raise
        except Exception as exc:
            backup = config.STATE_PATH.with_suffix(f".corrupt.{int(time.time())}.json")
            try:
                shutil.copy2(config.STATE_PATH, backup)
            except Exception:
                pass
            config.log(f"! [CRITICAL] checkpoint_state.json is corrupted ({exc}); backed up to {backup.name}. Aborting fail-closed.")
            raise StateCorruptionError(f"Corrupted state file backed up to {backup}: {exc}") from exc
    return {
        "updated_at": None,
        "pipeline_version": config.PIPELINE_VERSION,
        "story_bible_version": config.STORY_BIBLE_VERSION,
        "engine_build": config.ENGINE_BUILD,
        "sdk_version": config.get_genai_sdk_version(),
        "active_key_index": 0,
        "session_totals": {},
        "known_output_hashes": {},
        "files": {},
    }

def save_state(state: dict) -> None:
    """Save compact checkpoint_state.json atomically (decoupled from bulky audit arrays, F-RUN5-01)."""
    
    # V13-38: Clear resolved entries from json_parse_failed
    jfail = state.get("json_parse_failed", {})
    if isinstance(jfail, dict):
        for p_hash, file_dict in list(jfail.items()):
            if isinstance(file_dict, dict):
                for rel_path in list(file_dict.keys()):
                    file_entry = state.get("files", {}).get(rel_path)
                    if file_entry and file_entry.get("failed", 0) == 0 and file_entry.get("relationship_unfixed", 0) == 0:
                        del file_dict[rel_path]
                if not file_dict:
                    del jfail[p_hash]
                    
    # V13-39: Prune superseded output_sha256 entries per .rpy path in known_output_hashes
    known = state.get("known_output_hashes", {})
    if isinstance(known, dict):
        path_to_hashes = {}
        for h, p in known.items():
            if isinstance(p, str):
                path_to_hashes.setdefault(p, []).append(h)
        for p, hashes in path_to_hashes.items():
            if len(hashes) > 1:
                valid_hash = state.get("files", {}).get(p, {}).get("output_sha256")
                for h in hashes:
                    if h != valid_hash:
                        known.pop(h, None)

    state["updated_at"] = config.now_ist()
    state["pipeline_version"] = config.PIPELINE_VERSION
    state["story_bible_version"] = config.STORY_BIBLE_VERSION
    state["engine_build"] = config.ENGINE_BUILD
    state["sdk_version"] = config.get_genai_sdk_version()
    _atomic_write_text(config.STATE_PATH, json.dumps(state, indent=2, sort_keys=True))

def load_audit_details() -> dict[str, dict]:
    if config.AUDIT_DETAILS_PATH.exists():
        try:
            data = json.loads(config.AUDIT_DETAILS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            config.log("! audit_details JSON corrupted — rebuilding from current session.")
    return {}

def save_audit_details(details: dict[str, dict]) -> None:
    _atomic_write_text(config.AUDIT_DETAILS_PATH, json.dumps(details, ensure_ascii=False, indent=2, sort_keys=True))

def partial_path(rel_path: str, phase: str, prompt_hash: str = "") -> Path:
    """Include prompt_hash in partial key so prompt edits auto-invalidate stale partials (F007 / I17)."""
    key_str = f"{rel_path}::{phase}::{config.PIPELINE_VERSION}::{prompt_hash}"
    safe = hashlib.sha256(key_str.encode("utf-8")).hexdigest()[:16]
    return config.PARTIAL_DIR / f"{safe}.json"

def load_partial(rel_path: str, src_hash: str, phase: str, prompt_hash: str = "") -> dict[str, str]:
    cp = partial_path(rel_path, phase, prompt_hash=prompt_hash)
    if not cp.exists():
        return {}
    try:
        data = json.loads(cp.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if data.get("sha256") != src_hash:
        return {}
    if prompt_hash and data.get("prompt_hash") != prompt_hash:
        return {}
    raw_map = data.get("mapping")
    if not isinstance(raw_map, dict):
        return {}
    return {str(k): v for k, v in raw_map.items() if v is not None}

def save_partial(rel_path: str, src_hash: str, phase: str, mapping: dict[str, str], prompt_hash: str = "") -> None:
    config.ensure_dir(config.PARTIAL_DIR)
    cp = partial_path(rel_path, phase, prompt_hash=prompt_hash)
    payload = {
        "rel_path": rel_path,
        "sha256": src_hash,
        "phase": phase,
        "prompt_hash": prompt_hash,
        "pipeline_version": config.PIPELINE_VERSION,
        "saved_at": config.now_ist(),
        "mapping": {str(k): v for k, v in mapping.items() if v is not None},
    }
    _atomic_write_text(cp, json.dumps(payload, ensure_ascii=False, indent=2))

def clear_partial(rel_path: str, phase: str, prompt_hash: str = "") -> None:
    cp = partial_path(rel_path, phase, prompt_hash=prompt_hash)
    if cp.exists():
        cp.unlink()
    # Also remove legacy non-prompt-hashed partial if present
    if prompt_hash:
        legacy = partial_path(rel_path, phase, prompt_hash="")
        if legacy.exists():
            legacy.unlink()

def aggregate_audit_from_state(
    state: dict,
    files_total: int,
    files_processed: int,
    files_skipped_clean: int,
    session_stats: dict,
    audit_details: dict[str, dict] | None = None,
    files_skipped_staged: int = 0,
) -> dict:
    untranslated, overload, rel_unfixed = [], [], []
    details = audit_details if audit_details is not None else load_audit_details()
    for rel_path in sorted(state.get("files", {}).keys()):
        # Prefer decoupled audit_details; fall back to legacy inline state["files"][rel]["audit"]
        aud = details.get(rel_path) or state["files"][rel_path].get("audit") or {}
        untranslated.extend(aud.get("untranslated", []))
        overload.extend(aud.get("english_overload", []))
        rel_unfixed.extend(aud.get("relationship_unfixed", []))

    rolling = state.get("session_totals") or {}
    return {
        "pipeline_version": config.PIPELINE_VERSION,
        "story_bible_version": config.STORY_BIBLE_VERSION,
        "engine_build": config.ENGINE_BUILD,
        "sdk_version": config.get_genai_sdk_version(),
        "generated_at": config.now_ist(),
        "summary": {
            "files_total": files_total,
            "files_processed_this_session": files_processed,
            # V12-26: split skipped counter into clean vs staged
            "files_skipped_clean": files_skipped_clean,
            "files_skipped_staged": files_skipped_staged,
            "files_tracked_in_state": len(state.get("files", {})),
            # V12-24: branches_mirrored telemetry
            "branches_mirrored": rolling.get("branches_mirrored", session_stats.get("branches_mirrored", 0)),
            "vocals_resolved_pre_ai": rolling.get("vocals_resolved_pre_ai", session_stats.get("vocals_resolved_pre_ai", 0)),
            "critic_fixes": rolling.get("critic_fixes", session_stats.get("critic_fixes", 0)),
            "code_vars_unified": rolling.get("code_vars_unified", session_stats.get("code_vars_unified", 0)),
            # V12-25: all 14 healer keys — existing 5
            "tu_autofixed": rolling.get("tu_autofixed", session_stats.get("tu_autofixed", 0)),
            "gender_autofixed": rolling.get("gender_autofixed", session_stats.get("gender_autofixed", 0)),
            "daughter_mom_autofixed": rolling.get("daughter_mom_autofixed", session_stats.get("daughter_mom_autofixed", 0)),
            "mc_tu_autofixed": rolling.get("mc_tu_autofixed", session_stats.get("mc_tu_autofixed", 0)),
            "placeholders_unified": rolling.get("placeholders_unified", session_stats.get("placeholders_unified", 0)),
            # V12-25: new healer keys (daughter_dad, honorific_3p, deixis, chuchi_chhaati,
            #          broken_verb, ergative, hil_hila, spelled_time, tareeqa, sense_nahi_banata)
            "daughter_dad_autofixed": rolling.get("daughter_dad_autofixed", session_stats.get("daughter_dad_autofixed", 0)),
            "honorific_3p_autofixed": rolling.get("honorific_3p_autofixed", session_stats.get("honorific_3p_autofixed", 0)),
            "deixis_autofixed": rolling.get("deixis_autofixed", session_stats.get("deixis_autofixed", 0)),
            "chuchi_chhaati_autofixed": rolling.get("chuchi_chhaati_autofixed", session_stats.get("chuchi_chhaati_autofixed", 0)),
            "broken_verb_autofixed": rolling.get("broken_verb_autofixed", session_stats.get("broken_verb_autofixed", 0)),
            "ergative_autofixed": rolling.get("ergative_autofixed", session_stats.get("ergative_autofixed", 0)),
            "hil_hila_autofixed": rolling.get("hil_hila_autofixed", session_stats.get("hil_hila_autofixed", 0)),
            "spelled_time_autofixed": rolling.get("spelled_time_autofixed", session_stats.get("spelled_time_autofixed", 0)),
            "tareeqa_autofixed": rolling.get("tareeqa_autofixed", session_stats.get("tareeqa_autofixed", 0)),
            "sense_nahi_banata_autofixed": rolling.get("sense_nahi_banata_autofixed", session_stats.get("sense_nahi_banata_autofixed", 0)),
            "safety_mask_rescued": rolling.get("safety_mask_rescued", session_stats.get("safety_mask_rescued", 0)),
            "untranslated_count": len(untranslated),
            "english_overload_count": len(overload),
            "relationship_unfixed_count": len(rel_unfixed),
        },
        "untranslated": untranslated,
        "english_overload": overload,
        "relationship_unfixed": rel_unfixed,
    }

def write_audit_reports(audit_records: dict) -> None:
    """Atomic writes for all 4 audit reports so mid-write SIGKILL never truncates JSON/text (G-RUN6-03 / I44)."""
    _atomic_write_text(config.AUDIT_JSON_PATH, json.dumps(audit_records, ensure_ascii=False, indent=2))
    _atomic_write_text(
        config.AUDIT_UNTRANSLATED_PATH,
        "\n".join(audit_records["untranslated"]) + ("\n" if audit_records["untranslated"] else ""),
    )
    _atomic_write_text(
        config.AUDIT_OVERLOAD_PATH,
        "\n".join(audit_records["english_overload"]) + ("\n" if audit_records["english_overload"] else ""),
    )
    _atomic_write_text(
        config.AUDIT_REL_UNFIXED_PATH,
        "\n".join(audit_records["relationship_unfixed"]) + ("\n" if audit_records["relationship_unfixed"] else ""),
    )

_GITHUB_SHA_CACHE: dict[str, str] = {}

def _gh_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {config.GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "bozzu-engine-v2-0",
    }

def verify_github_repo_private() -> bool:
    """Confirm target GitHub repo is private before uploading copyrighted scripts/logs (H-RUN6-03 / I46)."""
    if not config.GITHUB_TOKEN or config.ALLOW_PUBLIC_REPO:
        return True
    url = f"https://api.github.com/repos/{config.GITHUB_OWNER}/{config.GITHUB_REPO}"
    req = urllib.request.Request(url, headers=_gh_headers(), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            is_priv = bool(meta.get("private", False))
            if not is_priv:
                config.log(
                    f"! [SECURITY] Refusing to push to PUBLIC repo {config.GITHUB_OWNER}/{config.GITHUB_REPO}. "
                    "Make repo private or set BOZZU_ALLOW_PUBLIC_REPO=1."
                )
            return is_priv
    except Exception as exc:
        config.log(f"! [SECURITY] Could not verify GitHub repo privacy ({exc}); failing closed (set BOZZU_ALLOW_PUBLIC_REPO=1 to override).")
        return False

def _parse_retry_after_sec(val: str | None, fallback: float) -> float:
    """Parse integer OR HTTP-date Retry-After header safely without ValueError (STO-02)."""
    if not val:
        return fallback
    s = str(val).strip()
    try:
        return max(fallback, min(120.0, float(int(s))))
    except Exception:
        pass
    try:
        dt = parsedate_to_datetime(s)
        delta = dt.timestamp() - time.time()
        return max(fallback, min(120.0, float(delta)))
    except Exception:
        return fallback

def _is_safe_repo_push_path(repo_path: str) -> tuple[bool, str]:
    """Reject '..' traversal and block any write targeting source directories (STO-04)."""
    try:
        norm = config.normalize_safe_repo_path(repo_path)
    except ValueError:
        return False, ""
    for src_raw in (config.GH_TARGET_SUB, config.GH_TARGET_FALLBACK):
        try:
            src_norm = config.normalize_safe_repo_path(src_raw)
            if norm == src_norm or norm.startswith(src_norm + "/"):
                return False, ""
        except ValueError:
            continue
    return True, norm

def github_push_file(local_path: Path, repo_path: str, commit_msg: str) -> bool:
    if not config.GITHUB_TOKEN or not local_path.exists() or not local_path.is_file():
        return False
    if not is_safe_work_path(local_path):
        config.log(f"! [SECURITY] Blocked upload outside WORK_ROOT or symlink: {local_path}")
        return False
    ok_rp, norm_repo_path = _is_safe_repo_push_path(repo_path)
    if not ok_rp:
        config.log(f"! [SECURITY] Blocked unsafe/traversal repo_path upload: {repo_path!r}")
        return False
    repo_path = norm_repo_path
    raw_bytes = local_path.read_bytes()
    if len(raw_bytes) > config.GITHUB_MAX_API_BYTES:
        config.log(f"! [GitHub] Skipping {repo_path} ({len(raw_bytes)} bytes exceeds 24 MB safe cap).")
        return False

    # URL-encode repo_path cleanly so spaces, '#', '?' work reliably (E-RUN5-04 / I36)
    encoded_path = urllib.parse.quote(repo_path.lstrip("/"), safe="/")
    api_url = f"https://api.github.com/repos/{config.GITHUB_OWNER}/{config.GITHUB_REPO}/contents/{encoded_path}"
    headers = _gh_headers()
    existing_sha = _GITHUB_SHA_CACHE.get(repo_path)
    get_req = urllib.request.Request(f"{api_url}?ref={urllib.parse.quote(config.GITHUB_BRANCH, safe='')}", headers=headers, method="GET")
    if not existing_sha:
        try:
            with urllib.request.urlopen(get_req, timeout=30) as resp:
                existing_sha = json.loads(resp.read().decode("utf-8")).get("sha")
                if existing_sha:
                    _GITHUB_SHA_CACHE[repo_path] = existing_sha
        except urllib.error.HTTPError as e:
            if e.code != 404:
                return False
        except Exception:
            return False

    body = {"message": commit_msg, "content": base64.b64encode(raw_bytes).decode("ascii"), "branch": config.GITHUB_BRANCH}
    if existing_sha:
        body["sha"] = existing_sha

    for attempt in range(4):
        put_req = urllib.request.Request(
            api_url,
            data=json.dumps(body).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="PUT",
        )
        try:
            with urllib.request.urlopen(put_req, timeout=45) as resp:
                new_sha = (json.loads(resp.read().decode("utf-8")).get("content") or {}).get("sha")
                if new_sha:
                    _GITHUB_SHA_CACHE[repo_path] = new_sha
                return True
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt < 3:
                hdr_val = e.headers.get("Retry-After") if e.headers else None
                time.sleep(_parse_retry_after_sec(hdr_val, 5.0 * (attempt + 1)))
                continue
            if e.code in (409, 422) and attempt < 3:
                _GITHUB_SHA_CACHE.pop(repo_path, None)
                try:
                    with urllib.request.urlopen(get_req, timeout=30) as resp:
                        latest_sha = json.loads(resp.read().decode("utf-8")).get("sha")
                        if latest_sha:
                            body["sha"] = latest_sha
                        else:
                            body.pop("sha", None)
                except Exception:
                    body.pop("sha", None)
                time.sleep(1.5 * (attempt + 1))
                continue
            return False
        except Exception:
            if attempt < 3:
                time.sleep(2.0 * (attempt + 1))
                continue
            return False
    return False

def load_push_queue() -> list[dict]:
    if not config.PUSH_QUEUE_PATH.exists():
        return []
    try:
        data = json.loads(config.PUSH_QUEUE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []

def save_push_queue(q: list[dict]) -> None:
    _atomic_write_text(config.PUSH_QUEUE_PATH, json.dumps(q, indent=2, sort_keys=True))

def push_or_enqueue(local_path: Path, repo_path: str, commit_msg: str, rel_path: str = "") -> bool:
    if not config.GITHUB_TOKEN:
        return False
    if not is_safe_work_path(local_path):
        config.log(f"! [SECURITY] Refused enqueue for unsafe path: {local_path}")
        return False
    if github_push_file(local_path, repo_path, commit_msg):
        return True
    q = [e for e in load_push_queue() if e.get("repo_path") != repo_path]
    q.append({
        "local_path": str(local_path),
        "repo_path": repo_path,
        "rel_path": rel_path,
        "commit_msg": commit_msg,
        "enqueued_at": config.now_ist(),
        "last_attempt_ts": time.time(),
        "attempts": 0,
    })
    save_push_queue(q)
    return False

def flush_push_queue(
    max_attempts: int = 5,
    state: dict | None = None,
    min_retry_interval_sec: float = 0.0,
    deadline_ts: float | None = None,
) -> tuple[int, int]:
    """Retry queued pushes safely inside WORK_ROOT, sync pushed_to_github in state, and log drops (E-RUN5-02/H-RUN6-02)."""
    q = load_push_queue()
    if not q:
        return (0, 0)
    succeeded, dropped, remaining = 0, 0, []
    now = time.time()
    for entry in q:
        if deadline_ts is not None and time.time() >= deadline_ts:
            remaining.append(entry)
            continue
        lp = Path(entry.get("local_path", ""))
        repo_p = entry.get("repo_path", "")
        if not is_safe_work_path(lp):
            config.log(f"! [SECURITY] Dropped unsafe push_queue path outside WORK_ROOT: {lp}")
            dropped += 1
            continue
        if not lp.exists():
            config.log(f"! [PushQueue] Dropped missing file: {lp}")
            dropped += 1
            continue
        last_ts = float(entry.get("last_attempt_ts", 0.0))
        if min_retry_interval_sec > 0 and (now - last_ts) < min_retry_interval_sec:
            remaining.append(entry)
            continue

        if github_push_file(lp, repo_p, entry.get("commit_msg", "Retry push")):
            succeeded += 1
            rp = entry.get("rel_path") or ""
            if state is not None and rp and rp in state.get("files", {}):
                state["files"][rp]["pushed_to_github"] = True
        else:
            entry["attempts"] = int(entry.get("attempts", 0)) + 1
            entry["last_attempt_ts"] = time.time()
            if entry["attempts"] >= max_attempts:
                config.log(f"! [PushQueue] DROPPED after {entry['attempts']} failed attempts: {repo_p}")
                dropped += 1
            else:
                remaining.append(entry)
    save_push_queue(remaining)
    return (succeeded, dropped)

def package_outputs_safe_zips(
    dst_root: Path,
    out_dir: Path,
    base_name: str,
    max_bytes: int = 20 * 1024 * 1024,
    allowed_rel_paths: set[str] | None = None,
) -> list[Path]:
    """Package ONLY verified non-empty *.rpy files using atomic .zip.tmp writes and a companion SHA-256 manifest
    (F-105 mirrored paths, F-106 0-byte reject, F-107 atomic ZIP creation, F-108 SHA-256 checksum manifest)."""
    files: list[Path] = []
    for fp in sorted(dst_root.rglob("*.rpy"), key=lambda p: p.relative_to(dst_root).as_posix()):
        if not fp.is_file() or fp.is_symlink():
            continue
        rel = fp.relative_to(dst_root).as_posix()
        if allowed_rel_paths is not None and rel not in allowed_rel_paths:
            config.log(f"! [ZIP] Skipping orphaned output file not in current source: {rel}")
            continue
        if fp.stat().st_size == 0:
            config.log(f"! [ZIP REJECT] Refusing to seal ZIP: 0-byte output file detected ({rel}).")
            return []
        files.append(fp)
    if not files:
        return []

    def _seal_atomic(batch: list[Path], final_path: Path) -> Path:
        tmp_zip = final_path.with_suffix(".zip.tmp")
        if tmp_zip.exists():
            tmp_zip.unlink()
        try:
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for item in batch:
                    zf.write(item, arcname=item.relative_to(dst_root).as_posix())
            tmp_zip.replace(final_path)
            return final_path
        except Exception:
            if tmp_zip.exists():
                tmp_zip.unlink()
            raise

    def _write_manifest(zips: list[Path]) -> None:
        manifest = {
            "pipeline_version": config.PIPELINE_VERSION,
            "story_bible_version": config.STORY_BIBLE_VERSION,
            "engine_build": config.ENGINE_BUILD,
            "generated_at": config.now_ist(),
            "file_count": len(files),
            "archives": [z.name for z in zips],
            "files_sha256": {
                fp.relative_to(dst_root).as_posix(): hashlib.sha256(fp.read_bytes()).hexdigest()
                for fp in files
            },
        }
        m_path = out_dir / f"{base_name}_sha256_manifest.json"
        _atomic_write_text(m_path, json.dumps(manifest, indent=2, sort_keys=True))

    single_zip = out_dir / f"{base_name}.zip"
    _seal_atomic(files, single_zip)
    if single_zip.stat().st_size <= max_bytes:
        _write_manifest([single_zip])
        return [single_zip]

    single_zip.unlink()
    parts: list[Path] = []
    part_idx = 1
    cur_batch: list[Path] = []
    cur_tmp = out_dir / f"{base_name}_part{part_idx}.zip.tmp"
    zf = zipfile.ZipFile(cur_tmp, "w", compression=zipfile.ZIP_DEFLATED)
    try:
        for fp in files:
            arc = fp.relative_to(dst_root).as_posix()
            zf.write(fp, arcname=arc)
            cur_batch.append(fp)
            zf.fp.flush()
            if cur_tmp.stat().st_size > max_bytes and len(cur_batch) > 1:
                overflow_fp = cur_batch.pop()
                zf.close()
                cur_tmp.unlink()
                final_p = out_dir / f"{base_name}_part{part_idx}.zip"
                parts.append(_seal_atomic(cur_batch, final_p))
                part_idx += 1
                cur_tmp = out_dir / f"{base_name}_part{part_idx}.zip.tmp"
                zf = zipfile.ZipFile(cur_tmp, "w", compression=zipfile.ZIP_DEFLATED)
                zf.write(overflow_fp, arcname=overflow_fp.relative_to(dst_root).as_posix())
                cur_batch = [overflow_fp]
        zf.close()
        if cur_batch:
            final_p = out_dir / f"{base_name}_part{part_idx}.zip"
            cur_tmp.replace(final_p)
            parts.append(final_p)
        elif cur_tmp.exists():
            cur_tmp.unlink()
    except Exception:
        try:
            zf.close()
        except Exception:
            pass
        if cur_tmp.exists():
            cur_tmp.unlink()
        raise

    _write_manifest(parts)
    return parts

def _git_auth_env() -> dict[str, str]:
    """Pass GitHub auth via GIT_CONFIG_* env vars (never argv, never written to .git/config) (E-RUN5-03/H-RUN6-01)."""
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    basic = base64.b64encode(f"x-access-token:{config.GITHUB_TOKEN}".encode("utf-8")).decode("ascii")
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraHeader"
    env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {basic}"
    return env

def _run_git(args: list[str], env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        err_safe = config.redact_secrets((r.stderr or r.stdout or "").strip())
        raise RuntimeError(f"git {' '.join(args[:3])} failed (rc={r.returncode}): {err_safe[:400]}")
    return r

def sync_from_github() -> dict:
    """Sparse-clone/pull from GitHub without embedding GITHUB_TOKEN in argv or .git/config (E-RUN5-03/E-RUN5-06)."""
    result = {"target": None, "target_fallback": None, "output": None, "state": None}
    if not config.GITHUB_TOKEN:
        return result
    env = _git_auth_env()
    clean_url = f"https://github.com/{config.GITHUB_OWNER}/{config.GITHUB_REPO}.git"
    # Minimal sparse-checkout first (do NOT pull entire bozzu_eng parent tree unless fallback is needed)
    primary_sparse = [config.GH_TARGET_SUB, config.GH_OUTPUT_SUB, config.GH_STATE_SUB]

    if not (config.GH_INPUT_DIR / ".git").exists():
        if config.GH_INPUT_DIR.exists():
            shutil.rmtree(config.GH_INPUT_DIR)
        r = _run_git(
            ["-c", "credential.helper=", "clone", "--filter=blob:none", "--no-checkout", clean_url, str(config.GH_INPUT_DIR)],
            env=env,
            check=False,
        )
        if r.returncode != 0:
            config.log(f"! [GitHub Sync] Clone failed (rc={r.returncode}): {config.redact_secrets(r.stderr.strip())[:300]}")
            return result
        _run_git(["-C", str(config.GH_INPUT_DIR), "sparse-checkout", "set", *primary_sparse], env=env, check=True)
        _run_git(["-C", str(config.GH_INPUT_DIR), "checkout", config.GITHUB_BRANCH], env=env, check=True)
    else:
        _run_git(["-C", str(config.GH_INPUT_DIR), "remote", "set-url", "origin", clean_url], env=env, check=True)
        r = _run_git(
            ["-C", str(config.GH_INPUT_DIR), "-c", "credential.helper=", "pull", "--ff-only", "origin", config.GITHUB_BRANCH],
            env=env,
            check=False,
        )
        if r.returncode != 0:
            _run_git(["-C", str(config.GH_INPUT_DIR), "-c", "credential.helper=", "fetch", "origin", config.GITHUB_BRANCH], env=env, check=True)
            _run_git(["-C", str(config.GH_INPUT_DIR), "reset", "--hard", f"origin/{config.GITHUB_BRANCH}"], env=env, check=True)
        _run_git(["-C", str(config.GH_INPUT_DIR), "sparse-checkout", "set", *primary_sparse], env=env, check=True)

    target_dir = config.GH_INPUT_DIR / config.GH_TARGET_SUB
    if not (target_dir.is_dir() and any(target_dir.rglob("*.rpy"))):
        # Only expand to GH_TARGET_FALLBACK when GH_TARGET_SUB is absent (E-RUN5-06)
        _run_git(
            ["-C", str(config.GH_INPUT_DIR), "sparse-checkout", "set", *primary_sparse, config.GH_TARGET_FALLBACK],
            env=env,
            check=True,
        )

    for key, sub in [
        ("target", config.GH_TARGET_SUB),
        ("target_fallback", config.GH_TARGET_FALLBACK),
        ("output", config.GH_OUTPUT_SUB),
        ("state", config.GH_STATE_SUB),
    ]:
        p = config.GH_INPUT_DIR / sub
        if p.is_dir() and any(p.rglob("*")):
            result[key] = p
    return result

def push_state_and_audits_to_github(tag: str = "Update", deadline_ts: float | None = None) -> None:
    uploads = [
        (config.STATE_PATH, f"{config.GH_STATE_SUB}/checkpoint_state.json", f"{tag} v{config.PIPELINE_VERSION} checkpoint"),
        (config.AUDIT_DETAILS_PATH, f"{config.GH_STATE_SUB}/audit_details_v2_0.json", f"{tag} v{config.PIPELINE_VERSION} audit_details"),
        (config.SOURCE_MANIFEST_PATH, f"{config.GH_STATE_SUB}/source_checksums.json", f"{tag} v{config.PIPELINE_VERSION} source_checksums"),
        (config.AUDIT_JSON_PATH, f"{config.GH_STATE_SUB}/audit_report_v2_0.json", f"{tag} v{config.PIPELINE_VERSION} audit_report"),
        (config.AUDIT_UNTRANSLATED_PATH, f"{config.GH_STATE_SUB}/audit_untranslated.txt", f"{tag} v{config.PIPELINE_VERSION} audit_untranslated"),
        (config.AUDIT_OVERLOAD_PATH, f"{config.GH_STATE_SUB}/audit_english_overload.txt", f"{tag} v{config.PIPELINE_VERSION} audit_overload"),
        (config.AUDIT_REL_UNFIXED_PATH, f"{config.GH_STATE_SUB}/audit_relationship_unfixed.txt", f"{tag} v{config.PIPELINE_VERSION} audit_rel_unfixed"),
    ]
    if config.LOG_PATH.exists():
        uploads.append((config.LOG_PATH, f"{config.GH_STATE_SUB}/{config.LOG_PATH.name}", f"{tag} v{config.PIPELINE_VERSION} log"))
    for local_p, repo_p, msg in uploads:
        if deadline_ts is not None and time.time() >= deadline_ts:
            config.log(f"! [Handoff Budget] Stopping state/audit pushes before deadline.")
            break
        if local_p.exists():
            push_or_enqueue(local_p, repo_p, msg)

def push_active_partials_to_github(deadline_ts: float | None = None) -> int:
    if not config.PARTIAL_DIR.exists():
        return 0
    pushed = 0
    for pf in sorted(config.PARTIAL_DIR.glob("*.json")):
        if deadline_ts is not None and time.time() >= deadline_ts:
            config.log(f"! [Handoff Budget] Stopping partial pushes after {pushed} file(s).")
            break
        if push_or_enqueue(pf, f"{config.GH_STATE_SUB}/partial_batches/{pf.name}", f"Handoff partial {pf.name}"):
            pushed += 1
    return pushed