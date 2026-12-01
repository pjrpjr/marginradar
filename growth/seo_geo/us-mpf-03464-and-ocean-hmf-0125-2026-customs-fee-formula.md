---
title: "FY2026 US MPF (0.3464%) & Ocean HMF (0.125%) Exact Customs Fee Formula & Calculator"
slug: "us-mpf-03464-and-ocean-hmf-0125-2026-customs-fee-formula"
description: "Exact FY2026 US Merchandise Processing Fee (MPF) minimum/maximum thresholds and Ocean Harbor Maintenance Fee (HMF) formulas with shipment examples."
category: "2026 Customs & Policy"
hts_code: "19 CFR 24.23 & 24.24"
target_keyword: "US MPF 0.3464 min 32.71 max 634.62 Ocean HMF 0.125 2026 formula"
updated: "2026-12-01"
---

# FY2026 US MPF (0.3464%) & Ocean HMF (0.125%) Exact Customs Fee Formula & Calculator

> **Scope & Privacy Notice:** MarginRadar provides deterministic engineering landed-cost modeling, public USITC and UK Trade Tariff estimation, and review-defect clustering tooling only. It is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel. Zero-data-resale guarantee: your ASINs and FOB quotes are never sold or shared.

## The Two Hidden US Customs Fees Most Margin Spreadsheets Omit

Even importers who remember Section 301 and MFN duties often forget **MPF** and **HMF** — two mandatory CBP ad valorem user fees assessed on the entered customs value (typically commercial invoice FOB value) of formal US imports.

## Exact FY2026 Formulas

### 1. Merchandise Processing Fee (MPF — 19 CFR 24.23)
- **Ad Valorem Rate:** `0.3464%` (`0.003464`)
- **FY2026 Minimum Fee (Floor):** `$32.71` per formal entry (applies whenever entered value is <= **$9,442.84**)
- **FY2026 Maximum Fee (Cap):** `$634.62` per formal entry (applies whenever entered value is >= **$183,204.39**)
- **USMCA Exemption:** Qualifying goods imported from Mexico or Canada under Special Program Indicator `S` pay **$0.00 MPF**.

```text
MPF_USD = min(634.62, max(32.71, Declared_FOB_Value * 0.003464))
```

### 2. Harbor Maintenance Fee (HMF — 19 CFR 24.24)
- **Ad Valorem Rate:** `0.125%` (`0.00125`)
- **Minimum / Maximum:** None (strictly linear on declared value)
- **Applies To:** Commercial cargo arriving via **ocean vessel** (Sea LCL and Sea FCL). Does **not** apply to air freight or overland USMCA truck shipments.

```text
HMF_USD = Declared_FOB_Value * 0.00125   # Ocean arrivals only
```

## Worked Shipment Examples (FY2026)

| Shipment Declared FOB Value | Mode | MPF Fee | Ocean HMF | Total User Fees | Effective Fee % |
|---:|---|---:|---:|---:|---:|
| $3,500 (small test PO) | Sea LCL | $32.71 *(floor)* | $4.38 | **$37.09** | **1.06%** |
| $15,000 (standard LCL) | Sea LCL | $51.96 | $18.75 | **$70.71** | **0.47%** |
| $60,000 (40HQ FCL) | Sea FCL | $207.84 | $75.00 | **$282.84** | **0.47%** |
| $220,000 (multi-FCL) | Sea FCL | $634.62 *(cap)* | $275.00 | **$909.62** | **0.41%** |
| $40,000 (Mexico USMCA) | Truck | **$0.00** | **$0.00** | **$0.00** | **0.00%** |

MarginRadar applies the exact FY2026 MPF floor/cap and ocean-only HMF rules automatically across every route calculation.

## Run This Calculation on Your Own SKU in 5 Seconds

Stop relying on outdated flat-duty spreadsheets or $99/month software subscriptions. Paste your ASIN, Shopify product URL, or FOB factory quote into **[MarginRadar](/#calculator)** for 1 free instant audit (`POST /api/try-free`), then scale on demand with flat-fee credits:

- **Starter Pack:** **$29 one-time** for 100 credits ($0.29/run, never expires)
- **Seller Pro:** **$89/month** for 500 credits/month ($0.178/run, cancel anytime)
- **Agency & Brand Vault:** **$199 one-time** for 1,000 credits ($0.199/run, never expires)

