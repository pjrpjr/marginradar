---
title: "Cotton Athletic T-Shirt Pack (HTS 6109.10.00.12): 2026 Apparel Tariff — China vs. Vietnam vs. India"
slug: "cotton-athletic-apparel-hts-6109-2026-tariff-vietnam-india-math"
description: "2026 landed-cost waterfall, Section 301 + reciprocal tariff breakdown, CN vs VN vs MX USMCA vs IN vs TH route savings, and factory QC spec for 3-Pack Heavyweight Combed Cotton Athletic T-Shirts (HTS 6109.10.00.12)."
category: "Category Tariff Calculator"
hts_code: "6109.10.00.12"
target_keyword: "cotton t-shirt HTS 6109.10 2026 tariff China Vietnam India"
updated: "2026-12-01"
---

# Cotton Athletic T-Shirt Pack (HTS 6109.10.00.12): 2026 Apparel Tariff — China vs. Vietnam vs. India

Knitted cotton apparel (`HTS 6109.10.00.12`) starts with one of the highest baseline MFN rates in the US tariff schedule at **16.5%**. In 2026, adding China Section 301 List 4A (7.5%), 2026 reciprocal tariffs, and UFLPA cotton-origin scrutiny makes India, Vietnam, and USMCA-compliant Mexico far safer sourcing hubs.

> **Scope & Privacy Notice:** MarginRadar provides deterministic engineering landed-cost modeling, public USITC and UK Trade Tariff estimation, and review-defect clustering tooling only. It is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel. Zero-data-resale guarantee: your ASINs and FOB quotes are never sold or shared.

## 2026 US Tariff Stack Breakdown (`HTS 6109.10.00.12`)

Apparel importers face 16.5% MFN duty across non-FTA origins before country overlays. China adds Section 301 (7.5%) and 2026 reciprocal duties (~54% combined) plus high CBP detention risk under UFLPA supply-chain traceability rules. India (Tiruppur) offers vertically integrated cotton spinning at lower FOB than China, while USMCA yarn-forward Mexico eliminates the 16.5% MFN rate altogether.

| Tariff & Customs Component | China Baseline Rate | Notes |
|---|---:|---|
| USITC General MFN Base Duty | 16.5% | Live lookup via USITC HTS REST API (`6109.10.00.12`) |
| US Section 301 China Overlay | 7.5% | Statutory China trade-remedy surcharge |
| 2026 Reciprocal Country Overlay | 30.0% | Stacked on top of MFN + Section 301 |
| **Combined China Effective Duty** | **54.0%** | Assessed on commercial invoice FOB value |
| US Merchandise Processing Fee (MPF) | 0.3464% | Min $32.71 / Max $634.62 per formal entry (exempt under USMCA) |
| US Ocean Harbor Maintenance Fee (HMF) | 0.125% | Applies to ocean vessel arrivals (Sea LCL / Sea FCL) |

## Multi-Origin Route Comparison (3,000 Units/Month @ $34.99 Retail)

Assumes baseline China FOB of **$6.40**, unit weight **1.35 lb**, and 2026 Amazon FBA channel costs (**$4.21** fulfillment + **15%** referral $5.25 + fourth-quarter peak storage, 12% TACoS PPC, and returns reserve = **$15.51/unit**).

| Route Lane | Origin | Effective Duty | Est. FOB | Landed / Unit | Transit | Net Margin | Savings / Unit vs CN | Annualized Savings |
|---|---|---:|---:|---:|---|---:|---:|---:|
| **CN-Sea-LCL** | CN | 54.0% | $6.40 | **$12.26** | 28–34d | 20.6% | +$0.00 | +$0/yr |
| **CN-Sea-FCL** | CN | 54.0% | $6.40 | **$11.43** | 24–30d | 23.0% | +$0.82 | +$29,700/yr |
| **CN-Air-DDP** | CN | 54.0% | $6.40 | **$16.21** | 7–11d | 9.3% | -$3.95 | -$142,362/yr |
| **VN-Sea-LCL** | VN | 36.5% | $6.53 | **$11.63** | 30–38d | 22.4% | +$0.62 | +$22,488/yr |
| **MX-Truck-USMCA** *(Best)* | MX | 0.0% | $7.36 | **$9.14** | 5–9d | 29.5% | +$3.12 | +$112,182/yr |
| **IN-Sea-LCL** | IN | 33.5% | $6.14 | **$11.24** | 35–44d | 23.5% | +$1.01 | +$36,539/yr |
| **TH-Sea-LCL** | TH | 34.5% | $6.72 | **$11.90** | 32–40d | 21.7% | +$0.36 | +$12,999/yr |

**Key Takeaway:** Switching from China Sea LCL to **MX-Truck-USMCA** cuts landed cost from **$12.26** to **$9.14/unit**, recovering **+$3.12/unit** (**+$112,182/year** at 3,000 units/month).

## 1-to-3-Star Review Defect Factory QC Checklist

Lowering tariffs alone will not hold a 4.5+ star listing if you ship the same factory defects as incumbents. Attach these three engineering clauses to your supplier RFQ:

### 1. Collar Bacon-Neck & 8% Post-Wash Shrinkage
- **Factory RFQ Fix:** Require pre-shrunk 220 GSM combed ring-spun cotton (< 3% vertical shrinkage after 3 washes) and 1x1 spandex-blended ribbed collar.

### 2. Inconsistent Sizing Across Batches
- **Factory RFQ Fix:** Enforce +/- 0.5-inch garment measurement tolerance across S–XXL using AQL 2.5 final random inspection.

### 3. Color Bleeding & Scratchy Neck Labels
- **Factory RFQ Fix:** Mandate ISO 105-C06 colorfastness grade >= 4 and tagless heat-transfer neck prints.


## Reproduce Live via MarginRadar API

```bash
curl -sS -X POST https://marginradar.local/api/try-free \
  -H "Content-Type: application/json" \
  -d '{"query":"B0B2W8D4F6","hts_hint":"6109.10.00.12","fob_usd":6.40,"retail_price_usd":34.99,"order_qty":3000,"weight_lb":1.35,"channel":"amazon_fba","origin_country":"CN","destination_country":"US"}'
```

## Frequently Asked Questions

### Why is Mexico USMCA such a huge advantage specifically for apparel?
Because baseline apparel MFN duty is 16.5%–32%, USMCA yarn-forward qualification saves both the high MFN rate AND 2026 reciprocal overlays.

### What documentation prevents UFLPA cotton detentions at US customs?
Maintain bale-to-garment chain-of-custody records (ginning, spinning, knitting, dyeing invoices) proving zero restricted-region cotton.

### How do Amazon apparel returns affect net margin?
Apparel averages 12%–18% return rates due to sizing; multi-packs (3-packs) improve order economics by amortizing FBA fulfillment fees.


## Run This Calculation on Your Own SKU in 5 Seconds

Stop relying on outdated flat-duty spreadsheets or $99/month software subscriptions. Paste your ASIN, Shopify product URL, or FOB factory quote into **[MarginRadar](/#calculator)** for 1 free instant audit (`POST /api/try-free`), then scale on demand with flat-fee credits:

- **Starter Pack:** **$29 one-time** for 100 credits ($0.29/run, never expires)
- **Seller Pro:** **$89/month** for 500 credits/month ($0.178/run, cancel anytime)
- **Agency & Brand Vault:** **$199 one-time** for 1,000 credits ($0.199/run, never expires)

