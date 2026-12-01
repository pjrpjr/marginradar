---
title: "Silicone Baby Feeding Set (HTS 3924.10.40.00): 2026 Tariff, CPSIA Cost & Defect Spec"
slug: "silicone-baby-feeding-set-hts-3924-2026-tariff-and-qc-spec"
description: "2026 landed-cost waterfall, Section 301 + reciprocal tariff breakdown, CN vs VN vs MX USMCA vs IN vs TH route savings, and factory QC spec for 8-Piece Suction Silicone Baby Feeding Set (Plate, Bowl, Bib, Utensils) (HTS 3924.10.40.00)."
category: "Category Tariff Calculator"
hts_code: "3924.10.40.00"
target_keyword: "silicone baby feeding set HTS 3924.10 2026 tariff CPSIA margin"
updated: "2026-12-01"
---

# Silicone Baby Feeding Set (HTS 3924.10.40.00): 2026 Tariff, CPSIA Cost & Defect Spec

Baby silicone suction plates and bibs (`HTS 3924.10.40.00`) command strong giftable AOV ($25–$32) on Amazon and Shopify, but parents leave brutal 1-star reviews if suction fails or silicone retains soap taste — while 2026 China tariffs take nearly $2.90 per set right off the top.

> **Scope & Privacy Notice:** MarginRadar provides deterministic engineering landed-cost modeling, public USITC and UK Trade Tariff estimation, and review-defect clustering tooling only. It is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel. Zero-data-resale guarantee: your ASINs and FOB quotes are never sold or shared.

## 2026 US Tariff Stack Breakdown (`HTS 3924.10.40.00`)

HTS `3924.10.40.00` carries 3.4% MFN + 25% Section 301 + 2026 reciprocal duties on China origin (~58.4%). In addition, baby feeding sets require CPSC Children's Product Certificate (CPC) and third-party CPSIA lead, phthalate, and small-parts testing ($450–$900 per colorway amortized across your PO).

| Tariff & Customs Component | China Baseline Rate | Notes |
|---|---:|---|
| USITC General MFN Base Duty | 3.4% | Live lookup via USITC HTS REST API (`3924.10.40.00`) |
| US Section 301 China Overlay | 25.0% | Statutory China trade-remedy surcharge |
| 2026 Reciprocal Country Overlay | 30.0% | Stacked on top of MFN + Section 301 |
| **Combined China Effective Duty** | **58.4%** | Assessed on commercial invoice FOB value |
| US Merchandise Processing Fee (MPF) | 0.3464% | Min $32.71 / Max $634.62 per formal entry (exempt under USMCA) |
| US Ocean Harbor Maintenance Fee (HMF) | 0.125% | Applies to ocean vessel arrivals (Sea LCL / Sea FCL) |

## Multi-Origin Route Comparison (2,000 Units/Month @ $27.99 Retail)

Assumes baseline China FOB of **$4.95**, unit weight **1.28 lb**, and 2026 Amazon FBA channel costs (**$4.14** fulfillment + **15%** referral $4.20 + fourth-quarter peak storage, 12% TACoS PPC, and returns reserve = **$13.27/unit**).

| Route Lane | Origin | Effective Duty | Est. FOB | Landed / Unit | Transit | Net Margin | Savings / Unit vs CN | Annualized Savings |
|---|---|---:|---:|---:|---|---:|---:|---:|
| **CN-Sea-LCL** | CN | 58.4% | $4.95 | **$10.14** | 28–34d | 16.4% | +$0.00 | +$0/yr |
| **CN-Sea-FCL** | CN | 58.4% | $4.95 | **$9.35** | 24–30d | 19.2% | +$0.79 | +$18,960/yr |
| **CN-Air-DDP** | CN | 58.4% | $4.95 | **$13.91** | 7–11d | 2.9% | -$3.76 | -$90,332/yr |
| **VN-Sea-LCL** | VN | 23.4% | $5.25 | **$9.08** | 30–38d | 20.1% | +$1.06 | +$25,406/yr |
| **MX-Truck-USMCA** *(Best)* | MX | 0.0% | $5.79 | **$7.51** | 5–9d | 25.8% | +$2.63 | +$63,231/yr |
| **IN-Sea-LCL** | IN | 20.4% | $5.30 | **$9.29** | 35–44d | 19.4% | +$0.85 | +$20,404/yr |
| **TH-Sea-LCL** | TH | 21.4% | $5.20 | **$9.05** | 32–40d | 20.3% | +$1.10 | +$26,301/yr |

**Key Takeaway:** Switching from China Sea LCL to **MX-Truck-USMCA** cuts landed cost from **$10.14** to **$7.51/unit**, recovering **+$2.63/unit** (**+$63,231/year** at 2,000 units/month).

## 1-to-3-Star Review Defect Factory QC Checklist

Lowering tariffs alone will not hold a 4.5+ star listing if you ship the same factory defects as incumbents. Attach these three engineering clauses to your supplier RFQ:

### 1. Suction Base Fails on Textured High-Chair Trays
- **Factory RFQ Fix:** Mold a continuous 110mm recessed vacuum skirt with hidden release tab (out of toddler reach) tested on both smooth PP and lightly matte trays.

### 2. Lingering Dishwasher Soap Taste
- **Factory RFQ Fix:** Require 100% platinum-cured food-grade silicone with zero filler oil (verified via pinch-white test) and 4-hour thermal post-cure.

### 3. Spoon Choking Hazard & Bib Button Tear
- **Factory RFQ Fix:** Add integrated anti-gag silicone choke shield on toddler utensils and thicken bib neck-clasp tabs to 3.0mm tear-resistant ribs.


## Reproduce Live via MarginRadar API

```bash
curl -sS -X POST https://marginradar.local/api/try-free \
  -H "Content-Type: application/json" \
  -d '{"query":"B09K5L8T2P","hts_hint":"3924.10.40.00","fob_usd":4.95,"retail_price_usd":27.99,"order_qty":2000,"weight_lb":1.28,"channel":"amazon_fba","origin_country":"CN","destination_country":"US"}'
```

## Frequently Asked Questions

### How much should I budget per unit for CPSIA / CPC lab testing?
At $650 per lab report across a 2,000-unit initial run, compliance testing adds $0.33/unit — include it in landed cost before setting retail price.

### Can Thailand or Vietnam factories mold multi-piece silicone baby sets?
Yes — Thailand and Vietnam silicone molding factories produce medical and baby-grade LSR/HTV sets with ~21%–23% US duty instead of ~58%.

### Why do 8-piece sets outperform single suction plates on Amazon FBA?
Bundling plate, bowl, bib, and spoons lifts retail from $14.99 to $27.99 while paying only one FBA fulfillment fee and one CPC kit test.


## Run This Calculation on Your Own SKU in 5 Seconds

Stop relying on outdated flat-duty spreadsheets or $99/month software subscriptions. Paste your ASIN, Shopify product URL, or FOB factory quote into **[MarginRadar](/#calculator)** for 1 free instant audit (`POST /api/try-free`), then scale on demand with flat-fee credits:

- **Starter Pack:** **$29 one-time** for 100 credits ($0.29/run, never expires)
- **Seller Pro:** **$89/month** for 500 credits/month ($0.178/run, cancel anytime)
- **Agency & Brand Vault:** **$199 one-time** for 1,000 credits ($0.199/run, never expires)

