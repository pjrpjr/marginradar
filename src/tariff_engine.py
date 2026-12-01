"""2026 Cross-Border Tariff, HTS Lookup, FX & Multi-Origin Route Comparator.

Pure Python 3.15 stdlib only:
- Live USITC HTS REST API (`https://hts.usitc.gov/reststop/search?keyword=...`)
- Live UK Trade Tariff API (`https://www.trade-tariff.service.gov.uk/api/v2/search?q=...`)
- Live Frankfurter FX API (`https://api.frankfurter.dev/v1/latest?base=USD`) with 2026 fallback rates
- Cross-tenant verified-hit SQLite WAL cache (`data/verified_cache.sqlite`) with 7d-30d adaptive TTL
  (never caches errors, false-200 pages, or empty failed lookups).
- 2026 US Section 301 China overlays, 2026 reciprocal country tariffs (CN, VN, MX USMCA vs non-USMCA,
  IN, TH, ID, MY, TW), US MPF (0.3464%, min $32.71, max $634.62), Ocean HMF (0.125%),
  Section 321 China/HK de minimis elimination warning, and EU/UK/CA/AU VAT/GST.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib import parse as urllib_parse

from .http_probe import probe_http

LOOP_DIR = Path(__file__).resolve().parent.parent
RULES_PATH = LOOP_DIR / "data" / "tariff_2026_rules.json"
DEFAULT_CACHE_DB = LOOP_DIR / "data" / "verified_cache.sqlite"

USITC_SEARCH_URL = "https://hts.usitc.gov/reststop/search"
UK_TARIFF_SEARCH_URL = "https://www.trade-tariff.service.gov.uk/api/v2/search"
FRANKFURTER_FX_URL = "https://api.frankfurter.dev/v1/latest"

TTL_MIN_SECONDS = 7 * 86400
TTL_FX_SECONDS = 7 * 86400
TTL_UK_TARIFF_SECONDS = 14 * 86400
TTL_USITC_HTS_SECONDS = 30 * 86400

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HTS_CODE_RE = re.compile(r"^\d{4}(?:\.?\d{2}){0,3}$")
_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")

_RULES_CACHE: Optional[Dict[str, Any]] = None


def load_tariff_rules(rules_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and cache the 2026 tariff rulebook JSON."""
    global _RULES_CACHE
    if rules_path is None and _RULES_CACHE is not None:
        return _RULES_CACHE
    target = Path(rules_path) if rules_path is not None else RULES_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    if rules_path is None:
        _RULES_CACHE = data
    return data


def _now_unix_ts() -> int:
    return int(time.time())


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", _HTML_TAG_RE.sub("", text or "")).strip()


def normalize_hts_prefix(raw: str) -> str:
    """Normalize an HTS string such as '85044095' -> '8504.40.95'."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) <= 4:
        return digits
    if len(digits) <= 6:
        return f"{digits[:4]}.{digits[4:]}"
    if len(digits) <= 8:
        return f"{digits[:4]}.{digits[4:6]}.{digits[6:]}"
    return f"{digits[:4]}.{digits[4:6]}.{digits[6:8]}.{digits[8:10]}"


def parse_ad_valorem_rate(rate_str: Optional[str]) -> Tuple[Optional[float], str]:
    """Parse USITC general duty strings like 'Free', '6.6%', or '3.4% + 2.5¢/kg'."""
    if rate_str is None:
        return None, ""
    cleaned = rate_str.strip()
    if not cleaned:
        return None, ""
    low = cleaned.lower()
    if low == "free":
        return 0.0, "Free"
    match = _PCT_RE.search(cleaned)
    if match:
        pct = float(match.group(1))
        return round(pct / 100.0, 6), cleaned
    return None, cleaned


class VerifiedCache:
    """Cross-tenant verified-hit SQLite WAL cache with 7d-30d adaptive TTL."""

    def __init__(self, db_path: str | Path = DEFAULT_CACHE_DB) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            self.db_path,
            timeout=10.0,
            isolation_level=None,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        try:
            self._init_schema()
        except Exception:
            self._conn.close()
            raise

    def _exec_retry(self, sql: str, retries: int = 8) -> None:
        for attempt in range(retries):
            try:
                self._conn.execute(sql)
                return
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() and attempt < retries - 1:
                    time.sleep(0.03 * (attempt + 1))
                    continue
                raise

    def _init_schema(self) -> None:
        self._conn.execute("PRAGMA busy_timeout=5000;")
        if self.db_path != ":memory:":
            self._exec_retry("PRAGMA journal_mode=WAL;")
            self._exec_retry("PRAGMA synchronous=NORMAL;")
        cur = self._conn.cursor()
        for attempt in range(8):
            try:
                cur.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS verified_cache (
                        cache_key TEXT PRIMARY KEY,
                        namespace TEXT NOT NULL,
                        source_url TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        stored_unix_ts INTEGER NOT NULL,
                        expires_unix_ts INTEGER NOT NULL,
                        ttl_seconds INTEGER NOT NULL,
                        hit_count INTEGER NOT NULL DEFAULT 0,
                        updated_at_utc TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_verified_cache_ns
                        ON verified_cache (namespace, expires_unix_ts);
                    """
                )
                return
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() and attempt < 7:
                    time.sleep(0.03 * (attempt + 1))
                    continue
                raise

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "VerifiedCache":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    @staticmethod
    def make_key(namespace: str, raw_key: str) -> str:
        norm = f"{namespace.strip().lower()}::{raw_key.strip().lower()}"
        return f"{namespace.strip().lower()}_{hashlib.sha256(norm.encode('utf-8')).hexdigest()[:24]}"

    def get(self, namespace: str, raw_key: str) -> Optional[Dict[str, Any]]:
        ckey = self.make_key(namespace, raw_key)
        now_ts = _now_unix_ts()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT payload_json, stored_unix_ts, expires_unix_ts, ttl_seconds, hit_count, source_url
                FROM verified_cache
                WHERE cache_key = ?
                """,
                (ckey,),
            ).fetchone()
            if row is None:
                return None
            if int(row["expires_unix_ts"]) <= now_ts:
                self._exec_retry("BEGIN IMMEDIATE;")
                try:
                    self._conn.execute(
                        "DELETE FROM verified_cache WHERE cache_key = ?", (ckey,)
                    )
                    self._conn.execute("COMMIT;")
                except Exception:
                    if self._conn.in_transaction:
                        self._conn.execute("ROLLBACK;")
                    raise
                return None
            self._exec_retry("BEGIN IMMEDIATE;")
            try:
                self._conn.execute(
                    "UPDATE verified_cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
                    (ckey,),
                )
                self._conn.execute("COMMIT;")
            except Exception:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK;")
                raise
            return {
                "payload": json.loads(row["payload_json"]),
                "source_url": row["source_url"],
                "stored_unix_ts": int(row["stored_unix_ts"]),
                "expires_unix_ts": int(row["expires_unix_ts"]),
                "ttl_seconds": int(row["ttl_seconds"]),
                "hit_count": int(row["hit_count"]) + 1,
                "cache_hit": True,
            }

    def put_verified(
        self,
        namespace: str,
        raw_key: str,
        payload: Any,
        *,
        source_url: str,
        ttl_seconds: int = TTL_USITC_HTS_SECONDS,
        verified_ok: bool = True,
    ) -> bool:
        """Store only verified, non-error payloads with adaptive TTL clamped to 7d-30d."""
        if not verified_ok or payload is None:
            return False
        if isinstance(payload, dict) and (
            payload.get("ok") is False or payload.get("error") not in (None, "", False)
        ):
            return False
        if isinstance(payload, list) and len(payload) == 0:
            return False

        clamped_ttl = max(TTL_MIN_SECONDS, min(TTL_USITC_HTS_SECONDS, int(ttl_seconds)))
        now_ts = _now_unix_ts()
        exp_ts = now_ts + clamped_ttl
        ckey = self.make_key(namespace, raw_key)
        encoded = json.dumps(payload, ensure_ascii=False)
        now_iso = _utc_now_iso()

        with self._lock:
            self._exec_retry("BEGIN IMMEDIATE;")
            try:
                self._conn.execute(
                    """
                    INSERT INTO verified_cache (
                        cache_key, namespace, source_url, payload_json,
                        stored_unix_ts, expires_unix_ts, ttl_seconds, hit_count, updated_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        source_url = excluded.source_url,
                        payload_json = excluded.payload_json,
                        stored_unix_ts = excluded.stored_unix_ts,
                        expires_unix_ts = excluded.expires_unix_ts,
                        ttl_seconds = excluded.ttl_seconds,
                        updated_at_utc = excluded.updated_at_utc
                    """,
                    (
                        ckey,
                        namespace.strip().lower(),
                        source_url,
                        encoded,
                        now_ts,
                        exp_ts,
                        clamped_ttl,
                        now_iso,
                    ),
                )
                self._conn.execute("COMMIT;")
            except Exception:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK;")
                raise
        return True

    def stats(self) -> Dict[str, Any]:
        now_ts = _now_unix_ts()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS total_entries,
                       COALESCE(SUM(CASE WHEN expires_unix_ts > ? THEN 1 ELSE 0 END), 0) AS active_entries,
                       COALESCE(SUM(hit_count), 0) AS total_hits
                FROM verified_cache
                """,
                (now_ts,),
            ).fetchone()
        return {
            "db_path": self.db_path,
            "total_entries": int(row["total_entries"]) if row else 0,
            "active_entries": int(row["active_entries"]) if row else 0,
            "total_hits": int(row["total_hits"]) if row else 0,
        }


def match_keyword_bridge(query: str, rules: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Map everyday Amazon/Shopify product keywords to a canonical 6/8-digit HTS prefix."""
    cfg = rules or load_tariff_rules()
    q_low = (query or "").strip().lower()
    if not q_low:
        return None
    best_entry: Optional[Dict[str, Any]] = None
    best_score = 0
    for entry in cfg.get("keyword_hts_bridge", []):
        score = 0
        for kw in entry.get("keywords", []):
            kw_low = str(kw).lower()
            if kw_low in q_low:
                score += max(2, len(kw_low))
        if score > best_score:
            best_score = score
            best_entry = entry
    return best_entry


def lookup_uk_tariff(
    query: str,
    *,
    cache: Optional[VerifiedCache] = None,
    timeout: float = 12.0,
    limit: int = 8,
    allow_live: bool = True,
) -> Dict[str, Any]:
    """Query the live UK Trade Tariff API v2 search endpoint with SQLite caching."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "source": "uk_trade_tariff", "query": q, "rows": [], "error": "Empty query"}

    if cache is not None:
        hit = cache.get("uk_tariff", q)
        if hit is not None:
            return {
                "ok": True,
                "source": "uk_trade_tariff",
                "data_provenance": "verified_cache_uk_tariff",
                "cache_hit": True,
                "query": q,
                "rows": hit["payload"][:limit],
                "url": hit["source_url"],
            }

    if not allow_live:
        return {
            "ok": False,
            "source": "uk_trade_tariff",
            "data_provenance": "live_disabled",
            "cache_hit": False,
            "query": q,
            "rows": [],
            "error": "Live UK tariff lookup disabled",
        }

    url = f"{UK_TARIFF_SEARCH_URL}?q={urllib_parse.quote(q)}"
    resp = probe_http(
        url,
        method="GET",
        headers={"Accept": "application/json"},
        timeout=timeout,
        retries=1,
        prefer_curl=False,
        strict_false_200=True,
    )
    if not resp.ok:
        return {
            "ok": False,
            "source": "uk_trade_tariff",
            "data_provenance": "uk_tariff_error",
            "cache_hit": False,
            "query": q,
            "rows": [],
            "url": url,
            "error": resp.error or f"HTTP {resp.status}",
        }

    try:
        parsed = resp.json()
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "source": "uk_trade_tariff",
            "data_provenance": "uk_tariff_invalid_json",
            "cache_hit": False,
            "query": q,
            "rows": [],
            "url": url,
            "error": str(exc),
        }

    attrs = ((parsed.get("data") or {}).get("attributes") or {}) if isinstance(parsed, dict) else {}
    gnm = attrs.get("goods_nomenclature_match") or {}
    rows: List[Dict[str, Any]] = []
    if attrs.get("type") == "exact_match" and isinstance(attrs.get("entry"), dict):
        entry = attrs["entry"]
        raw_id = str(entry.get("id") or "").split("-", 1)[0].strip()
        if raw_id:
            rows.append(
                {
                    "uk_commodity_code": raw_id,
                    "hs6_prefix": normalize_hts_prefix(raw_id[:6]),
                    "description": f"UK Trade Tariff exact match ({entry.get('endpoint', 'heading')} {raw_id})",
                    "bucket": str(entry.get("endpoint") or "exact_match"),
                    "declarable": entry.get("endpoint") == "commodities",
                }
            )
    for bucket in ("commodities", "headings", "chapters"):
        for item in gnm.get(bucket) or []:
            src = item.get("_source") if isinstance(item, dict) else None
            if not isinstance(src, dict):
                continue
            code_raw = str(src.get("goods_nomenclature_item_id") or "").strip()
            if not code_raw:
                continue
            rows.append(
                {
                    "uk_commodity_code": code_raw,
                    "hs6_prefix": normalize_hts_prefix(code_raw[:6]),
                    "description": _strip_html(str(src.get("description") or "")),
                    "bucket": bucket,
                    "declarable": bool(src.get("declarable", False)),
                }
            )
            if len(rows) >= max(limit, 12):
                break
        if len(rows) >= max(limit, 12):
            break

    if rows and cache is not None:
        cache.put_verified(
            "uk_tariff",
            q,
            rows,
            source_url=url,
            ttl_seconds=TTL_UK_TARIFF_SECONDS,
            verified_ok=True,
        )

    return {
        "ok": bool(rows),
        "source": "uk_trade_tariff",
        "data_provenance": "live_uk_trade_tariff_api",
        "cache_hit": False,
        "query": q,
        "rows": rows[:limit],
        "url": url,
        "error": None if rows else "No matching UK Trade Tariff commodities",
    }


def _parse_usitc_rows(raw_items: Any, limit: int = 15) -> List[Dict[str, Any]]:
    if not isinstance(raw_items, list):
        return []
    parsed_rows: List[Dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        htsno = str(item.get("htsno") or "").strip()
        desc = _strip_html(str(item.get("description") or ""))
        if not htsno and not desc:
            continue
        gen_raw = item.get("general")
        rate_float, rate_label = parse_ad_valorem_rate(
            str(gen_raw) if gen_raw is not None else ""
        )
        parsed_rows.append(
            {
                "htsno": htsno,
                "description": desc,
                "general": rate_label or (str(gen_raw or "").strip()),
                "mfn_rate": rate_float,
                "special": str(item.get("special") or "").strip(),
                "other": str(item.get("other") or "").strip(),
                "indent": int(item["indent"]) if str(item.get("indent", "")).isdigit() else 0,
                "units": item.get("units") if isinstance(item.get("units"), list) else [],
            }
        )
        if len(parsed_rows) >= limit:
            break
    return parsed_rows


def _query_usitc_once(
    keyword: str,
    *,
    timeout: float = 15.0,
    limit: int = 15,
) -> Tuple[bool, List[Dict[str, Any]], str, Optional[str], str]:
    url = f"{USITC_SEARCH_URL}?keyword={urllib_parse.quote(keyword)}"
    resp = probe_http(
        url,
        method="GET",
        headers={"Accept": "application/json"},
        timeout=timeout,
        retries=2,
        prefer_curl=True,
        strict_false_200=True,
    )
    if not resp.ok:
        return False, [], url, resp.error or f"HTTP {resp.status}", resp.transport
    try:
        parsed = resp.json()
    except json.JSONDecodeError as exc:
        return False, [], url, f"Invalid JSON from USITC: {exc}", resp.transport
    rows = _parse_usitc_rows(parsed, limit=limit)
    return True, rows, url, None, resp.transport


def lookup_usitc_hts(
    query: str,
    *,
    cache: Optional[VerifiedCache] = None,
    timeout: float = 15.0,
    limit: int = 12,
    allow_live: bool = True,
    use_uk_bridge: bool = True,
) -> Dict[str, Any]:
    """Query live USITC HTS REST API with consumer-keyword bridging & 30-day verified cache."""
    raw_q = (query or "").strip()
    if not raw_q:
        return {
            "ok": False,
            "query": raw_q,
            "effective_query": raw_q,
            "data_provenance": "invalid_query",
            "rows": [],
            "best_match": None,
            "error": "Query must be non-empty",
        }

    is_code = bool(_HTS_CODE_RE.match(raw_q.replace(" ", "")))
    norm_q = normalize_hts_prefix(raw_q) if is_code else raw_q
    bridge_hint = None if is_code else match_keyword_bridge(raw_q)

    cache_key = norm_q
    if cache is not None:
        hit = cache.get("usitc_hts", cache_key)
        if hit is not None:
            cached = hit["payload"]
            rows = cached.get("rows") or []
            return {
                "ok": True,
                "query": raw_q,
                "effective_query": cached.get("effective_query", norm_q),
                "data_provenance": "verified_cache_usitc_hts",
                "cache_hit": True,
                "transport": "sqlite_cache",
                "url": hit["source_url"],
                "row_count": len(rows),
                "rows": rows[:limit],
                "best_match": cached.get("best_match") or _pick_best_hts_row(rows, bridge_hint),
                "uk_bridge_used": bool(cached.get("uk_bridge_used", False)),
                "error": None,
            }

    if not allow_live:
        fallback_row = _build_fallback_hts_row(raw_q, bridge_hint)
        return {
            "ok": True,
            "query": raw_q,
            "effective_query": norm_q,
            "data_provenance": "offline_rulebook_estimate",
            "cache_hit": False,
            "transport": "offline",
            "url": USITC_SEARCH_URL,
            "row_count": 1,
            "rows": [fallback_row],
            "best_match": fallback_row,
            "uk_bridge_used": False,
            "error": None,
        }

    # Try bridged canonical HS prefix first for noisy consumer titles (avoids USITC single-letter false matches like 'USB-C' -> 'C. opilio').
    candidates: List[Tuple[str, bool]] = []
    if bridge_hint and bridge_hint.get("usitc_query"):
        candidates.append((str(bridge_hint["usitc_query"]), False))
    if not candidates or candidates[0][0] != norm_q:
        candidates.append((norm_q, False))

    last_url = f"{USITC_SEARCH_URL}?keyword={urllib_parse.quote(norm_q)}"
    last_err: Optional[str] = None
    last_transport = "curl"
    rows: List[Dict[str, Any]] = []
    effective_q = norm_q
    uk_bridge_used = False

    for cand, from_uk in candidates:
        ok, found, url, err, transport = _query_usitc_once(cand, timeout=timeout, limit=max(limit, 15))
        last_url = url
        last_transport = transport
        if ok and found:
            rows = found
            effective_q = cand
            uk_bridge_used = from_uk
            break
        if err:
            last_err = err

    # If still empty and UK bridge allowed, ask UK Trade Tariff for 6-digit HS prefix, then query USITC!
    if not rows and use_uk_bridge and not is_code:
        uk_res = lookup_uk_tariff(raw_q, cache=cache, timeout=min(timeout, 10.0), limit=5, allow_live=True)
        if uk_res.get("ok") and uk_res.get("rows"):
            hs6 = str(uk_res["rows"][0].get("hs6_prefix") or "").strip()
            if hs6:
                ok, found, url, err, transport = _query_usitc_once(hs6, timeout=timeout, limit=max(limit, 15))
                last_url = url
                last_transport = transport
                if ok and found:
                    rows = found
                    effective_q = hs6
                    uk_bridge_used = True
                elif err:
                    last_err = err

    if rows:
        best = _pick_best_hts_row(rows, bridge_hint)
        if cache is not None:
            cache.put_verified(
                "usitc_hts",
                cache_key,
                {
                    "effective_query": effective_q,
                    "rows": rows,
                    "best_match": best,
                    "uk_bridge_used": uk_bridge_used,
                },
                source_url=last_url,
                ttl_seconds=TTL_USITC_HTS_SECONDS,
                verified_ok=True,
            )
        return {
            "ok": True,
            "query": raw_q,
            "effective_query": effective_q,
            "data_provenance": "live_usitc_hts_api",
            "cache_hit": False,
            "transport": last_transport,
            "url": last_url,
            "row_count": len(rows),
            "rows": rows[:limit],
            "best_match": best,
            "uk_bridge_used": uk_bridge_used,
            "error": None,
        }

    # Never cache fallback/error hits!
    fallback_row = _build_fallback_hts_row(raw_q, bridge_hint)
    return {
        "ok": False,
        "query": raw_q,
        "effective_query": effective_q,
        "data_provenance": "rulebook_fallback_after_live_miss",
        "cache_hit": False,
        "transport": last_transport,
        "url": last_url,
        "row_count": 0,
        "rows": [],
        "best_match": fallback_row,
        "uk_bridge_used": uk_bridge_used,
        "error": last_err or "USITC returned 0 rows for query",
    }


def _pick_best_hts_row(
    rows: Sequence[Dict[str, Any]],
    bridge_hint: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if not rows:
        return None
    # Prefer a row with a concrete 8/10-digit htsno AND a parsed mfn_rate.
    scored: List[Tuple[int, Dict[str, Any]]] = []
    hint_prefix = str(bridge_hint.get("hts_code") or "")[:7] if bridge_hint else ""
    for row in rows:
        score = 0
        htsno = str(row.get("htsno") or "")
        if len(re.sub(r"\D", "", htsno)) >= 8:
            score += 10
        elif len(re.sub(r"\D", "", htsno)) >= 6:
            score += 5
        if row.get("mfn_rate") is not None:
            score += 12
        if hint_prefix and htsno.startswith(hint_prefix[:4]):
            score += 4
        if row.get("general"):
            score += 3
        scored.append((score, row))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    best = dict(scored[0][1])
    if best.get("mfn_rate") is None and bridge_hint is not None:
        best["mfn_rate"] = float(bridge_hint.get("mfn_rate", 0.035))
        best["mfn_rate_source"] = "rulebook_bridge_default"
    else:
        best["mfn_rate_source"] = "usitc_general_column_1"
    return best


def _build_fallback_hts_row(
    query: str,
    bridge_hint: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if bridge_hint:
        rate = float(bridge_hint.get("mfn_rate", 0.035))
        return {
            "htsno": str(bridge_hint["hts_code"]),
            "description": str(bridge_hint["description"]),
            "general": "Free" if rate == 0.0 else f"{round(rate * 100.0, 2)}%",
            "mfn_rate": rate,
            "mfn_rate_source": "rulebook_keyword_bridge",
            "special": "",
            "other": "",
            "indent": 2,
            "units": ["No."],
        }
    is_code = bool(_HTS_CODE_RE.match((query or "").replace(" ", "")))
    return {
        "htsno": normalize_hts_prefix(query) if is_code else "8543.70.98",
        "description": f"Estimated consumer goods classification for '{query}'",
        "general": "3.5%",
        "mfn_rate": 0.035,
        "mfn_rate_source": "default_consumer_goods_estimate",
        "special": "",
        "other": "",
        "indent": 2,
        "units": ["No."],
    }


def fetch_fx_rates(
    base: str = "USD",
    *,
    cache: Optional[VerifiedCache] = None,
    timeout: float = 10.0,
    allow_live: bool = True,
) -> Dict[str, Any]:
    """Fetch live Frankfurter FX rates (base USD) with 7-day SQLite cache and 2026 fallback."""
    base_code = (base or "USD").strip().upper()
    rules = load_tariff_rules()
    fallback = rules["fallback_fx_rates_usd"]

    if cache is not None:
        hit = cache.get("frankfurter_fx", base_code)
        if hit is not None:
            data = hit["payload"]
            return {
                "ok": True,
                "base": base_code,
                "date": data.get("date"),
                "rates": data.get("rates") or {},
                "data_provenance": "verified_cache_frankfurter_fx",
                "cache_hit": True,
                "url": hit["source_url"],
            }

    if allow_live:
        url = f"{FRANKFURTER_FX_URL}?base={urllib_parse.quote(base_code)}"
        resp = probe_http(
            url,
            method="GET",
            headers={"Accept": "application/json"},
            timeout=timeout,
            retries=1,
            prefer_curl=False,
            strict_false_200=True,
        )
        if resp.ok:
            try:
                parsed = resp.json()
                rates = parsed.get("rates") if isinstance(parsed, dict) else None
                if isinstance(rates, dict) and rates:
                    merged = dict(fallback["rates"]) if base_code == "USD" else {}
                    merged[base_code] = 1.0
                    for k, v in rates.items():
                        merged[str(k).upper()] = float(v)
                    payload = {
                        "base": base_code,
                        "date": str(parsed.get("date") or fallback["as_of_date"]),
                        "rates": merged,
                    }
                    if cache is not None:
                        cache.put_verified(
                            "frankfurter_fx",
                            base_code,
                            payload,
                            source_url=url,
                            ttl_seconds=TTL_FX_SECONDS,
                            verified_ok=True,
                        )
                    return {
                        "ok": True,
                        "base": base_code,
                        "date": payload["date"],
                        "rates": merged,
                        "data_provenance": "live_frankfurter_fx_api",
                        "cache_hit": False,
                        "url": url,
                    }
            except (json.JSONDecodeError, ValueError, TypeError):
                pass

    return {
        "ok": True,
        "base": "USD",
        "date": str(fallback["as_of_date"]),
        "rates": dict(fallback["rates"]),
        "data_provenance": "fallback_2026_fx_table",
        "cache_hit": False,
        "url": FRANKFURTER_FX_URL,
    }


def lookup_section_301_rate(hts_code: str, rules: Optional[Dict[str, Any]] = None) -> Tuple[float, str]:
    """Longest-prefix match for US Section 301 China tariff overlays."""
    cfg = rules or load_tariff_rules()
    sec301 = cfg["section_301_china_overlays"]
    norm = normalize_hts_prefix(hts_code)
    digits = re.sub(r"\D", "", norm)
    best_match: Optional[Tuple[int, float, str]] = None
    for rule in sec301.get("prefix_rules", []):
        prefix = str(rule.get("prefix") or "")
        pref_digits = re.sub(r"\D", "", prefix)
        if pref_digits and digits.startswith(pref_digits):
            cand = (len(pref_digits), float(rule["rate"]), str(rule["list"]))
            if best_match is None or cand[0] > best_match[0]:
                best_match = cand
    if best_match is not None:
        return best_match[1], best_match[2]
    return float(sec301["default_rate"]), str(sec301["default_list"])


def resolve_tariff_stack(
    *,
    hts_code: str,
    origin_country: str,
    destination_country: str = "US",
    mfn_rate: float = 0.035,
    usmca_qualified: bool = False,
    rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Calculate the full 2026 duty stack (MFN + Section 301 + 2026 reciprocal + VAT/GST + warnings)."""
    cfg = rules or load_tariff_rules()
    orig = (origin_country or "CN").strip().upper()
    dest = (destination_country or "US").strip().upper()
    norm_hts = normalize_hts_prefix(hts_code)

    vat_entry = cfg["destination_vat_gst"].get(dest) or cfg["destination_vat_gst"]["US"]
    vat_rate = float(vat_entry["rate"])
    warnings: List[str] = []

    if dest != "US":
        # Non-US destination (EU/UK/CA/AU): standard MFN + destination import VAT/GST.
        effective_mfn = 0.0 if (dest == "CA" and orig == "MX" and usmca_qualified) else float(mfn_rate)
        return {
            "hts_code": norm_hts,
            "origin_country": orig,
            "destination_country": dest,
            "usmca_qualified": bool(usmca_qualified),
            "base_mfn_rate": round(effective_mfn, 6),
            "section_301_rate": 0.0,
            "section_301_list": None,
            "reciprocal_2026_rate": 0.0,
            "total_duty_rate": round(effective_mfn, 6),
            "destination_vat_gst_rate": round(vat_rate, 6),
            "destination_vat_gst_label": str(vat_entry["label"]),
            "mpf_exempt": True,
            "section_321_cn_hk_warning": None,
            "warnings": warnings,
        }

    # US destination: MFN + Section 301 (CN/HK) + 2026 reciprocal overlay.
    country_table = cfg["us_2026_reciprocal_country_rates"]
    country_rule = country_table.get(orig) or {
        "country_name": orig,
        "reciprocal_rate": 0.10,
        "usmca_eligible": False,
        "notes": "Default 2026 US 10% baseline reciprocal rate.",
    }

    sec301_rate = 0.0
    sec301_list: Optional[str] = None
    sec321_warning: Optional[str] = None
    if orig in {"CN", "HK"}:
        sec301_rate, sec301_list = lookup_section_301_rate(norm_hts, cfg)
        sec321_warning = str(cfg["us_customs_fees"]["section_321_warning"])
        warnings.append(sec321_warning)

    effective_mfn = float(mfn_rate)
    mpf_exempt = False
    if orig == "MX":
        if usmca_qualified:
            effective_mfn = 0.0
            reciprocal_rate = 0.0
            mpf_exempt = True
        else:
            reciprocal_rate = float(country_rule.get("non_usmca_rate", 0.25))
            warnings.append(
                "Mexico origin without USMCA Certificate of Origin faces 25% non-USMCA tariff and standard MPF."
            )
    else:
        reciprocal_rate = float(country_rule.get("reciprocal_rate", 0.10))

    total_duty_rate = effective_mfn + sec301_rate + reciprocal_rate
    return {
        "hts_code": norm_hts,
        "origin_country": orig,
        "destination_country": dest,
        "usmca_qualified": bool(usmca_qualified),
        "base_mfn_rate": round(effective_mfn, 6),
        "section_301_rate": round(sec301_rate, 6),
        "section_301_list": sec301_list,
        "reciprocal_2026_rate": round(reciprocal_rate, 6),
        "total_duty_rate": round(total_duty_rate, 6),
        "destination_vat_gst_rate": round(vat_rate, 6),
        "destination_vat_gst_label": str(vat_entry["label"]),
        "mpf_exempt": mpf_exempt,
        "section_321_cn_hk_warning": sec321_warning,
        "warnings": warnings,
    }


def _compute_unit_cbm(
    length_in: float,
    width_in: float,
    height_in: float,
    carton_overhead_factor: float = 1.15,
) -> float:
    # 1 cubic inch = 0.000016387064 cubic meters.
    cu_in = max(1.0, float(length_in) * float(width_in) * float(height_in))
    return cu_in * 0.000016387064 * carton_overhead_factor


def compare_tariff_routes(
    *,
    fob_usd: float,
    retail_price_usd: float,
    hts_code: str,
    mfn_rate: float = 0.035,
    unit_weight_kg: float = 0.35,
    dimensions_in: Tuple[float, float, float] = (6.0, 4.0, 3.0),
    order_qty: int = 1000,
    monthly_units: int = 500,
    destination_country: str = "US",
    selling_fee_per_unit_usd: Optional[float] = None,
    origin_fob_overrides: Optional[Dict[str, float]] = None,
    rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Rank >= 6 multi-origin landed-cost routes with duty breakdown, transit days & annual savings."""
    cfg = rules or load_tariff_rules()
    customs = cfg["us_customs_fees"]
    qty = max(1, int(order_qty))
    monthly = max(1, int(monthly_units))
    fob_base = max(0.10, float(fob_usd))
    retail = max(1.0, float(retail_price_usd))
    weight_kg = max(0.02, float(unit_weight_kg))
    unit_cbm = _compute_unit_cbm(dimensions_in[0], dimensions_in[1], dimensions_in[2])
    dest = (destination_country or "US").strip().upper()

    # Default estimate of downstream selling/FBA/ad fee when invoked standalone (32% of retail).
    est_channel_cost = (
        float(selling_fee_per_unit_usd)
        if selling_fee_per_unit_usd is not None
        else round(retail * 0.32, 2)
    )

    evaluated: List[Dict[str, Any]] = []
    for route in cfg["multi_origin_routes"]:
        rid = str(route["route_id"])
        orig = str(route["origin_country"]).upper()
        mode = str(route["transport_mode"])
        usmca = bool(route.get("usmca_qualified", False))

        if origin_fob_overrides and orig in origin_fob_overrides:
            unit_fob = float(origin_fob_overrides[orig])
        else:
            unit_fob = round(fob_base * float(route["fob_multiplier"]), 4)

        # Chargeable freight: max(weight-based, volumetric CBM-based).
        freight_by_weight = weight_kg * float(route["freight_usd_per_kg"])
        freight_by_cbm = unit_cbm * float(route["freight_usd_per_cbm"])
        unit_freight = round(max(freight_by_weight, freight_by_cbm), 4)

        unit_insurance = round((unit_fob + unit_freight) * float(customs["insurance_rate_cif"]), 4)
        unit_broker = round(float(route["broker_and_drayage_usd_per_shipment"]) / qty, 4)

        stack = resolve_tariff_stack(
            hts_code=hts_code,
            origin_country=orig,
            destination_country=dest,
            mfn_rate=mfn_rate,
            usmca_qualified=usmca,
            rules=cfg,
        )

        # US customs valuation is FOB/transaction value; EU/UK/CA/AU customs value is CIF.
        customs_val_unit = unit_fob if dest == "US" else (unit_fob + unit_freight + unit_insurance)

        mfn_duty_unit = round(customs_val_unit * stack["base_mfn_rate"], 4)
        sec301_duty_unit = round(customs_val_unit * stack["section_301_rate"], 4)
        reciprocal_duty_unit = round(customs_val_unit * stack["reciprocal_2026_rate"], 4)
        total_duty_unit = round(mfn_duty_unit + sec301_duty_unit + reciprocal_duty_unit, 4)

        # US MPF: 0.3464% of shipment entered value, clamped [$32.71, $634.62], $0 if USMCA MX.
        shipment_mpf = 0.0
        unit_mpf = 0.0
        if dest == "US" and not stack["mpf_exempt"]:
            shipment_val = customs_val_unit * qty
            raw_mpf = shipment_val * float(customs["mpf_rate"])
            shipment_mpf = round(
                max(float(customs["mpf_min_usd"]), min(float(customs["mpf_max_usd"]), raw_mpf)),
                2,
            )
            unit_mpf = round(shipment_mpf / qty, 4)

        # US HMF: 0.125% for ocean freight modes only.
        unit_hmf = 0.0
        if dest == "US" and mode in set(customs["hmf_modes"]):
            unit_hmf = round(customs_val_unit * float(customs["hmf_rate"]), 4)

        # Destination VAT/GST (non-US markets) on CIF + duty.
        vat_base = unit_fob + unit_freight + unit_insurance + total_duty_unit
        unit_vat_gst = round(vat_base * stack["destination_vat_gst_rate"], 4)

        landed_cost = round(
            unit_fob
            + unit_freight
            + unit_insurance
            + unit_broker
            + total_duty_unit
            + unit_mpf
            + unit_hmf
            + unit_vat_gst,
            2,
        )
        net_profit = round(retail - landed_cost - est_channel_cost, 2)
        net_margin_pct = round((net_profit / retail) * 100.0, 2)

        evaluated.append(
            {
                "route_id": rid,
                "label": str(route["label"]),
                "origin_country": orig,
                "destination_country": dest,
                "transport_mode": mode,
                "usmca_qualified": usmca,
                "is_baseline": bool(route.get("is_baseline", False)),
                "transit_days_min": int(route["transit_days_min"]),
                "transit_days_max": int(route["transit_days_max"]),
                "transit_days_mid": round(
                    (int(route["transit_days_min"]) + int(route["transit_days_max"])) / 2.0, 1
                ),
                "recommended_moq": int(route["recommended_moq"]),
                "unit_fob_usd": round(unit_fob, 2),
                "unit_freight_usd": round(unit_freight, 2),
                "unit_insurance_usd": round(unit_insurance, 2),
                "unit_broker_drayage_usd": round(unit_broker, 2),
                "duty_breakdown": {
                    "base_mfn_rate_pct": round(stack["base_mfn_rate"] * 100.0, 2),
                    "section_301_rate_pct": round(stack["section_301_rate"] * 100.0, 2),
                    "section_301_list": stack["section_301_list"],
                    "reciprocal_2026_rate_pct": round(stack["reciprocal_2026_rate"] * 100.0, 2),
                    "total_duty_rate_pct": round(stack["total_duty_rate"] * 100.0, 2),
                    "base_mfn_usd": round(mfn_duty_unit, 2),
                    "section_301_usd": round(sec301_duty_unit, 2),
                    "reciprocal_2026_usd": round(reciprocal_duty_unit, 2),
                    "total_duty_usd": round(total_duty_unit, 2),
                    "mpf_usd": round(unit_mpf, 2),
                    "shipment_mpf_usd": shipment_mpf,
                    "hmf_usd": round(unit_hmf, 2),
                    "vat_gst_rate_pct": round(stack["destination_vat_gst_rate"] * 100.0, 2),
                    "vat_gst_usd": round(unit_vat_gst, 2),
                },
                "landed_cost_usd": landed_cost,
                "estimated_channel_fees_usd": round(est_channel_cost, 2),
                "net_profit_usd": net_profit,
                "net_margin_pct": net_margin_pct,
                "section_321_cn_hk_warning": stack["section_321_cn_hk_warning"],
                "warnings": stack["warnings"],
            }
        )

    baseline = next((r for r in evaluated if r["route_id"] == "CN-Sea-LCL"), evaluated[0])
    baseline_landed = float(baseline["landed_cost_usd"])

    for r in evaluated:
        savings_unit = round(baseline_landed - float(r["landed_cost_usd"]), 2)
        annual_savings = round(savings_unit * monthly * 12, 2)
        r["savings_vs_cn_baseline_usd"] = savings_unit
        r["annual_savings_vs_cn_baseline_usd"] = annual_savings

    evaluated.sort(key=lambda item: (item["landed_cost_usd"], item["transit_days_mid"]))
    for rank_idx, r in enumerate(evaluated, start=1):
        r["rank"] = rank_idx

    best_overall = evaluated[0]
    best_non_cn = next((r for r in evaluated if r["origin_country"] not in {"CN", "HK"}), best_overall)
    fastest = min(evaluated, key=lambda r: (r["transit_days_mid"], r["landed_cost_usd"]))

    return {
        "ok": True,
        "hts_code": normalize_hts_prefix(hts_code),
        "destination_country": dest,
        "order_qty": qty,
        "monthly_units": monthly,
        "baseline_route_id": baseline["route_id"],
        "baseline_landed_cost_usd": baseline_landed,
        "route_count": len(evaluated),
        "routes": evaluated,
        "best_overall_route": best_overall,
        "best_non_cn_switch_route": best_non_cn,
        "fastest_route": fastest,
        "section_321_notice": str(customs["section_321_warning"]) if dest == "US" else None,
        "disclaimer": str(cfg["disclaimer"]),
    }
