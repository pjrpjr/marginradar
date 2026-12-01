# MarginRadar Public HTTPS Deployment Guide

MarginRadar (`g20_17_crossborder_tariff_sourcing_radar`) runs on pure Python standard library with zero external pip dependencies, binds `0.0.0.0:${PORT}`, and exposes `GET /health` for container/cloud health checks.

## Included Manifests

- `deploy/Dockerfile`: Minimal Python + `curl` container image running as non-root `appuser`, listening on `0.0.0.0:${PORT}` (`8080` default) with `/health` health check.
- `deploy/fly.toml`: Fly.io public HTTPS deployment with forced TLS, `/health` probe, and persistent `/app/data` SQLite WAL volume.
- `deploy/render.yaml`: Render Blueprint Web Service manifest using `deploy/Dockerfile`, persistent `/app/data` disk, and `/health` probe.
- `deploy/Caddyfile`: Automatic Let's Encrypt HTTPS reverse proxy for single-VPS deployments pointing to `127.0.0.1:8797`.
- `deploy/deploy_public.sh`: One-command preflight + launch script (`local`, `docker`, `fly`, `render`).

## Environment Variables (Inject via Platform Secrets — Never Commit)

| Variable | Required | Description |
| :--- | :---: | :--- |
| `PORT` | Yes (cloud) | Listening HTTP port (`8080` on Fly.io/Render, `8797` local) |
| `MARGINRADAR_HOST` | No | Defaults to `0.0.0.0` whenever `PORT` is set |
| `CREEM_MODE` | Yes | `live` or `test` |
| `CREEM_API_KEY` | Yes | Creem API v1 secret key (never pass in CLI argv) |
| `CREEM_WEBHOOK_SECRET` | Yes | Creem webhook HMAC-SHA256 signing secret |
| `MARGINRADAR_DB_PATH` | No | Persistent SQLite WAL ledger path (`/app/data/credits.sqlite`) |
| `MARGINRADAR_CACHE_DB_PATH` | No | Cross-tenant SQLite WAL verified cache (`/app/data/verified_cache.sqlite`) |

## Quick Deploy Commands

### Fly.io
```bash
flyctl secrets set CREEM_MODE=live CREEM_API_KEY="..." CREEM_WEBHOOK_SECRET="..."
./deploy/deploy_public.sh fly
```

### Render
Connect the repository containing `deploy/render.yaml` in the Render Dashboard, populate `CREEM_API_KEY` and `CREEM_WEBHOOK_SECRET` in Render Secrets, and deploy.

### Single VPS + Caddy (Automatic HTTPS)
```bash
PORT=8797 ./deploy/deploy_public.sh local &
MARGINRADAR_DOMAIN=marginradar.yourdomain.com caddy run --config deploy/Caddyfile
```

## Post-Deploy Verification Checklist

1. `curl -fsS https://<your-domain>/health` returns `{"ok": true, "status": "ok", ...}`.
2. `curl -fsS https://<your-domain>/api/catalog` returns all 3 MarginRadar SKUs (`sku_marginradar_pack_100`, `sku_marginradar_seller_pro_89`, `sku_marginradar_agency_1000`).
3. Register `https://<your-domain>/api/webhooks/creem` in the Creem Dashboard for `checkout.completed`, `order.paid`, and `subscription.paid`.
4. Verify MCP JSON-RPC 2.0 discovery:
   ```bash
   curl -fsS -X POST https://<your-domain>/mcp \
     -H 'Content-Type: application/json' \
     -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
   ```
5. Verify agent & SEO discovery endpoints: `/llms.txt`, `/skill.md`, `/guides/`.
