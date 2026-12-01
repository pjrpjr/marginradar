# MarginRadar — 5-Minute Quickstart Guide

Run your first 2026 landed-cost audit, multi-origin tariff switch comparison, and 1-to-3-star review defect factory spec in under 5 minutes via browser, CLI, HTTP API, or MCP.

---

## 1. Browser 5-Second Try-Now (Zero Setup)

Start the MarginRadar pure-stdlib HTTP server locally (or open the deployed storefront URL):

```bash
python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action serve --port 8717
```

Open `http://127.0.0.1:8717/` in your browser:
1. Click any **1-Click Preset** (*65W GaN USB-C Charger*, *40oz Insulated Tumbler*, *Silicone Air Fryer Liners*, or *6mm TPE Yoga Mat*) — or paste your own Amazon ASIN, Shopify product URL, or factory FOB quote.
2. Click **Run Free 5-Second Audit** (`POST /api/try-free`, 1 free trial run with no card required).
3. Inspect:
   - **Radar Score (0–100)** & Verdict (`GO_LAUNCH`, `SWITCH_ORIGIN`, `NEGOTIATE_FOB`, `PASS_MARGIN_TRAP`)
   - **2026 Landed-Cost Waterfall** (FOB + Freight + HTS MFN + Section 301 + 2026 Reciprocal + US MPF/HMF + 2026 FBA fees)
   - **6+ Country Route Switch Matrix** (`CN`, `VN`, `MX` USMCA, `IN`, `TH`) with $/unit and annual savings
   - **1-to-3-Star Factory QC Spec** ready to copy into supplier RFQs

---

## 2. Command-Line Interface (`run_hand.py`)

Verify zero-warning runtime health and live USITC HTS connectivity:

```bash
python3 -W error /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action self-test
```

Run a live HTS code search:

```bash
python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action lookup-hts --query "insulated tumbler"
```

Pipe a JSON sourcing sheet into `analyze-product`:

```bash
cat <<'JSON' | python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action analyze-product
{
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
JSON
```

Compare multi-origin routes directly:

```bash
cat <<'JSON' | python3 /Users/a1-6/singularity/genesis/swarm_loops/loop_17/run_hand.py --action compare-tariff-routes
{
  "hts_code": "9617.00.30.00",
  "fob_usd": 4.85,
  "retail_price_usd": 32.00,
  "order_qty": 3000,
  "weight_lb": 1.45,
  "destination_country": "US"
}
JSON
```

---

## 3. HTTP REST API (`curl`)

Free trial audit:
```bash
curl -sS -X POST http://127.0.0.1:8717/api/try-free \
  -H "Content-Type: application/json" \
  -d '{
    "query": "B0BQZ9419L",
    "hts_hint": "9617.00.30.00",
    "fob_usd": 4.85,
    "retail_price_usd": 32.00,
    "order_qty": 3000,
    "weight_lb": 1.45,
    "channel": "amazon_fba",
    "origin_country": "CN",
    "destination_country": "US"
  }' | python3 -m json.tool
```

Fetch live SKU catalog:
```bash
curl -sS http://127.0.0.1:8717/api/catalog | python3 -m json.tool
```

Create a flat-fee Creem checkout session ($29 / 100 credits):
```bash
curl -sS -X POST http://127.0.0.1:8717/api/checkout \
  -H "Content-Type: application/json" \
  -d '{
    "sku_id": "sku_marginradar_pack_100",
    "email": "sourcing@example-brand.com"
  }' | python3 -m json.tool
```

---

## 4. Model Context Protocol (`POST /mcp`, JSON-RPC 2.0)

List all available agent tools:
```bash
curl -sS -X POST http://127.0.0.1:8717/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | python3 -m json.tool
```

Call `compare_tariff_routes` from an AI agent:
```bash
curl -sS -X POST http://127.0.0.1:8717/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/call",
    "params": {
      "name": "compare_tariff_routes",
      "arguments": {
        "hts_code": "8504.40.95.20",
        "fob_usd": 7.40,
        "retail_price_usd": 34.99,
        "order_qty": 2000,
        "weight_lb": 0.48
      }
    }
  }' | python3 -m json.tool
```

---

## 5. Credits, Privacy & Scope

- **Zero Lock-In Credits**: Start with `$29` for `100` credits (never expire), scale to `$89/mo` (`500` credits/mo), or buy `$199` for `1,000` agency credits.
- **Zero-Data-Resale Promise**: Your ASINs, FOB prices, and supplier sheets are never resold or shared with competing sellers.
- **Scope Disclaimer**: MarginRadar provides deterministic engineering landed-cost modeling and HTS tariff estimation tooling only; it is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel.
