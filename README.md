# MarginRadar — 2026 Cross-Border Landed-Cost, Tariff Route Switch & Review-Defect Radar

Pure Python 3 standard library service (`0` external pip dependencies) combining:
- **Live USITC HTS + UK Trade Tariff + Frankfurter FX** lookups with SQLite WAL verified-hit caching
- **2026 US Tariff Stack & 9-Origin Route Switch** (`CN`, `VN`, `MX` USMCA `0%` duty / `0%` MPF, `IN`, `TH`, `MY`) with Section 301, reciprocal tariffs, MPF (`0.3464%`), Ocean HMF (`0.125%`), and Section 321 warnings
- **2026 Amazon FBA, Shopify DTC & TikTok Shop Unit Economics** + `+10% / +25% / +50%` tariff-shock stress test
- **10-Bucket 1-to-3-Star Review Defect Clustering** & factory QC upgrade specs
- **Creem API v1 Checkout + HMAC-SHA256 Prepaid Credit Ledger** (`$29 / 100 credits`, `$89/mo Pro`, `$199 / 1,000 credits`)
- **MCP JSON-RPC 2.0 (`POST /mcp`)**, `/llms.txt`, `/skill.md`, and 32 English SEO/GEO guides (`/guides/`)

## One-Click Deploy on Render
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/pjrpjr/marginradar)

Set environment variables:
- `CREEM_MODE=live`
- `CREEM_API_KEY=<your Creem API key>`
- `CREEM_WEBHOOK_SECRET=<your Creem webhook signing secret>`
