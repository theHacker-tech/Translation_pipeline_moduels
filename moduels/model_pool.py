"""Tier 4: 9-project round-robin pool with hidden-SDK-retry disabled (attempts=1),
proactive sliding-window RPM + TPM + RPD limiter, Pacific-midnight daily lockout,
dead-key eviction on 401/403, 5xx progressive-backoff blacklisting, and exact unified cooldown sleep.
[v2.1.13: V12-27 strict prefer_models filter, V12-31 progressive 503 backoff + mark_success,
 V12-33 all_blacklisted over non-RPD-exhausted models only + exact wait-reason log,
 V13-05 primary daily exhaustion check triggers on gemini-3.5-flash-lite only]"""
from datetime import datetime, timedelta, timezone
import math
import re
import time
from . import config

try:
    from zoneinfo import ZoneInfo
    _PACIFIC_TZ = ZoneInfo("America/Los_Angeles")
except Exception:
    _PACIFIC_TZ = timezone(timedelta(hours=-8))

try:
    from google import genai
    from google.genai import types
except Exception:
    genai = None
    types = None

class AllKeysExhaustedError(RuntimeError):
    pass

class AllPrimaryModelsDailyExhaustedError(AllKeysExhaustedError):
    """Raised immediately when all live keys hit Pacific-day RPD caps on primary Flash models (v2.1.11)."""
    pass

_PRIMARY_FLASH_MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")
_PER_MINUTE_QUOTA_MARKERS = (
    "per minute",
    "per_minute",
    "perminute",
    "requestsperminute",
    "tokensperminute",
    "generaterequestsperminute",
    "rpm",
    "tpm",
)

_DAILY_QUOTA_MARKERS = (
    "per day",
    "per_day",
    "perday",
    "daily",
    "generaterequestsperday",
    "requestsperday",
    "day limit",
)
_ZERO_LIMIT_RE = re.compile(r"(?:\blimit\s*:\s*0\b|['\"]quotaValue['\"]\s*:\s*['\"]?0['\"]?)", re.IGNORECASE)
_RETRY_DELAY_RE = re.compile(
    r"(?:['\"]retryDelay['\"]\s*:\s*['\"](\d+(?:\.\d+)?)s['\"]|\bplease\s+retry\s+in\s+(\d+(?:\.\d+)?)s\b)",
    re.IGNORECASE,
)

# Sliding window duration slightly above 60s to absorb clock skew with Google's rate limiter
_WINDOW_SEC = 62.0

# V12-31: Maximum progressive 503 cooldown cap (seconds)
_MAX_503_COOLDOWN_SEC = 180

def _current_pacific_date() -> str:
    return datetime.now(_PACIFIC_TZ).strftime("%Y-%m-%d")

def _seconds_until_pacific_midnight() -> float:
    now_pt = datetime.now(_PACIFIC_TZ)
    next_mid = (now_pt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60.0, (next_mid - now_pt).total_seconds())

def _parse_retry_delay_seconds(reason: str, default_sec: int = 60) -> int:
    m = _RETRY_DELAY_RE.search(reason or "")
    if not m:
        return default_sec
    try:
        raw = float(m.group(1) or m.group(2))
        return max(35, min(120, math.ceil(raw) + 2))
    except Exception:
        return default_sec

def _build_client_http_options():
    """Disable google-genai SDK's hidden 5x internal retry loop (attempts=1) so our pool rotates immediately!"""
    if types is None:
        return None
    http_kwargs = {"timeout": config.REQUEST_TIMEOUT_MS}
    retry_cls = getattr(types, "HttpRetryOptions", None)
    if retry_cls is not None:
        try:
            http_kwargs["retry_options"] = retry_cls(attempts=1)
        except Exception:
            pass
    try:
        return types.HttpOptions(**http_kwargs)
    except Exception:
        return types.HttpOptions(timeout=config.REQUEST_TIMEOUT_MS)

class KeyModelPoolManager:
    def __init__(self, keys, model_specs, state, clients_override=None, max_unbounded_wait_sec: float = 300.0):
        self.keys = [k.strip() for k in keys if k and k.strip()]
        self.model_specs = list(model_specs)
        self.spec_by_name = {s["name"]: s for s in self.model_specs}
        self.state = state if isinstance(state, dict) else {}
        self.max_unbounded_wait_sec = float(max_unbounded_wait_sec)
        if clients_override is not None:
            self.clients = list(clients_override)
            if not self.clients:
                raise ValueError("At least one API client must be configured.")
            self.keys = [f"mock_key_{i}" for i in range(len(self.clients))]
        else:
            if not self.keys:
                raise ValueError("At least one API key must be configured in Kaggle Secrets.")
            http_opts = _build_client_http_options()
            self.clients = [
                genai.Client(api_key=k, http_options=http_opts)
                for k in self.keys
            ]
        try:
            raw_idx = int(self.state.get("active_key_index") or 0)
        except Exception:
            raw_idx = 0
        self.key_idx = raw_idx % len(self.keys)
        self.key_cooldown_until: dict[tuple[int, str], float] = {}
        self.model_blacklist_until: dict[str, float] = {}
        self.dead_keys: set[int] = set()
        # Rolling 62s request history: (key_idx, model_name) -> list[(timestamp, est_tokens)]
        self.window_usage: dict[tuple[int, str], list[tuple[float, int]]] = {}
        # Persistent Pacific-day RPD counter synced into state["daily_quota_usage"]
        self._daily_date: str = _current_pacific_date()
        self.daily_counts: dict[tuple[int, str], int] = {}
        # V12-31: Per-model consecutive 5xx streak counter for progressive backoff
        self.consecutive_5xx: dict[str, int] = {}
        self._load_daily_usage_from_state()

    def _load_daily_usage_from_state(self) -> None:
        today = _current_pacific_date()
        self._daily_date = today
        store = self.state.get("daily_quota_usage")
        if isinstance(store, dict) and store.get("pt_date") == today and isinstance(store.get("counts"), dict):
            for composite, cnt in store["counts"].items():
                try:
                    k_str, m_name = str(composite).split(":", 1)
                    k_i = int(k_str)
                    if 0 <= k_i < len(self.keys):
                        self.daily_counts[(k_i, m_name)] = int(cnt)
                except Exception:
                    continue
        else:
            self.daily_counts = {}
            self._sync_daily_usage_to_state()

    def _sync_daily_usage_to_state(self) -> None:
        self.state["daily_quota_usage"] = {
            "pt_date": self._daily_date,
            "counts": {f"{k_i}:{m_name}": cnt for (k_i, m_name), cnt in sorted(self.daily_counts.items())},
        }

    def _maybe_rollover_pacific_day(self) -> None:
        today = _current_pacific_date()
        if today != self._daily_date:
            config.log(f"[Quota-Shield] Pacific day rolled over ({self._daily_date} -> {today}); resetting daily RPD counters.")
            self._daily_date = today
            self.daily_counts.clear()
            self.key_cooldown_until.clear()
            self.consecutive_5xx.clear()
            self._sync_daily_usage_to_state()

    def _prune_window(self, pair: tuple[int, str], now: float) -> list[tuple[float, int]]:
        hist = self.window_usage.get(pair)
        if not hist:
            return []
        cutoff = now - _WINDOW_SEC
        pruned = [(ts, tok) for ts, tok in hist if ts > cutoff]
        if pruned:
            self.window_usage[pair] = pruned
        else:
            self.window_usage.pop(pair, None)
        return pruned

    def _release_expired_blocks(self, now: float) -> None:
        for k in [k for k, until in self.key_cooldown_until.items() if until <= now]:
            del self.key_cooldown_until[k]
        for m in [m for m, until in self.model_blacklist_until.items() if until <= now]:
            del self.model_blacklist_until[m]

    def _pair_next_ready_time(self, k_i: int, spec: dict, now: float, est_tokens: int) -> float:
        """Return epoch timestamp when (k_i, spec) is legally allowed to fire (<= now means ready NOW)."""
        m_name = spec["name"]
        ready = max(
            self.model_blacklist_until.get(m_name, 0.0),
            self.key_cooldown_until.get((k_i, m_name), 0.0),
        )
        # 1. Proactive RPD cap check (stops cleanly BEFORE crossing 500/20!)
        rpd_limit = int(spec.get("rpd_limit") or 0)
        if rpd_limit > 0 and self.daily_counts.get((k_i, m_name), 0) >= rpd_limit:
            pt_reset_ts = now + max(float(config.QUOTA_COOLDOWN_SEC), _seconds_until_pacific_midnight() + 600.0)
            ready = max(ready, pt_reset_ts)

        # 2. Proactive sliding-window RPM & TPM check
        hist = self._prune_window((k_i, m_name), now)
        rpm_limit = int(spec.get("rpm_limit") or 0)
        if rpm_limit > 0 and len(hist) >= rpm_limit:
            ready = max(ready, hist[0][0] + _WINDOW_SEC)

        tpm_limit = int(spec.get("tpm_limit") or 0)
        if tpm_limit > 0 and est_tokens > 0 and hist:
            used_tok = sum(t for _, t in hist)
            if used_tok + est_tokens > tpm_limit:
                # Find exact earliest timestamp when enough tokens age out of the 62s window
                needed = (used_tok + est_tokens) - tpm_limit
                freed = 0
                for ts, tok in hist:
                    freed += tok
                    if freed >= needed:
                        ready = max(ready, ts + _WINDOW_SEC)
                        break
                else:
                    ready = max(ready, hist[-1][0] + _WINDOW_SEC)
        return ready

    def _is_key_available(self, k_i: int, model_name: str, now: float, est_tokens: int = 0) -> bool:
        if k_i in self.dead_keys:
            return False
        spec = self.spec_by_name.get(model_name, {"name": model_name})
        return self._pair_next_ready_time(k_i, spec, now, est_tokens) <= now

    def record_request(self, k_i: int, model_name: str, est_tokens: int = 0) -> None:
        """Record a real outgoing API request into rolling 62s RPM/TPM window and Pacific-day RPD counter."""
        self._maybe_rollover_pacific_day()
        now = time.time()
        pair = (k_i, model_name)
        hist = self._prune_window(pair, now)
        hist.append((now, max(0, int(est_tokens))))
        self.window_usage[pair] = hist
        self.daily_counts[pair] = self.daily_counts.get(pair, 0) + 1
        self._sync_daily_usage_to_state()

    def _all_primary_models_daily_exhausted(self, live_keys: list[int], now: float) -> bool:
        """True when every configured primary Flash model in model_specs has hit daily RPD (or Pacific-midnight lockout) across all live keys."""
        # V13-05: Only check gemini-3.5-flash-lite. If Flash-Lite is out of RPD, the shift is over.
        # Do not wait for R3-reserved gemini-3.8-flash.
        for spec in self.model_specs:
            if spec["name"] == "gemini-3.5-flash-lite":
                m_name = spec["name"]
                rpd_limit = int(spec.get("rpd_limit") or 0)
                for k_i in live_keys:
                    hit_rpd = (rpd_limit > 0 and self.daily_counts.get((k_i, m_name), 0) >= rpd_limit)
                    long_lock = (self.key_cooldown_until.get((k_i, m_name), 0.0) - now) > 1800.0
                    if not (hit_rpd or long_lock):
                        return False
                return True
        return False

    def _select_available(self, prefer_models: list[str] | None, advance: bool, est_tokens: int = 0):
        # V12-27: strict allowlist filter — when prefer_models is provided, only those models are eligible.
        # This prevents 3.8-flash from absorbing Translate/Critic/R1/R2 overflow when Flash-Lite hits 503.
        if prefer_models:
            allowed = set(prefer_models)
            specs_order = [s for s in self.model_specs if s["name"] in allowed]
            rank = {m: idx for idx, m in enumerate(prefer_models)}
            specs_order.sort(key=lambda s: rank.get(s["name"], len(rank)))
        else:
            specs_order = list(self.model_specs)

        loop_start = time.time()
        while True:
            config.check_session_time_budget()
            self._maybe_rollover_pacific_day()
            live_keys = [i for i in range(len(self.keys)) if i not in self.dead_keys]
            if not live_keys:
                raise AllKeysExhaustedError("All configured API keys were evicted (401/403 invalid/revoked).")

            now = time.time()
            self._release_expired_blocks(now)

            gemma_only_req = bool(prefer_models) and all("gemma" in m.lower() for m in prefer_models)
            if config.EXIT_ON_PRIMARY_RPD_EXHAUSTED and not gemma_only_req and self._all_primary_models_daily_exhausted(live_keys, now):
                raise AllPrimaryModelsDailyExhaustedError(
                    "All live API keys reached Pacific-day RPD ceiling on primary Flash models (gemini-3.5-flash-lite & gemini-3.8-flash)."
                )

            for spec in specs_order:
                m_name = spec["name"]
                if self.model_blacklist_until.get(m_name, 0.0) > now:
                    continue
                for k_offset in range(len(self.keys)):
                    k_i = (self.key_idx + k_offset) % len(self.keys)
                    if k_i in self.dead_keys:
                        continue
                    if self._pair_next_ready_time(k_i, spec, now, est_tokens) <= now:
                        if advance:
                            self.key_idx = (k_i + 1) % len(self.keys)
                            self.state["active_key_index"] = self.key_idx
                        return k_i, self.clients[k_i], spec

            # V12-33 FULL: all_blacklisted is True only when every *non-RPD-exhausted* model is
            # 5xx-blacklisted. Models where every live key has hit the daily RPD limit are excluded
            # from this check so an RPD ceiling is never mislabelled as "5xx down".
            _non_rpd_specs = [
                spec for spec in specs_order
                if not all(
                    int(spec.get("rpd_limit") or 0) > 0
                    and self.daily_counts.get((k_i, spec["name"]), 0) >= int(spec.get("rpd_limit") or 0)
                    for k_i in live_keys
                )
            ]
            all_blacklisted = bool(_non_rpd_specs) and all(
                self.model_blacklist_until.get(spec["name"], 0.0) > now for spec in _non_rpd_specs
            )

            ready_waits = []
            for spec in specs_order:
                for k_i in live_keys:
                    r_ts = self._pair_next_ready_time(k_i, spec, now, est_tokens)
                    if r_ts > now:
                        ready_waits.append(r_ts - now)

            if ready_waits:
                soonest_rem = min(ready_waits)
                if soonest_rem > 1800.0 and not all_blacklisted:
                    raise AllPrimaryModelsDailyExhaustedError(
                        f"All permitted keys/models locked for ~{int(soonest_rem/60)} min (daily RPD ceiling) — exiting cleanly for handoff."
                    )
                wait_s = max(1, min(config.MAX_GLOBAL_WAIT, int(soonest_rem) + 1))
                self._guard_wait_budget(wait_s, loop_start)
                # V12-33: exact wait-reason label: 5xx blackout / RPD ceiling / RPM-TPM window
                all_rpd_locked = all(
                    (self.key_cooldown_until.get((k_i, spec["name"]), 0.0) - now) > 1800.0
                    or (int(spec.get("rpd_limit") or 0) > 0 and self.daily_counts.get((k_i, spec["name"]), 0) >= int(spec.get("rpd_limit") or 0))
                    for spec in specs_order
                    for k_i in live_keys
                )
                if all_blacklisted:
                    config.log(f"[5xx] ALL non-RPD models DOWN (5xx blackout). Sleeping {wait_s}s (next ready ~{int(soonest_rem)}s)...")
                elif all_rpd_locked:
                    config.log(f"[Quota-Shield] RPD ceiling — all permitted models at daily limit. Pacing {wait_s}s (next slot ~{int(soonest_rem)}s)...")
                else:
                    config.log(f"[Quota-Shield] RPM/TPM window full — pacing {wait_s}s (next slot ~{int(soonest_rem)}s)...")
                time.sleep(wait_s)
            else:
                raise AllKeysExhaustedError("No live API keys available.")

    def peek_available(self, prefer_models: list[str] | None = None, est_tokens: int = 0):
        """Return next available (key_idx, client, spec) WITHOUT advancing round-robin pointer (AI-01)."""
        return self._select_available(prefer_models=prefer_models, advance=False, est_tokens=est_tokens)

    def get_available(self, prefer_models: list[str] | None = None, est_tokens: int = 0):
        return self._select_available(prefer_models=prefer_models, advance=True, est_tokens=est_tokens)

    def _guard_wait_budget(self, wait_s: int, loop_start: float) -> None:
        rem = config.session_remaining_seconds()
        if rem is not None and rem <= wait_s:
            config.check_session_time_budget(margin_sec=wait_s + 1)
        elif rem is None and (time.time() - loop_start + wait_s) > self.max_unbounded_wait_sec:
            raise AllKeysExhaustedError(
                f"No session deadline configured and cooldown wait exceeds {self.max_unbounded_wait_sec:.0f}s."
            )

    def mark_dead_key(self, k_i: int, reason: str = "") -> None:
        if k_i not in self.dead_keys:
            self.dead_keys.add(k_i)
            config.log(f"! [Key {k_i+1}] Evicted for session (auth/permission error: {reason[:80]}).")

    def mark_503(self, model_name: str, reason: str = "") -> None:
        # V12-31: Progressive backoff — streak doubles cooldown each consecutive 5xx, capped at 180s.
        streak = self.consecutive_5xx.get(model_name, 0) + 1
        self.consecutive_5xx[model_name] = streak
        cooldown = min(config.MODEL_COOLDOWN_503 * (2 ** (streak - 1)), _MAX_503_COOLDOWN_SEC)
        self.model_blacklist_until[model_name] = time.time() + cooldown
        short_r = f" ({reason[:120]})" if reason else ""
        config.log(f"[{model_name}] 5xx unavailable{short_r} — blocking {cooldown}s (streak={streak}).")

    def mark_success(self, model_name: str) -> None:
        """Reset the consecutive 5xx streak for model_name on a successful API response (V12-31)."""
        if model_name in self.consecutive_5xx:
            self.consecutive_5xx.pop(model_name)

    def mark_429(self, k_i: int, model_name: str, reason: str) -> None:
        """Lock daily-exhausted (key, model) until real Pacific midnight + 10m (zero hourly spam!),
        and cool transient RPM/TPM 429s by Google's retryDelay (or 60s)."""
        self._maybe_rollover_pacific_day()
        low = (reason or "").lower()
        is_explicit_daily = (
            any(tok in low for tok in _DAILY_QUOTA_MARKERS)
            or bool(re.search(r"\brpd\b", low))
            or bool(_ZERO_LIMIT_RE.search(reason or ""))
        )
        is_per_minute = any(tok in low for tok in _PER_MINUTE_QUOTA_MARKERS)
        is_daily = is_explicit_daily and (not is_per_minute or bool(_ZERO_LIMIT_RE.search(reason or "")))
        if is_daily:
            lock_sec = max(float(config.QUOTA_COOLDOWN_SEC), _seconds_until_pacific_midnight() + 600.0)
            self.key_cooldown_until[(k_i, model_name)] = time.time() + lock_sec
            spec = self.spec_by_name.get(model_name, {})
            rpd_lim = int(spec.get("rpd_limit") or 0)
            if rpd_lim > 0:
                self.daily_counts[(k_i, model_name)] = max(self.daily_counts.get((k_i, model_name), 0), rpd_lim)
                self._sync_daily_usage_to_state()
            config.log(
                f"! [Key {k_i+1} | {model_name}] Daily RPD quota exhausted — locked {int(lock_sec)}s (until Pacific midnight reset)."
            )
        else:
            cd_sec = _parse_retry_delay_seconds(reason, default_sec=60)
            self.key_cooldown_until[(k_i, model_name)] = time.time() + cd_sec
            config.log(f"! [Key {k_i+1} | {model_name}] RPM/TPM 429 — cooling {cd_sec}s.")