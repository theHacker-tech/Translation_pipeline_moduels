"""Tier 0: Configuration, session clock, secret management, universal log redaction,
path-overlap guards, and canary isolation.
[Stage 3 Patch: H-RUN6-01, H-RUN7-04, F-RUN5-01, F006, D-RUN2-06, E-RUN5-06, G-RUN6-04, H-RUN6-04, F-09]
[v2.1.13: V12-31 MODEL_COOLDOWN_503 30s, REQUEST_TIMEOUT_MS 45s, GEMMA_BULK_FALLBACK flag]"""
import base64
import os
import posixpath
import re
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

try:
    from kaggle_secrets import UserSecretsClient
except Exception:
    UserSecretsClient = None

PIPELINE_VERSION = "2.0"
STORY_BIBLE_VERSION = "1.3"
ENGINE_BUILD = "2.1.13-forge-v1.3"
ALLOW_BIBLE_UPGRADE = os.environ.get("BOZZU_ALLOW_BIBLE_UPGRADE", "0").strip().lower() in ("1", "true", "yes")
MAX_CONSECUTIVE_FILE_ERRORS = int(os.environ.get("BOZZU_MAX_CONSECUTIVE_ERRORS", "5"))
REQUIRE_CANARY_GATE = os.environ.get("BOZZU_REQUIRE_CANARY_GATE", "0").strip().lower() in ("1", "true", "yes")
FORCE_REAUDIT_FLAGGED = True
SKIP_PRIOR_COMPLETED = os.environ.get("BOZZU_SKIP_PRIOR_COMPLETED", "0").strip().lower() in ("1", "true", "yes")
SKIP_PRIOR_STAGED = os.environ.get("BOZZU_SKIP_PRIOR_STAGED", "0").strip().lower() in ("1", "true", "yes")
REAUDIT_STAGED = os.environ.get("BOZZU_REAUDIT_STAGED", "0").strip().lower() in ("1", "true", "yes")
EXIT_ON_PRIMARY_RPD_EXHAUSTED = os.environ.get("BOZZU_EXIT_ON_PRIMARY_RPD_EXHAUSTED", "1").strip().lower() in ("1", "true", "yes")
MAX_REAUDIT_ATTEMPTS = int(os.environ.get("BOZZU_MAX_REAUDIT_ATTEMPTS", "2"))

# Deterministic temperatures by default (F006 / D-RUN2-06)
TRANSLATE_TEMPERATURE = float(os.environ.get("BOZZU_TRANSLATE_TEMP", "0.25"))
CRITIC_TEMPERATURE    = float(os.environ.get("BOZZU_CRITIC_TEMP", "0.0"))
REPAIR_TEMPERATURE    = float(os.environ.get("BOZZU_REPAIR_TEMP", "0.0"))
REPAIR_R3_TEMPERATURE = float(os.environ.get("BOZZU_REPAIR_R3_TEMP", "0.25"))

# Safety & push controls
ALLOW_PUBLIC_REPO = os.environ.get("BOZZU_ALLOW_PUBLIC_REPO", "0").strip().lower() in ("1", "true", "yes")
MIDFILE_PARTIAL_SYNC_EVERY_N_BATCHES = int(os.environ.get("BOZZU_PARTIAL_SYNC_BATCHES", "10"))
MAX_LOG_BYTES = 18 * 1024 * 1024  # Safely below GitHub's 24 MB Contents API cap

# 12-hour Kaggle background session guard (11h 15m default)
MAX_SESSION_SECONDS = int(os.environ.get("BOZZU_MAX_SESSION_SECONDS", str(11 * 3600 + 15 * 60)))
HANDOFF_BUDGET_SECONDS = int(os.environ.get("BOZZU_HANDOFF_BUDGET_SECONDS", str(20 * 60)))
LIVE_SYNC_EVERY_N_FILES = 10
SESSION_START_TS: float | None = None
SESSION_DEADLINE: float | None = None

class SessionTimeLimitReached(Exception):
    """Raised cleanly when approaching Kaggle's 12-hour background session limit."""
    pass

def init_session_clock(max_seconds: int | None = None) -> None:
    global SESSION_START_TS, SESSION_DEADLINE
    budget = MAX_SESSION_SECONDS if max_seconds is None else max_seconds
    SESSION_START_TS = time.time()
    SESSION_DEADLINE = (SESSION_START_TS + budget) if budget and budget > 0 else None

def session_remaining_seconds() -> float | None:
    if SESSION_DEADLINE is None:
        return None
    return max(0.0, SESSION_DEADLINE - time.time())

def check_session_time_budget(margin_sec: float = 0.0) -> None:
    if SESSION_DEADLINE is not None and time.time() >= (SESSION_DEADLINE - margin_sec):
        elapsed_min = (time.time() - (SESSION_START_TS or time.time())) / 60.0
        raise SessionTimeLimitReached(
            f"Graceful time budget reached after {elapsed_min:.1f} min (margin={margin_sec}s)."
        )

IST = timezone(timedelta(hours=5, minutes=30))
SESSION_STAMP = datetime.now(IST).strftime("%Y%m%d_%H%M%S")

CANARY_MODE = os.environ.get("BOZZU_CANARY_MODE", "0").strip().lower() in ("1", "true", "yes")
DEFAULT_CANARY_FILES = (
    "x-LiR1_MAS9.rpy",
    "x-LiR1_NS3_Yaz.rpy",
    "x-SR2_MS1.rpy",
    "x-SR2_MS2.rpy",
)

WORK_ROOT    = Path(os.environ.get("BOZZU_WORK_ROOT", "/kaggle/working")).resolve()
INPUT_ROOT   = Path("/kaggle/input")
WORK_IN_ROOT = WORK_ROOT / "input"
WORK_UP_ROOT = WORK_ROOT / "uploads"
SRC_ROOT     = WORK_ROOT / "staged_source_v2_0"
DST_ROOT     = WORK_ROOT / ("v2_0_canary_output" if CANARY_MODE else "v2_0_output")
STATE_DIR    = WORK_ROOT / ("v2_0_canary_state" if CANARY_MODE else "v2_0_pipeline_state")
LOG_PATH     = STATE_DIR / f"pipeline_run_{SESSION_STAMP}.log"
STATE_PATH   = STATE_DIR / "checkpoint_state.json"
PARTIAL_DIR  = STATE_DIR / "partial_batches"
PUSH_QUEUE_PATH = STATE_DIR / "push_queue.json"
SOURCE_MANIFEST_PATH = STATE_DIR / "source_checksums.json"
AUDIT_DETAILS_PATH   = STATE_DIR / "audit_details_v2_0.json"

AUDIT_JSON_PATH         = STATE_DIR / "audit_report_v2_0.json"
AUDIT_UNTRANSLATED_PATH = STATE_DIR / "audit_untranslated.txt"
AUDIT_OVERLOAD_PATH     = STATE_DIR / "audit_english_overload.txt"
AUDIT_REL_UNFIXED_PATH  = STATE_DIR / "audit_relationship_unfixed.txt"

GH_INPUT_DIR       = WORK_ROOT / "gh_repo_v2_0"
GH_TARGET_SUB      = "bozzu_eng/x-game/x-scripts"
GH_TARGET_FALLBACK = "bozzu_eng"
_GH_PREFIX         = "v2.0-hin/canary" if CANARY_MODE else "v2.0-hin"
GH_OUTPUT_SUB      = f"{_GH_PREFIX}/output/x-game/x-scripts"
GH_STAGING_SUB     = f"{_GH_PREFIX}/staging/x-game/x-scripts"
GH_STATE_SUB       = f"{_GH_PREFIX}/pipeline_state"
GH_ZIP_SUB         = _GH_PREFIX

SDK_DIR    = WORK_ROOT / "renpy-8.3.7-sdk"
UNRPYC_DIR = WORK_ROOT / "unrpyc"
PY_BIN     = f"{SDK_DIR}/lib/py3-linux-x86_64/python"

GITHUB_OWNER         = "theHacker-tech"
GITHUB_REPO          = "kaggle_files_receiver"
GITHUB_BRANCH        = "main"
GITHUB_MAX_API_BYTES = 24 * 1024 * 1024

# v2.1.3 Quota-Shield: Per-project client-side RPM/TPM/RPD ceilings + RPD-halving batch sizes
# (9 separate projects x 490 = 4,410 Flash-Lite RPD; 9 x 18 = 162 3.8-Flash RPD; 9 x 14K = 126K Gemma RPD)
MODEL_SPECS = [
    {
        "name": "gemini-3.5-flash-lite",
        "batch_size": int(os.environ.get("BOZZU_FLASH_LITE_BATCH", "24")),
        "max_input_tokens": 180000,
        "rpm_limit": int(os.environ.get("BOZZU_FLASH_LITE_RPM", "12")),
        "tpm_limit": int(os.environ.get("BOZZU_FLASH_LITE_TPM", "200000")),
        "rpd_limit": int(os.environ.get("BOZZU_FLASH_LITE_RPD", "490")),
    },
    {
        "name": "gemini-3.8-flash",
        "batch_size": int(os.environ.get("BOZZU_FLASH_38_BATCH", "12")),
        "max_input_tokens": 180000,
        "rpm_limit": int(os.environ.get("BOZZU_FLASH_38_RPM", "3")),
        "tpm_limit": int(os.environ.get("BOZZU_FLASH_38_TPM", "200000")),
        "rpd_limit": int(os.environ.get("BOZZU_FLASH_38_RPD", "18")),
    },
    {
        "name": "gemma-4-26b-a4b-it",
        "batch_size": int(os.environ.get("BOZZU_GEMMA_BATCH", "6")),
        "max_input_tokens": 6000,
        "rpm_limit": int(os.environ.get("BOZZU_GEMMA_RPM", "4")),
        "tpm_limit": int(os.environ.get("BOZZU_GEMMA_TPM", "12500")),
        "rpd_limit": int(os.environ.get("BOZZU_GEMMA_RPD", "14000")),
    },
]

MAX_RETRY          = 5
MAX_GLOBAL_WAIT    = 180
# V12-31: Reduced base 503 cooldown (30s); model_pool.py applies progressive 2x backoff per streak, capped at 180s.
MODEL_COOLDOWN_503 = int(os.environ.get("BOZZU_MODEL_COOLDOWN_503", "30"))
QUOTA_COOLDOWN_SEC = 3600
MAX_OUTPUT_TOKENS  = 8192
# V12-31: Reduced timeout (45s) so Gemma 504 hangs abort faster and the pool can rotate to Flash-Lite.
REQUEST_TIMEOUT_MS = int(os.environ.get("BOZZU_REQUEST_TIMEOUT_MS", "45000"))
INTER_BATCH_DELAY  = float(os.environ.get("BOZZU_INTER_BATCH_DELAY", "1.0"))
CONTEXT_RADIUS     = 8
CRITIC_CHUNK_SIZE  = int(os.environ.get("BOZZU_CRITIC_CHUNK_SIZE", "32"))
REPAIR_R1_BATCH_SIZE = int(os.environ.get("BOZZU_REPAIR_R1_BATCH", "10"))
REPAIR_R2_BATCH_SIZE = int(os.environ.get("BOZZU_REPAIR_R2_BATCH", "6"))
ENABLE_REPAIR_R3_ESCALATION = os.environ.get("BOZZU_ENABLE_R3", "1").strip().lower() not in ("0", "false", "no")
ENABLE_SCENE_CRITIC = os.environ.get("BOZZU_ENABLE_CRITIC", "1").strip().lower() not in ("0", "false", "no")
# V12-31: When False (default), Gemma is excluded from bulk Translate/Critic/Repair prefer_models lists
# and reserved strictly for Safety Stage-2 fallback. Set BOZZU_GEMMA_BULK_FALLBACK=1 to re-enable.
GEMMA_BULK_FALLBACK = os.environ.get("BOZZU_GEMMA_BULK_FALLBACK", "0").strip().lower() in ("1", "true", "yes")

def _load_optional_secret(name: str) -> str:
    env_val = os.environ.get(name, "").strip()
    if env_val:
        return env_val
    if UserSecretsClient is None:
        return ""
    try:
        return (UserSecretsClient().get_secret(name) or "").strip()
    except Exception:
        return ""

API_KEYS: list[str] = []
GITHUB_TOKEN: str = ""

def refresh_secrets() -> None:
    global API_KEYS, GITHUB_TOKEN
    raw = [_load_optional_secret(f"GEMINI_KEY_{i}") for i in (4, 5, 6, 7, 8, 9, 1, 2, 3)]
    API_KEYS = [k for k in raw if k]
    GITHUB_TOKEN = _load_optional_secret("GITHUB_TOKEN") or _load_optional_secret("GH_TOKEN")

refresh_secrets()

# Universal secret redaction patterns (H-RUN6-01 / H-RUN7-04 / I43)
_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"gh[pousr]_[0-9A-Za-z]{20,}"),
    re.compile(r"github_pat_[0-9A-Za-z_]{20,}"),
    re.compile(r"(x-access-token:)[^@\s'\"]+", re.IGNORECASE),
    re.compile(r"(Authorization:\s*(?:Bearer|Basic|token)\s+)[^\s'\"]+", re.IGNORECASE),
]

def redact_secrets(text: str) -> str:
    """Scrub raw, Base64-encoded, and URL-encoded API keys/GitHub tokens before logging (CFG-01/02)."""
    s = str(text)
    for secret in (*API_KEYS, GITHUB_TOKEN):
        if secret and len(secret) >= 6:
            s = s.replace(secret, "<REDACTED>")
            url_enc = urllib.parse.quote(secret, safe="")
            if url_enc != secret:
                s = s.replace(url_enc, "<REDACTED>")
            b64_raw = base64.b64encode(secret.encode("utf-8")).decode("ascii")
            s = s.replace(b64_raw, "<REDACTED>")
            b64_git = base64.b64encode(f"x-access-token:{secret}".encode("utf-8")).decode("ascii")
            s = s.replace(b64_git, "<REDACTED>")
    for pat in _SECRET_PATTERNS:
        if pat.groups >= 1:
            s = pat.sub(r"\1<REDACTED>", s)
        else:
            s = pat.sub("<REDACTED>", s)
    return s

def normalize_safe_repo_path(p: str) -> str:
    """Normalize a GitHub repo path and reject any '..' traversal or empty segments (CFG-04 / STO-04)."""
    raw = str(p or "").strip().replace("\\", "/")
    parts = [seg for seg in raw.split("/") if seg and seg != "."]
    if not parts or any(seg == ".." for seg in parts):
        raise ValueError(f"Unsafe or empty repo path (traversal/empty): {p!r}")
    norm = posixpath.normpath("/".join(parts)).strip("/")
    if not norm or norm == "." or norm.startswith(".."):
        raise ValueError(f"Unsafe repo path after normalization: {p!r}")
    return norm

def validate_repo_paths() -> None:
    """Ensure source, output, staging, and state repo paths are traversal-free and strictly disjoint (CFG-03/04)."""
    src_paths = [normalize_safe_repo_path(GH_TARGET_SUB), normalize_safe_repo_path(GH_TARGET_FALLBACK)]
    out_paths = [normalize_safe_repo_path(GH_OUTPUT_SUB), normalize_safe_repo_path(GH_STAGING_SUB), normalize_safe_repo_path(GH_STATE_SUB)]
    for sp in src_paths:
        for op in out_paths:
            if op == sp or op.startswith(sp + "/") or sp.startswith(op + "/"):
                raise ValueError(
                    f"Unsafe repo path overlap detected: output/state '{op}' overlaps source '{sp}'!"
                )
    for i in range(len(out_paths)):
        for j in range(i + 1, len(out_paths)):
            a, b = out_paths[i], out_paths[j]
            if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                raise ValueError(
                    f"Unsafe repo path overlap detected among output/staging/state: '{a}' vs '{b}'!"
                )

def get_genai_sdk_version() -> str:
    """Return installed google-genai SDK version for checkpoint provenance (H-RUN6-04)."""
    try:
        import importlib.metadata as _md
        return _md.version("google-genai")
    except Exception:
        try:
            from google import genai as _g
            return str(getattr(_g, "__version__", "unknown"))
        except Exception:
            return "not-installed"

def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)

def now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

def log(msg: str) -> None:
    ensure_dir(STATE_DIR)
    safe_msg = redact_secrets(msg)
    line = f"[{now_ist()}] {safe_msg}"
    print(line, flush=True)
    # Cap log size safely below GitHub's 24 MB Contents API limit (F-RUN5-01)
    if LOG_PATH.exists() and LOG_PATH.stat().st_size >= MAX_LOG_BYTES:
        return
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")