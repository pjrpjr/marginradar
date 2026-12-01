"""End-to-end tests for src/server.py, src/mcp_handler.py, and run_hand.py CLI."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib import error as urllib_error
from urllib import request as urllib_request

LOOP_17_DIR = pathlib.Path("/Users/a1-6/singularity/genesis/swarm_loops/loop_17")
if str(LOOP_17_DIR) not in sys.path:
    sys.path.insert(0, str(LOOP_17_DIR))

from src.server import create_server  # noqa: E402


def _http_call(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req = urllib_request.Request(url=url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib_request.urlopen(req, timeout=15.0) as resp:
            return int(resp.status), {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib_error.HTTPError as exc:
        try:
            raw = exc.read() if exc.fp is not None else b""
            hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
            return int(exc.code), hdrs, raw
        finally:
            exc.close()


class TestMarginRadarServerAndMcp(unittest.TestCase):
    """Spin up an isolated ephemeral ThreadingHTTPServer and verify all HTTP + MCP endpoints."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = pathlib.Path(self._tmp.name)
        self.webhook_secret = "whsec_server_e2e_test"
        self.cred_path = self.tmp_path / "payment.json"
        self.cred_path.write_text(
            json.dumps(
                {
                    "creem_api_key": "",
                    "creem_mode": "test",
                    "creem_webhook_secret": self.webhook_secret,
                }
            ),
            encoding="utf-8",
        )
        os.chmod(self.cred_path, 0o600)

        self.guides_dir = self.tmp_path / "guides"
        self.guides_dir.mkdir()
        (self.guides_dir / "section-301-guide.md").write_text(
            "# 2026 Section 301 Tariff Guide\nDeterministic guide body.\n",
            encoding="utf-8",
        )

        self.httpd, self.app = create_server(
            "127.0.0.1",
            0,
            db_path=self.tmp_path / "credits.sqlite",
            cache_db_path=self.tmp_path / "cache.sqlite",
            guides_dir=self.guides_dir,
            cred_path=self.cred_path,
        )
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.app.close()
        self.thread.join(timeout=3.0)
        self._tmp.cleanup()

    def test_get_routes_guides_and_security(self) -> None:
        st, hdrs, raw = _http_call(f"{self.base}/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", hdrs.get("content-type", ""))
        self.assertIn(b"MarginRadar", raw)

        st, _, raw = _http_call(f"{self.base}/health")
        self.assertEqual(st, 200)
        health = json.loads(raw)
        self.assertTrue(health["ok"])
        self.assertIn("cache", health)

        st, _, raw = _http_call(f"{self.base}/api/catalog")
        self.assertEqual(st, 200)
        cat = json.loads(raw)
        self.assertEqual(cat["count"], 3)

        st, _, _ = _http_call(f"{self.base}/api/credits")
        self.assertEqual(st, 400)

        st, _, raw = _http_call(f"{self.base}/api/credits?email=alice@brand.test")
        self.assertEqual(st, 200)
        bal = json.loads(raw)
        self.assertEqual(bal["credits"], 0)
        self.assertTrue(bal["free_trial_available"])

        st, _, _ = _http_call(f"{self.base}/api/hts-lookup")
        self.assertEqual(st, 400)

        st, _, raw = _http_call(f"{self.base}/api/hts-lookup?q=8504.40&live=0")
        self.assertEqual(st, 200)
        hts_data = json.loads(raw)
        self.assertEqual(hts_data["query"], "8504.40")

        st, _, raw = _http_call(f"{self.base}/llms.txt")
        self.assertEqual(st, 200)
        self.assertIn(b"MarginRadar", raw)

        st, _, raw = _http_call(f"{self.base}/skill.md")
        self.assertEqual(st, 200)
        self.assertIn(b"MarginRadar", raw)

        st, _, raw = _http_call(f"{self.base}/guides/")
        self.assertEqual(st, 200)
        self.assertIn(b"section-301-guide", raw)

        st, _, raw = _http_call(f"{self.base}/guides/section-301-guide")
        self.assertEqual(st, 200)
        self.assertIn(b"Section 301", raw)

        # Path traversal attempt rejected
        st, _, _ = _http_call(f"{self.base}/guides/..%2Fpayment.json")
        self.assertIn(st, (400, 404))

        # CORS preflight
        st, hdrs, _ = _http_call(f"{self.base}/api/analyze", method="OPTIONS")
        self.assertEqual(st, 204)
        self.assertEqual(hdrs.get("access-control-allow-origin"), "*")

        # Unknown route -> 404 with structured error envelope
        st, _, raw_404 = _http_call(f"{self.base}/does-not-exist")
        self.assertEqual(st, 404)
        err_404 = json.loads(raw_404)
        self.assertFalse(err_404["ok"])
        for field in ("error_code", "user_message", "recovery_hint"):
            self.assertIn(field, err_404)

    def test_try_free_credit_gate_webhook_and_checkout_flow(self) -> None:
        # Instant try-free works without account
        st, _, raw = _http_call(
            f"{self.base}/api/try-free",
            method="POST",
            body=json.dumps({"preset": "gan_charger_65w", "allow_live": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st, 200)
        res = json.loads(raw)
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "try_free")
        self.assertGreaterEqual(res["tariff_routes"]["route_count"], 6)

        # Credit-metered /api/analyze auto-grants 1 free trial credit then deducts it
        st1, _, raw1 = _http_call(
            f"{self.base}/api/analyze",
            method="POST",
            body=json.dumps(
                {
                    "preset": "insulated_tumbler_40oz",
                    "email": "founder@brand.test",
                    "allow_live": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st1, 200)
        d1 = json.loads(raw1)
        self.assertTrue(d1["free_trial_grant"]["granted"])
        self.assertEqual(d1["billing_deduction"]["credits_balance"], 0)
        acct_id = d1["billing_deduction"]["account_id"]

        # Second metered call without top-up returns 402 INSUFFICIENT_CREDITS
        st2, _, raw2 = _http_call(
            f"{self.base}/api/analyze",
            method="POST",
            body=json.dumps(
                {
                    "preset": "insulated_tumbler_40oz",
                    "email": "founder@brand.test",
                    "allow_live": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st2, 402)
        self.assertEqual(json.loads(raw2)["error_code"], "INSUFFICIENT_CREDITS")

        # Bad webhook signature rejected with 401
        wh_body = json.dumps(
            {
                "id": "evt_srv_100",
                "eventType": "checkout.completed",
                "object": {
                    "metadata": {
                        "account_id": acct_id,
                        "sku_id": "sku_marginradar_pack_100",
                        "credits": 100,
                    },
                    "order": {"amount": 2900, "currency": "USD"},
                },
            }
        ).encode("utf-8")
        st_bad, _, _ = _http_call(
            f"{self.base}/api/webhooks/creem",
            method="POST",
            body=wh_body,
            headers={"Content-Type": "application/json", "creem-signature": "bad_sig"},
        )
        self.assertEqual(st_bad, 401)

        # Valid webhook signature grants 100 credits idempotently
        good_sig = hmac.new(self.webhook_secret.encode("utf-8"), wh_body, hashlib.sha256).hexdigest()
        st_wh, _, raw_wh = _http_call(
            f"{self.base}/api/webhooks/creem",
            method="POST",
            body=wh_body,
            headers={"Content-Type": "application/json", "creem-signature": good_sig},
        )
        self.assertEqual(st_wh, 200)
        self.assertEqual(json.loads(raw_wh)["credits_balance"], 100)

        # Metered /api/analyze now succeeds and leaves 99 credits
        st3, _, raw3 = _http_call(
            f"{self.base}/api/analyze",
            method="POST",
            body=json.dumps(
                {
                    "preset": "gan_charger_65w",
                    "email": "founder@brand.test",
                    "allow_live": False,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st3, 200)
        self.assertEqual(json.loads(raw3)["billing_deduction"]["credits_balance"], 99)

        # Tariff routes + alias + reviews-analyze + checkout
        for route_ep in ("/api/tariff-routes", "/api/compare-tariff-routes"):
            st_r, _, raw_r = _http_call(
                f"{self.base}{route_ep}",
                method="POST",
                body=json.dumps({"fob_usd": 6.5, "retail_price_usd": 34.99, "hts_code": "8504.40.95"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st_r, 200)
            self.assertGreaterEqual(json.loads(raw_r)["route_count"], 6)

        st_rev, _, raw_rev = _http_call(
            f"{self.base}/api/reviews-analyze",
            method="POST",
            body=json.dumps({"reviews": ["Box arrived crushed and charger overheats!"]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_rev, 200)
        self.assertEqual(json.loads(raw_rev)["bucket_taxonomy_size"], 10)

        st_rev_bad, _, _ = _http_call(
            f"{self.base}/api/reviews-analyze",
            method="POST",
            body=json.dumps({"reviews": "not-a-list"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_rev_bad, 400)

        st_chk, _, raw_chk = _http_call(
            f"{self.base}/api/checkout",
            method="POST",
            body=json.dumps({"sku_id": "sku_marginradar_pack_100", "email": "buyer@brand.test", "dry_run": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_chk, 200)
        self.assertIn("checkout_url", json.loads(raw_chk))

    def test_mcp_jsonrpc_protocol_and_all_five_tools(self) -> None:
        def _mcp(payload: dict) -> dict:
            st, _, raw = _http_call(
                f"{self.base}/mcp",
                method="POST",
                body=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st, 200)
            return json.loads(raw)

        init = _mcp({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "marginradar")

        self.assertTrue(_mcp({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"]["pong"])

        tools = _mcp({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(
            names,
            {
                "analyze_product",
                "compare_tariff_routes",
                "lookup_hts_rate",
                "extract_review_gaps",
                "get_marginradar_catalog",
            },
        )

        # Call all 5 tools offline
        for idx, (tool_name, args) in enumerate(
            [
                ("analyze_product", {"preset": "gan_charger_65w", "allow_live": False}),
                ("compare_tariff_routes", {"fob_usd": 7.0, "retail_price_usd": 35.0, "hts_code": "8504.40.95"}),
                ("lookup_hts_rate", {"query": "8504.40", "allow_live": False}),
                ("extract_review_gaps", {"reviews": ["Gasket leaks and box crushed"]}),
                ("get_marginradar_catalog", {}),
            ],
            start=10,
        ):
            res = _mcp(
                {
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": args},
                }
            )
            self.assertFalse(res["result"]["isError"], f"Tool {tool_name} errored: {res}")
            self.assertIn("structuredContent", res["result"])

        # Unknown tool -> JSON-RPC -32601
        unk = _mcp(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "no_such_tool", "arguments": {}},
            }
        )
        self.assertEqual(unk["error"]["code"], -32601)

        # Invalid jsonrpc version -> -32600
        bad_ver = _mcp({"jsonrpc": "1.0", "id": 100, "method": "ping"})
        self.assertEqual(bad_ver["error"]["code"], -32600)


class TestRunHandCliSubprocess(unittest.TestCase):
    """Black-box subprocess tests of loop_17/run_hand.py under python3 -W error."""

    def test_run_hand_self_test_and_offline_actions(self) -> None:
        script = str(LOOP_17_DIR / "run_hand.py")
        proc = subprocess.run(
            [sys.executable, "-W", "error", script, "--action", "self-test"],
            capture_output=True,
            text=True,
            timeout=20.0,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(data["result"]["all_assertions_passed"])

        proc_cat = subprocess.run(
            [sys.executable, "-W", "error", script, "--action", "catalog"],
            capture_output=True,
            text=True,
            timeout=15.0,
            check=False,
        )
        self.assertEqual(proc_cat.returncode, 0, proc_cat.stderr)
        self.assertEqual(json.loads(proc_cat.stdout)["result"]["count"], 3)

        proc_routes = subprocess.run(
            [
                sys.executable,
                "-W",
                "error",
                script,
                "--action",
                "compare-tariff-routes",
                "--input-json",
                json.dumps({"fob_usd": 5.8, "retail_price_usd": 34.95, "hts_code": "9617.00.30.00"}),
            ],
            capture_output=True,
            text=True,
            timeout=15.0,
            check=False,
        )
        self.assertEqual(proc_routes.returncode, 0, proc_routes.stderr)
        self.assertGreaterEqual(json.loads(proc_routes.stdout)["result"]["route_count"], 6)


if __name__ == "__main__":
    unittest.main()
