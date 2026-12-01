# G20-17 MarginRadar — Competitor Pricing, 2026 Tariff Shock & 48-Hour Wedge Dossier

**Entity:** `g20_17_crossborder_tariff_sourcing_radar` (MarginRadar)  
**Date:** 2026-12-01  
**Data Backing:** Live verified pricing research, live USITC HTS REST API (`hts.usitc.gov`), live UK Trade Tariff API v2, live Frankfurter FX API (`2026-12-01`), and verified Treg / Causal Bazaar wholesale catalog rates.

---

## 1. Proven Demand: Competitor Pricing & Lock-In Matrix

Heavy cash burn and multi-hundred-million-dollar revenue across Amazon sourcing suites and customs/landed-cost platforms prove intense buyer willingness to pay. Yet the market is split down the middle between bloated monthly sourcing suites (blind to 2026 tariff stacks) and enterprise customs software (blind to Amazon FBA unit economics and product defects).

| Competitor | Primary Focus | Verified Pricing Tiers | Subscription / Buyer Pain | What They Miss in 2026 |
| :--- | :--- | :--- | :--- | :--- |
| **Helium 10** | All-in-one Amazon suite | Platinum **$129/mo** ($99/mo annual, $1,188/yr); Diamond **$359/mo** ($279/mo annual, $3,348/yr); Enterprise **$1,499+/mo** (legacy $39 Starter heavily capped/retired) | Sellers on r/AmazonFBA actively churn-cycle (buy 1 month, export, cancel) to escape paying $99-$359/mo for Walmart/TikTok/PPC bloat during sourcing sprints. | Manual static duty box; no live USITC HTS lookup, no 2026 multi-origin tariff switch, no 1-to-3-star defect factory QC spec. |
| **Jungle Scout** | Amazon product research & intelligence | Starter **$49/mo** ($29/mo annual); Growth Accelerator **$79/mo** ($49/mo annual); Brand Owner **$149/mo** ($129/mo annual, $1,548/yr); Cobalt custom enterprise | Harsh 40%-65% month-to-month surcharge forces annual lock-in; multi-seat and historical data paywalled behind $149/mo tier. | Zero multi-origin landed-cost routing (CN vs VN vs MX USMCA vs IN vs TH), zero MPF/HMF modeling, zero defect spec output. |
| **SellerAmp (SAS)** | Retail/online arbitrage profit check | Getting Started **$19.95/mo** (1,000 lookups); Getting Serious **$29.95/mo**; Going Pro **$49.95/mo** | Monthly recurring charge designed for domestic arbitrage scanning, not cross-border factory FOB importing. | Zero HTS code lookup, zero Section 301 / reciprocal tariffs, zero ocean vs air + Section 321 impact, zero review defect mining. |
| **Zonos** | Cross-border checkout landed cost | **$2.00 per order + 10% of duties, taxes & import fees** collected | Transactional checkout fee built for live DTC storefronts, not pre-sourcing SKU feasibility or container math. | Zero Amazon ASIN / FBA fee waterfall, zero origin-switching economics, zero review intelligence. |
| **SimplyDuty** | Developer duty & HS API | Starts at **£9.99/mo** (~$13/mo for ~100 API calls); tiered monthly subscriptions; free web spot calculator strictly capped | Recurring API subscription returning bare duty percentages without freight, MPF/HMF amortization, or FBA fees. | Cannot paste ASIN/Shopify URL, no 5-country sourcing switch table, no review defect factory spec. |
| **Flexport (Tariff Simulator)** | Freight forwarder tariff utility | **Free public web tool** (monetized via freight forwarding & customs brokerage contracts) | Requires manual 10-digit HTS code entry and customs compliance expertise; lead-gen funnel for freight brokerage. | No ASIN/Shopify URL ingestion, no Amazon FBA net-margin waterfall, no customer defect spec. |
| **Avalara (AvaTax + Landed Cost)** | Enterprise tax & customs compliance | Core US sales tax from **$79/state/mo**; Mid-market **$7,400–$18,000+/yr**; Enterprise + Landed Cost **$38,000–$75,000+/yr** | Sales-gated annual enterprise contracts + onboarding fees; unusable for lean sellers auditing 50-200 candidate SKUs. | Zero product sourcing, zero Amazon retail margin model, zero defect engineering. |

---

## 2. The 2026 Cross-Border Margin Crisis (Why Sellers Buy Today)

Sellers entering late 2026 are getting squeezed simultaneously by four compounding cost shocks that legacy FBA calculators fail to model together:

1. **Section 321 *De Minimis* Closure:** The indefinite shutdown of the $800 duty-free exemption for China/Hong Kong and non-postal commercial cargo ended direct-from-factory air parcel arbitrage. Every shipment now clears formal or informal customs and pays full duties + user fees.
2. **Stacked Section 301 + 2026 Reciprocal / Overcapacity Tariffs:** Beyond legacy China Section 301 Lists 1–4A (7.5%–25%+), USTR structural excess capacity determinations across 14 economies hit **China** (stacked extras of 35%–60%+), **Vietnam** (~20% reciprocal / up to 35% proposed), **India** (~17% reciprocal / up to 25% proposed), and **Thailand** (~18% proposed). Crucially, **Mexico** was left out of the 14-economy overcapacity sweep — meaning **USMCA-qualifying Mexico ("Special: S")** enters at **0% duty and 0% MPF**, creating $1.50–$4.50/unit margin swings on consumer electronics, stainless drinkware, fitness, and lighting.
3. **FY 2026 CBP User Fees:** Formal entries (> $2,500) carry **0.3464% Merchandise Processing Fee (MPF)** (min **$32.71**, max **$634.62** per entry), plus **0.125% Harbor Maintenance Fee (HMF)** on ocean freight with no cap.
4. **2026 Amazon FBA Fee Inflation:** Base FBA fulfillment fees rose in January 2026 (~+$0.08/unit), followed by Amazon's **3.5% Fuel & Logistics Surcharge effective April 17, 2026** (~+$0.17/unit), layered on top of **8%–15% referral fees** and annual **October 15 – January 14 holiday peak surcharges**.

---

## 3. Wholesale Data Supply Chain & 93%–99% Gross Margin Math

MarginRadar combines **zero-cost live government APIs** with **sub-penny Causal Bazaar / Treg wholesale endpoints** and a **cross-tenant SQLite WAL verified-hit cache (7d–30d adaptive TTL)**:

| Layer | Endpoint / Source | Verified Wholesale Unit Cost | Reliability / Role |
| :--- | :--- | :--- | :--- |
| **ASIN Detail (Primary)** | `treg:treg.amazon.product.detail` (`crawl4ai` -> `justoneapi` -> `serpapi`) | **$0.00135 – $0.015 / hit** (misses free) | 99.3% works / 95.4% hit on `$0.00135` primary |
| **Amazon Search** | `treg:treg.amazon.search.products` | **$0.0135 – $0.015 / hit** (misses free) | 99.5%–100% works for category/competitor lookup |
| **ASIN Fallback** | `treg:serpapi.x.amazon-product` | **$0.015 / success** | Full specs + embedded reviews fallback |
| **Review Scraping (Primary)** | `treg:crawl4ai.amazon.product.reviews` | **$0.00015 / success** (empty/failed free) | Ultra-low-cost 1-to-3-star review extraction |
| **Shopify URL Ingestion** | `treg:crawl4ai.shopify.store.products` | **$0.00015 / success** | Parses `/products.json` for pasted Shopify URLs |
| **Deep Reviews (Fallback)** | `apify:laisidata/amazon-reviews-scraper` | **~$0.015 – $0.030 / 10-review run** ($1.75–$3.00 / 1K rows) | Secondary deep-review fallback |
| **Wholesale HS Verification** | `monid:tendata/v2/trade/hs-code` | **~$0.005 / lookup** | Optional secondary HS verifier |
| **Official US HTS Rates** | `https://hts.usitc.gov/reststop/search?keyword=...` | **$0.00 (Free Live API)** | Verified HTTP 200 JSON (`general` MFN + `special` USMCA `S`) |
| **UK Tariff Rates** | `https://www.trade-tariff.service.gov.uk/api/v2/search?q=...` | **$0.00 (Free Live API)** | Verified HTTP 200 JSON for UK/EU route expansion |
| **Live FX Conversion** | `https://api.frankfurter.dev/v1/latest?base=USD` | **$0.00 (Free Live API)** | Verified 2026-12-01 (`CNY 6.6646`, `MXN 19.5819`, `INR 92.5`, `THB 33.835`) |

- **Cold-cache fast-path COGS:** `$0.00135 + $0.00015 + $0.00` = **$0.0015 / analysis**.
- **Worst-case waterfall COGS:** `$0.015 + $0.015 + $0.005` = **$0.035 / analysis**.
- **Blended COGS (with 70% cross-tenant SQLite cache hit rate):** **~$0.0024 / analysis**.
- **Retail Revenue per Credit:** **$0.178 – $0.290 / credit** -> **93%–99% gross margin** after payment processing fees.

---

## 4. Locked 48-Hour Wedge & Pricing Architecture

**The 1-Paste Pitch:** Paste any **Amazon ASIN**, **Shopify product URL**, or **factory FOB quote** -> get in under 5 seconds:
1. **2026 Full Landed-Cost & FBA Waterfall:** FOB + Ocean/Air Freight + Insurance + MFN Base Duty + Section 301 + 2026 Reciprocal Overlay + MPF (0.3464%) + HMF (0.125%) + Section 321 impact + Amazon Referral + 2026 FBA Fulfillment (with 3.5% Fuel Surcharge) -> Exact Net Margin % and ROI.
2. **5-Country Tariff Route Switch Table:** Instant side-by-side landed cost and per-unit savings comparing **China (CN)** vs **Vietnam (VN)** vs **Mexico USMCA (MX)** vs **India (IN)** vs **Thailand (TH)** with live FX conversion.
3. **1-to-3-Star Review Defect Factory QC Spec:** Clustered top customer failure modes translated directly into a copy-paste supplier engineering checklist (materials, tolerances, drop-test & pre-shipment inspection criteria) so sellers fix defects while switching factories.

**Pay-As-You-Go Pricing (Zero $99/mo Subscription Lock-In):**
- **Starter Pack — $29 one-time / 100 credits** ($0.29/credit): Built for solo Amazon FBA & Shopify sellers validating 20–100 candidate SKUs without another $129/mo subscription.
- **Pro Monthly — $89/mo / 500 credits** ($0.178/credit): Built for active brands running continuous SKU audits, supplier RFQ comparisons, and automated MCP agent pipelines.
- **Agency / Aggregator Pack — $199 one-time / 1,000 credits** ($0.199/credit): Built for sourcing agencies, freight advisors, and brand aggregators auditing full catalogs.

> **Compliance Guardrail:** MarginRadar provides deterministic engineering landed-cost modeling and tariff route estimation tooling sourced from public USITC HTS and FX feeds. It is not a licensed customs broker, tax filing service, or legal counsel.

---

## 5. Recommended Demo ASINs & High-Conversion Categories

Use these 5 verified presets across `builder`'s API defaults and `growth`'s interactive landing calculator & SEO pages:

| Preset Category | Demo Product | Reference ASIN | Live USITC HTS Code | MFN General Rate | USMCA (`S`) | China Sec. 301 | Why It Converts Instantly |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Consumer Electronics** | 65W 3-Port GaN USB-C Charger | `B09C5RG6KV` (alt `B08T5QN2TR`) | `8504.40.95.20` | **0.0% (Free)** | Free | **25%** | $6.80 CN FOB hit by ~45% stacked tariff -> VN/TH/MX switch saves **$1.50–$2.30/unit**; crisp defects (coil whine, loose prongs, USB-C dropout). |
| **Home & Kitchen Drinkware** | 40oz Insulated Stainless Tumbler | `B0BQZ9419L` (alt `B0B4F3N29G`) | `9617.00.30.00` | **6.9%** | Free | **25%** | ~51.9% total CN duty vs **0% MX USMCA** or ~23.9% IN; high cubic volume showcases Ocean + HMF/MPF math; iconic lid-leak & paint-chip defects. |
| **Cookware Accessories** | Silicone Air Fryer Liners (2-Pack) | `B0B5Z9H7K4` | `3924.10.40.00` | **3.4%** | Free | **25%** | $16.99 low-ticket SKU crushed by Section 321 closure & 3.5% FBA surcharge — proves immediate "avoid losing money" value. |
| **Fitness / Sports** | 6mm Non-Slip TPE Yoga Mat | `B08596L2M9` | `9506.91.00.30` | **4.6%** | Free | **7.5%** | Bulky dim-weight SKU where Mexico USMCA truck transit + 0% duty beats Asian ocean freight on both cashflow and unit margin. |
| **Home Office Lighting** | Dimmable Clamp LED Desk Lamp | `B09375W5K2` | `9405.21.80.10` | **3.9%** | Free | **25%** | $45.99 AOV where ~48.9% CN tariff eats ~$4.15/unit; VN/TH/MX route recovers **$1.80–$2.60/unit**; clear mechanical defects (clamp slip, arm sag). |
