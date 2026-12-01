---
title: "How US Section 301 (List 3 / List 4A) Stacks With 2026 Reciprocal Tariffs"
slug: "section-301-list-3-list-4a-vs-2026-reciprocal-tariff-stacking"
description: "Clear breakdown of how USITC Chapter 1-97 MFN duties stack additively with Chapter 99 Section 301 lists and 2026 reciprocal country tariffs."
category: "2026 Customs & Policy"
hts_code: "Chapter 99 Overlays"
target_keyword: "Section 301 List 3 List 4A 2026 reciprocal tariff stacking"
updated: "2026-12-01"
---

# How US Section 301 (List 3 / List 4A) Stacks With 2026 Reciprocal Tariffs

> **Scope & Privacy Notice:** MarginRadar provides deterministic engineering landed-cost modeling, public USITC and UK Trade Tariff estimation, and review-defect clustering tooling only. It is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel. Zero-data-resale guarantee: your ASINs and FOB quotes are never sold or shared.

## Tariffs Stack Additively — Never Assume One Replaces Another

A common and expensive importer misconception is assuming that a new 2026 reciprocal country tariff *replaces* the existing Section 301 tariff or baseline MFN duty. In US Customs entry accounting, Chapter 99 trade-remedy tariffs stack **additively** on top of the Chapter 1–97 General Column 1 MFN rate unless an explicit statutory exclusion applies.

## The 4-Layer 2026 US Duty Stack Formula

```text
Total_Effective_Duty_Rate = Base_MFN_Rate
                          + Section_301_Rate (China origin: 7.5%, 25%, or elevated 25%-100%)
                          + Reciprocal_Country_Rate_2026
                          + Special_Remedy_Rate (if AD/CVD or Sec 232 applies)
```

## Real-World Stacking Examples Across Popular E-Commerce HTS Codes

| Product | 10-Digit HTS | Base MFN | Sec 301 (CN) | 2026 Reciprocal Overlay | Stacked CN Rate |
|---|---|---:|---:|---:|---:|
| 65W GaN USB-C Charger | `8504.40.95.20` | 0.0% | 25.0% (List 3) | +32.5% | **57.5%** |
| 40oz Insulated Tumbler | `9617.00.30.00` | 6.9% | 25.0% (List 3) | +30.0% | **61.9%** |
| Silicone Air Fryer Liners | `3924.10.40.00` | 3.4% | 25.0% (List 3) | +30.0% | **58.4%** |
| 6mm TPE Yoga Mat | `9506.91.00.30` | 4.6% | 7.5% (List 4A) | +30.0% | **42.1%** |
| 10,000mAh Power Bank | `8507.60.00.20` | 3.4% | 25.0% (2026 step-up) | +30.0% | **58.4%** |
| Cotton T-Shirt Pack | `6109.10.00.12` | 16.5% | 7.5% (List 4A) | +30.0% | **54.0%** |

## Why Stress-Testing +10% / +25% / +50% Shocks Is Mandatory

Because trade proclamations and USTR exclusions shift faster than a 60-day ocean reorder cycle, MarginRadar computes your baseline landed cost AND automatically runs **+10%, +25%, and +50% tariff shock scenarios** on every audit so you know your exact break-even threshold before wiring a 30% deposit.

## Run This Calculation on Your Own SKU in 5 Seconds

Stop relying on outdated flat-duty spreadsheets or $99/month software subscriptions. Paste your ASIN, Shopify product URL, or FOB factory quote into **[MarginRadar](/#calculator)** for 1 free instant audit (`POST /api/try-free`), then scale on demand with flat-fee credits:

- **Starter Pack:** **$29 one-time** for 100 credits ($0.29/run, never expires)
- **Seller Pro:** **$89/month** for 500 credits/month ($0.178/run, cancel anytime)
- **Agency & Brand Vault:** **$199 one-time** for 1,000 credits ($0.199/run, never expires)

