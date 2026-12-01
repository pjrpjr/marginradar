# MarginRadar — Pricing Architecture, Unit Economics & 48-Hour Revenue Playbook

> **Product:** MarginRadar (`g20_17_crossborder_tariff_sourcing_radar`)
> **Category:** Deterministic 2026 Cross-Border Landed-Cost, Multi-Origin Tariff Route Switching & Review-Defect Factory Spec Engine
> **Billing Infrastructure:** Creem.io API v1 (flat-fee prepaid credit packs & recurring monthly credit subscription)
> **Scope Notice:** MarginRadar provides deterministic engineering landed-cost modeling, HTS duty estimation, and review-defect clustering tooling only. It is not a licensed customs brokerage and does not provide tax, customs brokerage, or regulatory counsel.

---

## 1. The 2026 Market Wedge: Why Sellers Pay Within 48 Hours

Cross-border Amazon FBA, Shopify DTC, and TikTok Shop sellers face an acute margin squeeze in 2026:

1. **Stacked 2026 US Tariff Shock:** Baseline HTS MFN rates now stack with US Section 301 China tariffs (7.5% to 25%, plus elevated 25%–100% lists), 2026 reciprocal country tariffs across China, Vietnam, India, Thailand, and non-USMCA Mexico, US Merchandise Processing Fee (MPF 0.3464%, min $32.71 / max $634.62), and Ocean Harbor Maintenance Fee (HMF 0.125%).
2. **China/Hong Kong Section 321 De Minimis Closure:** Direct-to-consumer parcel sellers shipping sub-$800 packages from China or Hong Kong can no longer bypass formal customs entries and duty assessments. A single miscalculated landed-cost sheet can wipe out an entire container's margin before the first unit sells.
3. **Subscription Fatigue Against Legacy Suites:** Incumbent research tools charge $129–$359/month ($99–$279/mo billed annually on Helium 10) or $49–$149/month (Jungle Scout) and $19.95–$49.95/month (SellerAmp) for keyword/arbitrage workflows without deterministic 2026 multi-origin tariff routing, while duty platforms charge $2/order plus 10% of duties/taxes (Zonos) or $7,400–$75,000+/year enterprise retainers (Avalara). Meanwhile, Amazon's 2026 3.5% FBA fuel surcharge (effective April 17, 2026) squeezes thin margins even further.

**MarginRadar's Sharp Wedge:** Paste one Amazon ASIN, Shopify product URL, or factory FOB quote and receive in under 5 seconds:
- Full **2026 Landed-Cost Waterfall** (FOB + Freight + HTS MFN + Section 301 + 2026 Reciprocal + MPF/HMF + Amazon FBA dimensional weight / referral / fourth-quarter peak storage / PPC / returns reserve).
- **Multi-Origin Tariff Route Switch Matrix** comparing 6+ real shipping lanes (`CN-Sea-LCL`, `CN-Sea-FCL`, `CN-Air-DDP`, `VN-Sea-LCL`, `MX-Truck-USMCA`, `IN-Sea-LCL`, `TH-Sea-LCL`) with exact $/unit and annualized savings vs. a China baseline.
- **1-to-3-Star Review Defect Factory Spec** turning competitor negative reviews into an engineering QC checklist and BOM upgrade sheet for factory quotes.
- **Zero-Lock-In Pricing:** Pay $29 once for 100 credits that never expire — no $99/month subscription trap.

---

## 2. Three-Tier Creem SKU Catalog

All SKUs are flat-fee digital software credits processed via Creem.io (`tax_mode: "exclusive"`, `tax_category: "saas"`, currency `USD`). Every new user also receives **1 free instant trial run** (`POST /api/try-free`) to experience the full landed-cost waterfall and route matrix before paying.

| SKU ID | Public Name | Price (USD) | Billing Model | Credits Included | Effective Price / Credit | Target Buyer Persona |
|---|---|---:|---|---:|---:|---|
| `sku_marginradar_pack_100` | **MarginRadar Starter Pack (100 Credits)** | **$29.00** | One-time (never expires) | 100 | **$0.290** | Solo Amazon FBA / Shopify / TikTok Shop sellers validating 10–100 candidate SKUs or emergency tariff re-quotes |
| `sku_marginradar_seller_pro_89` | **MarginRadar Seller Pro (500 Credits/Month)** | **$89.00 / mo** | Recurring (`every-month`, cancel anytime) | 500 / month | **$0.178** | Active 6-to-7-figure private-label brands running weekly catalog tariff stress tests, supplier switches, and MCP automations |
| `sku_marginradar_agency_1000` | **MarginRadar Agency & Brand Vault (1,000 Credits)** | **$199.00** | One-time (never expires) | 1,000 | **$0.199** | Sourcing agencies, 3PL operators, aggregators, and multi-brand studios auditing full supplier catalogs without recurring seat fees |

### Credit Metering Schedule (Simple & Predictable)

| Action / Endpoint | Credits Deducted | Included Output |
|---|---:|---|
| Free Trial (`/api/try-free`) | 0 (1 free run/account) | Full landed-cost waterfall + 6-lane route switch + preset/custom review defect summary |
| Full Product & Sourcing Audit (`/api/analyze`) | 1 credit | Live HTS lookup + FX + 2026 landed-cost waterfall + 6+ origin route switch + +10%/+25%/+50% tariff shock stress test + 10-bucket review defect spec + SHA-256 attestation |
| Multi-Origin Tariff Route Compare (`/api/tariff-routes`) | 1 credit | Ranked 6+ country/mode route table (`CN`, `VN`, `MX` USMCA, `IN`, `TH`) with annual savings projection |
| Live HTS Code & Duty Lookup (`/api/hts-lookup`) | 0 credits (bundled / cached) | Live USITC HTS + UK Trade Tariff search & Section 301/reciprocal overlay |
| Review Defect Factory Spec (`/api/reviews-analyze`) | 1 credit | 10-bucket 1-to-3-star defect clustering + supplier QC & BOM modification sheet |

---

## 3. Unit COGS & 93%+ Gross Margin Proof

MarginRadar achieves software-grade margins by combining **zero-cost authoritative government APIs**, a **cross-tenant SQLite WAL verified-hit cache** (7-to-30-day adaptive TTL on verified HTS/FX/product lookups), and **optional pay-per-call wholesale Causal Bazaar enrichment** only when a cache miss requires live marketplace scraping.

### 3.1 Variable Cost per Analysis Run (COGS Breakdown)

| Cost Component | Data Source / Infrastructure | Unit Cost (Cold Miss) | Cache Hit Rate (Steady State) | Blended Cost / Run |
|---|---|---:|---:|---:|
| US HTS Tariff Schedule Lookup | Live USITC HTS REST API (`hts.usitc.gov/reststop`) | $0.0000 | 75% | $0.0000 |
| UK / EU / CA / AU Tariff Lookup | Live UK Trade Tariff API + deterministic 2026 rules | $0.0000 | 75% | $0.0000 |
| Live FX Conversion | Frankfurter API (`api.frankfurter.dev/v1/latest`) | $0.0000 | 95% | $0.0000 |
| Shopify Product Fetch | Direct `/products/<handle>.json` stdlib probe | $0.0000 | 50% | $0.0000 |
| Deterministic Math & Compute | Pure Python 3.15 stdlib (zero heavy LLM inference) | $0.0003 | N/A | $0.0003 |
| Optional Wholesale Product Enrichment | Causal Bazaar (`treg:treg.amazon.product.detail` fast path / `serpapi`) | $0.0014 – $0.0150 | 70% | $0.0005 – $0.0045 |
| Optional Wholesale Review Scrape | Causal Bazaar (`treg:crawl4ai.amazon.product.reviews` / `apify` fallback) | $0.0002 – $0.0150 | 70% | $0.0001 – $0.0045 |
| Optional Wholesale Shopify Scrape | Direct `/products/<handle>.json` or `treg:crawl4ai.shopify.store.products` | $0.0000 – $0.0002 | 60% | $0.0001 |
| Optional Wholesale HS Verification | Causal Bazaar (`monid:tendata/v2/trade/hs-code`) | $0.0050 | 70% | $0.0015 |
| **Total COGS — Fast-Path Deterministic Mode** | Government APIs + crawl4ai fast path + Compute | **$0.0015 – $0.0020** | — | **$0.0020 – $0.0024** |
| **Total COGS — Full Fallback Wholesale Mode** | Above + SerpAPI + Apify + Tendata cold cache miss | **$0.0200 – $0.0350** | — | **$0.0080 – $0.0150** |

### 3.2 Gross Margin by SKU (After Creem Merchant-of-Record Fees)

Assuming conservative Creem.io merchant-of-record processing fees of **3.9% + $0.40 per transaction** and blended compute + wholesale enrichment COGS across both modes:

| SKU | Revenue | Creem Fee (3.9% + $0.40) | Net Proceeds | COGS @ Base ($0.002/run) | COGS @ Enriched ($0.012/run) | Gross Margin (Base) | Gross Margin (Enriched) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Starter Pack ($29 / 100 cr)** | $29.00 | $1.53 | $27.47 | $0.20 | $1.20 | **94.0%** | **90.6%** *(93.4% at $0.004 blended)* |
| **Seller Pro ($89/mo / 500 cr)** | $89.00 | $3.87 | $85.13 | $1.00 | $6.00 *(at 100% utilization)*; $2.40 *(at 40% typical)* | **94.5%** | **93.0%** *(typical)* / **88.9%** *(100% peak)* |
| **Agency Vault ($199 / 1000 cr)** | $199.00 | $8.16 | $190.84 | $2.00 | $12.00 *(peak)*; $5.00 *(blended)* | **94.9%** | **93.4%** *(blended)* |

**Blended Portfolio Gross Margin:** With realistic cross-tenant SQLite cache hit rates (60%–80% on repeat ASINs and HTS codes) and ~50% mix of direct FOB/Shopify/cached runs vs. live wholesale scrapes, average COGS sits at **$0.004–$0.006 per credit**, yielding **93.5% to 95.1% net gross margin after all payment fees**.

> **Unit-Economics Guardrail:** Even in an extreme stress case where a user burns 100% of credits on cold-cache wholesale Amazon scrapes, every SKU stays strongly cash-positive on day 1 with zero negative-margin exposure.

---

## 4. 48-Hour Zero-Ad-Spend Cash Conversion Strategy

No paid ads, no waiting months for domain authority. Cash conversion within 48 hours runs on a **dual human + AI-agent distribution engine**:

### Track A — Human Buyer Conversion (Storefront + Programmatic SEO/GEO)
1. **5-Second Instant Value Proof (Zero Signup Wall):** Landing page opens with 1-click preset demos (*65W GaN USB-C Charger*, *40oz Insulated Stainless Tumbler*, *Silicone Kitchen Utensil Set*) wired directly to `POST /api/try-free`. Buyers immediately see the China vs. Vietnam vs. Mexico USMCA tariff savings in dollars per unit and annual container savings before seeing a paywall.
2. **High-Intent Impulse Checkout ($29 Anchor):** Position `$29 / 100 credits` directly against "$99/mo software subscriptions" and "$4,200+ container duty overpayments". One saved mistake pays for the pack 145x over.
3. **30+ Programmatic English SEO/GEO Landing Guides (`/guides/<slug>`):** High-intent 2026 long-tail queries where buyers are actively calculating tariff exposure today:
   - Category landed-cost & Section 301 calculators (USB-C chargers, tumblers, LED strips, pet gear, silicone cookware, yoga mats, Bluetooth earbuds, apparel, power tools, toys).
   - Country-switch comparison guides (*China vs Vietnam 2026 Tariff*, *China vs Mexico USMCA Nearshoring Calculator*, *China vs India Electronics & Textiles*, *China vs Thailand Home Goods*).
   - 2026 policy emergency pages (*Section 321 China De Minimis Closure Calculator*, *US MPF & Ocean HMF Fee Formula*, *Amazon FBA 2026 Dimensional Weight & Fourth-Quarter Peak Storage*).
4. **Direct Organic Distribution Loops:** Share live interactive calculator links and specific ASIN tariff breakdowns in high-intent seller forums (Amazon FBA Reddit communities, Shopify merchant threads, IndieHackers, X/Twitter sourcing threads, LinkedIn supply-chain posts) with zero spam and genuine per-SKU tariff math.

### Track B — AI Agent & Tool-Marketplace Distribution (Machine-Native Revenue)
1. **Native MCP Endpoint (`POST /mcp`):** JSON-RPC 2.0 server exposing `analyze_product`, `compare_tariff_routes`, `lookup_hts`, and `extract_review_gaps` so autonomous sourcing agents and coding copilots invoke MarginRadar directly.
2. **Discovery Files (`/llms.txt` & `/skill.md`):** Concise, citation-ready instructions for AI search engines (Perplexity, ChatGPT Search, Claude, Gemini) and agent frameworks to discover MarginRadar when users ask *"calculate 2026 China vs Vietnam tariff for Amazon FBA"*.
3. **Multi-Market Listings:** Publish callable endpoints on **Causal Bazaar** and **Treg Hub** with deterministic JSON outputs and verifiable `attestation_sha256` hashes.

---

## 5. 72-Hour & 14-Day Market Kill Clock (Capital Discipline)

| Checkpoint | Trigger Window | Pass Criteria (Scale Up) | Pivot / Kill Action |
|---|---|---|---|
| **72-Hour Pulse** | Hours 0 – 72 | >= 100 interactive calculator runs (`try-free` / `analyze`), >= 15 checkout intents, >= 1 live paid Creem order ($29+) | If traffic exists but checkout conversion < 1%, test $19 starter pack or sharpen top-3 category presets; verify checkout latency & webhook delivery |
| **14-Day Verdict** | Days 1 – 14 | >= $300 net Creem cash collected OR >= 5 recurring Seller Pro / Agency buyers + growing organic/MCP call velocity | If < $100 total revenue after full SEO/GEO indexing + community distribution + marketplace listings, archive campaign cleanly and reallocate focus to highest-converting niche vertical (e.g., Mexico USMCA nearshoring B2B packs) |

---

## 6. Privacy & Compliance Guarantee

- **Zero-Data-Resale Promise:** User-submitted ASINs, factory FOB prices, supplier quotes, and order volumes are processed strictly to compute landed-cost reports. We never sell, broker, or expose merchant sourcing inputs or winning SKU lists to competitors or third-party data aggregators.
- **Hashed Account Identifiers:** Billing accounts are stored using salted SHA-256 hashes (`acct_<hash>`), never plaintext PII in telemetry logs.
- **Deterministic Engineering Tooling Disclaimer:** All duty, MPF, HMF, and landed-cost numbers are deterministic engineering estimates derived from public USITC HTS, UK Trade Tariff, and FX feeds plus documented 2026 policy schedules. MarginRadar is not a licensed customs brokerage and does not provide formal customs, tax, or regulatory counsel. Always verify final commercial entry declarations with a licensed customs broker.
