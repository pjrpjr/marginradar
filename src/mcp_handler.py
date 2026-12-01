"""JSON-RPC 2.0 Model Context Protocol (MCP) handler for MarginRadar (`POST /mcp`).

Pure Python 3.15 stdlib only:
- Implements `initialize`, `notifications/initialized`, `ping`, `tools/list`, and `tools/call`.
- Exposes 5 MarginRadar tools:
  1. `analyze_product`
  2. `compare_tariff_routes`
  3. `lookup_hts_rate`
  4. `extract_review_gaps`
  5. `get_marginradar_catalog`
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Optional

from . import __version__
from .billing import load_catalog_skus
from .margin_engine import analyze_product
from .product_intel import cluster_review_defects
from .tariff_engine import (
    VerifiedCache,
    compare_tariff_routes,
    lookup_uk_tariff,
    lookup_usitc_hts,
)

MCP_PROTOCOL_VERSION = "2025-03-26"

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "analyze_product",
        "description": (
            "Run full 2026 MarginRadar cross-border sourcing analysis: live USITC HTS & FX lookup, "
            "multi-origin tariff route switch (CN vs VN vs MX USMCA vs IN vs TH), Amazon FBA / Shopify DTC / "
            "TikTok Shop unit economics, +10%/+25%/+50% tariff shock stress test, 1-to-3-star review defect "
            "factory spec, 0-100 Radar Score, verdict, and SHA-256 attestation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Product keyword, Amazon URL/ASIN, or Shopify URL"},
                "preset": {"type": "string", "description": "Optional preset id (gan_charger_65w, insulated_tumbler_40oz, anc_earbuds_pro, smart_pet_feeder, silicone_air_fryer_liner, aluminum_laptop_stand)"},
                "hts_code": {"type": "string", "description": "Optional explicit HTS code override (e.g. 8504.40.95)"},
                "retail_price_usd": {"type": "number", "description": "Target retail price in USD"},
                "fob_usd": {"type": "number", "description": "Factory FOB unit cost in USD (China baseline)"},
                "unit_weight_kg": {"type": "number", "description": "Unit packaged weight in kg"},
                "weight_lb": {"type": "number", "description": "Optional unit packaged weight in lb (converted to kg)"},
                "order_qty": {"type": "integer", "description": "Shipment batch quantity (default 1000)"},
                "monthly_units": {"type": "integer", "description": "Estimated monthly unit sales volume"},
                "destination_country": {"type": "string", "description": "Destination market: US, EU, UK, CA, or AU"},
                "reviews": {"type": "array", "items": {"type": "string"}, "description": "Optional 1-to-3-star review texts"},
                "allow_live": {"type": "boolean", "description": "Whether to query live USITC/FX APIs (default true)"},
            },
        },
    },
    {
        "name": "compare_tariff_routes",
        "description": (
            "Rank 6+ multi-origin cross-border routes (CN-Sea-LCL, CN-Sea-FCL, CN-Air-DDP, VN-Sea-LCL, "
            "MX-Truck-USMCA, MX-Truck-NonUSMCA, IN-Sea-LCL, TH-Sea-LCL, MY-Sea-LCL) with 2026 Section 301, "
            "reciprocal duties, US MPF/HMF, Section 321 warnings, transit days, net margin, and annual savings."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["fob_usd", "retail_price_usd", "hts_code"],
            "properties": {
                "fob_usd": {"type": "number"},
                "retail_price_usd": {"type": "number"},
                "hts_code": {"type": "string"},
                "mfn_rate": {"type": "number", "description": "Base MFN rate as decimal (e.g. 0.035 for 3.5%)"},
                "unit_weight_kg": {"type": "number"},
                "weight_lb": {"type": "number"},
                "order_qty": {"type": "integer"},
                "monthly_units": {"type": "integer"},
                "destination_country": {"type": "string"},
            },
        },
    },
    {
        "name": "lookup_hts_rate",
        "description": (
            "Query live USITC HTS REST API (and optionally UK Trade Tariff API v2) with 30-day verified "
            "SQLite WAL cache to retrieve HTS classifications and general column-1 MFN rates."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "description": "HTS prefix (e.g. 8504.40) or product keyword"},
                "include_uk": {"type": "boolean", "description": "Also query UK Trade Tariff API v2"},
                "limit": {"type": "integer", "description": "Maximum rows to return (default 8)"},
                "allow_live": {"type": "boolean", "description": "Allow live upstream API query (default true)"},
            },
        },
    },
    {
        "name": "extract_review_gaps",
        "description": (
            "Deterministically cluster 1-to-3-star product reviews into 10 engineering defect buckets and "
            "generate a factory BOM/QC upgrade RFQ specification with estimated FOB delta and return reduction."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["reviews"],
            "properties": {
                "product_title": {"type": "string"},
                "reviews": {
                    "type": "array",
                    "description": "Array of review strings or {rating, title, body} objects",
                },
            },
        },
    },
    {
        "name": "get_marginradar_catalog",
        "description": "List MarginRadar flat-fee prepaid credit packs and Seller Pro subscription SKUs.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _weight_kg_from_args(args: Mapping[str, Any], default: Optional[float] = None) -> Optional[float]:
    if args.get("unit_weight_kg") is not None:
        return float(args["unit_weight_kg"])
    if args.get("weight_lb") is not None:
        return round(float(args["weight_lb"]) * 0.45359237, 4)
    return default


def _jsonrpc_ok(req_id: Any, result: Any) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> Dict[str, Any]:
    err: Dict[str, Any] = {"code": int(code), "message": str(message)}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_mcp_request(
    payload: Any,
    *,
    cache: Optional[VerifiedCache] = None,
    catalog_path: Any = None,
    state_path: Any = None,
) -> Dict[str, Any]:
    """Dispatch a single JSON-RPC 2.0 MCP request object and return the JSON-RPC response dict."""
    if not isinstance(payload, dict):
        return _jsonrpc_error(None, -32600, "Invalid Request: JSON body must be an object.")

    req_id = payload.get("id")
    if payload.get("jsonrpc") != "2.0":
        return _jsonrpc_error(req_id, -32600, "Invalid Request: jsonrpc must be '2.0'.")

    method = str(payload.get("method") or "").strip()
    params = payload.get("params") or {}
    if not isinstance(params, dict):
        return _jsonrpc_error(req_id, -32602, "Invalid params: must be an object.")

    if method == "initialize":
        return _jsonrpc_ok(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {
                    "name": "marginradar",
                    "title": "MarginRadar 2026 Cross-Border Tariff & Sourcing Radar",
                    "version": __version__,
                },
            },
        )

    if method == "notifications/initialized":
        return _jsonrpc_ok(req_id, {"acknowledged": True})

    if method == "ping":
        return _jsonrpc_ok(req_id, {"pong": True})

    if method == "tools/list":
        return _jsonrpc_ok(req_id, {"tools": MCP_TOOLS})

    if method == "tools/call":
        tool_name = str(params.get("name") or "").strip()
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid arguments: must be a JSON object.")

        try:
            tool_result = _dispatch_tool(
                tool_name,
                args,
                cache=cache,
                catalog_path=catalog_path,
                state_path=state_path,
            )
        except KeyError:
            return _jsonrpc_error(req_id, -32601, f"Unknown MCP tool: {tool_name!r}")
        except Exception as exc:  # noqa: BLE001
            return _jsonrpc_ok(
                req_id,
                {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}],
                },
            )

        return _jsonrpc_ok(
            req_id,
            {
                "isError": False,
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(tool_result, ensure_ascii=False),
                    }
                ],
                "structuredContent": tool_result,
            },
        )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method!r}")


def _dispatch_tool(
    tool_name: str,
    args: Mapping[str, Any],
    *,
    cache: Optional[VerifiedCache] = None,
    catalog_path: Any = None,
    state_path: Any = None,
) -> Dict[str, Any]:
    if tool_name == "analyze_product":
        return analyze_product(
            query=str(args.get("query") or ""),
            url=str(args.get("url") or ""),
            asin=str(args.get("asin") or ""),
            preset=str(args.get("preset") or ""),
            title=str(args.get("title") or ""),
            category=str(args.get("category") or ""),
            retail_price_usd=args.get("retail_price_usd"),
            fob_usd=args.get("fob_usd"),
            unit_weight_kg=_weight_kg_from_args(args),
            dimensions_in=args.get("dimensions_in"),
            order_qty=int(args.get("order_qty") or 1000),
            monthly_units=args.get("monthly_units"),
            destination_country=str(args.get("destination_country") or "US"),
            hts_code=args.get("hts_code") or args.get("hts_hint"),
            tacos_pct=float(args.get("tacos_pct") or 15.0),
            return_rate_pct=float(args.get("return_rate_pct") or 5.0),
            peak_fourth_quarter=bool(args.get("peak_fourth_quarter", False)),
            reviews=args.get("reviews"),
            bazaar_payload=args.get("bazaar_payload"),
            cache=cache,
            allow_live=bool(args.get("allow_live", True)),
        )

    if tool_name == "compare_tariff_routes":
        hts_raw = str(args.get("hts_code") or args.get("hts_hint") or "8504.40.95")
        return compare_tariff_routes(
            fob_usd=float(args.get("fob_usd") or 7.40),
            retail_price_usd=float(args.get("retail_price_usd") or 34.99),
            hts_code=hts_raw,
            mfn_rate=float(args.get("mfn_rate") if args.get("mfn_rate") is not None else 0.035),
            unit_weight_kg=_weight_kg_from_args(args, default=0.35) or 0.35,
            order_qty=int(args.get("order_qty") or 1000),
            monthly_units=int(args.get("monthly_units") or 500),
            destination_country=str(args.get("destination_country") or "US"),
        )

    if tool_name == "lookup_hts_rate":
        q = str(args.get("query") or "").strip()
        allow_live = bool(args.get("allow_live", True))
        limit = int(args.get("limit") or 8)
        usitc = lookup_usitc_hts(q, cache=cache, allow_live=allow_live, limit=limit)
        out: Dict[str, Any] = {"ok": bool(usitc.get("ok")), "usitc": usitc}
        if bool(args.get("include_uk", False)):
            out["uk_tariff"] = lookup_uk_tariff(q, cache=cache, allow_live=allow_live, limit=limit)
        return out

    if tool_name == "extract_review_gaps":
        return cluster_review_defects(
            args.get("reviews") or [],
            product_title=str(args.get("product_title") or ""),
        )

    if tool_name == "get_marginradar_catalog":
        skus = load_catalog_skus(catalog_path=catalog_path, state_path=state_path)
        return {"ok": True, "count": len(skus), "skus": skus}

    raise KeyError(tool_name)
