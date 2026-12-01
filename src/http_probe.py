"""Stdlib bidirectional HTTP probe client (`urllib` <-> `curl -K -`).

Features:
- Pure Python 3.15 standard library only (zero external packages, zero ResourceWarnings).
- Explicit `HTTPError` cleanup in `finally` blocks.
- Bidirectional transport: `urllib` with automatic `curl -K -` fallback on SSL/TLS EOF or
  connection reset, plus `prefer_curl=True` (and automatic curl preference for known
  TLS-sensitive hosts like `api.creem.io` and `hts.usitc.gov`) with `urllib` fallback.
- Secrets and headers passed only via `curl -K -` stdin config (never in process argv).
- Exponential backoff retry on transient HTTP codes (408, 425, 429, 500, 502, 503, 504)
  and transport errors.
- Strict `detect_false_200()` rejecting CAPTCHA/anti-bot gates, login walls, soft-404s,
  empty 200 bodies, and JSON error payloads (`ok: false`, `success: false`, `error`, `errors`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import random
import re
import ssl
import subprocess
import time
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

DEFAULT_USER_AGENT = "MarginRadar-G20-17/1.0 (+stdlib)"
_TRANSIENT_HTTP_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})
_DEFAULT_CURL_PREFERRED_HOSTS = frozenset(
    {
        "api.creem.io",
        "test-api.creem.io",
        "hts.usitc.gov",
    }
)

_LOGIN_URL_RE = re.compile(
    r"(?:/login|/signin|/sign-in|/auth/|/oauth|/sso|/session/new|"
    r"accounts\.google\.com|login\.microsoftonline\.com|/ap/signin)",
    re.IGNORECASE,
)
_CAPTCHA_RE = re.compile(
    r"(?:verify\s+you\s+are\s+human|g-recaptcha|hcaptcha|cf-turnstile|cloudflare\s+ray\s+id|"
    r"checking\s+your\s+browser\s+before\s+accessing|attention\s+required!\s*\|\s*cloudflare|"
    r"enable\s+javascript\s+and\s+cookies\s+to\s+continue|enter\s+the\s+characters\s+you\s+see\s+below|"
    r"sorry,\s+we\s+just\s+need\s+to\s+make\s+sure\s+you['’]?re\s+not\s+a\s+robot)",
    re.IGNORECASE,
)
_LOGIN_WALL_BODY_RE = re.compile(
    r"(?:please\s+(?:log|sign)\s+in\s+to\s+(?:continue|view|access)|"
    r"you\s+must\s+be\s+logged\s+in\s+to|session\s+expired.*sign\s+in)",
    re.IGNORECASE,
)
_SOFT_404_TITLE_RE = re.compile(
    r"<title[^>]*>[^<]{0,140}(?:404|not\s+found|page\s+not\s+found|doesn['’]?t\s+exist|error\s+404)[^<]*</title>",
    re.IGNORECASE | re.DOTALL,
)
_SOFT_404_BODY_RE = re.compile(
    r"(?:<h1[^>]*>[^<]{0,100}(?:404|page\s+not\s+found|not\s+found)[^<]*</h1>|"
    r"this\s+page\s+(?:could\s+not\s+be\s+found|does\s+not\s+exist|is\s+unavailable))",
    re.IGNORECASE | re.DOTALL,
)
_FALSE_200_JSON_ERROR_RE = re.compile(
    r'"(?:error|errors)"\s*:\s*(?:"[^"]+"|\{|\[)',
    re.IGNORECASE,
)


class HttpProbeError(RuntimeError):
    """Raised when an HTTP request fails after retries or triggers false-200 rejection."""


@dataclass
class ProbeResponse:
    """Normalized HTTP probe result with transport and interception metadata."""

    ok: bool
    status: Optional[int]
    url: str
    final_url: str
    headers: Dict[str, str] = field(default_factory=dict)
    body_bytes: bytes = b""
    transport: str = "urllib"
    intercepted_reason: Optional[str] = None
    error: Optional[str] = None
    elapsed_ms: int = 0
    attempts: int = 1
    checked_at_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def text(self) -> str:
        return self.body_bytes.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text)

    def to_summary(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "status": self.status,
            "url": self.url,
            "final_url": self.final_url,
            "transport": self.transport,
            "intercepted_reason": self.intercepted_reason,
            "error": self.error,
            "elapsed_ms": self.elapsed_ms,
            "attempts": self.attempts,
            "content_length": len(self.body_bytes),
            "checked_at_utc": self.checked_at_utc,
        }


def _validate_header(name: str, value: str) -> Tuple[str, str]:
    clean_name = str(name).strip()
    clean_val = str(value).strip()
    if not clean_name or "\r" in clean_name or "\n" in clean_name or ":" in clean_name:
        raise ValueError(f"Invalid HTTP header name: {name!r}")
    if "\r" in clean_val or "\n" in clean_val:
        raise ValueError(f"Invalid HTTP header value for {clean_name!r} (contains CR/LF)")
    return clean_name, clean_val


def _curl_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def detect_false_200(
    status: Optional[int],
    final_url: str,
    headers: Mapping[str, str],
    body_text: str,
) -> Optional[str]:
    """Reject CAPTCHA/anti-bot pages, login walls, soft-404s, empty 200s, and JSON error envelopes."""
    if status is None:
        return "no_http_status"
    if status >= 400:
        return f"http_{status}"

    content_type = ""
    for k, v in headers.items():
        if k.lower() == "content-type":
            content_type = v.lower()
            break

    if _LOGIN_URL_RE.search(final_url or ""):
        return "login_wall_redirect"

    sample = body_text[:32768]
    if _CAPTCHA_RE.search(sample):
        return "anti_bot_or_captcha"

    stripped = body_text.strip()
    is_html = ("html" in content_type) or ("<html" in sample[:512].lower())
    if is_html:
        if _LOGIN_WALL_BODY_RE.search(sample) and len(body_text) < 250_000:
            return "login_wall_body"
        if _SOFT_404_TITLE_RE.search(sample):
            return "soft_404_title"
        if len(body_text) < 40_000 and _SOFT_404_BODY_RE.search(sample):
            return "soft_404_body"
        if not stripped:
            return "empty_html_200"

    looks_json = ("json" in content_type) or (
        stripped.startswith("{") and stripped.endswith("}")
    )
    if looks_json:
        if not stripped:
            return "empty_json_200"
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                if parsed.get("ok") is False or parsed.get("success") is False:
                    return "false_200_json_error"
                if parsed.get("error") not in (None, "", False, 0):
                    return "false_200_json_error"
                if parsed.get("errors") not in (None, "", False, 0, [], {}):
                    return "false_200_json_error"
        except json.JSONDecodeError:
            if "json" in content_type or _FALSE_200_JSON_ERROR_RE.search(sample):
                return "invalid_json_200"

    return None


def _request_via_urllib(
    method: str,
    url: str,
    headers: Dict[str, str],
    body: Optional[bytes],
    timeout: float,
) -> ProbeResponse:
    req = urllib_request.Request(url=url, data=body, method=method.upper())
    has_ua = any(k.lower() == "user-agent" for k in headers)
    if not has_ua:
        req.add_header("User-Agent", DEFAULT_USER_AGENT)
    for k, v in headers.items():
        req.add_header(k, v)

    start = time.monotonic()
    try:
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            final_url = resp.geturl() or url
            status = int(resp.status)
            elapsed = int((time.monotonic() - start) * 1000)
            reason = detect_false_200(
                status, final_url, resp_headers, raw.decode("utf-8", errors="replace")
            )
            return ProbeResponse(
                ok=(200 <= status < 400) and (reason is None),
                status=status,
                url=url,
                final_url=final_url,
                headers=resp_headers,
                body_bytes=raw,
                transport="urllib",
                intercepted_reason=reason,
                error=reason,
                elapsed_ms=elapsed,
            )
    except urllib_error.HTTPError as exc:
        try:
            raw = exc.read() if exc.fp is not None else b""
            resp_headers = {
                k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])
            }
            final_url = exc.geturl() or url
            status = int(exc.code)
            reason_text = str(exc.reason)
        finally:
            exc.close()
        elapsed = int((time.monotonic() - start) * 1000)
        return ProbeResponse(
            ok=False,
            status=status,
            url=url,
            final_url=final_url,
            headers=resp_headers,
            body_bytes=raw,
            transport="urllib",
            intercepted_reason=f"http_{status}",
            error=f"HTTP {status}: {reason_text}",
            elapsed_ms=elapsed,
        )


def _request_via_curl(
    method: str,
    url: str,
    headers: Dict[str, str],
    body: Optional[bytes],
    timeout: float,
    follow_redirects: bool = True,
    http11: bool = False,
) -> ProbeResponse:
    """Invoke curl passing URL, headers, and payload via `-K -` stdin (zero secrets in argv)."""
    lines: List[str] = [
        f'url = "{_curl_escape(url)}"',
        f'request = "{_curl_escape(method.upper())}"',
        f"max-time = {max(1, int(round(timeout)))}",
        f"connect-timeout = {max(1, min(15, int(round(timeout))))}",
    ]
    if http11:
        lines.append("http1.1")
    if follow_redirects:
        lines.append("location")
        lines.append("max-redirs = 5")
    has_ua = any(k.lower() == "user-agent" for k in headers)
    if not has_ua:
        lines.append(f'header = "User-Agent: {_curl_escape(DEFAULT_USER_AGENT)}"')
    for k, v in headers.items():
        ck, cv = _validate_header(k, v)
        lines.append(f'header = "{_curl_escape(f"{ck}: {cv}")}"')
    if body is not None:
        text_body = body.decode("utf-8")
        lines.append(f'data-raw = "{_curl_escape(text_body)}"')

    config_stdin = "\n".join(lines) + "\n"
    marker = "__MARGINRADAR_CURL_META__:"
    write_out = f"\n{marker}%{{http_code}}\t%{{url_effective}}\t%{{content_type}}"

    start = time.monotonic()
    try:
        proc = subprocess.run(
            ["curl", "-sS", "-K", "-", "-w", write_out],
            input=config_stdin.encode("utf-8"),
            capture_output=True,
            timeout=timeout + 5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        elapsed = int((time.monotonic() - start) * 1000)
        return ProbeResponse(
            ok=False,
            status=None,
            url=url,
            final_url=url,
            transport="curl",
            intercepted_reason="curl_transport_error",
            error=str(exc),
            elapsed_ms=elapsed,
        )
    elapsed = int((time.monotonic() - start) * 1000)

    if proc.returncode != 0:
        err_msg = (
            proc.stderr.decode("utf-8", errors="replace").strip()
            or f"curl exit {proc.returncode}"
        )
        return ProbeResponse(
            ok=False,
            status=None,
            url=url,
            final_url=url,
            transport="curl",
            intercepted_reason="curl_transport_error",
            error=err_msg,
            elapsed_ms=elapsed,
        )

    raw_out = proc.stdout
    marker_bytes = f"\n{marker}".encode("ascii")
    idx = raw_out.rfind(marker_bytes)
    if idx == -1:
        return ProbeResponse(
            ok=False,
            status=None,
            url=url,
            final_url=url,
            body_bytes=raw_out,
            transport="curl",
            intercepted_reason="curl_parse_error",
            error="Missing curl metadata marker",
            elapsed_ms=elapsed,
        )

    body_bytes = raw_out[:idx]
    meta_str = (
        raw_out[idx + len(marker_bytes) :].decode("utf-8", errors="replace").strip()
    )
    parts = meta_str.split("\t", 2)
    status = int(parts[0]) if parts and parts[0].isdigit() else None
    final_url = parts[1] if len(parts) > 1 and parts[1] else url
    content_type = parts[2] if len(parts) > 2 else ""
    resp_headers = {"content-type": content_type} if content_type else {}

    reason = detect_false_200(
        status,
        final_url,
        resp_headers,
        body_bytes.decode("utf-8", errors="replace"),
    )
    ok = (status is not None and 200 <= status < 400) and (reason is None)
    return ProbeResponse(
        ok=ok,
        status=status,
        url=url,
        final_url=final_url,
        headers=resp_headers,
        body_bytes=body_bytes,
        transport="curl",
        intercepted_reason=reason,
        error=reason if not ok else None,
        elapsed_ms=elapsed,
    )


def _should_fallback_to_curl(exc: BaseException) -> bool:
    if isinstance(exc, ssl.SSLError):
        return True
    if isinstance(exc, urllib_error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, ssl.SSLError):
            return True
        msg = str(reason or exc).lower()
        if any(
            tok in msg
            for tok in ("ssl", "eof", "tls", "handshake", "certificate", "reset")
        ):
            return True
    msg = str(exc).lower()
    return any(
        tok in msg for tok in ("ssl", "eof", "remote end closed", "connection reset")
    )


def probe_http(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[Mapping[str, str]] = None,
    json_body: Optional[Any] = None,
    raw_body: Optional[bytes] = None,
    timeout: float = 15.0,
    retries: int = 2,
    prefer_curl: Optional[bool] = None,
    allow_fallback: bool = True,
    strict_false_200: bool = True,
) -> ProbeResponse:
    """Execute an HTTP request with bidirectional urllib <-> curl(-K -) resilience & backoff."""
    parsed = urllib_parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Unsupported or invalid URL: {url!r}")

    host = (parsed.hostname or "").lower()
    use_curl_first = (
        (host in _DEFAULT_CURL_PREFERRED_HOSTS)
        if prefer_curl is None
        else bool(prefer_curl)
    )

    clean_headers: Dict[str, str] = {}
    if headers:
        for k, v in headers.items():
            ck, cv = _validate_header(k, v)
            clean_headers[ck] = cv

    body_bytes: Optional[bytes] = raw_body
    if json_body is not None:
        body_bytes = json.dumps(json_body, ensure_ascii=True).encode("utf-8")
        if not any(k.lower() == "content-type" for k in clean_headers):
            clean_headers["Content-Type"] = "application/json"

    last_resp: Optional[ProbeResponse] = None
    total_attempts = max(1, int(retries) + 1)

    for attempt in range(1, total_attempts + 1):
        resp: ProbeResponse
        if use_curl_first:
            resp = _request_via_curl(
                method,
                url,
                clean_headers,
                body_bytes,
                timeout,
                http11=(attempt > 1),
            )
            if resp.intercepted_reason == "curl_transport_error" and allow_fallback:
                try:
                    u_resp = _request_via_urllib(
                        method, url, clean_headers, body_bytes, timeout
                    )
                    if u_resp.ok or u_resp.status is not None:
                        resp = u_resp
                except Exception:  # noqa: BLE001
                    pass
        else:
            try:
                resp = _request_via_urllib(
                    method, url, clean_headers, body_bytes, timeout
                )
            except Exception as exc:  # noqa: BLE001
                last_err = str(exc)
                if allow_fallback and _should_fallback_to_curl(exc):
                    resp = _request_via_curl(
                        method,
                        url,
                        clean_headers,
                        body_bytes,
                        timeout,
                        http11=(attempt > 1),
                    )
                else:
                    resp = ProbeResponse(
                        ok=False,
                        status=None,
                        url=url,
                        final_url=url,
                        transport="urllib",
                        intercepted_reason="network_error",
                        error=last_err,
                    )

        resp.attempts = attempt
        if not strict_false_200 and resp.status is not None and 200 <= resp.status < 400:
            if resp.intercepted_reason not in {
                "anti_bot_or_captcha",
                "login_wall_redirect",
                "login_wall_body",
            }:
                resp.ok = True

        last_resp = resp
        if resp.ok:
            return resp

        transient = (resp.status in _TRANSIENT_HTTP_CODES) or (
            resp.status is None
            and resp.intercepted_reason in {"network_error", "curl_transport_error"}
        )
        if not transient or attempt >= total_attempts:
            return resp

        backoff = min(4.0, (0.35 * (2 ** (attempt - 1))) + random.uniform(0.05, 0.2))
        time.sleep(backoff)

    assert last_resp is not None
    return last_resp


def request_json(
    method: str,
    url: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    payload: Optional[Any] = None,
    timeout: float = 20.0,
    retries: int = 2,
    prefer_curl: Optional[bool] = None,
) -> Any:
    """Perform an HTTP JSON API call and return parsed JSON (dict or list), raising HttpProbeError on failure."""
    merged_headers = {"Accept": "application/json"}
    if headers:
        merged_headers.update(headers)
    resp = probe_http(
        url=url,
        method=method,
        headers=merged_headers,
        json_body=payload,
        timeout=timeout,
        retries=retries,
        prefer_curl=prefer_curl,
        strict_false_200=True,
    )
    if not resp.ok:
        snippet = resp.text[:400].strip()
        raise HttpProbeError(
            f"{method.upper()} {url} failed (status={resp.status}, reason={resp.intercepted_reason}, "
            f"transport={resp.transport}): {snippet or resp.error}"
        )
    if not resp.text.strip():
        return {"ok": True, "status": resp.status, "transport": resp.transport}
    try:
        return resp.json()
    except json.JSONDecodeError as exc:
        raise HttpProbeError(f"Invalid JSON from {url}: {exc}") from exc
