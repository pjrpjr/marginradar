# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    MARGINRADAR_HOST=0.0.0.0 \
    MARGINRADAR_DB_PATH=/app/data/credits.sqlite \
    MARGINRADAR_CACHE_DB_PATH=/app/data/verified_cache.sqlite

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/sh appuser

WORKDIR /app

COPY src/ /app/src/
COPY data/tariff_2026_rules.json /app/data/tariff_2026_rules.json
COPY data/creem_catalog_state.json /app/data/creem_catalog_state.json
COPY growth/ /app/growth/
COPY run_hand.py /app/run_hand.py
COPY llms.txt* skill.md* /app/

RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/health" || exit 1

CMD ["sh", "-c", "exec python3 -W error -m src.server --host 0.0.0.0 --port ${PORT:-8080}"]
