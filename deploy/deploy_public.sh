#!/usr/bin/env bash
set -euo pipefail

# Public HTTPS deployment helper for G20-17 MarginRadar
# Usage:
#   ./deploy/deploy_public.sh local
#   ./deploy/deploy_public.sh docker
#   ./deploy/deploy_public.sh fly
#   ./deploy/deploy_public.sh render

MODE="${1:-local}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT_VAL="${PORT:-8797}"

cd "$ROOT_DIR"

echo "[MarginRadar] Preflight self-test under python3 -W error..."
python3 -W error "$ROOT_DIR/run_hand.py" --action self-test >/dev/null
echo "[MarginRadar] Self-test passed."

case "$MODE" in
  local)
    echo "[MarginRadar] Starting local server on http://0.0.0.0:${PORT_VAL} ..."
    exec python3 -W error -m src.server --host 0.0.0.0 --port "$PORT_VAL"
    ;;
  docker)
    echo "[MarginRadar] Building Docker image marginradar:latest ..."
    docker build -f deploy/Dockerfile -t marginradar:latest .
    echo "[MarginRadar] Running container on port ${PORT_VAL} (pass CREEM_API_KEY / CREEM_WEBHOOK_SECRET via env file)..."
    docker run --rm -p "${PORT_VAL}:8080" -e PORT=8080 -v "$ROOT_DIR/data:/app/data" marginradar:latest
    ;;
  fly)
    command -v flyctl >/dev/null 2>&1 || { echo "Install flyctl first: https://fly.io/docs/hands-on/install-flyctl/"; exit 1; }
    echo "[MarginRadar] Deploying to Fly.io using deploy/fly.toml ..."
    flyctl deploy --config deploy/fly.toml --dockerfile deploy/Dockerfile
    ;;
  render)
    echo "[MarginRadar] Push this directory to Git and connect deploy/render.yaml via Render Blueprints."
    echo "Health check path: /health | Webhook endpoint: https://<your-domain>/api/webhooks/creem"
    ;;
  *)
    echo "Unknown mode: $MODE (expected: local | docker | fly | render)" >&2
    exit 1
    ;;
esac
