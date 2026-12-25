#!/usr/bin/env bash
# Smoke test script for End2EndAutomation Platform
set -e

BASE_URL="${1:-http://127.0.0.1:5000}"
MAX_RETRIES=10
RETRY_INTERVAL=1

echo "================================================================================"
echo "🩺 Executing Post-Deployment Smoke Tests against: $BASE_URL"
echo "================================================================================"

# 1. Wait for server readiness
echo "⏳ Waiting for service to become responsive..."
READY=0
for i in $(seq 1 $MAX_RETRIES); do
    if curl -s -f "$BASE_URL/" >/dev/null 2>&1; then
        READY=1
        echo "✅ Service is reachable after attempt $i."
        break
    fi
    sleep $RETRY_INTERVAL
done

if [ "$READY" -eq 0 ]; then
    echo "❌ [Smoke Test Error]: Service at $BASE_URL failed to respond within $((MAX_RETRIES * RETRY_INTERVAL))s!"
    exit 1
fi

# 2. Test Root Endpoint
echo "🔍 1. Verifying Root API status..."
ROOT_RES=$(curl -s "$BASE_URL/")
if ! echo "$ROOT_RES" | grep -q "End-to-End Automation API Platform"; then
    echo "❌ Root endpoint verification failed! Output: $ROOT_RES"
    exit 1
fi
echo "✅ Root API endpoint is healthy."

# 3. Test Newt AI Status & Inference
echo "🔍 2. Verifying Newt AI service..."
NEWT_STATUS=$(curl -s "$BASE_URL/api/newt-ai/status")
if ! echo "$NEWT_STATUS" | grep -q '"status":\s*"online"'; then
    echo "❌ Newt AI status check failed! Output: $NEWT_STATUS"
    exit 1
fi

NEWT_INFER=$(curl -s -X POST "$BASE_URL/api/newt-ai/infer" \
    -H "Content-Type: application/json" \
    -d '{"prompt": "Smoke test prompt"}')
if ! echo "$NEWT_INFER" | grep -q "Newt AI Response"; then
    echo "❌ Newt AI inference check failed! Output: $NEWT_INFER"
    exit 1
fi
echo "✅ Newt AI service is healthy and functional."

# 4. Test FinQ Status & Analysis
echo "🔍 3. Verifying FinQ analytics service..."
FINQ_STATUS=$(curl -s "$BASE_URL/api/finq/status")
if ! echo "$FINQ_STATUS" | grep -q '"status":\s*"online"'; then
    echo "❌ FinQ status check failed! Output: $FINQ_STATUS"
    exit 1
fi

FINQ_ANALYZE=$(curl -s -X POST "$BASE_URL/api/finq/analyze" \
    -H "Content-Type: application/json" \
    -d '{"asset": "EQUITY", "amount": 1000}')
if ! echo "$FINQ_ANALYZE" | grep -q "recommendation"; then
    echo "❌ FinQ risk analysis check failed! Output: $FINQ_ANALYZE"
    exit 1
fi
echo "✅ FinQ analytics service is healthy and functional."

# 5. Test CRUD API Endpoint
echo "🔍 4. Verifying Items API endpoint..."
ITEMS_RES=$(curl -s "$BASE_URL/api/items")
if ! echo "$ITEMS_RES" | grep -q "Item 1"; then
    echo "❌ Items endpoint check failed! Output: $ITEMS_RES"
    exit 1
fi
echo "✅ Items API endpoint is healthy."

# 6. Test Observability Endpoints & Correlation Tracing
echo "🔍 5. Verifying Operations & Observability endpoints..."
HEALTH_RES=$(curl -s "$BASE_URL/healthz")
if ! echo "$HEALTH_RES" | grep -q '"status":\s*"healthy"'; then
    echo "❌ /healthz probe check failed! Output: $HEALTH_RES"
    exit 1
fi

METRICS_RES=$(curl -s "$BASE_URL/metrics")
if ! echo "$METRICS_RES" | grep -q "http_requests_total"; then
    echo "❌ /metrics exposition check failed! Output: $METRICS_RES"
    exit 1
fi

REQ_HEADER=$(curl -s -I "$BASE_URL/" | grep -i "X-Request-ID" || true)
if [ -z "$REQ_HEADER" ]; then
    echo "❌ X-Request-ID correlation header missing in response!"
    exit 1
fi
echo "✅ Observability (metrics, health probes, correlation tracing) is healthy."

echo "================================================================================"
if [[ ${REQUIRE_AI_WEB:-0} == 1 ]]; then
    curl -fsS --max-time 10 "$BASE_URL/ai/" | grep -q '/ai/assets/'
    code=$(curl -sS --max-time 10 -o /dev/null -w '%{http_code}' "$BASE_URL/api/ai-agent/sessions")
    [[ $code == 401 || $code == 503 ]] || exit 1
    echo "AI workspace and anonymous session protection passed."
fi
echo "🎉 All Post-Deployment Smoke Tests PASSED successfully!"
echo "================================================================================"
exit 0
