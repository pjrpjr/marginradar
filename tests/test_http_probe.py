"""Unit tests for src/http_probe.py (bidirectional urllib <-> curl -K -, false-200 detection, retries)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import pathlib
import ssl
import subprocess
import sys
import threading
import unittest
from unittest import mock

LOOP_17_DIR = pathlib.Path("/Users/a1-6/singularity/genesis/swarm_loops/loop_17")
if str(LOOP_17_DIR) not in sys.path:
    sys.path.insert(0, str(LOOP_17_DIR))

from src import http_probe  # noqa: E402
from src.http_probe import (  # noqa: E402
    HttpProbeError,
    ProbeResponse,
    detect_false_200,
    probe_http,
    request_json,
)


class _StubHandler(BaseHTTPRequestHandler):
    retry_counter = {"503_hits": 0}

    def log_message(self, fmt: str, *args) -> None:
        return

    def _reply(self, code: int, body: bytes, content_type: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/ok-json":
            self._reply(200, json.dumps({"ok": True, "value": 42}).encode("utf-8"))
        elif self.path == "/false-200-json":
            self._reply(200, json.dumps({"ok": False, "error": "quota exceeded"}).encode("utf-8"))
        elif self.path == "/captcha-200":
            self._reply(
                200,
                b"<html><head><title>Just a moment</title></head><body>Please verify you are human (cf-turnstile)</body></html>",
                "text/html",
            )
        elif self.path == "/soft-404":
            self._reply(
                200,
                b"<html><head><title>404 Page Not Found</title></head><body><h1>Page Not Found</h1></body></html>",
                "text/html",
            )
        elif self.path == "/http-404":
            self._reply(404, b'{"error": "missing"}')
        elif self.path == "/flaky-503":
            self.retry_counter["503_hits"] += 1
            if self.retry_counter["503_hits"] == 1:
                self._reply(503, b'{"error": "temporary overload"}')
            else:
                self._reply(200, b'{"ok": true, "recovered": true}')
        else:
            self._reply(404, b'{"error": "unknown"}')

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8"))
        self._reply(
            200,
            json.dumps(
                {
                    "ok": True,
                    "echo": data,
                    "auth_present": bool(self.headers.get("X-Api-Key")),
                }
            ).encode("utf-8"),
        )


class TestFalse200Detection(unittest.TestCase):
    """Verify strict false-200 rejection across CAPTCHA, login walls, soft-404, and JSON error envelopes."""

    def test_detect_false_200_cases(self) -> None:
        self.assertEqual(detect_false_200(None, "https://a.test", {}, ""), "no_http_status")
        self.assertEqual(detect_false_200(500, "https://a.test", {}, "err"), "http_500")
        self.assertEqual(
            detect_false_200(200, "https://a.test/login?next=/app", {"content-type": "text/html"}, "<html>ok</html>"),
            "login_wall_redirect",
        )
        self.assertEqual(
            detect_false_200(
                200,
                "https://a.test/item",
                {"content-type": "text/html"},
                "<html><body>Checking your browser before accessing this site</body></html>",
            ),
            "anti_bot_or_captcha",
        )
        self.assertEqual(
            detect_false_200(
                200,
                "https://a.test/item",
                {"content-type": "text/html"},
                "<html><body>Please sign in to continue viewing this catalog.</body></html>",
            ),
            "login_wall_body",
        )
        self.assertEqual(
            detect_false_200(
                200,
                "https://a.test/missing",
                {"content-type": "text/html"},
                "<html><head><title>404 Not Found</title></head><body>Oops</body></html>",
            ),
            "soft_404_title",
        )
        self.assertEqual(
            detect_false_200(
                200,
                "https://a.test/api",
                {"content-type": "application/json"},
                '{"ok": false, "message": "failed"}',
            ),
            "false_200_json_error",
        )
        self.assertEqual(
            detect_false_200(
                200,
                "https://a.test/api",
                {"content-type": "application/json"},
                '{"error": "rate_limit"}',
            ),
            "false_200_json_error",
        )
        self.assertEqual(
            detect_false_200(
                200,
                "https://a.test/api",
                {"content-type": "application/json"},
                "   ",
            ),
            "empty_json_200",
        )
        self.assertIsNone(
            detect_false_200(
                200,
                "https://a.test/api",
                {"content-type": "application/json"},
                '{"ok": true, "rows": [1, 2, 3]}',
            )
        )


class TestHttpProbeLocalServerAndFallback(unittest.TestCase):
    """Test real local HTTP server roundtrips, retries, header safety, and urllib <-> curl fallback."""

    @classmethod
    def setUpClass(cls) -> None:
        ThreadingHTTPServer.allow_reuse_address = True
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=3.0)

    def test_urllib_ok_false_200_and_http_error_cleanup(self) -> None:
        ok_resp = probe_http(f"{self.base}/ok-json", prefer_curl=False, retries=0)
        self.assertTrue(ok_resp.ok)
        self.assertEqual(ok_resp.status, 200)
        self.assertEqual(ok_resp.json()["value"], 42)
        self.assertEqual(ok_resp.transport, "urllib")

        false_json = probe_http(f"{self.base}/false-200-json", prefer_curl=False, retries=0)
        self.assertFalse(false_json.ok)
        self.assertEqual(false_json.intercepted_reason, "false_200_json_error")

        captcha = probe_http(f"{self.base}/captcha-200", prefer_curl=False, retries=0)
        self.assertFalse(captcha.ok)
        self.assertEqual(captcha.intercepted_reason, "anti_bot_or_captcha")

        soft_404 = probe_http(f"{self.base}/soft-404", prefer_curl=False, retries=0)
        self.assertFalse(soft_404.ok)
        self.assertEqual(soft_404.intercepted_reason, "soft_404_title")

        err_404 = probe_http(f"{self.base}/http-404", prefer_curl=False, retries=0)
        self.assertFalse(err_404.ok)
        self.assertEqual(err_404.status, 404)

        with self.assertRaises(HttpProbeError):
            request_json("GET", f"{self.base}/http-404", prefer_curl=False, retries=0)

    def test_transient_503_retry_recovers(self) -> None:
        _StubHandler.retry_counter["503_hits"] = 0
        with mock.patch.object(http_probe.time, "sleep", return_value=None):
            resp = probe_http(f"{self.base}/flaky-503", prefer_curl=False, retries=2)
        self.assertTrue(resp.ok)
        self.assertEqual(resp.attempts, 2)
        self.assertTrue(resp.json()["recovered"])

    def test_curl_stdin_keeps_secrets_out_of_argv(self) -> None:
        secret_key = "creem_super_secret_token_xyz"
        captured_argv = []
        captured_stdin = []
        real_run = subprocess.run

        def _spy_run(cmd, *args, **kwargs):
            captured_argv.append(list(cmd))
            captured_stdin.append(kwargs.get("input", b"").decode("utf-8", errors="replace"))
            return real_run(cmd, *args, **kwargs)

        with mock.patch.object(http_probe.subprocess, "run", side_effect=_spy_run):
            data = request_json(
                "POST",
                f"{self.base}/echo",
                headers={"X-Api-Key": secret_key},
                payload={"hello": "marginradar"},
                prefer_curl=True,
                retries=0,
            )

        self.assertTrue(data["ok"])
        self.assertTrue(data["auth_present"])
        self.assertEqual(data["echo"]["hello"], "marginradar")
        self.assertEqual(len(captured_argv), 1)
        joined_argv = " ".join(captured_argv[0])
        self.assertNotIn(secret_key, joined_argv)
        self.assertIn("-K", captured_argv[0])
        self.assertIn(secret_key, captured_stdin[0])

    def test_bidirectional_fallback_urllib_ssl_to_curl_and_curl_to_urllib(self) -> None:
        curl_resp = ProbeResponse(
            ok=True,
            status=200,
            url="https://example.test/data",
            final_url="https://example.test/data",
            body_bytes=b'{"ok": true, "via": "curl"}',
            transport="curl",
        )
        with (
            mock.patch.object(
                http_probe,
                "_request_via_urllib",
                side_effect=ssl.SSLError("EOF occurred in violation of protocol"),
            ),
            mock.patch.object(http_probe, "_request_via_curl", return_value=curl_resp) as m_curl,
        ):
            res = probe_http("https://example.test/data", prefer_curl=False, retries=0)
        self.assertTrue(res.ok)
        self.assertEqual(res.transport, "curl")
        m_curl.assert_called_once()

        urllib_resp = ProbeResponse(
            ok=True,
            status=200,
            url="https://api.creem.io/v1/products/search",
            final_url="https://api.creem.io/v1/products/search",
            body_bytes=b'{"items": []}',
            transport="urllib",
        )
        curl_fail = ProbeResponse(
            ok=False,
            status=None,
            url="https://api.creem.io/v1/products/search",
            final_url="https://api.creem.io/v1/products/search",
            transport="curl",
            intercepted_reason="curl_transport_error",
            error="curl exit 35",
        )
        with (
            mock.patch.object(http_probe, "_request_via_curl", return_value=curl_fail),
            mock.patch.object(http_probe, "_request_via_urllib", return_value=urllib_resp) as m_urllib,
        ):
            res2 = probe_http("https://api.creem.io/v1/products/search", prefer_curl=True, retries=0)
        self.assertTrue(res2.ok)
        self.assertEqual(res2.transport, "urllib")
        m_urllib.assert_called_once()

    def test_invalid_url_and_header_crlf_rejected(self) -> None:
        with self.assertRaises(ValueError):
            probe_http("ftp://example.com/file")
        with self.assertRaises(ValueError):
            probe_http("https://example.com", headers={"X-Bad\r\nInjected": "1"})
        with self.assertRaises(ValueError):
            probe_http("https://example.com", headers={"X-Ok": "val\r\nEvil: 1"})


if __name__ == "__main__":
    unittest.main()
