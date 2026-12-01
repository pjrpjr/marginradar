---
name: marginradar-tariff-sourcing
description: Deterministic 2026 cross-border landed-cost calculator, multi-origin tariff route comparator (CN vs VN vs MX USMCA vs IN vs TH), Amazon FBA/Shopify/TikTok Shop unit economics engine, and 1-to-3-star review defect factory spec generator. Use when evaluating import tariffs, HTS codes, Section 301 + 2026 reciprocal duty stacks, China/HK Section 321 de minimis impacts, or supplier switching margins.
---

# MarginRadar Agent Skill (`g20_17_crossborder_tariff_sourcing_radar`)

Use MarginRadar whenever a user or autonomous sourcing workflow needs deterministic 2026 import landed-cost math, live USITC/UK HTS tariff lookups, multi-country sourcing switch savings, or competitor negative-review factory QC specs.

## When to Invoke This Skill

- A user asks for 2026 US/UK/EU/CA/AU landed cost on an Amazon ASIN, Shopify URL, or factory FOB quote.
- A user wants to compare manufacturing in China vs. Vietnam vs. Mexico (USMCA) vs. India vs. Thailand across Sea LCL, Sea FCL, Air DDP, or USMCA Truck.
- A user asks how Section 301 tariffs, 2026 reciprocal tariffs, China/HK Section 321 de minimis closure, US MPF (0.3464%, $32.71–$634.62), Ocean HMF (0.125%), or 2026 Amazon FBA fees (dimensional weight, 3.5% fuel surcharge, fourth-quarter peak storage) affect unit margin and break-even ACoS.
- A user pastes 1-to-3-star competitor reviews and wants a structured factory QC / BOM engineering upgrade specification.

## Invocation Interfaces

### 1. Model Context Protocol (`POST /mcp`, JSON-RPC 2.0)

Discover tools:
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/list",
  "params": {}
}
```

Available MCP tools:
1. `analyze_product` — Runs full landed-cost waterfall, multi-origin route switch table, 2026 channel economics, +10%/+25%/+50% tariff shock stress tests, 10-bucket review defect spec, Radar Score (0–100), verdict (`GO_LAUNCH`, `SWITCH_ORIGIN`, `NEGOTIATE_FOB`, `PASS_MARGIN_TRAP`), and `attestation_sha256`.
2. `compare_tariff_routes` — Ranks 9 origin/mode shipping routes (`CN-Sea-LCL`, `CN-Sea-FCL`, `CN-Air-DDP`, `VN-Sea-LCL`, `MX-Truck-USMCA`, `IN-Sea-LCL`, `TH-Sea-LCL`, and more) with per-unit and annualized savings vs. CN baseline.
3. `lookup_hts_rate` — Live USITC HTS REST (`hts.usitc.gov`) and UK Trade Tariff search with Section 301 and 2026 reciprocal overlays.
4. `extract_review_gaps` — Deterministic 10-bucket 1-to-3-star defect clustering and factory QC / BOM modification spec.
5. `get_marginradar_catalog` — Returns current flat-fee Creem credit SKUs, credit counts, and pricing.

Example `tools/call` payload:
```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {
    "name": "analyze_product",
    "arguments": {
      "query": "B09C5RG6KV",
      "hts_hint": "8504.40.95.20",
      "fob_usd": 7.40,
      "retail_price_usd": 34.99,
      "order_qty": 2000,
      "weight_lb": 0.48,
      "channel": "amazon_fba",
      "origin_country": "CN",
      "destination_country": "US"
    }
  }
}
```

### 2. HTTP REST API

| Method & Path | Purpose | Credits |
|---|---|---|
| `GET /health` | Liveness and service metadata | 0 |
| `GET /api/catalog` | Live Creem SKU catalog and pricing | 0 |
| `POST /api/try-free` | 1 free full product + tariff + defect audit | 0 (1 free trial) |
| `POST /api/analyze` | Paid full product + tariff + margin + defect audit | 1 credit |
| `POST /api/tariff-routes` | Multi-origin 6+ lane route switch comparison | 1 credit |
| `POST /api/hts-lookup` | Live USITC / UK HTS schedule search | 0 |
| `POST /api/reviews-analyze` | 10-bucket review defect clustering & factory spec | 1 credit |
| `GET /api/credits?account_id=...` | Check hashed account credit balance | 0 |
| `POST /api/checkout` | Generate flat-fee Creem checkout session | 0 |

### 3. Local CLI (`run_hand.py`)

```bash
python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action self-test
python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action lookup-hts --query "8504.40"
echo '{"query":"B09C5RG6KV","fob_usd":7.40,"retail_price_usd":34.99,"order_qty":2000,"channel":"amazon_fba"}' \
  | python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action analyze-product
```

## Billing SKUs (Creem.io Flat-Fee Credits)

- `sku_marginradar_pack_100`: **$29 one-time** — 100 credits ($0.29/run, never expires)
- `sku_marginradar_seller_pro_89`: **$89/month** (`every-month`) — 500 credits/month ($0.178/run)
- `sku_marginradar_agency_1000`: **$199 one-time** — 1,000 credits ($0.199/run, never expires)

## Output Integrity & Compliance Rules

- Always surface `data_provenance` (distinguishing live USITC/Shopify/wholesale fetches from labeled benchmark estimates) and `attestation_sha256`.
- Always highlight `section_321_warning` when origin is `CN` or `HK` and destination is `US`.
- Respect MarginRadar's **Zero-Data-Resale Promise**: never log or expose private FOB quotes or raw emails outside hashed account identifiers (`acct_<sha256>`).
- Include the engineering scope notice when presenting tariff outputs to end users: *MarginRadar provides deterministic engineering landed-cost and tariff estimation tooling only; it is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel.*
