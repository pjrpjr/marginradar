"""Unit tests for src/billing.py (payment compliance, 0600 perms, HMAC webhook, WAL CreditLedger, concurrency)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest

LOOP_17_DIR = pathlib.Path("/Users/a1-6/singularity/genesis/swarm_loops/loop_17")
if str(LOOP_17_DIR) not in sys.path:
    sys.path.insert(0, str(LOOP_17_DIR))

from src.billing import (  # noqa: E402
    BillingComplianceError,
    BillingConfigError,
    CreditLedger,
    DEFAULT_SKUS,
    InsufficientCreditsError,
    create_checkout_session,
    hash_identity,
    load_catalog_skus,
    load_payment_config,
    sync_catalog_to_creem,
    validate_payment_copy,
    verify_creem_signature,
)


class TestPaymentComplianceAndConfig(unittest.TestCase):
    """Test copy compliance rules, credential file 0600 enforcement, and identity hashing."""

    def test_validate_payment_copy_accepts_skus_and_rejects_banned_copy(self) -> None:
        for sku in DEFAULT_SKUS:
            validate_payment_copy(f"{sku['name']}. {sku['description']}")
        for sku in load_catalog_skus():
            validate_payment_copy(f"{sku['name']}. {sku['description']}")

        # Negated disclaimers are allowed
        validate_payment_copy(
            "Flat-fee software pack with zero commission and not a law firm or licensed customs brokerage."
        )

        bad_samples = [
            "Pay via Lemon Squeezy checkout",
            "Available on Gumroad",
            "Hosted on Polar.sh",
            "We charge a 15% cut contingency fee on tariff savings",
            "Official CPA firm audit report and legal advice",
            "Send us your portal password to sync",
        ]
        for bad in bad_samples:
            with self.assertRaises(BillingComplianceError, msg=f"Should reject: {bad}"):
                validate_payment_copy(bad)

    def test_credential_file_permissions_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            cred = pathlib.Path(tmp_dir) / "payment.json"
            cred.write_text(
                json.dumps(
                    {
                        "creem_api_key": "creem_test_secret_123",
                        "creem_mode": "test",
                        "creem_webhook_secret": "whsec_secret_456",
                    }
                ),
                encoding="utf-8",
            )
            os.chmod(cred, 0o644)
            with self.assertRaises(BillingConfigError):
                load_payment_config(cred_path=cred, require_cred_file=True)

            os.chmod(cred, 0o600)
            cfg = load_payment_config(cred_path=cred, require_cred_file=True)
            self.assertTrue(cfg.has_creem_key)
            self.assertTrue(cfg.has_webhook_secret)
            redacted = json.dumps(cfg.redacted_status())
            self.assertNotIn("creem_test_secret_123", redacted)
            self.assertNotIn("whsec_secret_456", redacted)

    def test_hash_identity_and_signature(self) -> None:
        h1 = hash_identity("Buyer@Example.COM ")
        h2 = hash_identity("buyer@example.com")
        self.assertEqual(h1, h2)
        self.assertTrue(h1.startswith("acct_"))
        self.assertNotIn("buyer", h1)
        self.assertEqual(hash_identity(h1), h1)

        body = b'{"id":"evt_1","eventType":"checkout.completed"}'
        secret = "whsec_unit_test"
        digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        self.assertTrue(verify_creem_signature(body, digest, secret))
        self.assertTrue(verify_creem_signature(body, f"sha256={digest}", secret))
        self.assertFalse(verify_creem_signature(body, "deadbeef", secret))
        self.assertFalse(verify_creem_signature(body, digest, ""))
        self.assertFalse(verify_creem_signature(b"", digest, secret))


class TestCreditLedgerAndCatalogDryRun(unittest.TestCase):
    """Test SQLite WAL CreditLedger free trial, idempotent webhooks, atomic deductions, and concurrency."""

    def test_free_trial_webhook_and_deduction_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = pathlib.Path(tmp_dir) / "credits.sqlite"
            secret = "whsec_lifecycle_test"
            with CreditLedger(db_path) as ledger:
                acct = hash_identity("seller@brand.test")
                b0 = ledger.get_balance(acct)
                self.assertEqual(b0["credits_balance"], 0)
                self.assertTrue(b0["free_trial_available"])

                t1 = ledger.claim_free_trial(acct)
                self.assertTrue(t1["granted"])
                self.assertEqual(t1["credits_balance"], 1)

                t2 = ledger.claim_free_trial(acct)
                self.assertFalse(t2["granted"])
                self.assertTrue(t2["already_claimed"])
                self.assertEqual(t2["credits_balance"], 1)

                evt = json.dumps(
                    {
                        "id": "evt_pack_100",
                        "eventType": "checkout.completed",
                        "object": {
                            "metadata": {
                                "account_id": acct,
                                "sku_id": "sku_marginradar_pack_100",
                                "credits": 100,
                            },
                            "order": {"amount": 2900, "currency": "USD"},
                        },
                    }
                ).encode("utf-8")
                sig = hmac.new(secret.encode("utf-8"), evt, hashlib.sha256).hexdigest()

                with self.assertRaises(BillingComplianceError):
                    ledger.grant_credits_from_webhook(evt, "invalid_sig", webhook_secret=secret)

                g1 = ledger.grant_credits_from_webhook(evt, sig, webhook_secret=secret)
                self.assertTrue(g1["granted"])
                self.assertFalse(g1["idempotent_replay"])
                self.assertEqual(g1["credits_balance"], 101)

                g2 = ledger.grant_credits_from_webhook(evt, sig, webhook_secret=secret)
                self.assertTrue(g2["idempotent_replay"])
                self.assertFalse(g2["granted"])
                self.assertEqual(g2["credits_balance"], 101)

                # Non-grantable webhook event records event without granting credits
                evt_other = json.dumps({"id": "evt_cancel_1", "eventType": "subscription.canceled"}).encode("utf-8")
                sig_other = hmac.new(secret.encode("utf-8"), evt_other, hashlib.sha256).hexdigest()
                g_other = ledger.grant_credits_from_webhook(evt_other, sig_other, webhook_secret=secret)
                self.assertFalse(g_other["granted"])
                self.assertEqual(g_other["credits_added"], 0)

                # Atomic deduction + idempotent replay
                d1 = ledger.deduct_credit(acct, 50, idem_key="run_abc")
                self.assertEqual(d1["credits_balance"], 51)
                d2 = ledger.deduct_credit(acct, 50, idem_key="run_abc")
                self.assertTrue(d2["idempotent_replay"])
                self.assertEqual(d2["credits_balance"], 51)

                with self.assertRaises(InsufficientCreditsError):
                    ledger.deduct_credit(acct, 999)

    def test_concurrent_deductions_never_go_negative(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = pathlib.Path(tmp_dir) / "concurrent.sqlite"
            secret = "whsec_conc"
            with CreditLedger(db_path) as ledger:
                acct = hash_identity("concurrent@brand.test")
                evt = json.dumps(
                    {
                        "id": "evt_conc_10",
                        "eventType": "order.paid",
                        "object": {"metadata": {"account_id": acct, "credits": 10}},
                    }
                ).encode("utf-8")
                sig = hmac.new(secret.encode("utf-8"), evt, hashlib.sha256).hexdigest()
                ledger.grant_credits_from_webhook(evt, sig, webhook_secret=secret)

                successes = []
                failures = []
                lock = threading.Lock()

                def _worker(idx: int) -> None:
                    try:
                        ledger.deduct_credit(acct, 1, idem_key=f"conc_{idx}")
                        with lock:
                            successes.append(idx)
                    except InsufficientCreditsError:
                        with lock:
                            failures.append(idx)

                threads = [threading.Thread(target=_worker, args=(i,)) for i in range(18)]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join(timeout=5.0)

                self.assertEqual(len(successes), 10)
                self.assertEqual(len(failures), 8)
                self.assertEqual(ledger.get_balance(acct)["credits_balance"], 0)

    def test_sync_and_checkout_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            state_path = pathlib.Path(tmp_dir) / "state.json"
            sync_res = sync_catalog_to_creem(execute=False, state_path=state_path)
            self.assertTrue(sync_res["ok"])
            self.assertEqual(sync_res["sku_count"], 3)
            self.assertFalse(sync_res["executed_live"])

            for sid in (
                "sku_marginradar_pack_100",
                "sku_marginradar_seller_pro_89",
                "sku_marginradar_agency_1000",
            ):
                chk = create_checkout_session(
                    sku_id=sid,
                    customer_email="buyer@example.com",
                    state_path=state_path,
                    dry_run=True,
                )
                self.assertTrue(chk["ok"])
                self.assertTrue(chk["dry_run"])
                self.assertIn("https://", chk["checkout_url"])

            with self.assertRaises(ValueError):
                create_checkout_session(sku_id="sku_does_not_exist", state_path=state_path, dry_run=True)


if __name__ == "__main__":
    unittest.main()
