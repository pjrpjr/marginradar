---
title: "UK, EU, Canada & Australia 2026 Import VAT, GST & Duty Landed-Cost Guide"
slug: "uk-eu-canada-australia-2026-vat-gst-import-landed-cost-guide"
description: "How CIF customs valuation, UK 20% VAT, EU 19%-21% VAT, Canada 5% GST, and Australia 10% GST work when expanding cross-border catalogs beyond the US."
category: "2026 Customs & Policy"
hts_code: "UK / EU / CA / AU Import Rules"
target_keyword: "UK EU Canada Australia 2026 import VAT GST landed cost calculator"
updated: "2026-12-01"
---

# UK, EU, Canada & Australia 2026 Import VAT, GST & Duty Landed-Cost Guide

> **Scope & Privacy Notice:** MarginRadar provides deterministic engineering landed-cost modeling, public USITC and UK Trade Tariff estimation, and review-defect clustering tooling only. It is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel. Zero-data-resale guarantee: your ASINs and FOB quotes are never sold or shared.

## Expanding Beyond the US? Watch the CIF Valuation Trap

Unlike the United States — which assesses customs duties on **FOB** value (excluding international ocean/air freight) — the United Kingdom, European Union, and many international markets assess import duties on **CIF** value (Cost + Insurance + Freight), and then calculate **Import VAT** on top of `(CIF + Duty)`.

## 2026 International Import Tax Reference Table

| Destination Market | Valuation Basis | Standard VAT / GST Rate | Live Tariff Lookup | Key Seller Note |
|---|---|---:|---|---|
| **United States (US)** | FOB | 0% federal VAT (state sales tax at retail) | USITC HTS REST API | Highest 2026 China Section 301 + reciprocal stack |
| **United Kingdom (UK)** | CIF | **20% VAT** | UK Trade Tariff API v2 | VAT-registered sellers reclaim import VAT via PVA |
| **European Union (EU)** | CIF | **19% – 21% VAT** (DE 19%, FR 20%, NL 21%) | TARIC / EU rules | IOSS covers B2C parcels <= EUR 150 |
| **Canada (CA)** | FOB / Value for Duty | **5% GST** (+ PST/HST by province) | CBSA Tariff | USMCA duty-free on qualifying MX/US origin |
| **Australia (AU)** | FOB (Customs Value) | **10% GST** | ABF Tariff | 10% GST applies on low-value imported goods <= AUD 1,000 |

## Why UK & EU Diversification Smooths 2026 Tariff Risk

A Chinese-made 65W GaN charger facing **57.5% duty entering the US** typically faces **0%–3.3% duty entering the UK or EU** (plus reclaimable import VAT for VAT-registered entities). Many Amazon sellers now allocate China factory capacity to Amazon UK/DE/AU while shifting US-bound inventory to Vietnam or Mexico USMCA.

MarginRadar queries the live **UK Trade Tariff API** (`trade-tariff.service.gov.uk/api/v2/search`) and **Frankfurter ECB FX rates** (`api.frankfurter.dev`) to model non-US landed costs in seconds.

## Run This Calculation on Your Own SKU in 5 Seconds

Stop relying on outdated flat-duty spreadsheets or $99/month software subscriptions. Paste your ASIN, Shopify product URL, or FOB factory quote into **[MarginRadar](/#calculator)** for 1 free instant audit (`POST /api/try-free`), then scale on demand with flat-fee credits:

- **Starter Pack:** **$29 one-time** for 100 credits ($0.29/run, never expires)
- **Seller Pro:** **$89/month** for 500 credits/month ($0.178/run, cancel anytime)
- **Agency & Brand Vault:** **$199 one-time** for 1,000 credits ($0.199/run, never expires)

