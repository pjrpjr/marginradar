"""Engineering gate & kernel invariant verification suite for G20-17 MarginRadar (loop_17).

Pure Python 3 standard library only. Zero banned jargon.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SINGULARITY_ROOT = pathlib.Path("/Users/a1-6/singularity")
LOOP_17_DIR = SINGULARITY_ROOT / "genesis" / "swarm_loops" / "loop_17"
LINT_SCRIPT_PATH = (
    SINGULARITY_ROOT / "finals" / "_work" / "scripts" / "jargon_and_dedup_lint.py"
)
ORGANISM_ID = "g20_17_crossborder_tariff_sourcing_radar"
DOMAIN_SIGNATURE = "empire.crossborder_tariff_sourcing_radar"

if str(SINGULARITY_ROOT) not in sys.path:
    sys.path.insert(0, str(SINGULARITY_ROOT))

from core_kit.payment_kit import validate_payment_copy  # noqa: E402
from genesis.kernel.broker_bridge import harvest_organisms  # noqa: E402
from genesis.kernel.energy_gate import evaluate_stage_transition  # noqa: E402
from genesis.kernel.laws import (  # noqa: E402
    LawViolationError,
    can_graduate_to_public,
    validate_bazaar_card,
    validate_oracle_item,
    validate_organism_spec,
)
from genesis.kernel.models import (  # noqa: E402
    GenomeSnapshot,
    HumanOracleItem,
    MarketCardRecord,
    OrganismSpec,
    SorryBounty,
)
from genesis.kernel.sorry_market import SorryMarket  # noqa: E402


def _load_lint_module():
    spec = importlib.util.spec_from_file_location(
        "jargon_and_dedup_lint", str(LINT_SCRIPT_PATH)
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load lint module at {LINT_SCRIPT_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestZeroJargonLint(unittest.TestCase):
    """Verify zero-jargon lint rules and self-check all loop_17 deliverables."""

    def test_lint_catches_synthetic_jargon_and_allows_normal_identifiers(self) -> None:
        lint_mod = _load_lint_module()
        bad_token_1 = "L" + "1"
        bad_token_2 = "R" + "AF"
        bad_token_3 = "E" + "poch"
        violations = lint_mod.lint_lines(
            "synthetic.md",
            [
                f"This uses {bad_token_1} and {bad_token_2} and {bad_token_3}.",
                "Valid identifiers like EL25 and RabbitMQ must pass cleanly.",
            ],
        )
        found_tokens = {tok for _path, _line, tok in violations}
        self.assertEqual(found_tokens, {bad_token_1, bad_token_2, bad_token_3})

    def test_loop_17_files_pass_jargon_lint(self) -> None:
        lint_mod = _load_lint_module()
        target_exts = {".py", ".md", ".html", ".json", ".txt", ".sh", ".toml", ".yaml"}
        target_names = {"Dockerfile", "Caddyfile"}
        files = [
            p
            for p in sorted(LOOP_17_DIR.rglob("*"))
            if p.is_file()
            and "__pycache__" not in p.parts
            and (p.suffix.lower() in target_exts or p.name in target_names)
        ]
        self.assertGreater(len(files), 0, "Expected at least one file in loop_17")
        all_violations = []
        for path in files:
            lines = path.read_text(encoding="utf-8").splitlines()
            all_violations.extend(lint_mod.lint_lines(str(path), lines))
        self.assertEqual(
            all_violations,
            [],
            f"Jargon lint violations detected: {all_violations}",
        )


class TestLoop2DeliverablesAndDeployPack(unittest.TestCase):
    """Verify Loop 2 live probe snapshot, 30+ SEO/GEO guides, llms.txt, skill.md, deploy bundle, and kill clock."""

    def test_loop2_live_probe_snapshot_valid(self) -> None:
        probe_path = LOOP_17_DIR / "data" / "loop2_live_probe.json"
        self.assertTrue(probe_path.is_file(), "Missing data/loop2_live_probe.json")
        data = json.loads(probe_path.read_text(encoding="utf-8"))
        usitc = data.get("usitc_hts_probes", [])
        self.assertGreaterEqual(len(usitc), 6)
        self.assertTrue(all(p.get("ok") and p.get("repeat_cache_hit") for p in usitc))
        self.assertTrue((data.get("uk_trade_tariff_probe") or {}).get("ok"))
        self.assertTrue((data.get("frankfurter_fx_probe") or {}).get("ok"))
        shopify = data.get("live_shopify_probes", [])
        self.assertGreaterEqual(len(shopify), 2)
        self.assertTrue(
            all(
                p.get("fetched_ok")
                and (p.get("data_provenance") or {}).get("product") == "live_shopify_json"
                for p in shopify
            )
        )

    def test_seo_geo_guides_agent_discovery_and_deploy_bundle(self) -> None:
        guides = sorted((LOOP_17_DIR / "growth" / "seo_geo").glob("*.md"))
        self.assertGreaterEqual(len(guides), 30)
        self.assertTrue((LOOP_17_DIR / "llms.txt").is_file())
        self.assertTrue((LOOP_17_DIR / "skill.md").is_file())
        for name in (
            "Dockerfile",
            "fly.toml",
            "render.yaml",
            "Caddyfile",
            "deploy_public.sh",
            "PUBLIC_DEPLOY_README.md",
        ):
            self.assertTrue((LOOP_17_DIR / "deploy" / name).is_file(), f"Missing deploy/{name}")

        proc = subprocess.run(
            ["bash", "-n", str(LOOP_17_DIR / "deploy" / "deploy_public.sh")],
            capture_output=True,
            text=True,
            timeout=10.0,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

        kc = json.loads((LOOP_17_DIR / "growth" / "market_kill_clock.json").read_text(encoding="utf-8"))
        self.assertEqual(kc.get("public_https_deadline_hours"), 72)
        self.assertEqual(kc.get("zero_revenue_kill_days"), 14)

        mm = json.loads((LOOP_17_DIR / "growth" / "multi_market_listing.json").read_text(encoding="utf-8"))
        self.assertIsInstance(mm, dict)
        self.assertTrue(bool(mm))

    def test_loop3_live_e2e_receipts_and_creem_catalog_state(self) -> None:
        receipts_path = LOOP_17_DIR / "data" / "live_e2e_receipts.json"
        self.assertTrue(receipts_path.is_file(), "Missing data/live_e2e_receipts.json")
        receipts = json.loads(receipts_path.read_text(encoding="utf-8"))
        bazaar_rcpt = receipts.get("causal_bazaar_verified_receipt") or {}
        self.assertEqual(bazaar_rcpt.get("outcome"), "ok")
        self.assertGreater(int(bazaar_rcpt.get("paid_micros", 0)), 0)
        self.assertTrue(bool(bazaar_rcpt.get("receipt_sig")))
        self.assertLessEqual(float(receipts.get("total_combined_spend_usd", 99.0)), 2.0)

        state_path = LOOP_17_DIR / "data" / "creem_catalog_state.json"
        self.assertTrue(state_path.is_file(), "Missing data/creem_catalog_state.json")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state.get("mode"), "live")
        skus = state.get("skus") or {}
        for sku_id in (
            "sku_marginradar_pack_100",
            "sku_marginradar_seller_pro_89",
            "sku_marginradar_agency_1000",
        ):
            self.assertIn(sku_id, skus)
            self.assertTrue(str(skus[sku_id].get("creem_product_id", "")).startswith("prod_"))
            self.assertIn("creem.io", str(skus[sku_id].get("checkout_url", "")))


class TestPaymentCopyCompliance(unittest.TestCase):
    """Verify Creem catalog and storefront copy pass payment_kit compliance checks."""

    def test_creem_catalog_payment_copy_if_present(self) -> None:
        catalog_path = LOOP_17_DIR / "growth" / "creem_catalog.json"
        if not catalog_path.is_file():
            return
        payload = json.loads(catalog_path.read_text(encoding="utf-8"))
        items = payload if isinstance(payload, list) else payload.get("products", payload.get("skus", []))
        self.assertIsInstance(items, list)
        self.assertGreaterEqual(len(items), 1)
        for item in items:
            if not isinstance(item, dict):
                continue
            for field in ("name", "title", "description", "summary", "tagline"):
                val = item.get(field)
                if isinstance(val, str) and val.strip():
                    validate_payment_copy(val)


class TestKernelLawsAndModels(unittest.TestCase):
    """Verify Cosmic Law validators for organisms, Bazaar cards, sorries, and oracles."""

    def test_organism_spec_law_enforcement(self) -> None:
        valid_spec = OrganismSpec(
            organism_id=ORGANISM_ID,
            track="EMPIRE_ORGANISM",
            stage="STAGE_1",
            energy_budget_usd=2.0,
            terminal_inequality="R_0 > 1.0",
            domain_signature=DOMAIN_SIGNATURE,
        )
        validated = validate_organism_spec(valid_spec)
        self.assertEqual(validated.energy_budget_usd, 2.0)

        for bad_override in (
            {"model_id": "unauthorized-model-xyz"},
            {"stage": "STAGE_0", "energy_budget_usd": 2.0},
            {"stage": "STAGE_1", "energy_budget_usd": 16.0},
            {"terminal_inequality": "Operate sms otp brokering service"},
        ):
            payload = valid_spec.to_dict()
            payload.update(bad_override)
            with self.assertRaises(LawViolationError):
                validate_organism_spec(payload)

    def test_bazaar_card_graduation_and_anti_spam(self) -> None:
        public_card = MarketCardRecord(
            card_id="g20_17_margin_tariff_router_v1",
            author_organism_id=ORGANISM_ID,
            track="AXIOM_FORGE",
            is_public=1,
            outputs_spec={
                "format": "json",
                "fields": ["landed_cost", "origin_routes", "defect_spec"],
                "deterministic": True,
            },
            proven_runs=1,
            downstream_callers=[f"{ORGANISM_ID}_smoke_caller"],
            status="PUBLIC_TOLL",
            exclusive_alpha=False,
        )
        checked = validate_bazaar_card(public_card)
        eligible, reason = can_graduate_to_public(checked)
        self.assertTrue(eligible, reason)

        with self.assertRaises(LawViolationError):
            validate_bazaar_card(
                {**public_card.to_dict(), "exclusive_alpha": True, "is_public": 1}
            )

        with self.assertRaises(LawViolationError):
            validate_bazaar_card(
                {**public_card.to_dict(), "track": "EMPIRE_ORGANISM", "is_public": 1}
            )

        with self.assertRaises(LawViolationError):
            validate_bazaar_card(
                {**public_card.to_dict(), "outputs_spec": {}, "is_public": 0}
            )

        self_caller_card = {
            **public_card.to_dict(),
            "downstream_callers": [ORGANISM_ID],
        }
        with self.assertRaises(LawViolationError):
            validate_bazaar_card(self_caller_card)

    def test_oracle_item_law4_validation(self) -> None:
        good = HumanOracleItem(
            item_id="HO-G20-17-01",
            organism_id=ORGANISM_ID,
            action_plain_zh="Confirm Creem checkout link is live",
            one_click_url="https://example.com/checkout",
            prep_completed_pct=99.5,
            expected_value_usd=89.0,
            verified_evidence={"http_status": 200},
            requires_terminal=False,
        )
        self.assertEqual(validate_oracle_item(good).item_id, "HO-G20-17-01")

        for bad_override in (
            {"requires_terminal": True},
            {"prep_completed_pct": 98.5},
            {"verified_evidence": ""},
            {"action_plain_zh": "   "},
            {"one_click_url": ""},
        ):
            payload = good.to_dict()
            payload.update(bad_override)
            with self.assertRaises(LawViolationError):
                validate_oracle_item(payload)

    def test_sorry_bounty_roundtrip_and_market_dedup(self) -> None:
        market = SorryMarket()
        b1 = SorryBounty(
            sorry_id="SORRY-G20-17-001",
            emitter_organism_id=ORGANISM_ID,
            title="Deterministic HTS 2026 tariff route verifier",
            blackbox_contract={"input": "asin_or_fob", "output": "tariff_report_json"},
            acceptance_test_spec="assert report['ok'] is True",
            domain_signature=DOMAIN_SIGNATURE,
        )
        roundtrip = SorryBounty.from_dict(b1.to_dict())
        self.assertEqual(roundtrip.sorry_id, b1.sorry_id)

        market.ingest(b1)
        b2 = SorryBounty(
            sorry_id="SORRY-G20-17-002",
            emitter_organism_id="g20_18_peer_organism",
            title="  Deterministic HTS 2026   tariff route verifier ",
            blackbox_contract={"input": "asin_or_fob", "output": "tariff_report_json"},
            acceptance_test_spec="assert report['ok'] is True",
            domain_signature=DOMAIN_SIGNATURE,
        )
        deduped = market.ingest(b2)
        self.assertEqual(deduped.demand_count, 2)
        resolved = market.resolve_sorry(
            "SORRY-G20-17-001", "g20_17_margin_tariff_router_v1"
        )
        self.assertEqual(resolved.status, "PROVEN")
        self.assertEqual(resolved.proven_card_id, "g20_17_margin_tariff_router_v1")


class TestGenomeSnapshotVerification(unittest.TestCase):
    """Verify GenomeSnapshot SHA-256 tamper detection and energy gate enforcement."""

    def test_checksum_valid_and_tamper_rejected(self) -> None:
        snap = GenomeSnapshot(
            organism_id=ORGANISM_ID,
            generation=1,
            exit_state="PROVEN",
            proven_artifacts=["tests/test_gates.py"],
            bazaar_card_ids=["g20_17_margin_tariff_router_v1"],
            external_receipts=[{"receipt_id": "rcpt_test_1", "net_usd": 29.0}],
            r0_estimate=2.5,
            energy_spent_usd=0.0,
        )
        self.assertEqual(len(snap.checksum_sha256), 64)
        self.assertTrue(snap.verify_checksum())

        tampered = GenomeSnapshot.from_dict(
            {**snap.to_dict(), "r0_estimate": 999.0}
        )
        self.assertFalse(tampered.verify_checksum())

        spec = OrganismSpec(
            organism_id=ORGANISM_ID,
            track="EMPIRE_ORGANISM",
            stage="STAGE_1",
            energy_budget_usd=2.0,
            terminal_inequality="R_0 > 1.0",
            domain_signature=DOMAIN_SIGNATURE,
        )
        denied = evaluate_stage_transition(spec, tampered)
        self.assertFalse(denied["allowed"])
        self.assertIn("checksum", denied["reason"].lower())

        allowed = evaluate_stage_transition(spec, snap)
        self.assertTrue(allowed["allowed"])
        self.assertEqual(allowed["next_stage"], "STAGE_2")


class TestIsolatedHarvestOrganisms(unittest.TestCase):
    """Test harvest_organisms() exclusively inside an isolated TemporaryDirectory."""

    def test_harvest_in_temporary_directory_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = pathlib.Path(tmp_dir)
            loop_dir = tmp_root / "genesis" / "swarm_loops" / "loop_17"
            (loop_dir / "cards").mkdir(parents=True)
            (loop_dir / "sorries").mkdir(parents=True)
            (loop_dir / "oracle").mkdir(parents=True)
            (tmp_root / "genesis" / "state").mkdir(parents=True)

            snap = GenomeSnapshot(
                organism_id=ORGANISM_ID,
                generation=1,
                exit_state="PROVEN",
                proven_artifacts=["tests/test_gates.py"],
                bazaar_card_ids=["g20_17_margin_tariff_router_v1"],
                external_receipts=[{"receipt_id": "rcpt_iso_1", "net_usd": 89.0}],
                r0_estimate=3.0,
                energy_spent_usd=0.0,
            )
            (loop_dir / "genome.json").write_text(
                json.dumps(snap.to_dict(), indent=2), encoding="utf-8"
            )

            card = MarketCardRecord(
                card_id="g20_17_margin_tariff_router_v1",
                author_organism_id=ORGANISM_ID,
                track="AXIOM_FORGE",
                is_public=1,
                outputs_spec={
                    "format": "json",
                    "fields": ["landed_cost", "origin_routes"],
                },
                proven_runs=1,
                downstream_callers=[f"{ORGANISM_ID}_smoke_caller"],
                status="PUBLIC_TOLL",
                exclusive_alpha=False,
            )
            (loop_dir / "cards" / "card.json").write_text(
                json.dumps(card.to_dict(), indent=2), encoding="utf-8"
            )

            sorry = SorryBounty(
                sorry_id="SORRY-ISO-17",
                emitter_organism_id=ORGANISM_ID,
                title="Isolated sorry test",
                blackbox_contract={"in": "x", "out": "y"},
                acceptance_test_spec="assert True",
                domain_signature=DOMAIN_SIGNATURE,
            )
            (loop_dir / "sorries" / "sorry.json").write_text(
                json.dumps(sorry.to_dict(), indent=2), encoding="utf-8"
            )

            oracle = HumanOracleItem(
                item_id="HO-ISO-17",
                organism_id=ORGANISM_ID,
                action_plain_zh="Verify isolated oracle",
                one_click_url="https://example.com/iso",
                prep_completed_pct=100.0,
                expected_value_usd=29.0,
                verified_evidence="ok",
            )
            (loop_dir / "oracle" / "oracle.json").write_text(
                json.dumps(oracle.to_dict(), indent=2), encoding="utf-8"
            )

            summary = harvest_organisms(tmp_root)
            self.assertEqual(summary["warnings"], [])
            self.assertEqual(summary["harvested_genomes"], 1)
            self.assertTrue(summary["genomes"][0]["checksum_valid"])
            self.assertEqual(summary["sorry_market"]["open_count"], 1)
            self.assertEqual(summary["oracle_queue"]["pending_count"], 1)
            self.assertEqual(len(summary["bazaar_cards"]), 1)
            self.assertTrue(
                (tmp_root / "genesis" / "state" / "harvest_snapshot.json").is_file()
            )
            self.assertTrue(
                (tmp_root / "genesis" / "HUMAN_ORACLE_QUEUE.md").is_file()
            )


class TestOnDiskArchivesIfPresent(unittest.TestCase):
    """Validate on-disk cards/, sorries/, oracle/, genome.json, and Edge Hand wrapper once created."""

    def test_on_disk_archives_when_present(self) -> None:
        card_files = sorted((LOOP_17_DIR / "cards").glob("*.json"))
        sorry_files = sorted((LOOP_17_DIR / "sorries").glob("*.json"))
        oracle_files = sorted((LOOP_17_DIR / "oracle").glob("*.json"))
        genome_path = LOOP_17_DIR / "genome.json"
        result_path = LOOP_17_DIR / "result.json"

        self.assertGreaterEqual(len(card_files), 1, "Expected >= 1 Bazaar card in cards/")
        self.assertGreaterEqual(len(sorry_files), 1, "Expected >= 1 SorryBounty in sorries/")
        self.assertGreaterEqual(len(oracle_files), 1, "Expected >= 1 HumanOracleItem in oracle/")
        self.assertTrue(genome_path.is_file(), "Missing loop_17/genome.json")
        self.assertTrue(result_path.is_file(), "Missing loop_17/result.json")

        for cp in card_files:
            card_raw = json.loads(cp.read_text(encoding="utf-8"))
            card = validate_bazaar_card(card_raw)
            if card.is_public == 1:
                eligible, reason = can_graduate_to_public(card)
                self.assertTrue(eligible, reason)
            self.assertEqual(card_raw.get("run_id"), "r_1a30724be612")

        for sp in sorry_files:
            sb = SorryBounty.from_dict(json.loads(sp.read_text(encoding="utf-8")))
            self.assertEqual(sb.emitter_organism_id, ORGANISM_ID)

        for op in oracle_files:
            oi = validate_oracle_item(json.loads(op.read_text(encoding="utf-8")))
            self.assertFalse(oi.requires_terminal)

        snap = GenomeSnapshot.from_dict(
            json.loads(genome_path.read_text(encoding="utf-8"))
        )
        self.assertTrue(snap.verify_checksum())
        self.assertEqual(snap.exit_state, "PROVEN")
        self.assertGreater(snap.r0_estimate, 1.0)
        res_obj = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(res_obj.get("exit_state"), "PROVEN")
        self.assertEqual(res_obj.get("genome_checksum_sha256"), snap.checksum_sha256)

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = pathlib.Path(tmp_dir)
            tmp_loop = tmp_root / "genesis" / "swarm_loops" / "loop_17"
            (tmp_root / "genesis" / "state").mkdir(parents=True)
            for sub in ("cards", "sorries", "oracle"):
                shutil.copytree(LOOP_17_DIR / sub, tmp_loop / sub)
            shutil.copy2(genome_path, tmp_loop / "genome.json")
            summary = harvest_organisms(tmp_root)
            self.assertEqual(summary["warnings"], [])
            self.assertEqual(summary["harvested_genomes"], 1)
            self.assertTrue(summary["genomes"][0]["checksum_valid"])
            self.assertGreaterEqual(len(summary["bazaar_cards"]), 1)
            self.assertGreaterEqual(summary["sorry_market"]["open_count"], 2)
            self.assertGreaterEqual(summary["oracle_queue"]["pending_count"], 1)

    def test_edge_hand_wrapper_if_present(self) -> None:
        wrapper = pathlib.Path(
            "/Users/a1-6/Library/Application Support/causal-bazaar/genesis-loop_17/run_hand.py"
        )
        self.assertTrue(wrapper.is_file(), f"Missing wrapper: {wrapper}")
        proc = subprocess.run(
            [str(wrapper), "--action", "self-test"],
            capture_output=True,
            text=True,
            timeout=20.0,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data.get("ok"), data)
        self.assertTrue(data["result"]["all_assertions_passed"])

        stdin_payload = json.dumps(
            {
                "action": "compare-tariff-routes",
                "fob_usd": 7.40,
                "retail_price_usd": 36.99,
                "hts_code": "8504.40.95.20",
            }
        )
        proc2 = subprocess.run(
            [str(wrapper)],
            input=stdin_payload,
            capture_output=True,
            text=True,
            timeout=20.0,
            check=False,
        )
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        res2 = json.loads(proc2.stdout)
        self.assertTrue(res2.get("ok"), res2)
        self.assertGreaterEqual(res2["result"]["route_count"], 6)


if __name__ == "__main__":
    unittest.main()
