"""G20-17 MarginRadar — Cross-Border Tariff, Landed Cost & Sourcing Radar.

Pure Python 3.15 standard library package providing:
- TLS-resilient HTTP probing (`http_probe`)
- Live USITC HTS, UK Trade Tariff & Frankfurter FX lookup + 2026 multi-origin tariff engine (`tariff_engine`)
- Product ingestion (Amazon ASIN/URL, Shopify JSON, Causal Bazaar payloads) & 10-bucket review defect clustering (`product_intel`)
- 2026 Amazon FBA / Shopify DTC / TikTok Shop unit economics, stress testing & Radar Score (`margin_engine`)
- Creem API v1 billing & SQLite WAL prepaid credit ledger (`billing`)
- JSON-RPC 2.0 MCP server (`mcp_handler`), ThreadingHTTPServer (`server`), and CLI (`cli`).
"""

from __future__ import annotations

__version__ = "1.0.0"
__service__ = "marginradar_g20_17"
