"""Command-line interface for G20-17 MarginRadar (`python3 -m src.cli`)."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence

from .billing import (
    CreditLedger,
    CreemClient,
    DEFAULT_CRED_PATH,
    DEFAULT_LEDGER_DB_PATH,
    create_checkout_session,
    hash_identity,
    load_catalog_skus,
    load_payment_config,
    sync_catalog_to_creem,
    verify_creem_signature,
)
from .margin_engine import analyze_product
from .product_intel import cluster_review_defects
from .tariff_engine import (
    DEFAULT_CACHE_DB,
    VerifiedCache,
    compare_tariff_routes,
    lookup_uk_tariff,
    lookup_usitc_hts,
)


def _load_json_arg(raw: str) -> Any:
    cand = Path(raw)
    if cand.exists() and cand.is_file():
        return json.loads(cand.read_text(encoding="utf-8"))
    return json.loads(raw)


def run_billing_doctor(cred_path: Path = DEFAULT_CRED_PATH) -> Dict[str, Any]:
    """Verify Creem config/live list, 3-SKU dry-run checkouts, HMAC signatures, free trial & SQLite WAL ledger."""
    cfg = load_payment_config(cred_path=cred_path, require_cred_file=False)
    creem_live_ok: Optional[bool] = None
    remote_products_count: Optional[int] = None
    creem_error: Optional[str] = None

    if cfg.has_creem_key:
        try:
            client = CreemClient(api_key=cfg.creem_api_key, mode=cfg.creem_mode)
            listed = client.list_products(page_number=1, page_size=50, dry_run=False)
            creem_live_ok = True
            remote_products_count = len(listed.get("items") or [])
        except Exception as exc:  # noqa: BLE001
            creem_live_ok = False
            creem_error = str(exc)[:240]

    catalog_skus = load_catalog_skus()
    dry_checkouts: List[Dict[str, Any]] = []
    for sku in catalog_skus:
        sid = str(sku.get("sku_id") or "")
        if not sid:
            continue
        chk = create_checkout_session(
            sku_id=sid,
            customer_email="doctor@marginradar.example",
            cred_path=cred_path,
            dry_run=True,
        )
        dry_checkouts.append(
            {
                "sku_id": sid,
                "price_cents": chk["price_cents"],
                "billing_type": chk["billing_type"],
                "billing_period": chk["billing_period"],
                "credits": chk["credits"],
                "ok": chk["ok"],
                "checkout_url": chk["checkout_url"],
            }
        )

    with CreditLedger(":memory:") as ledger:
        wh_secret = "whsec_marginradar_doctor"
        trial1 = ledger.claim_free_trial("doctor@marginradar.example")
        trial2 = ledger.claim_free_trial("doctor@marginradar.example")
        evt_body = json.dumps(
            {
                "id": "evt_mr_doc_1",
                "eventType": "checkout.completed",
                "object": {
                    "metadata": {
                        "account_id": trial1["account_id"],
                        "sku_id": "sku_marginradar_pack_100",
                        "credits": 100,
                    },
                    "order": {"amount": 2900, "currency": "USD"},
                },
            }
        ).encode("utf-8")
        sig = hmac.new(wh_secret.encode("utf-8"), evt_body, hashlib.sha256).hexdigest()
        sig_ok = verify_creem_signature(evt_body, sig, wh_secret) and (
            not verify_creem_signature(evt_body, "invalid_sig", wh_secret)
        )
        g1 = ledger.grant_credits_from_webhook(evt_body, sig, webhook_secret=wh_secret)
        g2 = ledger.grant_credits_from_webhook(evt_body, sig, webhook_secret=wh_secret)
        d1 = ledger.deduct_credit(trial1["account_id"], 1, idem_key="mr_doc_run_1")
        d2 = ledger.deduct_credit(trial1["account_id"], 1, idem_key="mr_doc_run_1")
        ledger_ok = (
            trial1["granted"]
            and trial1["credits_balance"] == 1
            and trial2["already_claimed"]
            and sig_ok
            and g1["granted"]
            and g1["credits_balance"] == 101
            and g2["idempotent_replay"]
            and d1["credits_balance"] == 100
            and d2["idempotent_replay"]
        )

    return {
        "ok": bool(ledger_ok and len(dry_checkouts) == 3 and (creem_live_ok is not False)),
        "cred_exists": cred_path.exists(),
        "billing": cfg.redacted_status(),
        "creem_live_ok": creem_live_ok,
        "remote_products_count": remote_products_count,
        "creem_error": creem_error,
        "catalog_sku_count": len(dry_checkouts),
        "dry_run_checkouts": dry_checkouts,
        "ledger_e2e_ok": ledger_ok,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m src.cli",
        description="G20-17 MarginRadar — 2026 Cross-Border Tariff, Landed Cost & Sourcing CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_an = sub.add_parser("analyze-product", help="Run full MarginRadar product analysis.")
    p_an.add_argument("--query", default="", help="Product keyword, Amazon URL/ASIN, or Shopify URL")
    p_an.add_argument("--preset", default="", help="Preset ID (e.g. gan_charger_65w, insulated_tumbler_40oz)")
    p_an.add_argument("--hts-code", default=None, help="Explicit HTS code override")
    p_an.add_argument("--retail-price", type=float, default=None, help="Target retail price USD")
    p_an.add_argument("--fob", type=float, default=None, help="China baseline FOB USD")
    p_an.add_argument("--weight-kg", type=float, default=None, help="Unit weight in kg")
    p_an.add_argument("--order-qty", type=int, default=1000, help="Order batch quantity")
    p_an.add_argument("--monthly-units", type=int, default=None, help="Monthly unit sales")
    p_an.add_argument("--dest", default="US", help="Destination market (US, EU, UK, CA, AU)")
    p_an.add_argument("--offline", action="store_true", help="Disable live upstream API lookups")

    p_rt = sub.add_parser("compare-tariff-routes", help="Compare 6+ multi-origin landed-cost routes.")
    p_rt.add_argument("--fob", type=float, required=True, help="China baseline FOB USD")
    p_rt.add_argument("--retail-price", type=float, required=True, help="Target retail price USD")
    p_rt.add_argument("--hts-code", required=True, help="HTS code (e.g. 8504.40.95)")
    p_rt.add_argument("--mfn-rate", type=float, default=0.035, help="Base MFN rate decimal")
    p_rt.add_argument("--weight-kg", type=float, default=0.35, help="Unit weight in kg")
    p_rt.add_argument("--order-qty", type=int, default=1000, help="Order batch quantity")
    p_rt.add_argument("--monthly-units", type=int, default=500, help="Monthly unit sales")
    p_rt.add_argument("--dest", default="US", help="Destination country")

    p_hts = sub.add_parser("lookup-hts", help="Live USITC HTS & optional UK Trade Tariff lookup.")
    p_hts.add_argument("--query", required=True, help="HTS prefix or product keyword")
    p_hts.add_argument("--include-uk", action="store_true", help="Also query UK Trade Tariff API v2")
    p_hts.add_argument("--limit", type=int, default=8, help="Max rows")
    p_hts.add_argument("--offline", action="store_true", help="Disable live upstream API")

    p_rev = sub.add_parser("extract-review-gaps", help="Cluster 1-to-3-star reviews into 10 defect buckets.")
    p_rev.add_argument("--reviews-json", required=True, help="Inline JSON array or path to JSON file")
    p_rev.add_argument("--title", default="", help="Product title for RFQ brief")

    sub.add_parser("catalog", help="Show the 3 MarginRadar billing SKUs.")

    p_cred = sub.add_parser("credits", help="Check credit balance for email or account_id.")
    p_cred.add_argument("--email", default="", help="Buyer email (hashed locally)")
    p_cred.add_argument("--account-id", default="", help="Hashed account_id")
    p_cred.add_argument("--db-path", default=str(DEFAULT_LEDGER_DB_PATH), help="SQLite ledger path")

    p_chk = sub.add_parser("checkout", help="Create a Creem checkout session for a SKU.")
    p_chk.add_argument("--sku-id", required=True, help="SKU ID")
    p_chk.add_argument("--email", default="", help="Customer email")
    p_chk.add_argument("--account-id", default="", help="Optional account_id")
    p_chk.add_argument("--execute", action="store_true", help="Call live Creem API when configured")

    p_sync = sub.add_parser("sync-catalog", help="Validate or sync 3 SKUs with Creem API v1.")
    p_sync.add_argument("--execute", action="store_true", help="Execute live Creem product sync")

    p_doc = sub.add_parser("billing-doctor", help="Run billing health & E2E ledger verification.")
    p_doc.add_argument("--cred-path", default=str(DEFAULT_CRED_PATH), help="Path to 0600 payment.json")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        return _dispatch_cli(args)
    except Exception as exc:  # noqa: BLE001
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_code": "CLI_EXECUTION_ERROR",
                    "error": str(exc),
                    "user_message": f"MarginRadar CLI command '{args.command}' failed.",
                    "recovery_hint": "Verify inputs with `python3 -m src.cli --help` or pass `--offline` for local deterministic runs.",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 1


def _dispatch_cli(args: argparse.Namespace) -> int:

    if args.command == "analyze-product":
        with VerifiedCache(DEFAULT_CACHE_DB) as cache:
            report = analyze_product(
                query=args.query,
                preset=args.preset,
                hts_code=args.hts_code,
                retail_price_usd=args.retail_price,
                fob_usd=args.fob,
                unit_weight_kg=args.weight_kg,
                order_qty=args.order_qty,
                monthly_units=args.monthly_units,
                destination_country=args.dest,
                cache=cache,
                allow_live=not args.offline,
            )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report.get("ok") else 1

    if args.command == "compare-tariff-routes":
        res = compare_tariff_routes(
            fob_usd=args.fob,
            retail_price_usd=args.retail_price,
            hts_code=args.hts_code,
            mfn_rate=args.mfn_rate,
            unit_weight_kg=args.weight_kg,
            order_qty=args.order_qty,
            monthly_units=args.monthly_units,
            destination_country=args.dest,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if args.command == "lookup-hts":
        with VerifiedCache(DEFAULT_CACHE_DB) as cache:
            usitc = lookup_usitc_hts(
                args.query, cache=cache, limit=args.limit, allow_live=not args.offline
            )
            out: Dict[str, Any] = {"ok": bool(usitc.get("ok")), "usitc": usitc}
            if args.include_uk:
                out["uk_tariff"] = lookup_uk_tariff(
                    args.query, cache=cache, limit=args.limit, allow_live=not args.offline
                )
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0 if out["ok"] else 1

    if args.command == "extract-review-gaps":
        reviews = _load_json_arg(args.reviews_json)
        res = cluster_review_defects(reviews, product_title=args.title)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if args.command == "catalog":
        skus = load_catalog_skus()
        print(json.dumps({"ok": True, "count": len(skus), "skus": skus}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "credits":
        acct = hash_identity(args.account_id or args.email)
        with CreditLedger(args.db_path) as ledger:
            bal = ledger.get_balance(acct)
        print(json.dumps({"ok": True, **bal}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "checkout":
        res = create_checkout_session(
            sku_id=args.sku_id,
            account_id=args.account_id,
            customer_email=args.email,
            dry_run=(not args.execute) if args.execute else None,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "sync-catalog":
        res = sync_catalog_to_creem(execute=bool(args.execute))
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if args.command == "billing-doctor":
        out = run_billing_doctor(cred_path=Path(args.cred_path))
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0 if out["ok"] else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
