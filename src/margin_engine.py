"""2026 Cross-Border Unit Economics, Amazon FBA / DTC / TikTok Shop Fees, Stress Test & Radar Score.

Pure Python 3.15 stdlib only:
- 2026 Amazon US FBA fee engine: dimensional weight (`L*W*H / 139`), size tiers, referral fees (8%-17%),
  monthly storage ($0.78/cu ft) + fourth-quarter peak storage ($2.40/cu ft), PPC/TACoS, returns reserve.
- Shopify DTC and TikTok Shop side-by-side unit economics.
- Break-even retail price, break-even ACoS, contribution margin, ROI %.
- +10% / +25% / +50% incremental tariff shock stress test.
- 0-100 deterministic Radar Score, Verdict (`GO_LAUNCH` / `SWITCH_ORIGIN` / `NEGOTIATE_FOB` / `PASS_MARGIN_TRAP`),
  and canonical `attestation_sha256`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .product_intel import cluster_review_defects, resolve_product_input
from .tariff_engine import (
    VerifiedCache,
    compare_tariff_routes,
    fetch_fx_rates,
    lookup_usitc_hts,
    match_keyword_bridge,
)

DISCLAIMER_TEXT = (
    "MarginRadar provides deterministic engineering landed-cost, 2026 tariff estimation, "
    "and unit-economics modeling tooling. It does not provide licensed customs brokerage, "
    "CPA services, or legal/tax advice."
)

CATEGORY_REFERRAL_FEES: Dict[str, float] = {
    "consumer_electronics": 0.08,
    "computers": 0.08,
    "cell_phone_accessories": 0.15,
    "home_kitchen": 0.15,
    "pet_supplies": 0.15,
    "sports_outdoors": 0.15,
    "toys_games": 0.15,
    "office_products": 0.15,
    "luggage_bags": 0.15,
    "furniture": 0.15,
    "footwear": 0.15,
    "beauty_personal_care": 0.15,
    "apparel": 0.17,
}


def calculate_fba_fees(
    *,
    retail_price_usd: float,
    unit_weight_kg: float,
    dimensions_in: Tuple[float, float, float],
    category: str = "home_kitchen",
    storage_months: float = 2.0,
    peak_fourth_quarter: bool = False,
    tacos_pct: float = 15.0,
    return_rate_pct: float = 5.0,
) -> Dict[str, Any]:
    """Calculate 2026 US Amazon FBA dimensional weight, size tier, fulfillment, referral & storage fees."""
    price = max(1.0, float(retail_price_usd))
    l_in, w_in, h_in = sorted([max(0.5, float(d)) for d in dimensions_in], reverse=True)
    actual_lb = max(0.05, float(unit_weight_kg) * 2.20462262)
    dim_lb = (l_in * w_in * h_in) / 139.0
    girth_plus_len = l_in + 2.0 * (w_in + h_in)
    cubic_feet = (l_in * w_in * h_in) / 1728.0

    # 2026 US FBA size tier classification
    if l_in <= 15.0 and w_in <= 12.0 and h_in <= 0.75 and actual_lb <= 1.0:
        size_tier = "small_standard"
        billable_lb = actual_lb
        oz = math.ceil(billable_lb * 16.0)
        if oz <= 4:
            fulfillment_fee = 3.22
        elif oz <= 8:
            fulfillment_fee = 3.40
        elif oz <= 12:
            fulfillment_fee = 3.58
        else:
            fulfillment_fee = 3.77
    elif l_in <= 18.0 and w_in <= 14.0 and h_in <= 8.0 and max(actual_lb, dim_lb) <= 20.0:
        size_tier = "large_standard"
        billable_lb = max(actual_lb, dim_lb)
        if billable_lb <= 0.5:
            fulfillment_fee = 3.86
        elif billable_lb <= 1.0:
            fulfillment_fee = 4.55
        elif billable_lb <= 2.0:
            fulfillment_fee = 5.65
        elif billable_lb <= 3.0:
            fulfillment_fee = 6.32
        else:
            extra_quarter_lbs = math.ceil((billable_lb - 3.0) * 4.0)
            fulfillment_fee = 6.32 + (extra_quarter_lbs * 0.08)
    elif l_in <= 59.0 and w_in <= 33.0 and h_in <= 33.0 and girth_plus_len <= 130.0 and max(actual_lb, dim_lb) <= 50.0:
        size_tier = "large_bulky"
        billable_lb = max(actual_lb, dim_lb)
        fulfillment_fee = 9.61 + max(0.0, math.ceil(billable_lb - 1.0)) * 0.38
    else:
        size_tier = "extra_large"
        billable_lb = max(actual_lb, dim_lb)
        fulfillment_fee = 26.33 + max(0.0, math.ceil(billable_lb - 1.0)) * 0.42

    # Low-price FBA discount ($0.77 off under $10)
    if price < 10.0:
        fulfillment_fee = max(2.25, fulfillment_fee - 0.77)

    # Referral fee (8%-17%, with 8% sub-tier for beauty under $10, min $0.30)
    cat_key = (category or "home_kitchen").strip().lower()
    ref_rate = CATEGORY_REFERRAL_FEES.get(cat_key, 0.15)
    if cat_key == "beauty_personal_care" and price <= 10.0:
        ref_rate = 0.08
    referral_fee = max(0.30, price * ref_rate)

    # Monthly storage: $0.78/cu ft (Jan-Sep) and $2.40/cu ft (fourth-quarter peak Oct-Dec).
    standard_storage_rate = 0.78
    fourth_quarter_storage_rate = 2.40
    blended_monthly_rate = (9.0 * standard_storage_rate + 3.0 * fourth_quarter_storage_rate) / 12.0
    applied_monthly_rate = fourth_quarter_storage_rate if peak_fourth_quarter else blended_monthly_rate
    storage_fee = cubic_feet * applied_monthly_rate * max(0.5, float(storage_months))
    fourth_quarter_peak_storage_fee = cubic_feet * fourth_quarter_storage_rate * max(0.5, float(storage_months))

    # PPC / TACoS and returns reserve (return processing + unsellable loss ~45% of price + FBA fee on returned fraction)
    ppc_fee = price * (max(0.0, float(tacos_pct)) / 100.0)
    ret_frac = max(0.0, float(return_rate_pct)) / 100.0
    returns_reserve = ret_frac * (price * 0.35 + fulfillment_fee * 0.65)

    total_fba_channel_cost = fulfillment_fee + referral_fee + storage_fee + ppc_fee + returns_reserve

    return {
        "channel": "amazon_fba",
        "size_tier": size_tier,
        "actual_weight_lb": round(actual_lb, 3),
        "dimensional_weight_lb": round(dim_lb, 3),
        "billable_weight_lb": round(billable_lb, 3),
        "cubic_feet": round(cubic_feet, 4),
        "referral_rate_pct": round(ref_rate * 100.0, 2),
        "referral_fee_usd": round(referral_fee, 2),
        "fulfillment_fee_usd": round(fulfillment_fee, 2),
        "storage_fee_usd": round(storage_fee, 2),
        "fourth_quarter_peak_storage_usd": round(fourth_quarter_peak_storage_fee, 2),
        "storage_mode": "fourth_quarter_peak" if peak_fourth_quarter else "annualized_blended",
        "ppc_tacos_pct": round(float(tacos_pct), 2),
        "ppc_cost_usd": round(ppc_fee, 2),
        "return_rate_pct": round(float(return_rate_pct), 2),
        "returns_reserve_usd": round(returns_reserve, 2),
        "total_channel_cost_usd": round(total_fba_channel_cost, 2),
    }


def calculate_channel_economics(
    *,
    retail_price_usd: float,
    landed_cost_usd: float,
    unit_weight_kg: float,
    dimensions_in: Tuple[float, float, float],
    category: str = "home_kitchen",
    tacos_pct: float = 15.0,
    return_rate_pct: float = 5.0,
    peak_fourth_quarter: bool = False,
) -> Dict[str, Any]:
    """Compare Amazon FBA, Shopify DTC, and TikTok Shop unit economics side by side."""
    price = max(1.0, float(retail_price_usd))
    landed = max(0.10, float(landed_cost_usd))

    fba = calculate_fba_fees(
        retail_price_usd=price,
        unit_weight_kg=unit_weight_kg,
        dimensions_in=dimensions_in,
        category=category,
        peak_fourth_quarter=peak_fourth_quarter,
        tacos_pct=tacos_pct,
        return_rate_pct=return_rate_pct,
    )
    fba_net_profit = round(price - landed - fba["total_channel_cost_usd"], 2)
    fba_margin_pct = round((fba_net_profit / price) * 100.0, 2)
    fba_roi_pct = round((fba_net_profit / landed) * 100.0, 1)

    # Break-even ACoS on Amazon FBA = pre-ad contribution margin %
    fba_pre_ad_profit = price - landed - (fba["total_channel_cost_usd"] - fba["ppc_cost_usd"])
    fba_breakeven_acos_pct = round(max(0.0, (fba_pre_ad_profit / price) * 100.0), 2)

    # Break-even retail price solving P * (1 - ref - tacos - 0.35*ret) = landed + fulfill + storage + 0.65*ret*fulfill
    ref_frac = fba["referral_rate_pct"] / 100.0
    tacos_frac = float(tacos_pct) / 100.0
    ret_frac = float(return_rate_pct) / 100.0
    denom = max(0.10, 1.0 - ref_frac - tacos_frac - (0.35 * ret_frac))
    fixed_unit_cost = landed + fba["fulfillment_fee_usd"] + fba["storage_fee_usd"] + (ret_frac * 0.65 * fba["fulfillment_fee_usd"])
    fba_breakeven_price = round(fixed_unit_cost / denom, 2)

    fba["landed_cost_usd"] = round(landed, 2)
    fba["net_profit_usd"] = fba_net_profit
    fba["net_margin_pct"] = fba_margin_pct
    fba["roi_pct"] = fba_roi_pct
    fba["breakeven_acos_pct"] = fba_breakeven_acos_pct
    fba["breakeven_retail_price_usd"] = fba_breakeven_price

    # Shopify DTC: 2.9% + $0.30 payment fee + 3PL pick/pack/shipping ($5.40 base + $0.75/lb) + 22% CAC/ad spend + returns
    billable_lb = float(fba["billable_weight_lb"])
    dtc_payment = round(price * 0.029 + 0.30, 2)
    dtc_3pl = round(5.40 + max(0.0, billable_lb - 1.0) * 0.85, 2)
    dtc_ad_pct = max(18.0, float(tacos_pct) + 7.0)
    dtc_ad = round(price * (dtc_ad_pct / 100.0), 2)
    dtc_returns = round(ret_frac * (price * 0.30 + dtc_3pl * 0.50), 2)
    dtc_total_channel = round(dtc_payment + dtc_3pl + dtc_ad + dtc_returns, 2)
    dtc_profit = round(price - landed - dtc_total_channel, 2)
    dtc_margin_pct = round((dtc_profit / price) * 100.0, 2)
    dtc_pre_ad = price - landed - (dtc_total_channel - dtc_ad)
    shopify_dtc = {
        "channel": "shopify_dtc",
        "payment_processing_usd": dtc_payment,
        "third_party_fulfillment_usd": dtc_3pl,
        "cac_ad_pct": round(dtc_ad_pct, 2),
        "cac_ad_usd": dtc_ad,
        "returns_reserve_usd": dtc_returns,
        "total_channel_cost_usd": dtc_total_channel,
        "landed_cost_usd": round(landed, 2),
        "net_profit_usd": dtc_profit,
        "net_margin_pct": dtc_margin_pct,
        "roi_pct": round((dtc_profit / landed) * 100.0, 1),
        "breakeven_acos_pct": round(max(0.0, (dtc_pre_ad / price) * 100.0), 2),
    }

    # TikTok Shop: 6% platform referral fee + 18% creator affiliate/spark ads + FBT/3PL ($4.95 base + $0.65/lb) + returns
    tt_referral = round(price * 0.06, 2)
    tt_fulfill = round(4.95 + max(0.0, billable_lb - 1.0) * 0.65, 2)
    tt_affiliate_pct = 18.0
    tt_affiliate = round(price * (tt_affiliate_pct / 100.0), 2)
    tt_returns = round(ret_frac * (price * 0.35 + tt_fulfill * 0.55), 2)
    tt_total_channel = round(tt_referral + tt_fulfill + tt_affiliate + tt_returns, 2)
    tt_profit = round(price - landed - tt_total_channel, 2)
    tt_margin_pct = round((tt_profit / price) * 100.0, 2)
    tt_pre_ad = price - landed - (tt_total_channel - tt_affiliate)
    tiktok_shop = {
        "channel": "tiktok_shop",
        "platform_referral_fee_usd": tt_referral,
        "fulfillment_fee_usd": tt_fulfill,
        "affiliate_and_ads_pct": tt_affiliate_pct,
        "affiliate_and_ads_usd": tt_affiliate,
        "returns_reserve_usd": tt_returns,
        "total_channel_cost_usd": tt_total_channel,
        "landed_cost_usd": round(landed, 2),
        "net_profit_usd": tt_profit,
        "net_margin_pct": tt_margin_pct,
        "roi_pct": round((tt_profit / landed) * 100.0, 1),
        "breakeven_acos_pct": round(max(0.0, (tt_pre_ad / price) * 100.0), 2),
    }

    return {
        "amazon_fba": fba,
        "shopify_dtc": shopify_dtc,
        "tiktok_shop": tiktok_shop,
    }


def run_tariff_shock_stress_test(
    *,
    retail_price_usd: float,
    unit_fob_usd: float,
    baseline_landed_cost_usd: float,
    fba_channel_cost_usd: float,
    shocks_pct: Sequence[int] = (10, 25, 50),
) -> List[Dict[str, Any]]:
    """Stress test +10% / +25% / +50% incremental tariff shocks on unit margin and required retail lift."""
    price = max(1.0, float(retail_price_usd))
    base_profit = price - baseline_landed_cost_usd - fba_channel_cost_usd
    base_margin_pct = (base_profit / price) * 100.0

    scenarios: List[Dict[str, Any]] = []
    for shock in shocks_pct:
        added_duty = round(unit_fob_usd * (float(shock) / 100.0), 2)
        shocked_landed = round(baseline_landed_cost_usd + added_duty, 2)
        shocked_profit = round(price - shocked_landed - fba_channel_cost_usd, 2)
        shocked_margin_pct = round((shocked_profit / price) * 100.0, 2)
        # Retail price lift needed to hold absolute dollar profit (accounting for ~30% variable fee drag)
        req_price_lift = round(added_duty / 0.70, 2)
        scenarios.append(
            {
                "shock_label": f"+{int(shock)}%_tariff_shock",
                "incremental_tariff_pct": int(shock),
                "added_duty_per_unit_usd": added_duty,
                "shocked_landed_cost_usd": shocked_landed,
                "shocked_net_profit_usd": shocked_profit,
                "shocked_net_margin_pct": shocked_margin_pct,
                "margin_erosion_pts": round(shocked_margin_pct - base_margin_pct, 2),
                "survives_positive_margin": shocked_profit > 0.0,
                "required_retail_price_lift_usd": req_price_lift,
                "suggested_new_retail_price_usd": round(price + req_price_lift, 2),
            }
        )
    return scenarios


def compute_radar_score_and_verdict(
    *,
    baseline_margin_pct: float,
    best_route_margin_pct: float,
    best_route_origin: str,
    savings_vs_cn_usd: float,
    stress_test: Sequence[Dict[str, Any]],
    active_defect_buckets: int,
    retail_price_usd: float,
) -> Dict[str, Any]:
    """Compute deterministic 0-100 Radar Score and actionable sourcing verdict."""
    # 1. Best-route net margin score (0-40)
    margin_score = max(0.0, min(40.0, (best_route_margin_pct + 5.0) * (40.0 / 35.0)))
    # 2. Tariff resilience / stress-test survival (0-25)
    survived = sum(1 for s in stress_test if s.get("survives_positive_margin"))
    stress_score = (survived / max(1, len(stress_test))) * 25.0
    # 3. Origin switchability advantage (0-15)
    switch_score = 15.0 if (best_route_origin not in {"CN", "HK"} and savings_vs_cn_usd >= 0.75) else (
        10.0 if best_route_origin not in {"CN", "HK"} else 6.0
    )
    # 4. Product differentiation headroom via review defects (0-10)
    defect_score = min(10.0, 4.0 + active_defect_buckets * 1.5)
    # 5. Price-point headroom (0-10; $25-$85 sweet spot for FBA fee ratio)
    if 25.0 <= retail_price_usd <= 85.0:
        price_score = 10.0
    elif 18.0 <= retail_price_usd < 25.0 or 85.0 < retail_price_usd <= 150.0:
        price_score = 7.0
    else:
        price_score = 4.0

    radar_score = int(round(max(0.0, min(100.0, margin_score + stress_score + switch_score + defect_score + price_score))))

    if best_route_margin_pct < 8.0:
        verdict = "PASS_MARGIN_TRAP"
        verdict_reason = (
            f"Even on the lowest-cost route ({best_route_origin}), net margin is {best_route_margin_pct:.1f}% (<8% floor). "
            "Tariff stack + fulfillment fees leave insufficient buffer for PPC or returns."
        )
    elif baseline_margin_pct < 15.0 and best_route_origin not in {"CN", "HK"} and best_route_margin_pct >= 15.0:
        verdict = "SWITCH_ORIGIN"
        verdict_reason = (
            f"China baseline margin compresses to {baseline_margin_pct:.1f}% under 2026 Section 301 + reciprocal tariffs, "
            f"while switching to {best_route_origin} recovers +${savings_vs_cn_usd:.2f}/unit and lifts net margin to {best_route_margin_pct:.1f}%."
        )
    elif best_route_margin_pct >= 20.0 and radar_score >= 68:
        verdict = "GO_LAUNCH" if best_route_origin in {"CN", "HK"} or baseline_margin_pct >= 18.0 else "SWITCH_ORIGIN"
        verdict_reason = (
            f"Strong unit economics ({best_route_margin_pct:.1f}% net margin on best route {best_route_origin}, "
            f"Radar Score {radar_score}/100) with clear review-gap differentiation."
        )
    else:
        verdict = "NEGOTIATE_FOB"
        verdict_reason = (
            f"Viable niche ({best_route_margin_pct:.1f}% net margin on {best_route_origin}), "
            "but negotiate a 10%-15% FOB reduction or bundle value-add upgrades before locking MOQ."
        )

    return {
        "radar_score": radar_score,
        "verdict": verdict,
        "verdict_reason": verdict_reason,
        "score_components": {
            "margin_score_40": round(margin_score, 1),
            "tariff_resilience_25": round(stress_score, 1),
            "origin_switch_advantage_15": round(switch_score, 1),
            "review_gap_headroom_10": round(defect_score, 1),
            "price_point_headroom_10": round(price_score, 1),
        },
    }


def analyze_product(
    *,
    query: str = "",
    url: str = "",
    asin: str = "",
    preset: str = "",
    title: str = "",
    category: str = "",
    retail_price_usd: Optional[float] = None,
    fob_usd: Optional[float] = None,
    unit_weight_kg: Optional[float] = None,
    dimensions_in: Optional[Sequence[float]] = None,
    order_qty: int = 1000,
    monthly_units: Optional[int] = None,
    destination_country: str = "US",
    hts_code: Optional[str] = None,
    tacos_pct: float = 15.0,
    return_rate_pct: float = 5.0,
    peak_fourth_quarter: bool = False,
    reviews: Optional[Sequence[Mapping[str, Any]]] = None,
    bazaar_payload: Optional[Mapping[str, Any]] = None,
    cache: Optional[VerifiedCache] = None,
    allow_live: bool = True,
) -> Dict[str, Any]:
    """Run full end-to-end MarginRadar analysis: product intel + live HTS/FX + route switch + FBA/DTC + stress test."""
    profile = resolve_product_input(
        query=query,
        url=url,
        asin=asin,
        preset=preset,
        title=title,
        category=category,
        retail_price_usd=retail_price_usd,
        fob_usd=fob_usd,
        unit_weight_kg=unit_weight_kg,
        dimensions_in=dimensions_in,
        monthly_units=monthly_units,
        hts_code=hts_code,
        reviews=reviews,
        bazaar_payload=bazaar_payload,
        allow_live_shopify=allow_live,
    )

    # Resolve HTS code via live USITC (cached) or bridge hint.
    lookup_term = (
        profile.get("hts_code")
        or profile.get("hts_query")
        or profile.get("title")
        or query
        or "8504.40"
    )
    hts_lookup = lookup_usitc_hts(
        str(lookup_term),
        cache=cache,
        allow_live=allow_live,
        limit=6,
    )
    best_hts = hts_lookup.get("best_match") or {}
    bridge = match_keyword_bridge(str(profile.get("title") or query))
    resolved_hts_code = str(
        profile.get("hts_code")
        or best_hts.get("htsno")
        or (bridge["hts_code"] if bridge else "8543.70.98")
    )
    resolved_mfn = (
        float(best_hts["mfn_rate"])
        if best_hts.get("mfn_rate") is not None
        else float(bridge["mfn_rate"] if bridge else 0.035)
    )

    dims_tuple: Tuple[float, float, float] = (
        float(profile["dimensions_in"][0]),
        float(profile["dimensions_in"][1]),
        float(profile["dimensions_in"][2]),
    )
    retail = float(profile["retail_price_usd"])
    fob = float(profile["fob_usd"])
    weight_kg = float(profile["unit_weight_kg"])
    m_units = int(profile["monthly_units"])

    # Compute FBA channel cost first so multi-origin route comparator uses exact FBA channel fees.
    fba_preview = calculate_fba_fees(
        retail_price_usd=retail,
        unit_weight_kg=weight_kg,
        dimensions_in=dims_tuple,
        category=str(profile["category"]),
        peak_fourth_quarter=peak_fourth_quarter,
        tacos_pct=tacos_pct,
        return_rate_pct=return_rate_pct,
    )

    routes_report = compare_tariff_routes(
        fob_usd=fob,
        retail_price_usd=retail,
        hts_code=resolved_hts_code,
        mfn_rate=resolved_mfn,
        unit_weight_kg=weight_kg,
        dimensions_in=dims_tuple,
        order_qty=order_qty,
        monthly_units=m_units,
        destination_country=destination_country,
        selling_fee_per_unit_usd=fba_preview["total_channel_cost_usd"],
    )

    best_route = routes_report["best_overall_route"]
    baseline_route = next(
        (r for r in routes_report["routes"] if r["route_id"] == routes_report["baseline_route_id"]),
        routes_report["routes"][0],
    )

    # Full 3-channel economics on both CN baseline and Best Origin route.
    baseline_channels = calculate_channel_economics(
        retail_price_usd=retail,
        landed_cost_usd=float(baseline_route["landed_cost_usd"]),
        unit_weight_kg=weight_kg,
        dimensions_in=dims_tuple,
        category=str(profile["category"]),
        tacos_pct=tacos_pct,
        return_rate_pct=return_rate_pct,
        peak_fourth_quarter=peak_fourth_quarter,
    )
    best_route_channels = calculate_channel_economics(
        retail_price_usd=retail,
        landed_cost_usd=float(best_route["landed_cost_usd"]),
        unit_weight_kg=weight_kg,
        dimensions_in=dims_tuple,
        category=str(profile["category"]),
        tacos_pct=tacos_pct,
        return_rate_pct=return_rate_pct,
        peak_fourth_quarter=peak_fourth_quarter,
    )

    stress_test = run_tariff_shock_stress_test(
        retail_price_usd=retail,
        unit_fob_usd=float(baseline_route["unit_fob_usd"]),
        baseline_landed_cost_usd=float(baseline_route["landed_cost_usd"]),
        fba_channel_cost_usd=float(fba_preview["total_channel_cost_usd"]),
    )

    review_intel = cluster_review_defects(
        profile.get("reviews") or [],
        product_title=str(profile["title"]),
    )

    fx_snapshot = fetch_fx_rates("USD", cache=cache, allow_live=allow_live)

    scoring = compute_radar_score_and_verdict(
        baseline_margin_pct=float(baseline_channels["amazon_fba"]["net_margin_pct"]),
        best_route_margin_pct=float(best_route_channels["amazon_fba"]["net_margin_pct"]),
        best_route_origin=str(best_route["origin_country"]),
        savings_vs_cn_usd=float(best_route["savings_vs_cn_baseline_usd"]),
        stress_test=stress_test,
        active_defect_buckets=int(review_intel["active_bucket_count"]),
        retail_price_usd=retail,
    )

    generated_at = datetime.now(timezone.utc).isoformat()
    attestation_payload = {
        "title": profile["title"],
        "hts_code": resolved_hts_code,
        "destination_country": routes_report["destination_country"],
        "retail_price_usd": retail,
        "fob_usd": fob,
        "baseline_landed_cost_usd": baseline_route["landed_cost_usd"],
        "best_route_id": best_route["route_id"],
        "best_route_landed_cost_usd": best_route["landed_cost_usd"],
        "radar_score": scoring["radar_score"],
        "verdict": scoring["verdict"],
    }
    attestation_sha256 = hashlib.sha256(
        json.dumps(attestation_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return {
        "ok": True,
        "service": "marginradar_g20_17",
        "generated_at_utc": generated_at,
        "data_provenance": {
            "product": profile["data_provenance"],
            "hts": hts_lookup["data_provenance"],
            "fx": fx_snapshot["data_provenance"],
            "reviews": profile["reviews_provenance"],
        },
        "product": {
            "title": profile["title"],
            "asin": profile.get("asin"),
            "preset_id": profile.get("preset_id"),
            "category": profile["category"],
            "retail_price_usd": retail,
            "fob_usd": fob,
            "unit_weight_kg": weight_kg,
            "dimensions_in": list(dims_tuple),
            "order_qty": int(order_qty),
            "monthly_units": m_units,
            "rating": profile.get("rating"),
            "review_count": profile.get("review_count"),
        },
        "hts_classification": {
            "hts_code": resolved_hts_code,
            "description": best_hts.get("description") or (bridge["description"] if bridge else ""),
            "mfn_rate_pct": round(resolved_mfn * 100.0, 2),
            "usitc_live_rows_count": hts_lookup["row_count"],
            "usitc_cache_hit": bool(hts_lookup.get("cache_hit", False)),
            "usitc_query_used": hts_lookup["effective_query"],
            "sample_usitc_rows": hts_lookup["rows"][:3],
        },
        "fx_rates": {
            "base": fx_snapshot["base"],
            "date": fx_snapshot["date"],
            "key_rates": {
                k: fx_snapshot["rates"][k]
                for k in ("CNY", "MXN", "INR", "THB", "MYR", "EUR", "GBP", "CAD", "AUD")
                if k in fx_snapshot["rates"]
            },
        },
        "tariff_routes": routes_report,
        "channel_economics": {
            "cn_baseline_route": baseline_channels,
            "best_origin_route": best_route_channels,
        },
        "tariff_shock_stress_test": stress_test,
        "review_defect_intelligence": review_intel,
        "radar_score": scoring["radar_score"],
        "verdict": scoring["verdict"],
        "verdict_reason": scoring["verdict_reason"],
        "score_components": scoring["score_components"],
        "attestation_sha256": attestation_sha256,
        "disclaimer": DISCLAIMER_TEXT,
    }
