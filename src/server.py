"""Stdlib ThreadingHTTPServer for G20-17 MarginRadar (`python3 -m src.server`).

Routes:
- GET  /                         -> growth/landing_page.html
- GET  /health, /api/health      -> service health, redacted billing & cache stats
- GET  /api/catalog              -> 3 MarginRadar SKUs (merged with creem_catalog_state.json)
- GET  /api/credits              -> credit balance + free trial status (?email= or ?account_id=)
- GET  /api/hts-lookup?q=...     -> live USITC + optional UK Trade Tariff lookup
- POST /api/hts-lookup           -> JSON body HTS lookup
- POST /api/try-free             -> instant 1-paste analysis (no card required)
- POST /api/analyze              -> full MarginRadar analysis (optional credit deduction)
- POST /api/tariff-routes        -> multi-origin tariff route comparator (alias: /api/compare-tariff-routes)
- POST /api/reviews-analyze      -> 10-bucket 1-to-3-star review defect clustering & factory spec
- POST /api/checkout             -> Creem checkout session (live or dry-run)
- POST /api/webhooks/creem       -> HMAC-SHA256 verified idempotent credit grant
- POST /mcp                      -> JSON-RPC 2.0 MCP server endpoint
- GET  /llms.txt                 -> agent discovery manifesto from loop_17/llms.txt
- GET  /skill.md                 -> agent skill specification from loop_17/skill.md
- GET  /guides/, /guides/<slug>  -> SEO/GEO Markdown & HTML guides from growth/seo_geo/
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Sequence
from urllib import parse as urllib_parse

from . import __service__, __version__
from .billing import (
    BillingApiError,
    BillingComplianceError,
    BillingConfigError,
    CreditLedger,
    DEFAULT_CATALOG_PATH,
    DEFAULT_CATALOG_STATE_PATH,
    DEFAULT_LEDGER_DB_PATH,
    InsufficientCreditsError,
    create_checkout_session,
    hash_identity,
    load_catalog_skus,
    load_payment_config,
)
from .http_probe import HttpProbeError
from .margin_engine import analyze_product
from .mcp_handler import handle_mcp_request
from .product_intel import cluster_review_defects
from .tariff_engine import (
    DEFAULT_CACHE_DB,
    VerifiedCache,
    compare_tariff_routes,
    lookup_uk_tariff,
    lookup_usitc_hts,
    match_keyword_bridge,
)

LOOP_DIR = Path(__file__).resolve().parent.parent
LANDING_HTML_PATH = LOOP_DIR / "growth" / "landing_page.html"
LLMS_TXT_PATH = LOOP_DIR / "llms.txt"
SKILL_MD_PATH = LOOP_DIR / "skill.md"
GUIDES_DIR = LOOP_DIR / "growth" / "seo_geo"
MAX_BODY_BYTES = 1_572_864

_SAFE_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,120}$")


def _parse_weight_kg(body: Dict[str, Any], default: Optional[float] = None) -> Optional[float]:
    if body.get("unit_weight_kg") is not None:
        return float(body["unit_weight_kg"])
    if body.get("weight_lb") is not None:
        return round(float(body["weight_lb"]) * 0.45359237, 4)
    return default


def _error_payload(
    error_code: str,
    error: str,
    user_message: str,
    recovery_hint: str,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "ok": False,
        "error_code": error_code,
        "error": error,
        "user_message": user_message,
        "recovery_hint": recovery_hint,
    }
    if extra:
        out.update(extra)
    return out


class MarginRadarApp:
    """Shared thread-safe application state (SQLite WAL ledger + verified cache)."""

    def __init__(
        self,
        *,
        db_path: str | Path = DEFAULT_LEDGER_DB_PATH,
        cache_db_path: str | Path = DEFAULT_CACHE_DB,
        landing_path: Path = LANDING_HTML_PATH,
        catalog_path: Path = DEFAULT_CATALOG_PATH,
        catalog_state_path: Path = DEFAULT_CATALOG_STATE_PATH,
        llms_path: Path = LLMS_TXT_PATH,
        skill_path: Path = SKILL_MD_PATH,
        guides_dir: Path = GUIDES_DIR,
        cred_path: Optional[Path] = None,
    ) -> None:
        self.ledger = CreditLedger(db_path)
        self.cache = VerifiedCache(cache_db_path)
        self.landing_path = Path(landing_path)
        self.catalog_path = Path(catalog_path)
        self.catalog_state_path = Path(catalog_state_path)
        self.llms_path = Path(llms_path)
        self.skill_path = Path(skill_path)
        self.guides_dir = Path(guides_dir)
        self.cred_path = cred_path

    def close(self) -> None:
        self.ledger.close()
        self.cache.close()

    def sku_credits_map(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for sku in load_catalog_skus(self.catalog_path, self.catalog_state_path):
            sid = str(sku.get("sku_id") or "").strip()
            if sid:
                out[sid] = int(sku.get("credits") or 100)
            prod_id = str(sku.get("creem_product_id") or sku.get("product_id") or "").strip()
            if prod_id:
                out[prod_id] = int(sku.get("credits") or 100)
        return out


def _render_guides_index(guides_dir: Path) -> bytes:
    items: List[str] = []
    if guides_dir.exists() and guides_dir.is_dir():
        for entry in sorted(guides_dir.iterdir()):
            if entry.is_file() and entry.suffix.lower() in {".html", ".md"} and entry.name.lower() != "index.html":
                slug = entry.stem
                safe_slug = html.escape(slug)
                label = html.escape(slug.replace("-", " ").replace("_", " ").title())
                items.append(f'<li><a href="/guides/{safe_slug}">{label}</a> <code>({entry.suffix.lstrip(".")})</code></li>')
    body_list = "\n".join(items) if items else "<li>Guides catalog is publishing soon.</li>"
    page = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>MarginRadar 2026 Tariff &amp; Sourcing Guides</title></head>"
        "<body style='font-family:system-ui,-apple-system,sans-serif;max-width:860px;margin:2rem auto;padding:0 1.25rem;line-height:1.6;color:#111827;'>"
        "<h1>MarginRadar 2026 Cross-Border Tariff &amp; Sourcing Guides</h1>"
        "<p>Deterministic 2026 Section 301, USMCA, Amazon FBA, and multi-origin landed-cost playbooks.</p>"
        f"<ul>{body_list}</ul>"
        "<p><a href='/'>&larr; Back to MarginRadar Calculator</a></p>"
        "</body></html>"
    )
    return page.encode("utf-8")


def _default_llms_txt() -> bytes:
    return (
        "# MarginRadar (G20-17)\n"
        "> 2026 Cross-Border Landed-Cost, Multi-Origin Tariff Route Switch & Review-Defect Factory Spec Engine.\n\n"
        "## Endpoints\n"
        "- POST /api/try-free: Instant 2026 landed-cost waterfall + multi-origin route switch + defect spec\n"
        "- POST /api/analyze: Full MarginRadar report with SHA-256 attestation\n"
        "- POST /api/tariff-routes: Rank 6+ origin shipping routes (CN, VN, MX USMCA, IN, TH, MY)\n"
        "- GET  /api/hts-lookup?q=8504.40: Live USITC HTS & UK Trade Tariff lookup\n"
        "- POST /api/reviews-analyze: 10-bucket 1-to-3-star review defect clustering\n"
        "- POST /mcp: JSON-RPC 2.0 Model Context Protocol server\n"
    ).encode("utf-8")


def _default_skill_md() -> bytes:
    return (
        "# MarginRadar Agent Skill\n\n"
        "Connect via JSON-RPC 2.0 at `POST /mcp` (`initialize`, `tools/list`, `tools/call`) "
        "or REST API (`/api/try-free`, `/api/analyze`, `/api/tariff-routes`, `/api/hts-lookup`, `/api/reviews-analyze`).\n"
    ).encode("utf-8")


def make_handler(app: MarginRadarApp) -> type[BaseHTTPRequestHandler]:
    class MarginRadarHandler(BaseHTTPRequestHandler):
        server_version = f"MarginRadarHTTP/{__version__}"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", raw)

        def _send_error_json(
            self,
            status: int,
            error_code: str,
            error: str,
            user_message: str,
            recovery_hint: str,
            extra: Optional[Dict[str, Any]] = None,
        ) -> None:
            self._send_json(
                status,
                _error_payload(error_code, error, user_message, recovery_hint, extra=extra),
            )

        def _read_raw_body(self) -> bytes:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                return b""
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length header") from exc
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError(f"Request body exceeds limit ({MAX_BODY_BYTES} bytes)")
            return self.rfile.read(length) if length > 0 else b""

        def _read_json_body(self) -> Dict[str, Any]:
            raw = self._read_raw_body()
            if not raw.strip():
                return {}
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("JSON request body must be an object.")
            return parsed

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, creem-signature, X-Creem-Signature")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib_parse.urlsplit(self.path)
            path = parsed.path

            if path in {"/", "/index.html"}:
                if app.landing_path.exists():
                    self._send_bytes(200, "text/html; charset=utf-8", app.landing_path.read_bytes())
                else:
                    fallback = (
                        "<!doctype html><html><head><title>MarginRadar</title></head>"
                        "<body><h1>MarginRadar API Online</h1><p>Use /health, /api/try-free, /mcp</p></body></html>"
                    ).encode("utf-8")
                    self._send_bytes(200, "text/html; charset=utf-8", fallback)
                return

            if path in {"/health", "/api/health"}:
                cfg = load_payment_config(cred_path=app.cred_path, require_cred_file=False)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "status": "ok",
                        "service": __service__,
                        "version": __version__,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "billing": cfg.redacted_status(),
                        "cache": app.cache.stats(),
                    },
                )
                return

            if path == "/api/catalog":
                skus = load_catalog_skus(app.catalog_path, app.catalog_state_path)
                self._send_json(200, {"ok": True, "count": len(skus), "skus": skus})
                return

            if path == "/api/credits":
                qs = urllib_parse.parse_qs(parsed.query)
                acct = (qs.get("account_id") or [""])[0].strip()
                email = (qs.get("email") or qs.get("customer_email") or [""])[0].strip()
                if not acct and not email:
                    self._send_error_json(
                        400,
                        "MISSING_IDENTITY",
                        "Provide ?email= or ?account_id=",
                        "Enter an account ID or buyer email to check your MarginRadar credit balance.",
                        "Call GET /api/credits?email=you@brand.com or GET /api/credits?account_id=acct_...",
                    )
                    return
                resolved = hash_identity(acct or email)
                bal = app.ledger.get_balance(resolved)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "account_id": bal["account_id"],
                        "credits": bal["credits_balance"],
                        "credits_balance": bal["credits_balance"],
                        "free_trial_available": bal["free_trial_available"],
                        "free_trial_claimed": bal["free_trial_claimed"],
                        "plan_tier": bal["plan_tier"],
                    },
                )
                return

            if path == "/api/hts-lookup":
                qs = urllib_parse.parse_qs(parsed.query)
                q = (qs.get("q") or qs.get("keyword") or qs.get("hts") or [""])[0].strip()
                if not q:
                    self._send_error_json(
                        400,
                        "MISSING_QUERY",
                        "Provide ?q=<keyword_or_hts_code>",
                        "Provide a product keyword or 4-to-10-digit HTS prefix to look up tariff rates.",
                        "Example: GET /api/hts-lookup?q=8504.40 or GET /api/hts-lookup?q=insulated+tumbler",
                    )
                    return
                include_uk = (qs.get("include_uk") or ["0"])[0].lower() in {"1", "true", "yes"}
                allow_live = (qs.get("live") or ["1"])[0].lower() not in {"0", "false", "no"}
                limit = int((qs.get("limit") or ["10"])[0]) if (qs.get("limit") or ["10"])[0].isdigit() else 10
                usitc = lookup_usitc_hts(q, cache=app.cache, allow_live=allow_live, limit=limit)
                resp_payload: Dict[str, Any] = {"ok": bool(usitc.get("ok")), "query": q, "usitc": usitc}
                if include_uk:
                    resp_payload["uk_tariff"] = lookup_uk_tariff(
                        q, cache=app.cache, allow_live=allow_live, limit=limit
                    )
                self._send_json(200, resp_payload)
                return

            if path == "/llms.txt":
                data = app.llms_path.read_bytes() if app.llms_path.exists() else _default_llms_txt()
                self._send_bytes(200, "text/plain; charset=utf-8", data)
                return

            if path == "/skill.md":
                data = app.skill_path.read_bytes() if app.skill_path.exists() else _default_skill_md()
                self._send_bytes(200, "text/markdown; charset=utf-8", data)
                return

            if path in {"/guides", "/guides/"}:
                index_file = app.guides_dir / "index.html"
                if index_file.exists():
                    self._send_bytes(200, "text/html; charset=utf-8", index_file.read_bytes())
                else:
                    self._send_bytes(200, "text/html; charset=utf-8", _render_guides_index(app.guides_dir))
                return

            if path.startswith("/guides/"):
                slug = path[len("/guides/") :].strip("/")
                if not slug or "/" in slug or ".." in slug or not _SAFE_SLUG_RE.match(slug):
                    self._send_error_json(
                        400,
                        "INVALID_GUIDE_SLUG",
                        "Invalid guide slug",
                        "The requested guide path is invalid.",
                        "Browse available guides at GET /guides/",
                    )
                    return
                candidates = [
                    app.guides_dir / slug,
                    app.guides_dir / f"{slug}.html",
                    app.guides_dir / f"{slug}.md",
                ]
                resolved_root = app.guides_dir.resolve()
                for cand in candidates:
                    if cand.exists() and cand.is_file():
                        if resolved_root not in cand.resolve().parents:
                            continue
                        ctype = (
                            "text/html; charset=utf-8"
                            if cand.suffix.lower() == ".html"
                            else "text/markdown; charset=utf-8"
                        )
                        self._send_bytes(200, ctype, cand.read_bytes())
                        return
                self._send_error_json(
                    404,
                    "GUIDE_NOT_FOUND",
                    f"Guide {slug!r} not found",
                    f"No guide matching '{slug}' was found.",
                    "Visit GET /guides/ to view the full index of 2026 tariff and sourcing guides.",
                )
                return

            self._send_error_json(
                404,
                "ENDPOINT_NOT_FOUND",
                f"Unknown endpoint {path}",
                f"The path '{path}' does not exist on MarginRadar.",
                "See GET /health, GET /api/catalog, GET /llms.txt, or POST /mcp.",
            )

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib_parse.urlsplit(self.path)
            path = parsed.path

            if path == "/api/webhooks/creem":
                try:
                    raw = self._read_raw_body()
                    sig = self.headers.get("creem-signature") or self.headers.get("X-Creem-Signature") or ""
                    res = app.ledger.grant_credits_from_webhook(
                        raw,
                        sig,
                        sku_credits_map=app.sku_credits_map(),
                        cred_path=app.cred_path,
                    )
                    self._send_json(200, res)
                except BillingComplianceError as exc:
                    self._send_error_json(
                        401,
                        "INVALID_WEBHOOK_SIGNATURE",
                        str(exc),
                        "Creem webhook signature verification failed.",
                        "Verify creem-signature header matches CREEM_WEBHOOK_SECRET.",
                    )
                except Exception as exc:  # noqa: BLE001
                    self._send_error_json(
                        400,
                        "INVALID_WEBHOOK_PAYLOAD",
                        str(exc),
                        "Webhook request body could not be parsed.",
                        "Send a valid Creem API v1 JSON webhook payload.",
                    )
                return

            try:
                body = self._read_json_body()
            except Exception as exc:  # noqa: BLE001
                self._send_error_json(
                    400,
                    "INVALID_JSON_BODY",
                    str(exc),
                    "The request body must be a valid JSON object.",
                    "Set Content-Type: application/json and send a JSON object payload.",
                )
                return

            if path == "/mcp":
                mcp_resp = handle_mcp_request(
                    body,
                    cache=app.cache,
                    catalog_path=app.catalog_path,
                    state_path=app.catalog_state_path,
                )
                self._send_json(200, mcp_resp)
                return

            if path == "/api/checkout":
                sku_id = str(body.get("sku_id") or "").strip()
                if not sku_id:
                    self._send_error_json(
                        400,
                        "MISSING_SKU_ID",
                        "sku_id is required",
                        "Select a MarginRadar credit pack or Seller Pro plan to start checkout.",
                        "Fetch available sku_id values from GET /api/catalog.",
                    )
                    return
                try:
                    res = create_checkout_session(
                        sku_id=sku_id,
                        account_id=str(body.get("account_id") or ""),
                        customer_email=str(body.get("customer_email") or body.get("email") or ""),
                        success_url=body.get("success_url"),
                        catalog_path=app.catalog_path,
                        state_path=app.catalog_state_path,
                        cred_path=app.cred_path,
                        dry_run=body.get("dry_run"),
                    )
                    self._send_json(200, res)
                except (BillingApiError, HttpProbeError) as exc:
                    self._send_error_json(
                        502,
                        "UPSTREAM_BILLING_ERROR",
                        str(exc),
                        "Creem checkout API is temporarily unreachable.",
                        "Retry in a few seconds or pass dry_run=true for local verification.",
                    )
                except (ValueError, BillingConfigError, BillingComplianceError) as exc:
                    self._send_error_json(
                        400,
                        "INVALID_CHECKOUT_REQUEST",
                        str(exc),
                        "Checkout request parameters were rejected.",
                        "Verify sku_id matches GET /api/catalog (e.g., sku_marginradar_pack_100).",
                    )
                return

            if path == "/api/hts-lookup":
                q = str(body.get("query") or body.get("q") or body.get("hts_code") or "").strip()
                if not q:
                    self._send_error_json(
                        400,
                        "MISSING_QUERY",
                        "query is required",
                        "Provide a product keyword or HTS prefix in `query`.",
                        "Example: {\"query\": \"8504.40\", \"include_uk\": true}",
                    )
                    return
                allow_live = bool(body.get("allow_live", True))
                limit = int(body.get("limit") or 10)
                usitc = lookup_usitc_hts(q, cache=app.cache, allow_live=allow_live, limit=limit)
                out: Dict[str, Any] = {"ok": bool(usitc.get("ok")), "query": q, "usitc": usitc}
                if bool(body.get("include_uk", False)):
                    out["uk_tariff"] = lookup_uk_tariff(
                        q, cache=app.cache, allow_live=allow_live, limit=limit
                    )
                self._send_json(200, out)
                return

            if path == "/api/reviews-analyze":
                reviews = body.get("reviews")
                if not isinstance(reviews, list):
                    self._send_error_json(
                        400,
                        "INVALID_REVIEWS_INPUT",
                        "`reviews` must be a JSON array.",
                        "Pass a list of 1-to-3-star review strings or {rating, title, body} objects.",
                        "Example: {\"product_title\": \"65W Charger\", \"reviews\": [\"Overheats on load\"]}",
                    )
                    return
                res = cluster_review_defects(
                    reviews,
                    product_title=str(body.get("product_title") or body.get("title") or ""),
                )
                self._send_json(200, res)
                return

            if path in {"/api/tariff-routes", "/api/compare-tariff-routes"}:
                try:
                    hts_raw = str(body.get("hts_code") or body.get("hts_hint") or "").strip()
                    mfn_val = body.get("mfn_rate")
                    if not hts_raw:
                        bridge = match_keyword_bridge(str(body.get("query") or body.get("title") or ""))
                        hts_raw = str(bridge["hts_code"]) if bridge else "8504.40.95"
                        if mfn_val is None and bridge:
                            mfn_val = float(bridge["mfn_rate"])
                    res = compare_tariff_routes(
                        fob_usd=float(body.get("fob_usd") or 7.40),
                        retail_price_usd=float(body.get("retail_price_usd") or 34.99),
                        hts_code=hts_raw,
                        mfn_rate=float(mfn_val) if mfn_val is not None else 0.035,
                        unit_weight_kg=_parse_weight_kg(body, default=0.35) or 0.35,
                        order_qty=int(body.get("order_qty") or 1000),
                        monthly_units=int(body.get("monthly_units") or 500),
                        destination_country=str(body.get("destination_country") or "US"),
                    )
                    self._send_json(200, res)
                except Exception as exc:  # noqa: BLE001
                    self._send_error_json(
                        400,
                        "INVALID_ROUTE_INPUT",
                        str(exc),
                        "Could not compute multi-origin tariff routes from the supplied values.",
                        "Verify numeric fob_usd, retail_price_usd, order_qty, and valid hts_code.",
                    )
                return

            if path in {"/api/try-free", "/api/analyze"}:
                is_try_free = path == "/api/try-free"
                acct_raw = str(body.get("account_id") or "").strip()
                email_raw = str(body.get("customer_email") or body.get("email") or "").strip()
                consume_credit = bool(body.get("consume_credit", not is_try_free and bool(acct_raw or email_raw)))
                acct_id = hash_identity(acct_raw or email_raw) if (acct_raw or email_raw) else ""

                trial_info: Optional[Dict[str, Any]] = None
                if consume_credit:
                    if not acct_id:
                        self._send_error_json(
                            402,
                            "INSUFFICIENT_CREDITS",
                            "Provide account_id or email to run credit-metered analysis, or use /api/try-free.",
                            "Enter your account ID or buyer email with credits, or run a free preview via /api/try-free.",
                            "Purchase a $29 / 100-credit pack at POST /api/checkout.",
                        )
                        return
                    bal = app.ledger.get_balance(acct_id)
                    if int(bal["credits_balance"]) < 1 and bal["free_trial_available"]:
                        trial_info = app.ledger.claim_free_trial(acct_id)
                        bal = app.ledger.get_balance(acct_id)
                    if int(bal["credits_balance"]) < 1:
                        self._send_error_json(
                            402,
                            "INSUFFICIENT_CREDITS",
                            f"Account {acct_id} has 0 credits remaining.",
                            "Your MarginRadar credits are exhausted.",
                            "Purchase 100 credits ($29 one-time) or Seller Pro ($89/mo) via POST /api/checkout.",
                            extra={"account_id": acct_id, "credits": 0},
                        )
                        return

                try:
                    report = analyze_product(
                        query=str(body.get("query") or ""),
                        url=str(body.get("url") or ""),
                        asin=str(body.get("asin") or ""),
                        preset=str(body.get("preset") or ""),
                        title=str(body.get("title") or ""),
                        category=str(body.get("category") or ""),
                        retail_price_usd=body.get("retail_price_usd"),
                        fob_usd=body.get("fob_usd"),
                        unit_weight_kg=_parse_weight_kg(body),
                        dimensions_in=body.get("dimensions_in"),
                        order_qty=int(body.get("order_qty") or 1000),
                        monthly_units=body.get("monthly_units"),
                        destination_country=str(body.get("destination_country") or "US"),
                        hts_code=body.get("hts_code") or body.get("hts_hint"),
                        tacos_pct=float(body.get("tacos_pct") or 15.0),
                        return_rate_pct=float(body.get("return_rate_pct") or 5.0),
                        peak_fourth_quarter=bool(body.get("peak_fourth_quarter", False)),
                        reviews=body.get("reviews"),
                        bazaar_payload=body.get("bazaar_payload"),
                        cache=app.cache,
                        allow_live=bool(body.get("allow_live", True)),
                    )
                except HttpProbeError as exc:
                    self._send_error_json(
                        502,
                        "UPSTREAM_LOOKUP_ERROR",
                        str(exc),
                        "Upstream tariff or storefront API failed to respond.",
                        "Retry shortly or pass allow_live=false for deterministic offline modeling.",
                    )
                    return
                except Exception as exc:  # noqa: BLE001
                    self._send_error_json(
                        400,
                        "INVALID_ANALYSIS_INPUT",
                        str(exc),
                        "Could not analyze the supplied product parameters.",
                        "Provide a product query, preset, ASIN, Shopify URL, or numeric fob_usd & retail_price_usd.",
                    )
                    return

                if consume_credit and acct_id:
                    try:
                        ded = app.ledger.deduct_credit(
                            acct_id,
                            amount=1,
                            reason=f"analyze:{report['product']['title'][:40]}",
                            idem_key=body.get("idem_key"),
                        )
                        report["billing_deduction"] = ded
                        if trial_info:
                            report["free_trial_grant"] = trial_info
                    except InsufficientCreditsError as exc:
                        self._send_error_json(
                            402,
                            "INSUFFICIENT_CREDITS",
                            str(exc),
                            "Your account lacks sufficient credits for this run.",
                            "Top up credits at POST /api/checkout.",
                        )
                        return

                report["mode"] = "try_free" if is_try_free else "analyze"
                self._send_json(200, report)
                return

            self._send_error_json(
                404,
                "ENDPOINT_NOT_FOUND",
                f"Unknown endpoint {path}",
                f"The POST path '{path}' does not exist on MarginRadar.",
                "Available POST endpoints: /api/try-free, /api/analyze, /api/tariff-routes, /api/hts-lookup, /api/reviews-analyze, /api/checkout, /api/webhooks/creem, /mcp.",
            )

    return MarginRadarHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8797,
    *,
    db_path: str | Path = DEFAULT_LEDGER_DB_PATH,
    cache_db_path: str | Path = DEFAULT_CACHE_DB,
    landing_path: Path = LANDING_HTML_PATH,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    catalog_state_path: Path = DEFAULT_CATALOG_STATE_PATH,
    llms_path: Path = LLMS_TXT_PATH,
    skill_path: Path = SKILL_MD_PATH,
    guides_dir: Path = GUIDES_DIR,
    cred_path: Optional[Path] = None,
) -> tuple[ThreadingHTTPServer, MarginRadarApp]:
    app = MarginRadarApp(
        db_path=db_path,
        cache_db_path=cache_db_path,
        landing_path=landing_path,
        catalog_path=catalog_path,
        catalog_state_path=catalog_state_path,
        llms_path=llms_path,
        skill_path=skill_path,
        guides_dir=guides_dir,
        cred_path=cred_path,
    )
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer((host, int(port)), make_handler(app))
    httpd.daemon_threads = True
    return httpd, app


def main(argv: Optional[Sequence[str]] = None) -> int:
    env_port = os.environ.get("PORT") or os.environ.get("MARGINRADAR_PORT") or "8797"
    default_host = os.environ.get("MARGINRADAR_HOST") or ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")

    parser = argparse.ArgumentParser(description="MarginRadar G20-17 HTTP & MCP Server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=int(env_port))
    parser.add_argument("--db-path", default=os.environ.get("MARGINRADAR_DB_PATH", str(DEFAULT_LEDGER_DB_PATH)))
    parser.add_argument("--cache-db-path", default=os.environ.get("MARGINRADAR_CACHE_DB_PATH", str(DEFAULT_CACHE_DB)))
    args = parser.parse_args(list(argv) if argv is not None else None)

    httpd, app = create_server(
        host=args.host,
        port=args.port,
        db_path=args.db_path,
        cache_db_path=args.cache_db_path,
    )
    actual_port = httpd.server_address[1]
    print(
        json.dumps(
            {
                "ok": True,
                "service": __service__,
                "listening": f"http://{args.host}:{actual_port}/",
                "mcp_endpoint": f"http://{args.host}:{actual_port}/mcp",
                "db_path": str(args.db_path),
                "cache_db_path": str(args.cache_db_path),
            }
        ),
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
