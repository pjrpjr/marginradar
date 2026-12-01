"""Unit tests for src/margin_engine.py and src/product_intel.py (FBA/DTC/TikTok, stress test, reviews, presets)."""

from __future__ import annotations

import json
import pathlib
import sys
import unittest
from unittest import mock

LOOP_17_DIR = pathlib.Path("/Users/a1-6/singularity/genesis/swarm_loops/loop_17")
if str(LOOP_17_DIR) not in sys.path:
    sys.path.insert(0, str(LOOP_17_DIR))

from src import product_intel  # noqa: E402
from src.http_probe import ProbeResponse  # noqa: E402
from src.margin_engine import (  # noqa: E402
    DISCLAIMER_TEXT,
    analyze_product,
    calculate_channel_economics,
    calculate_fba_fees,
    compute_radar_score_and_verdict,
    run_tariff_shock_stress_test,
)
from src.product_intel import (  # noqa: E402
    DEFECT_BUCKETS,
    cluster_review_defects,
    extract_asin,
    fetch_shopify_product,
    parse_bazaar_payload,
)
from src.tariff_engine import VerifiedCache  # noqa: E402


class TestFbaAndChannelEconomics(unittest.TestCase):
    """Test 2026 Amazon FBA fee tiers, dimensional weight, fourth-quarter storage, and DTC/TikTok comparisons."""

    def test_fba_size_tiers_dim_weight_and_fourth_quarter_storage(self) -> None:
        small = calculate_fba_fees(
            retail_price_usd=18.99,
            unit_weight_kg=0.12,
            dimensions_in=(6.0, 4.0, 0.5),
            category="home_kitchen",
            peak_fourth_quarter=False,
        )
        self.assertEqual(small["size_tier"], "small_standard")
        self.assertEqual(small["referral_rate_pct"], 15.0)

        # Dimensional weight dominates on bulky light item (14*10*6 / 139 = 6.04 lb >> 0.5 lb)
        dim_heavy = calculate_fba_fees(
            retail_price_usd=39.99,
            unit_weight_kg=0.23,
            dimensions_in=(14.0, 10.0, 6.0),
            category="consumer_electronics",
            peak_fourth_quarter=False,
        )
        self.assertEqual(dim_heavy["size_tier"], "large_standard")
        self.assertGreater(dim_heavy["dimensional_weight_lb"], dim_heavy["actual_weight_lb"])
        self.assertEqual(dim_heavy["billable_weight_lb"], dim_heavy["dimensional_weight_lb"])
        self.assertEqual(dim_heavy["referral_rate_pct"], 8.0)

        peak = calculate_fba_fees(
            retail_price_usd=39.99,
            unit_weight_kg=0.23,
            dimensions_in=(14.0, 10.0, 6.0),
            category="consumer_electronics",
            peak_fourth_quarter=True,
        )
        self.assertGreater(peak["storage_fee_usd"], dim_heavy["storage_fee_usd"])
        self.assertEqual(peak["storage_mode"], "fourth_quarter_peak")

        # Low-price <$10 discount applies
        low_price = calculate_fba_fees(
            retail_price_usd=8.99,
            unit_weight_kg=0.10,
            dimensions_in=(5.0, 3.0, 0.5),
            category="beauty_personal_care",
        )
        self.assertEqual(low_price["referral_rate_pct"], 8.0)
        self.assertLess(low_price["fulfillment_fee_usd"], small["fulfillment_fee_usd"])

    def test_channel_economics_and_stress_test(self) -> None:
        econ = calculate_channel_economics(
            retail_price_usd=36.99,
            landed_cost_usd=9.50,
            unit_weight_kg=0.16,
            dimensions_in=(4.2, 2.8, 1.5),
            category="consumer_electronics",
        )
        for key in ("amazon_fba", "shopify_dtc", "tiktok_shop"):
            self.assertIn(key, econ)
            self.assertIn("net_profit_usd", econ[key])
            self.assertIn("net_margin_pct", econ[key])
            self.assertIn("breakeven_acos_pct", econ[key])

        shocks = run_tariff_shock_stress_test(
            retail_price_usd=36.99,
            unit_fob_usd=7.40,
            baseline_landed_cost_usd=12.00,
            fba_channel_cost_usd=13.50,
        )
        self.assertEqual(len(shocks), 3)
        self.assertEqual([s["incremental_tariff_pct"] for s in shocks], [10, 25, 50])
        self.assertGreater(shocks[2]["added_duty_per_unit_usd"], shocks[0]["added_duty_per_unit_usd"])
        self.assertGreater(shocks[2]["required_retail_price_lift_usd"], 0.0)

    def test_radar_score_verdicts(self) -> None:
        trap = compute_radar_score_and_verdict(
            baseline_margin_pct=2.0,
            best_route_margin_pct=5.0,
            best_route_origin="MX",
            savings_vs_cn_usd=1.0,
            stress_test=[{"survives_positive_margin": False}],
            active_defect_buckets=2,
            retail_price_usd=14.0,
        )
        self.assertEqual(trap["verdict"], "PASS_MARGIN_TRAP")
        self.assertTrue(0 <= trap["radar_score"] <= 100)

        switch = compute_radar_score_and_verdict(
            baseline_margin_pct=11.0,
            best_route_margin_pct=22.0,
            best_route_origin="MX",
            savings_vs_cn_usd=3.20,
            stress_test=[{"survives_positive_margin": True}] * 3,
            active_defect_buckets=4,
            retail_price_usd=36.99,
        )
        self.assertEqual(switch["verdict"], "SWITCH_ORIGIN")

        go = compute_radar_score_and_verdict(
            baseline_margin_pct=24.0,
            best_route_margin_pct=28.0,
            best_route_origin="MX",
            savings_vs_cn_usd=2.10,
            stress_test=[{"survives_positive_margin": True}] * 3,
            active_defect_buckets=5,
            retail_price_usd=44.99,
        )
        self.assertEqual(go["verdict"], "GO_LAUNCH")


class TestProductIntelAndEndToEndAnalyze(unittest.TestCase):
    """Test ASIN extraction, Shopify live fetch mock, Bazaar payload parsing, 10-bucket review engine, and analyze_product."""

    def test_extract_asin_and_parse_bazaar_payload(self) -> None:
        self.assertEqual(extract_asin("https://www.amazon.com/dp/B09C5RG6KV?th=1"), "B09C5RG6KV")
        self.assertEqual(extract_asin("https://www.amazon.com/gp/product/b0bqz9419l/ref=foo"), "B0BQZ9419L")
        self.assertEqual(extract_asin("Check B0B5Z9H7K4 please"), "B0B5Z9H7K4")
        self.assertIsNone(extract_asin("insulated stainless tumbler"))

        bazaar_norm = parse_bazaar_payload(
            {
                "data": {
                    "asin": "B09C5RG6KV",
                    "product_title": "65W GaN USB-C Charger",
                    "product_price": "$36.99",
                    "product_star_rating": "4.5",
                    "product_num_ratings": "4820",
                    "reviews": [
                        {"rating": 1, "title": "Overheats", "body": "Gets dangerously hot and shuts off"},
                        {"rating": 5, "title": "Great!", "body": "Works fine"},
                    ],
                }
            }
        )
        self.assertEqual(bazaar_norm["asin"], "B09C5RG6KV")
        self.assertEqual(bazaar_norm["retail_price_usd"], 36.99)
        self.assertEqual(len(bazaar_norm["reviews"]), 2)

        # Live treg nested result.output.product + result.rows review unwrapping
        treg_norm = parse_bazaar_payload(
            {
                "result": {
                    "output": {
                        "product": {
                            "asin": "B09C5RG6KV",
                            "title": "Anker 65W Max 3-Port USB C Charger Block",
                            "price": "$29.99",
                        }
                    },
                    "rows": [
                        {"rating": 1, "title": "Hot", "text": "Charger overheats on 65W"},
                    ],
                }
            }
        )
        self.assertEqual(treg_norm["asin"], "B09C5RG6KV")
        self.assertEqual(treg_norm["retail_price_usd"], 29.99)
        self.assertEqual(len(treg_norm["reviews"]), 1)

        # Live treg search result.output.products[0] unwrapping
        search_norm = parse_bazaar_payload(
            {
                "result": {
                    "output": {
                        "products": [
                            {
                                "asin": "B0CP9Z1S51",
                                "title": "STANLEY Quencher H2.0 Flow State Tumbler, 40 oz",
                                "price": "$45.00",
                            }
                        ]
                    }
                }
            }
        )
        self.assertEqual(search_norm["asin"], "B0CP9Z1S51")
        self.assertEqual(search_norm["retail_price_usd"], 45.0)

    def test_fetch_shopify_product_mocked(self) -> None:
        fake_shopify = ProbeResponse(
            ok=True,
            status=200,
            url="https://demo-store.myshopify.com/products/insulated-tumbler.json",
            final_url="https://demo-store.myshopify.com/products/insulated-tumbler.json",
            body_bytes=json.dumps(
                {
                    "product": {
                        "title": "40oz Trail Tumbler",
                        "vendor": "TrailCraft",
                        "product_type": "Kitchen Tumbler",
                        "body_html": "<p>Double wall vacuum stainless tumbler.</p>",
                        "variants": [{"price": "38.00", "grams": 590}],
                    }
                }
            ).encode("utf-8"),
            transport="urllib",
        )
        with mock.patch.object(product_intel, "probe_http", return_value=fake_shopify):
            parsed = fetch_shopify_product("https://demo-store.myshopify.com/products/insulated-tumbler")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["data_provenance"], "live_shopify_json")
        self.assertEqual(parsed["retail_price_usd"], 38.0)
        self.assertAlmostEqual(parsed["unit_weight_kg"], 0.59, places=3)

    def test_review_defect_clustering_10_buckets(self) -> None:
        self.assertEqual(len(DEFECT_BUCKETS), 10)
        reviews = [
            {"rating": 5, "title": "Love it", "body": "Not a single leak or overheat!"},
            {"rating": 1, "title": "Leaks badly", "body": "Silicone gasket leaks coffee in my bag."},
            {"rating": 2, "title": "Box smashed", "body": "Cardboard box arrived crushed and dented in transit."},
            {"rating": 1, "title": "Chemical smell", "body": "Strong rubber odor from lid gasket."},
        ]
        res = cluster_review_defects(reviews, product_title="40oz Tumbler")
        self.assertTrue(res["ok"])
        self.assertEqual(res["bucket_taxonomy_size"], 10)
        self.assertEqual(res["negative_reviews_analyzed"], 3)
        self.assertGreaterEqual(res["active_bucket_count"], 3)
        self.assertIn("factory_upgrade_spec", res)
        self.assertGreater(res["factory_upgrade_spec"]["total_estimated_fob_delta_usd"], 0.0)

    def test_analyze_product_end_to_end_deterministic_attestation(self) -> None:
        with VerifiedCache(":memory:") as cache:
            r1 = analyze_product(preset="gan_charger_65w", cache=cache, allow_live=False)
            r2 = analyze_product(preset="gan_charger_65w", cache=cache, allow_live=False)

        self.assertTrue(r1["ok"])
        self.assertEqual(len(r1["attestation_sha256"]), 64)
        self.assertEqual(r1["attestation_sha256"], r2["attestation_sha256"])
        self.assertEqual(r1["disclaimer"], DISCLAIMER_TEXT)
        self.assertGreaterEqual(r1["tariff_routes"]["route_count"], 6)
        self.assertEqual(len(r1["tariff_shock_stress_test"]), 3)
        self.assertIn("cn_baseline_route", r1["channel_economics"])
        self.assertIn("best_origin_route", r1["channel_economics"])


if __name__ == "__main__":
    unittest.main()
