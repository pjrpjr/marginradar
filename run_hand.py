#!/usr/bin/env python3
"""Causal Bazaar Edge Hand entrypoint for G20-17 MarginRadar (loop_17).

Pure Python 3.15 standard library only.
Supports actions:
  analyze-product | compare-tariff-routes | lookup-hts | extract-review-gaps |
  catalog | credits | checkout | billing-doctor | self-test
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import pathlib
import sys
from typing import Any, Dict, Optional

BASE_DIR = pathlib.Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.billing import (  # noqa: E402
    CreditLedger,
    create_checkout_session,
    hash_identity,
    load_catalog_skus,
    verify_creem_signature,
)
from src.cli import run_billing_doctor  # noqa: E402
from src.margin_engine import analyze_product  # noqa: E402
from src.mcp_handler import handle_mcp_request  # noqa: E402
from src.product_intel import cluster_review_defects  # noqa: E402
from src.tariff_engine import (  # noqa: E402
    DEFAULT_CACHE_DB,
    VerifiedCache,
    compare_tariff_routes,
    lookup_uk_tariff,
    lookup_usitc_hts,
)


def _load_input_payload(args: argparse.Namespace) -> Dict[str, Any]:
    if args.input_json:
        return json.loads(args.input_json)
    if args.input_file:
        return json.loads(pathlib.Path(args.input_file).read_text(encoding="utf-8"))
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            return json.loads(raw)
    return {}


def _run_self_test(db_path: str) -> Dict[str, Any]:
    """Deterministic offline self-test covering tariff routes, FBA/DTC margins, review clustering, MCP, and billing."""
    with VerifiedCache(":memory:") as cache:
        report = analyze_product(
            preset="gan_charger_65w",
            order_qty=1000,
            monthly_units=900,
            cache=cache,
            allow_live=False,
        )
        # Verify verified-cache rejects errors and stores verified payloads cleanly
        rejected_err = cache.put_verified(
            "usitc_hts", "bad", {"ok": False, "error": "boom"}, source_url="https://hts.usitc.gov"
        )
        stored_ok = cache.put_verified(
            "usitc_hts", "8504.40", {"rows": [{"htsno": "8504.40.95"}]}, source_url="https://hts.usitc.gov"
        )
        cached_hit = cache.get("usitc_hts", "8504.40")

        mcp_init = handle_mcp_request(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, cache=cache
        )
        mcp_tools = handle_mcp_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, cache=cache
        )
        mcp_call = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "analyze_product",
                    "arguments": {"preset": "insulated_tumbler_40oz", "allow_live": False},
                },
            },
            cache=cache,
        )

    routes = report["tariff_routes"]["routes"]
    route_ids = {r["route_id"] for r in routes}
    mx_usmca = next(r for r in routes if r["route_id"] == "MX-Truck-USMCA")
    cn_lcl = next(r for r in routes if r["route_id"] == "CN-Sea-LCL")

    skus = load_catalog_skus()
    sku_ids = {s.get("sku_id") for s in skus}

    with CreditLedger(db_path) as ledger:
        secret = "whsec_marginradar_selftest"
        t1 = ledger.claim_free_trial("selftest@marginradar.example")
        t2 = ledger.claim_free_trial("selftest@marginradar.example")
        evt = json.dumps(
            {
                "id": "evt_mr_st_1",
                "eventType": "checkout.completed",
                "object": {
                    "metadata": {
                        "account_id": t1["account_id"],
                        "sku_id": "sku_marginradar_pack_100",
                        "credits": 100,
                    },
                    "order": {"amount": 2900, "currency": "USD"},
                },
            }
        ).encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), evt, hashlib.sha256).hexdigest()
        g1 = ledger.grant_credits_from_webhook(evt, sig, webhook_secret=secret)
        g2 = ledger.grant_credits_from_webhook(evt, sig, webhook_secret=secret)
        d1 = ledger.deduct_credit(t1["account_id"], 1, idem_key="st_deduct_1")
        d2 = ledger.deduct_credit(t1["account_id"], 1, idem_key="st_deduct_1")
        sig_valid = verify_creem_signature(evt, sig, secret) and not verify_creem_signature(evt, "wrong", secret)

    checks = {
        "routes_ge_6": len(routes) >= 6,
        "core_routes_present": {"CN-Sea-LCL", "CN-Sea-FCL", "CN-Air-DDP", "VN-Sea-LCL", "MX-Truck-USMCA", "IN-Sea-LCL", "TH-Sea-LCL"}.issubset(route_ids),
        "mx_usmca_zero_duty_and_mpf": mx_usmca["duty_breakdown"]["total_duty_usd"] == 0.0 and mx_usmca["duty_breakdown"]["mpf_usd"] == 0.0,
        "cn_sec301_and_sec321_present": cn_lcl["duty_breakdown"]["section_301_rate_pct"] == 25.0 and bool(cn_lcl["section_321_cn_hk_warning"]),
        "stress_test_3_shocks": len(report["tariff_shock_stress_test"]) == 3,
        "review_buckets_10": report["review_defect_intelligence"]["bucket_taxonomy_size"] == 10 and report["review_defect_intelligence"]["active_bucket_count"] >= 3,
        "radar_score_and_attestation": 0 <= int(report["radar_score"]) <= 100 and len(report["attestation_sha256"]) == 64,
        "verified_cache_invariants": (not rejected_err) and stored_ok and (cached_hit is not None and cached_hit["cache_hit"]),
        "three_skus_loaded": {"sku_marginradar_pack_100", "sku_marginradar_seller_pro_89", "sku_marginradar_agency_1000"}.issubset(sku_ids),
        "free_trial_once": t1["granted"] and t1["credits_balance"] == 1 and t2["already_claimed"],
        "billing_webhook_idempotent": sig_valid and g1["credits_balance"] == 101 and g2["idempotent_replay"],
        "billing_deduct_idempotent": d1["credits_balance"] == 100 and d2["idempotent_replay"],
        "mcp_jsonrpc_ok": (
            "result" in mcp_init
            and len(mcp_tools["result"]["tools"]) >= 5
            and not mcp_call["result"]["isError"]
        ),
    }

    return {
        "all_assertions_passed": all(checks.values()),
        "checks": checks,
        "sample_radar_score": report["radar_score"],
        "sample_verdict": report["verdict"],
        "sample_best_route": report["tariff_routes"]["best_overall_route"]["route_id"],
        "sample_attestation_sha256": report["attestation_sha256"],
    }


def execute_hand(
    action: str,
    payload: Optional[Dict[str, Any]] = None,
    *,
    db_path: str = ":memory:",
    cache_db_path: str = str(DEFAULT_CACHE_DB),
) -> Dict[str, Any]:
    """Execute one MarginRadar Edge Hand action and return structured JSON output."""
    req = payload or {}

    if action == "self-test":
        res = _run_self_test(db_path)
        return {"ok": bool(res["all_assertions_passed"]), "action": action, "result": res}

    if action == "catalog":
        skus = load_catalog_skus()
        return {"ok": True, "action": action, "result": {"count": len(skus), "skus": skus}}

    if action == "credits":
        acct = hash_identity(str(req.get("account_id") or req.get("customer_email") or req.get("email") or ""))
        with CreditLedger(db_path) as ledger:
            bal = ledger.get_balance(acct)
        return {"ok": True, "action": action, "result": bal}

    if action == "checkout":
        res = create_checkout_session(
            sku_id=str(req.get("sku_id") or "sku_marginradar_pack_100"),
            account_id=str(req.get("account_id") or ""),
            customer_email=str(req.get("customer_email") or req.get("email") or ""),
            success_url=req.get("success_url"),
            dry_run=req.get("dry_run"),
        )
        return {"ok": True, "action": action, "result": res}

    if action == "billing-doctor":
        out = run_billing_doctor()
        return {"ok": bool(out["ok"]), "action": action, "result": out}

    if action == "lookup-hts":
        q = str(req.get("query") or req.get("q") or req.get("hts_code") or "8504.40").strip()
        allow_live = bool(req.get("allow_live", True))
        limit = int(req.get("limit") or 10)
        with VerifiedCache(cache_db_path) as cache:
            usitc = lookup_usitc_hts(q, cache=cache, allow_live=allow_live, limit=limit)
            out: Dict[str, Any] = {"usitc": usitc}
            if bool(req.get("include_uk", False)):
                out["uk_tariff"] = lookup_uk_tariff(q, cache=cache, allow_live=allow_live, limit=limit)
        return {"ok": bool(usitc.get("ok")), "action": action, "result": out}

    if action == "compare-tariff-routes":
        weight_kg = (
            float(req["unit_weight_kg"])
            if req.get("unit_weight_kg") is not None
            else (
                round(float(req["weight_lb"]) * 0.45359237, 4)
                if req.get("weight_lb") is not None
                else 0.35
            )
        )
        res = compare_tariff_routes(
            fob_usd=float(req.get("fob_usd") or 7.40),
            retail_price_usd=float(req.get("retail_price_usd") or 34.99),
            hts_code=str(req.get("hts_code") or req.get("hts_hint") or "8504.40.95"),
            mfn_rate=float(req.get("mfn_rate") if req.get("mfn_rate") is not None else 0.035),
            unit_weight_kg=weight_kg,
            order_qty=int(req.get("order_qty") or 1000),
            monthly_units=int(req.get("monthly_units") or 500),
            destination_country=str(req.get("destination_country") or "US"),
        )
        return {"ok": bool(res.get("ok")), "action": action, "result": res}

    if action == "extract-review-gaps":
        res = cluster_review_defects(
            req.get("reviews") or [],
            product_title=str(req.get("product_title") or req.get("title") or ""),
        )
        return {"ok": bool(res.get("ok")), "action": action, "result": res}

    if action == "analyze-product":
        weight_kg = (
            float(req["unit_weight_kg"])
            if req.get("unit_weight_kg") is not None
            else (
                round(float(req["weight_lb"]) * 0.45359237, 4)
                if req.get("weight_lb") is not None
                else None
            )
        )
        with VerifiedCache(cache_db_path) as cache:
            report = analyze_product(
                query=str(req.get("query") or ""),
                url=str(req.get("url") or ""),
                asin=str(req.get("asin") or ""),
                preset=str(req.get("preset") or ("gan_charger_65w" if not req else "")),
                title=str(req.get("title") or ""),
                category=str(req.get("category") or ""),
                retail_price_usd=req.get("retail_price_usd"),
                fob_usd=req.get("fob_usd"),
                unit_weight_kg=weight_kg,
                dimensions_in=req.get("dimensions_in"),
                order_qty=int(req.get("order_qty") or 1000),
                monthly_units=req.get("monthly_units"),
                destination_country=str(req.get("destination_country") or "US"),
                hts_code=req.get("hts_code") or req.get("hts_hint"),
                tacos_pct=float(req.get("tacos_pct") or 15.0),
                return_rate_pct=float(req.get("return_rate_pct") or 5.0),
                peak_fourth_quarter=bool(req.get("peak_fourth_quarter", False)),
                reviews=req.get("reviews"),
                bazaar_payload=req.get("bazaar_payload"),
                cache=cache,
                allow_live=bool(req.get("allow_live", True)),
            )
        return {"ok": bool(report.get("ok")), "action": action, "result": report}

    return {"ok": False, "action": action, "result": {"error": f"Unknown action {action!r}"}}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="MarginRadar G20-17 Edge Hand")
    parser.add_argument(
        "--action",
        default=None,
        choices=[
            "analyze-product",
            "compare-tariff-routes",
            "lookup-hts",
            "extract-review-gaps",
            "catalog",
            "credits",
            "checkout",
            "billing-doctor",
            "self-test",
        ],
        help="Edge Hand action",
    )
    parser.add_argument("--input-json", default=None, help="Inline JSON request payload")
    parser.add_argument("--input-file", default=None, help="Path to JSON request payload")
    parser.add_argument("--db-path", default=":memory:", help="Optional SQLite WAL ledger path")
    parser.add_argument("--cache-db-path", default=str(DEFAULT_CACHE_DB), help="SQLite verified cache path")
    args = parser.parse_args(argv)

    payload = _load_input_payload(args)
    action = args.action or str(payload.get("action") or "self-test")
    output = execute_hand(
        action,
        payload,
        db_path=args.db_path,
        cache_db_path=args.cache_db_path,
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
