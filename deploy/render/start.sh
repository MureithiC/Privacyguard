#!/bin/sh
# Start script for the single-container demo image.
set -e
export PUBLIC_WEB_URL="${PUBLIC_WEB_URL:-${RENDER_EXTERNAL_URL:-http://localhost:${PORT:-10000}}}"

cd /app
alembic upgrade head
# Fictional demo organisations only when demo data is wanted (SEED_DEMO=true).
if [ "${SEED_DEMO:-false}" = "true" ]; then python -m app.seed --demo; else python -m app.seed; fi
# Refresh the official California Data Broker Registry in the background; a failure never blocks start-up.
( python -m app.modules.legal.broker_registry || echo "Data broker registry import failed; will retry on next start." >&2 ) &

# The API listens only inside the container. It trusts X-Forwarded-For from the local Next.js proxy so
# rate limits apply per visitor rather than to the proxy.
uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 &
API_PID=$!

cd /web
HOSTNAME=0.0.0.0 PORT="${PORT:-10000}" node server.js &
WEB_PID=$!

# If either process exits, stop the container so the platform restarts it.
while kill -0 "$API_PID" 2>/dev/null && kill -0 "$WEB_PID" 2>/dev/null; do sleep 5; done
echo "A process exited; stopping." >&2
kill "$API_PID" "$WEB_PID" 2>/dev/null || true
exit 1
