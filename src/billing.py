"""Creem API v1 billing wrapper and SQLite WAL prepaid credit ledger for MarginRadar (G20-17).

Pure Python 3.15 stdlib only, zero deprecation warnings.
Security & isolation invariants:
- Reads `~/.singularity_creds/payment.json` read-only, enforcing 0600/0400 permissions.
- Persists Creem catalog sync state strictly to `loop_17/data/creem_catalog_state.json`.
- Never prints, returns, or logs raw API keys, webhook secrets, or raw customer emails.
- Uses `http_probe.request_json` with TLS-resilient `curl -K -` stdin transport for Creem.
- SQLite WAL `CreditLedger` with `BEGIN IMMEDIATE`, 1 free trial credit per account,
  idempotent HMAC-SHA256 `creem-signature` webhook grants, and atomic credit deductions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .http_probe import HttpProbeError, request_json

LOOP_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CRED_PATH = Path.home() / ".singularity_creds" / "payment.json"
DEFAULT_CATALOG_PATH = LOOP_DIR / "growth" / "creem_catalog.json"
DEFAULT_CATALOG_STATE_PATH = LOOP_DIR / "data" / "creem_catalog_state.json"
DEFAULT_LEDGER_DB_PATH = LOOP_DIR / "data" / "credits.sqlite"

CREEM_LIVE_BASE_URL = "https://api.creem.io/v1"
CREEM_TEST_BASE_URL = "https://test-api.creem.io/v1"

GRANTABLE_WEBHOOK_EVENTS = frozenset(
    {
        "checkout.completed",
        "order.paid",
        "subscription.paid",
        "subscription.active",
        "payment.succeeded",
    }
)

DEFAULT_SKUS: List[Dict[str, Any]] = [
    {
        "sku_id": "sku_marginradar_pack_100",
        "project_id": "g20_17_crossborder_tariff_sourcing_radar",
        "name": "MarginRadar Starter Pack (100 Credits)",
        "description": (
            "One-time flat-fee prepaid pack of 100 MarginRadar analysis credits ($0.29 per credit). "
            "Includes live USITC and UK HTS lookups, 2026 Section 301 and reciprocal tariff calculations, "
            "multi-origin route comparisons, 2026 Amazon FBA and Shopify DTC unit economics, and "
            "1-to-3-star review defect factory specs. Deterministic engineering estimation tooling only; "
            "not a licensed customs brokerage."
        ),
        "price_cents": 2900,
        "price_usd": 29.0,
        "currency": "USD",
        "billing_type": "onetime",
        "credits": 100,
        "tax_mode": "exclusive",
        "tax_category": "saas",
    },
    {
        "sku_id": "sku_marginradar_seller_pro_89",
        "project_id": "g20_17_crossborder_tariff_sourcing_radar",
        "name": "MarginRadar Seller Pro (500 Credits/Month)",
        "description": (
            "Monthly recurring flat-fee software subscription granting 500 MarginRadar analysis credits "
            "every billing cycle. Built for active cross-border brands running 2026 tariff stress tests, "
            "multi-origin factory switching, Amazon FBA fourth-quarter peak storage modeling, and "
            "automated MCP/API workflows. Deterministic engineering estimation tooling only; "
            "not a licensed customs brokerage."
        ),
        "price_cents": 8900,
        "price_usd": 89.0,
        "currency": "USD",
        "billing_type": "recurring",
        "billing_period": "every-month",
        "credits": 500,
        "tax_mode": "exclusive",
        "tax_category": "saas",
    },
    {
        "sku_id": "sku_marginradar_agency_1000",
        "project_id": "g20_17_crossborder_tariff_sourcing_radar",
        "name": "MarginRadar Agency & Brand Vault (1,000 Credits)",
        "description": (
            "One-time flat-fee bulk credit pack granting 1,000 prepaid MarginRadar analysis credits. "
            "Engineered for sourcing agencies, freight forwarders, and multi-brand operators auditing "
            "supplier catalogs across China, Vietnam, Mexico USMCA, India, and Thailand with SHA-256 "
            "attested JSON reports. Deterministic engineering estimation tooling only; "
            "not a licensed customs brokerage."
        ),
        "price_cents": 19900,
        "price_usd": 199.0,
        "currency": "USD",
        "billing_type": "onetime",
        "credits": 1000,
        "tax_mode": "exclusive",
        "tax_category": "saas",
    },
]


class BillingConfigError(ValueError):
    """Raised when payment credentials or file permissions are invalid."""


class BillingComplianceError(ValueError):
    """Raised when product/checkout copy or webhook signature fails compliance checks."""


class BillingApiError(RuntimeError):
    """Raised when Creem API v1 returns an error."""


class InsufficientCreditsError(RuntimeError):
    """Raised when an account lacks sufficient credits for an operation."""


_SENTENCE_SPLIT_RE = re.compile(
    r"(?:(?<!\bSec)(?<!\bNo)(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\be\.g)(?<!\bi\.e)[.!?。！？\n]+)"
)

_UNCONDITIONAL_FORBIDDEN_COPY: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("banned_platform_lemon_squeezy", re.compile(r"\blemon\s*squeezy\b", re.IGNORECASE)),
    ("banned_platform_gumroad", re.compile(r"\bgumroad\b", re.IGNORECASE)),
    ("banned_platform_polar", re.compile(r"\bpolar\.sh\b", re.IGNORECASE)),
    (
        "portal_password_request",
        re.compile(r"\b(?:send|share|give)\s+(?:us\s+)?your\s+(?:portal\s+)?password\b", re.IGNORECASE),
    ),
    ("zh_recovery_cut", re.compile(r"按(?:追回|回款)额?抽成")),
)

_NEGATABLE_FORBIDDEN_COPY: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("percentage_cut", re.compile(r"%\s*cut\b|\bpercentage\s+(?:cut|split|fee|based)\b", re.IGNORECASE)),
    ("contingency_fee", re.compile(r"\bcontingen(?:t|cy)\b", re.IGNORECASE)),
    ("commission_fee", re.compile(r"\bcommission\b", re.IGNORECASE)),
    ("success_fee", re.compile(r"\bsuccess\s+fee\b", re.IGNORECASE)),
    ("cpa_firm_claim", re.compile(r"\bcpa\s+firm\b", re.IGNORECASE)),
    ("law_firm_claim", re.compile(r"\blaw\s+firm\b", re.IGNORECASE)),
    ("audit_report_claim", re.compile(r"\baudit\s+report\b", re.IGNORECASE)),
    ("legal_representation_claim", re.compile(r"\blegal\s+(?:representation|advice)\b", re.IGNORECASE)),
)

_COPY_NEGATION_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"\bnot\s+(?:a|an|for|providing|offering|intended|legal|audit|licensed)\b", re.IGNORECASE),
    re.compile(r"\bnon[-\s]?(?:contingent|audit|legal|cpa)\b", re.IGNORECASE),
    re.compile(r"\bzero\b", re.IGNORECASE),
    re.compile(r"\bno\b", re.IGNORECASE),
    re.compile(r"\bnever\b", re.IGNORECASE),
    re.compile(r"\b0\s*%", re.IGNORECASE),
    re.compile(r"\bdoes\s+not\s+(?:provide|issue|offer|charge)\b", re.IGNORECASE),
    re.compile(r"\bdo\s+not\s+(?:provide|issue|offer|charge)\b", re.IGNORECASE),
    re.compile(r"\bwithout\b", re.IGNORECASE),
    re.compile(r"(?:非|不提供|绝不|无|零)"),
)


def validate_payment_copy(text: str) -> str:
    """Validate SKU and checkout copy against payment compliance guardrails."""
    if not isinstance(text, str) or not text.strip():
        raise BillingComplianceError("Payment copy must be a non-empty string.")
    violations: List[str] = []
    for label, pat in _UNCONDITIONAL_FORBIDDEN_COPY:
        if pat.search(text):
            violations.append(label)
    for sentence in [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]:
        has_negation = any(np.search(sentence) for np in _COPY_NEGATION_PATTERNS)
        for label, pat in _NEGATABLE_FORBIDDEN_COPY:
            if pat.search(sentence) and not has_negation:
                violations.append(f"{label}: '{sentence[:80]}'")
    if violations:
        raise BillingComplianceError("Compliance copy violation(s): " + "; ".join(violations))
    return text


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_identity(raw_identifier: str) -> str:
    """Hash email or raw identity string into deterministic non-PII `acct_<sha256[:16]>`."""
    cleaned = (raw_identifier or "").strip().lower()
    if not cleaned:
        return "acct_anonymous"
    if cleaned.startswith("acct_") and len(cleaned) >= 12 and "@" not in cleaned:
        return cleaned
    return "acct_" + hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]


def assert_secure_file_mode(path: Path) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077 != 0:
        raise BillingConfigError(
            f"Insecure file permissions {oct(mode)} on {path}; expected 0600 or 0400."
        )


@dataclass
class PaymentConfig:
    """Out-of-repo payment credentials (never serialized with secrets)."""

    creem_api_key: str = ""
    creem_mode: str = "test"
    creem_webhook_secret: str = ""
    storefront_url: str = ""
    support_email: str = ""

    @property
    def has_creem_key(self) -> bool:
        return bool(self.creem_api_key.strip())

    @property
    def has_webhook_secret(self) -> bool:
        return bool(self.creem_webhook_secret.strip())

    def redacted_status(self) -> Dict[str, Any]:
        return {
            "creem_mode": self.creem_mode,
            "has_creem_key": self.has_creem_key,
            "has_webhook_secret": self.has_webhook_secret,
            "storefront_url": self.storefront_url,
        }


def load_payment_config(
    cred_path: Optional[Path] = None,
    require_cred_file: bool = False,
) -> PaymentConfig:
    """Read `~/.singularity_creds/payment.json` read-only with 0600/0400 enforcement."""
    target = Path(cred_path) if cred_path is not None else DEFAULT_CRED_PATH
    raw: Dict[str, Any] = {}
    if target.exists():
        assert_secure_file_mode(target)
        loaded = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise BillingConfigError(f"Credential file must contain a JSON object: {target}")
        raw = loaded
    elif require_cred_file:
        raise BillingConfigError(f"Credential file not found: {target}")

    mode = str(os.environ.get("CREEM_MODE") or raw.get("creem_mode") or "test").strip().lower()
    if mode not in {"test", "live"}:
        raise BillingConfigError(f"Invalid creem_mode {mode!r}; expected 'test' or 'live'.")

    return PaymentConfig(
        creem_api_key=str(os.environ.get("CREEM_API_KEY") or raw.get("creem_api_key") or "").strip(),
        creem_mode=mode,
        creem_webhook_secret=str(
            os.environ.get("CREEM_WEBHOOK_SECRET") or raw.get("creem_webhook_secret") or ""
        ).strip(),
        storefront_url=str(raw.get("storefront_url") or "").strip(),
        support_email=str(raw.get("support_email") or "").strip(),
    )


def verify_creem_signature(
    raw_body: bytes,
    signature_header: str,
    webhook_secret: str,
) -> bool:
    """Verify Creem.io webhook `creem-signature` HMAC-SHA256 digest in constant time."""
    if not webhook_secret or not signature_header or not raw_body:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided.split("=", 1)[1].strip()
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected.lower(), provided.lower())


class CreemClient:
    """Creem API v1 client using TLS-resilient `-K -` curl stdin transport."""

    def __init__(
        self,
        api_key: str = "",
        mode: str = "test",
        base_url: Optional[str] = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.mode = mode.strip().lower()
        if base_url is not None:
            self.base_url = base_url.rstrip("/")
        else:
            self.base_url = CREEM_TEST_BASE_URL if self.mode == "test" else CREEM_LIVE_BASE_URL

    def _headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self._api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def list_products(
        self,
        page_number: int = 1,
        page_size: int = 50,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/products/search?page_number={int(page_number)}&page_size={int(page_size)}"
        if dry_run:
            return {"dry_run": True, "method": "GET", "url": url, "items": []}
        if not self._api_key:
            raise BillingConfigError("Creem API key is missing.")
        try:
            resp = request_json("GET", url, headers=self._headers(), prefer_curl=True)
        except HttpProbeError as exc:
            raise BillingApiError(f"Creem list_products failed: {exc}") from exc
        if not isinstance(resp, dict):
            return {"items": resp if isinstance(resp, list) else [], "pagination": None}
        items = resp.get("items") or resp.get("products") or resp.get("data") or []
        if not isinstance(items, list):
            items = []
        return {"items": items, "pagination": resp.get("pagination")}

    def create_product(
        self,
        *,
        name: str,
        description: str,
        price_cents: int,
        currency: str = "USD",
        billing_type: str = "onetime",
        billing_period: Optional[str] = None,
        tax_mode: str = "exclusive",
        tax_category: str = "saas",
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        validate_payment_copy(f"{name}. {description}")
        if int(price_cents) <= 0:
            raise ValueError("price_cents must be positive.")
        payload: Dict[str, Any] = {
            "name": name,
            "description": description,
            "price": int(price_cents),
            "currency": currency.upper(),
            "billing_type": billing_type,
            "tax_mode": tax_mode,
            "tax_category": tax_category,
        }
        if billing_type == "recurring":
            payload["billing_period"] = billing_period or "every-month"

        url = f"{self.base_url}/products"
        if dry_run:
            return {"dry_run": True, "method": "POST", "url": url, "payload": payload}
        if not self._api_key:
            raise BillingConfigError("Creem API key is missing.")
        try:
            resp = request_json("POST", url, headers=self._headers(), payload=payload, prefer_curl=True)
            return resp if isinstance(resp, dict) else {"data": resp}
        except HttpProbeError as exc:
            raise BillingApiError(f"Creem create_product failed: {exc}") from exc

    def create_checkout(
        self,
        *,
        product_id: str,
        account_id: str = "",
        customer_email: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        success_url: Optional[str] = None,
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        meta: Dict[str, str] = {}
        if account_id:
            meta["account_id"] = account_id
        if metadata:
            for k, v in metadata.items():
                meta[str(k)] = str(v)

        payload: Dict[str, Any] = {
            "product_id": product_id,
            "metadata": meta,
        }
        if customer_email and "@" in customer_email:
            payload["customer"] = {"email": customer_email.strip()}
        if success_url:
            payload["success_url"] = success_url

        url = f"{self.base_url}/checkouts"
        if dry_run or not self._api_key or not product_id or product_id.startswith("dry_"):
            return {
                "dry_run": True,
                "method": "POST",
                "url": url,
                "checkout_url": f"https://creem.io/payment/{product_id or 'pending_sync'}",
                "payload": payload,
            }
        try:
            resp = request_json("POST", url, headers=self._headers(), payload=payload, prefer_curl=True)
            return resp if isinstance(resp, dict) else {"data": resp}
        except HttpProbeError as exc:
            raise BillingApiError(f"Creem create_checkout failed: {exc}") from exc


def load_catalog_state(state_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load synced Creem product IDs/links strictly from `loop_17/data/creem_catalog_state.json`."""
    target = Path(state_path) if state_path is not None else DEFAULT_CATALOG_STATE_PATH
    if not target.exists():
        return {"skus": {}, "updated_at_utc": None}
    try:
        parsed = json.loads(target.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else {"skus": {}, "updated_at_utc": None}
    except json.JSONDecodeError:
        return {"skus": {}, "updated_at_utc": None}


def save_catalog_state(state: Dict[str, Any], state_path: Optional[Path] = None) -> Path:
    """Persist Creem catalog state strictly inside `loop_17/data/creem_catalog_state.json`."""
    target = Path(state_path) if state_path is not None else DEFAULT_CATALOG_STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(state)
    payload["updated_at_utc"] = utc_now_iso()
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def load_catalog_skus(
    catalog_path: Optional[Path] = None,
    state_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Load SKUs from `growth/creem_catalog.json` (fallback DEFAULT_SKUS) merged with local catalog state."""
    target = Path(catalog_path) if catalog_path is not None else DEFAULT_CATALOG_PATH
    skus: List[Dict[str, Any]] = []
    if target.exists():
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            skus = [dict(x) for x in raw if isinstance(x, dict)]
        elif isinstance(raw, dict):
            for key in ("skus", "products", "items", "catalog"):
                val = raw.get(key)
                if isinstance(val, list):
                    skus = [dict(x) for x in val if isinstance(x, dict)]
                    break
    if not skus:
        skus = [dict(s) for s in DEFAULT_SKUS]

    state = load_catalog_state(state_path)
    state_skus = state.get("skus") if isinstance(state.get("skus"), dict) else {}
    for sku in skus:
        sid = str(sku.get("sku_id") or sku.get("id") or "").strip()
        synced = state_skus.get(sid) if sid else None
        if isinstance(synced, dict):
            if synced.get("creem_product_id") and not sku.get("creem_product_id"):
                sku["creem_product_id"] = synced["creem_product_id"]
            if synced.get("checkout_url") and not sku.get("checkout_url"):
                sku["checkout_url"] = synced["checkout_url"]
    return skus


def sync_catalog_to_creem(
    *,
    execute: bool = False,
    catalog_path: Optional[Path] = None,
    state_path: Optional[Path] = None,
    cred_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate and optionally sync the 3 MarginRadar SKUs to Creem API v1, saving state to loop_17/data/."""
    skus = load_catalog_skus(catalog_path=catalog_path, state_path=state_path)
    cfg = load_payment_config(cred_path=cred_path, require_cred_file=False)
    client = CreemClient(api_key=cfg.creem_api_key, mode=cfg.creem_mode)
    state = load_catalog_state(state_path)
    state_skus = dict(state.get("skus") or {})

    remote_by_name: Dict[str, Dict[str, Any]] = {}
    if execute and cfg.has_creem_key:
        listed = client.list_products(page_number=1, page_size=100, dry_run=False)
        for item in listed.get("items") or []:
            if isinstance(item, dict) and item.get("name"):
                remote_by_name[str(item["name"]).strip().lower()] = item

    results: List[Dict[str, Any]] = []
    for sku in skus:
        sid = str(sku.get("sku_id") or "").strip()
        name = str(sku.get("name") or sid)
        desc = str(sku.get("description") or name)
        validate_payment_copy(f"{name}. {desc}")

        existing = remote_by_name.get(name.strip().lower())
        if execute and cfg.has_creem_key:
            if existing:
                prod = existing
                action_taken = "reused_existing"
            else:
                prod = client.create_product(
                    name=name,
                    description=desc,
                    price_cents=int(sku.get("price_cents") or 2900),
                    currency=str(sku.get("currency") or "USD"),
                    billing_type=str(sku.get("billing_type") or "onetime"),
                    billing_period=sku.get("billing_period"),
                    tax_mode=str(sku.get("tax_mode") or "exclusive"),
                    tax_category=str(sku.get("tax_category") or "saas"),
                    dry_run=False,
                )
                action_taken = "created_live"
            prod_id = str(prod.get("id") or prod.get("product_id") or "")
            checkout_url = str(prod.get("product_url") or (f"https://creem.io/payment/{prod_id}" if prod_id else ""))
            if prod_id:
                state_skus[sid] = {
                    "sku_id": sid,
                    "creem_product_id": prod_id,
                    "checkout_url": checkout_url,
                    "mode": cfg.creem_mode,
                    "billing_type": str(sku.get("billing_type") or "onetime"),
                    "billing_period": sku.get("billing_period"),
                    "price_cents": int(sku.get("price_cents") or 0),
                    "credits": int(sku.get("credits") or 0),
                }
            results.append(
                {
                    "sku_id": sid,
                    "action": action_taken,
                    "creem_product_id": prod_id,
                    "checkout_url": checkout_url,
                }
            )
        else:
            dry = client.create_product(
                name=name,
                description=desc,
                price_cents=int(sku.get("price_cents") or 2900),
                currency=str(sku.get("currency") or "USD"),
                billing_type=str(sku.get("billing_type") or "onetime"),
                billing_period=sku.get("billing_period"),
                tax_mode=str(sku.get("tax_mode") or "exclusive"),
                tax_category=str(sku.get("tax_category") or "saas"),
                dry_run=True,
            )
            results.append({"sku_id": sid, "action": "dry_run_validated", "request": dry})

    saved_path: Optional[Path] = None
    if execute and state_skus:
        saved_path = save_catalog_state(
            {"mode": cfg.creem_mode, "skus": state_skus},
            state_path=state_path,
        )

    return {
        "ok": True,
        "mode": cfg.creem_mode,
        "executed_live": bool(execute and cfg.has_creem_key),
        "state_path": str(saved_path) if saved_path else str(state_path or DEFAULT_CATALOG_STATE_PATH),
        "sku_count": len(results),
        "results": results,
    }


def create_checkout_session(
    *,
    sku_id: str,
    account_id: str = "",
    customer_email: str = "",
    success_url: Optional[str] = None,
    catalog_path: Optional[Path] = None,
    state_path: Optional[Path] = None,
    cred_path: Optional[Path] = None,
    dry_run: Optional[bool] = None,
) -> Dict[str, Any]:
    """Create a Creem checkout session for one of the 3 MarginRadar SKUs."""
    skus = load_catalog_skus(catalog_path=catalog_path, state_path=state_path)
    sku_entry = next((s for s in skus if s.get("sku_id") == sku_id or s.get("id") == sku_id), None)
    if sku_entry is None:
        raise ValueError(
            f"Unknown sku_id {sku_id!r}; available={[s.get('sku_id') or s.get('id') for s in skus]}"
        )

    name = str(sku_entry.get("name") or sku_id)
    desc = str(sku_entry.get("description") or name)
    validate_payment_copy(f"{name}. {desc}")

    product_id = str(
        sku_entry.get("creem_product_id") or sku_entry.get("product_id") or f"dry_{sku_id}"
    )
    credits = int(sku_entry.get("credits") or 100)
    resolved_account = (
        hash_identity(account_id)
        if account_id.strip()
        else (hash_identity(customer_email) if customer_email.strip() else "acct_guest")
    )

    cfg = load_payment_config(cred_path=cred_path, require_cred_file=False)
    use_dry_run = (not cfg.has_creem_key or product_id.startswith("dry_")) if dry_run is None else bool(dry_run)
    client = CreemClient(api_key=cfg.creem_api_key, mode=cfg.creem_mode)
    res = client.create_checkout(
        product_id=product_id,
        account_id=resolved_account,
        customer_email=customer_email,
        metadata={"sku_id": sku_id, "credits": credits},
        success_url=success_url,
        dry_run=use_dry_run,
    )
    return {
        "ok": True,
        "sku_id": sku_id,
        "account_id": resolved_account,
        "credits": credits,
        "price_cents": int(sku_entry.get("price_cents") or 0),
        "billing_type": str(sku_entry.get("billing_type") or "onetime"),
        "billing_period": sku_entry.get("billing_period"),
        "mode": cfg.creem_mode,
        "dry_run": bool(res.get("dry_run", use_dry_run)),
        "checkout_url": res.get("checkout_url") or res.get("url"),
        "checkout": res,
    }


class CreditLedger:
    """SQLite WAL prepaid credit ledger with 1 free trial credit, idempotent webhooks & atomic deductions."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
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

    def _execute_with_retry(self, sql: str, retries: int = 8) -> None:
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
            self._execute_with_retry("PRAGMA journal_mode=WAL;")
            self._execute_with_retry("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        cur = self._conn.cursor()
        for attempt in range(8):
            try:
                cur.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS accounts (
                        account_id TEXT PRIMARY KEY,
                        credits_balance INTEGER NOT NULL DEFAULT 0 CHECK (credits_balance >= 0),
                        free_trial_claimed INTEGER NOT NULL DEFAULT 0,
                        plan_tier TEXT NOT NULL DEFAULT 'free',
                        created_at_utc TEXT NOT NULL,
                        updated_at_utc TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS webhook_events (
                        event_id TEXT PRIMARY KEY,
                        event_type TEXT NOT NULL,
                        account_id TEXT NOT NULL,
                        sku_id TEXT NOT NULL,
                        credits_granted INTEGER NOT NULL DEFAULT 0,
                        amount_cents INTEGER NOT NULL DEFAULT 0,
                        currency TEXT NOT NULL DEFAULT 'USD',
                        payer_hash TEXT NOT NULL,
                        created_at_utc TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS credit_transactions (
                        tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        idem_key TEXT UNIQUE,
                        account_id TEXT NOT NULL,
                        delta INTEGER NOT NULL,
                        reason TEXT NOT NULL,
                        balance_after INTEGER NOT NULL,
                        created_at_utc TEXT NOT NULL
                    );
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

    def __enter__(self) -> "CreditLedger":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def get_balance(self, account_id: str) -> Dict[str, Any]:
        clean = hash_identity(account_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT account_id, credits_balance, free_trial_claimed, plan_tier, updated_at_utc FROM accounts WHERE account_id = ?",
                (clean,),
            ).fetchone()
        if row is None:
            return {
                "account_id": clean,
                "credits_balance": 0,
                "free_trial_claimed": False,
                "free_trial_available": True,
                "plan_tier": "free",
                "updated_at_utc": None,
            }
        claimed = bool(row["free_trial_claimed"])
        return {
            "account_id": row["account_id"],
            "credits_balance": int(row["credits_balance"]),
            "free_trial_claimed": claimed,
            "free_trial_available": not claimed,
            "plan_tier": row["plan_tier"],
            "updated_at_utc": row["updated_at_utc"],
        }

    def claim_free_trial(self, account_id: str) -> Dict[str, Any]:
        """Atomically grant 1 free trial credit once per hashed account_id."""
        clean = hash_identity(account_id)
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.cursor()
            self._execute_with_retry("BEGIN IMMEDIATE;")
            try:
                row = cur.execute(
                    "SELECT credits_balance, free_trial_claimed FROM accounts WHERE account_id = ?",
                    (clean,),
                ).fetchone()
                if row is not None and int(row["free_trial_claimed"]) == 1:
                    cur.execute("COMMIT;")
                    return {
                        "ok": True,
                        "granted": False,
                        "already_claimed": True,
                        "account_id": clean,
                        "credits_added": 0,
                        "credits_balance": int(row["credits_balance"]),
                    }

                if row is None:
                    new_bal = 1
                    cur.execute(
                        """
                        INSERT INTO accounts (
                            account_id, credits_balance, free_trial_claimed, plan_tier, created_at_utc, updated_at_utc
                        ) VALUES (?, 1, 1, 'free_trial', ?, ?)
                        """,
                        (clean, now, now),
                    )
                else:
                    new_bal = int(row["credits_balance"]) + 1
                    cur.execute(
                        """
                        UPDATE accounts
                        SET credits_balance = ?, free_trial_claimed = 1, updated_at_utc = ?
                        WHERE account_id = ?
                        """,
                        (new_bal, now, clean),
                    )

                cur.execute(
                    """
                    INSERT OR IGNORE INTO credit_transactions (
                        idem_key, account_id, delta, reason, balance_after, created_at_utc
                    ) VALUES (?, ?, 1, 'free_trial_grant', ?, ?)
                    """,
                    (f"trial:{clean}", clean, new_bal, now),
                )
                cur.execute("COMMIT;")
                return {
                    "ok": True,
                    "granted": True,
                    "already_claimed": False,
                    "account_id": clean,
                    "credits_added": 1,
                    "credits_balance": new_bal,
                }
            except Exception:
                if self._conn.in_transaction:
                    cur.execute("ROLLBACK;")
                raise

    def grant_credits_from_webhook(
        self,
        raw_body: bytes,
        signature_header: str,
        webhook_secret: Optional[str] = None,
        *,
        default_credits: int = 100,
        sku_credits_map: Optional[Dict[str, int]] = None,
        cred_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Verify Creem HMAC-SHA256 `creem-signature` and idempotently grant credits."""
        secret = webhook_secret
        if secret is None:
            cfg = load_payment_config(cred_path=cred_path, require_cred_file=False)
            secret = cfg.creem_webhook_secret

        if not verify_creem_signature(raw_body, signature_header, secret):
            raise BillingComplianceError("Invalid creem-signature webhook digest.")

        payload = json.loads(raw_body.decode("utf-8"))
        event_id = str(payload.get("id") or payload.get("event_id") or "").strip()
        if not event_id:
            event_id = "evt_" + hashlib.sha256(raw_body).hexdigest()[:24]

        event_type = str(
            payload.get("eventType") or payload.get("event_type") or payload.get("type") or "unknown"
        ).strip()
        obj = payload.get("object") or payload.get("data") or {}
        if not isinstance(obj, dict):
            obj = {}
        meta = obj.get("metadata") or payload.get("metadata") or {}
        if not isinstance(meta, dict):
            meta = {}

        customer = obj.get("customer") or {}
        if not isinstance(customer, dict):
            customer = {}
        payer_email = str(customer.get("email") or obj.get("customer_email") or "")
        payer_hash = hash_identity(payer_email) if payer_email else "acct_unknown"

        raw_account = str(
            meta.get("account_id")
            or meta.get("project_id")
            or obj.get("external_id")
            or payer_hash
        ).strip()
        account_id = hash_identity(raw_account)

        order = obj.get("order") or {}
        if not isinstance(order, dict):
            order = {}
        amount_cents = order.get("amount") or obj.get("amount") or 0
        currency = str(order.get("currency") or obj.get("currency") or "USD").upper()
        sku_id = str(meta.get("sku_id") or obj.get("product_id") or "default").strip()

        credits_to_grant = 0
        if event_type in GRANTABLE_WEBHOOK_EVENTS:
            if meta.get("credits") is not None:
                credits_to_grant = max(0, int(meta["credits"]))
            elif sku_credits_map and sku_id in sku_credits_map:
                credits_to_grant = max(0, int(sku_credits_map[sku_id]))
            else:
                credits_to_grant = max(0, int(default_credits))

        plan_tier = "pro_monthly" if "pro" in sku_id.lower() else "prepaid"
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.cursor()
            self._execute_with_retry("BEGIN IMMEDIATE;")
            try:
                existing = cur.execute(
                    "SELECT event_id, account_id, credits_granted FROM webhook_events WHERE event_id = ?",
                    (event_id,),
                ).fetchone()
                if existing is not None:
                    bal = cur.execute(
                        "SELECT credits_balance FROM accounts WHERE account_id = ?",
                        (existing["account_id"],),
                    ).fetchone()
                    cur.execute("COMMIT;")
                    return {
                        "ok": True,
                        "idempotent_replay": True,
                        "granted": False,
                        "event_id": event_id,
                        "event_type": event_type,
                        "account_id": existing["account_id"],
                        "credits_added": 0,
                        "credits_balance": int(bal["credits_balance"]) if bal else 0,
                    }

                cur.execute(
                    """
                    INSERT INTO webhook_events (
                        event_id, event_type, account_id, sku_id, credits_granted,
                        amount_cents, currency, payer_hash, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        event_type,
                        account_id,
                        sku_id,
                        credits_to_grant,
                        int(amount_cents) if isinstance(amount_cents, (int, float)) else 0,
                        currency,
                        payer_hash,
                        now,
                    ),
                )

                if credits_to_grant > 0:
                    cur.execute(
                        """
                        INSERT INTO accounts (
                            account_id, credits_balance, free_trial_claimed, plan_tier, created_at_utc, updated_at_utc
                        ) VALUES (?, ?, 0, ?, ?, ?)
                        ON CONFLICT(account_id) DO UPDATE SET
                            credits_balance = accounts.credits_balance + excluded.credits_balance,
                            plan_tier = excluded.plan_tier,
                            updated_at_utc = excluded.updated_at_utc
                        """,
                        (account_id, credits_to_grant, plan_tier, now, now),
                    )
                    row = cur.execute(
                        "SELECT credits_balance FROM accounts WHERE account_id = ?",
                        (account_id,),
                    ).fetchone()
                    new_bal = int(row["credits_balance"])
                    cur.execute(
                        """
                        INSERT INTO credit_transactions (
                            idem_key, account_id, delta, reason, balance_after, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"wh:{event_id}",
                            account_id,
                            credits_to_grant,
                            f"webhook:{event_type}:{sku_id}",
                            new_bal,
                            now,
                        ),
                    )
                else:
                    row = cur.execute(
                        "SELECT credits_balance FROM accounts WHERE account_id = ?",
                        (account_id,),
                    ).fetchone()
                    new_bal = int(row["credits_balance"]) if row else 0

                cur.execute("COMMIT;")
                return {
                    "ok": True,
                    "idempotent_replay": False,
                    "granted": credits_to_grant > 0,
                    "event_id": event_id,
                    "event_type": event_type,
                    "account_id": account_id,
                    "sku_id": sku_id,
                    "credits_added": credits_to_grant,
                    "credits_balance": new_bal,
                }
            except Exception:
                if self._conn.in_transaction:
                    cur.execute("ROLLBACK;")
                raise

    def deduct_credit(
        self,
        account_id: str,
        amount: int = 1,
        *,
        reason: str = "analysis_run",
        idem_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Atomically deduct credits with idempotency support."""
        if amount <= 0:
            raise ValueError("Deduction amount must be positive.")
        clean_acct = hash_identity(account_id)
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.cursor()
            self._execute_with_retry("BEGIN IMMEDIATE;")
            try:
                if idem_key:
                    prev = cur.execute(
                        "SELECT tx_id, account_id, delta, balance_after FROM credit_transactions WHERE idem_key = ?",
                        (idem_key,),
                    ).fetchone()
                    if prev is not None:
                        cur.execute("COMMIT;")
                        return {
                            "ok": True,
                            "idempotent_replay": True,
                            "account_id": prev["account_id"],
                            "deducted": 0,
                            "credits_balance": int(prev["balance_after"]),
                            "tx_id": int(prev["tx_id"]),
                        }

                row = cur.execute(
                    "SELECT credits_balance FROM accounts WHERE account_id = ?",
                    (clean_acct,),
                ).fetchone()
                bal = int(row["credits_balance"]) if row else 0
                if bal < amount:
                    cur.execute("ROLLBACK;")
                    raise InsufficientCreditsError(
                        f"Account {clean_acct} has {bal} credits; requires {amount}."
                    )

                new_bal = bal - amount
                cur.execute(
                    "UPDATE accounts SET credits_balance = ?, updated_at_utc = ? WHERE account_id = ?",
                    (new_bal, now, clean_acct),
                )
                cur.execute(
                    """
                    INSERT INTO credit_transactions (
                        idem_key, account_id, delta, reason, balance_after, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (idem_key, clean_acct, -amount, reason, new_bal, now),
                )
                tx_id = cur.lastrowid
                cur.execute("COMMIT;")
                return {
                    "ok": True,
                    "idempotent_replay": False,
                    "account_id": clean_acct,
                    "deducted": amount,
                    "credits_balance": new_bal,
                    "tx_id": int(tx_id) if tx_id is not None else 0,
                }
            except Exception:
                if self._conn.in_transaction:
                    cur.execute("ROLLBACK;")
                raise
