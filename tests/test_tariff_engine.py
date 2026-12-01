"""Unit tests for src/tariff_engine.py (2026 tariffs, MPF/HMF, USMCA, FX, HTS lookup, SQLite WAL cache)."""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

LOOP_17_DIR = pathlib.Path("/Users/a1-6/singularity/genesis/swarm_loops/loop_17")
if str(LOOP_17_DIR) not in sys.path:
    sys.path.insert(0, str(LOOP_17_DIR))

from src import tariff_engine  # noqa: E402
from src.http_probe import ProbeResponse  # noqa: E402
from src.tariff_engine import (  # noqa: E402
    TTL_MIN_SECONDS,
    TTL_USITC_HTS_SECONDS,
    VerifiedCache,
    compare_tariff_routes,
    fetch_fx_rates,
    lookup_section_301_rate,
    lookup_uk_tariff,
    lookup_usitc_hts,
    match_keyword_bridge,
    normalize_hts_prefix,
    parse_ad_valorem_rate,
    resolve_tariff_stack,
)


class TestHtsHelpersAndCache(unittest.TestCase):
    """Test HTS string normalization, ad valorem parsing, keyword bridge, and SQLite WAL VerifiedCache."""

    def test_normalize_and_parse_rates(self) -> None:
        self.assertEqual(normalize_hts_prefix("8504409520"), "8504.40.95.20")
        self.assertEqual(normalize_hts_prefix("9617.00.30"), "9617.00.30")
        self.assertEqual(normalize_hts_prefix("8504"), "8504")

        self.assertEqual(parse_ad_valorem_rate("Free"), (0.0, "Free"))
        self.assertEqual(parse_ad_valorem_rate("6.9%"), (0.069, "6.9%"))
        self.assertEqual(parse_ad_valorem_rate("3.4% + 2.5¢/kg")[0], 0.034)
        self.assertIsNone(parse_ad_valorem_rate("2.5 cents each")[0])

    def test_keyword_bridge_matches_core_products(self) -> None:
        charger = match_keyword_bridge("65W GaN USB-C Charger")
        self.assertIsNotNone(charger)
        self.assertTrue(str(charger["hts_code"]).startswith("8504.40"))

        tumbler = match_keyword_bridge("40oz Insulated Stainless Tumbler")
        self.assertIsNotNone(tumbler)
        self.assertTrue(str(tumbler["hts_code"]).startswith("9617.00"))

    def test_verified_cache_wal_ttl_and_rejects_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = pathlib.Path(tmp_dir) / "cache.sqlite"
            with VerifiedCache(db_path) as cache:
                self.assertFalse(
                    cache.put_verified(
                        "usitc_hts",
                        "bad_err",
                        {"ok": False, "error": "upstream 500"},
                        source_url="https://hts.usitc.gov",
                    )
                )
                self.assertFalse(
                    cache.put_verified(
                        "usitc_hts",
                        "empty_list",
                        [],
                        source_url="https://hts.usitc.gov",
                    )
                )
                self.assertFalse(
                    cache.put_verified(
                        "usitc_hts",
                        "unverified",
                        {"rows": [1]},
                        source_url="https://hts.usitc.gov",
                        verified_ok=False,
                    )
                )

                # TTL clamped to [7d, 30d]
                self.assertTrue(
                    cache.put_verified(
                        "usitc_hts",
                        "8504.40",
                        [{"htsno": "8504.40.95.20", "mfn_rate": 0.0}],
                        source_url="https://hts.usitc.gov/reststop/search?keyword=8504.40",
                        ttl_seconds=60,
                    )
                )
                hit1 = cache.get("usitc_hts", "8504.40")
                self.assertIsNotNone(hit1)
                self.assertTrue(hit1["cache_hit"])
                self.assertEqual(hit1["ttl_seconds"], TTL_MIN_SECONDS)
                self.assertEqual(hit1["hit_count"], 1)

                hit2 = cache.get("usitc_hts", "8504.40")
                self.assertEqual(hit2["hit_count"], 2)

                # Max TTL clamp
                self.assertTrue(
                    cache.put_verified(
                        "usitc_hts",
                        "9617.00",
                        [{"htsno": "9617.00.30.00", "mfn_rate": 0.069}],
                        source_url="https://hts.usitc.gov/reststop/search?keyword=9617.00",
                        ttl_seconds=999 * 86400,
                    )
                )
                hit_max = cache.get("usitc_hts", "9617.00")
                self.assertEqual(hit_max["ttl_seconds"], TTL_USITC_HTS_SECONDS)

                stats = cache.stats()
                self.assertEqual(stats["total_entries"], 2)
                self.assertEqual(stats["active_entries"], 2)
                self.assertGreaterEqual(stats["total_hits"], 3)


class TestTariffStacksAndRoutes(unittest.TestCase):
    """Test 2026 US Section 301, reciprocal rates, USMCA, MPF/HMF, VAT/GST, and route comparison."""

    def test_section_301_and_tariff_stack_us_and_non_us(self) -> None:
        rate_8504, lst_8504 = lookup_section_301_rate("8504.40.95.20")
        self.assertEqual(rate_8504, 0.25)
        self.assertTrue(bool(lst_8504))

        cn_stack = resolve_tariff_stack(
            hts_code="8504.40.95.20",
            origin_country="CN",
            destination_country="US",
            mfn_rate=0.0,
        )
        self.assertEqual(cn_stack["section_301_rate"], 0.25)
        self.assertGreater(cn_stack["reciprocal_2026_rate"], 0.0)
        self.assertIsNotNone(cn_stack["section_321_cn_hk_warning"])
        self.assertFalse(cn_stack["mpf_exempt"])

        mx_usmca = resolve_tariff_stack(
            hts_code="8504.40.95.20",
            origin_country="MX",
            destination_country="US",
            mfn_rate=0.069,
            usmca_qualified=True,
        )
        self.assertEqual(mx_usmca["total_duty_rate"], 0.0)
        self.assertTrue(mx_usmca["mpf_exempt"])

        mx_non_usmca = resolve_tariff_stack(
            hts_code="8504.40.95.20",
            origin_country="MX",
            destination_country="US",
            mfn_rate=0.05,
            usmca_qualified=False,
        )
        self.assertAlmostEqual(mx_non_usmca["reciprocal_2026_rate"], 0.25, places=4)
        self.assertFalse(mx_non_usmca["mpf_exempt"])

        uk_dest = resolve_tariff_stack(
            hts_code="8504.40.95.20",
            origin_country="CN",
            destination_country="UK",
            mfn_rate=0.025,
        )
        self.assertEqual(uk_dest["section_301_rate"], 0.0)
        self.assertGreater(uk_dest["destination_vat_gst_rate"], 0.15)
        self.assertIsNone(uk_dest["section_321_cn_hk_warning"])

    def test_compare_tariff_routes_mpf_clamp_hmf_and_savings(self) -> None:
        res = compare_tariff_routes(
            fob_usd=7.40,
            retail_price_usd=36.99,
            hts_code="8504.40.95.20",
            mfn_rate=0.0,
            unit_weight_kg=0.16,
            dimensions_in=(4.2, 2.8, 1.5),
            order_qty=1000,
            monthly_units=900,
            destination_country="US",
        )
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["route_count"], 6)
        routes = res["routes"]
        by_id = {r["route_id"]: r for r in routes}

        # Sorted ascending by landed_cost_usd
        landed_costs = [r["landed_cost_usd"] for r in routes]
        self.assertEqual(landed_costs, sorted(landed_costs))

        # MX USMCA has 0 duty and 0 MPF and 0 HMF (truck)
        mx = by_id["MX-Truck-USMCA"]
        self.assertEqual(mx["duty_breakdown"]["total_duty_usd"], 0.0)
        self.assertEqual(mx["duty_breakdown"]["mpf_usd"], 0.0)
        self.assertEqual(mx["duty_breakdown"]["hmf_usd"], 0.0)

        # CN Sea LCL has HMF > 0 and MPF clamped at min $32.71 when shipment value is $7,400
        cn_sea = by_id["CN-Sea-LCL"]
        self.assertEqual(cn_sea["duty_breakdown"]["shipment_mpf_usd"], 32.71)
        self.assertGreater(cn_sea["duty_breakdown"]["hmf_usd"], 0.0)

        # CN Air DDP has HMF == 0 (air mode is exempt from Ocean HMF)
        cn_air = by_id["CN-Air-DDP"]
        self.assertEqual(cn_air["duty_breakdown"]["hmf_usd"], 0.0)

        # Verify MPF max clamp ($634.62) on huge shipment value ($300,000)
        huge = compare_tariff_routes(
            fob_usd=30.0,
            retail_price_usd=99.0,
            hts_code="8504.40.95.20",
            mfn_rate=0.0,
            order_qty=10000,
            monthly_units=2000,
        )
        cn_huge = next(r for r in huge["routes"] if r["route_id"] == "CN-Sea-LCL")
        self.assertEqual(cn_huge["duty_breakdown"]["shipment_mpf_usd"], 634.62)

        # Annual savings = per-unit savings * monthly_units * 12
        best = res["best_overall_route"]
        expected_annual = round(best["savings_vs_cn_baseline_usd"] * 900 * 12, 2)
        self.assertAlmostEqual(best["annual_savings_vs_cn_baseline_usd"], expected_annual, places=2)


class TestMockedLiveLookupsAndFx(unittest.TestCase):
    """Test USITC, UK Tariff, and Frankfurter FX lookups with mocked responses and verified cache."""

    def test_usitc_uk_and_fx_cache_and_fallback(self) -> None:
        with VerifiedCache(":memory:") as cache:
            fake_usitc = ProbeResponse(
                ok=True,
                status=200,
                url="https://hts.usitc.gov/reststop/search?keyword=8504.40",
                final_url="https://hts.usitc.gov/reststop/search?keyword=8504.40",
                body_bytes=json.dumps(
                    [
                        {
                            "htsno": "8504.40.95.20",
                            "description": "Power supplies for automatic data processing machines",
                            "general": "Free",
                            "special": "Free (A,AU,BH,CL,CO,D,E,IL,JO,KR,MA,OM,P,PA,PE,S,SG)",
                            "other": "35%",
                            "indent": "3",
                            "units": ["No."],
                        }
                    ]
                ).encode("utf-8"),
                transport="curl",
            )
            with mock.patch.object(tariff_engine, "probe_http", return_value=fake_usitc) as m_probe:
                live = lookup_usitc_hts("8504.40", cache=cache, allow_live=True)
                self.assertTrue(live["ok"])
                self.assertFalse(live["cache_hit"])
                self.assertEqual(live["best_match"]["htsno"], "8504.40.95.20")
                self.assertEqual(live["best_match"]["mfn_rate"], 0.0)

                # Second call must hit SQLite cache without calling probe_http again
                cached = lookup_usitc_hts("8504.40", cache=cache, allow_live=True)
                self.assertTrue(cached["ok"])
                self.assertTrue(cached["cache_hit"])
                self.assertEqual(m_probe.call_count, 1)

            fake_uk = ProbeResponse(
                ok=True,
                status=200,
                url="https://www.trade-tariff.service.gov.uk/api/v2/search?q=headphones",
                final_url="https://www.trade-tariff.service.gov.uk/api/v2/search?q=headphones",
                body_bytes=json.dumps(
                    {
                        "data": {
                            "attributes": {
                                "goods_nomenclature_match": {
                                    "commodities": [
                                        {
                                            "_source": {
                                                "goods_nomenclature_item_id": "8518300090",
                                                "description": "Headphones and earphones",
                                                "declarable": True,
                                            }
                                        }
                                    ]
                                }
                            }
                        }
                    }
                ).encode("utf-8"),
                transport="urllib",
            )
            with mock.patch.object(tariff_engine, "probe_http", return_value=fake_uk):
                uk_res = lookup_uk_tariff("headphones", cache=cache, allow_live=True)
                self.assertTrue(uk_res["ok"])
                self.assertEqual(uk_res["rows"][0]["hs6_prefix"], "8518.30")

            # FX offline fallback works cleanly
            fx_fallback = fetch_fx_rates("USD", cache=cache, allow_live=False)
            self.assertTrue(fx_fallback["ok"])
            self.assertEqual(fx_fallback["data_provenance"], "fallback_2026_fx_table")
            self.assertIn("CNY", fx_fallback["rates"])
            self.assertIn("MXN", fx_fallback["rates"])


if __name__ == "__main__":
    unittest.main()
