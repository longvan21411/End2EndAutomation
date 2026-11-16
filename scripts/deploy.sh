#!/usr/bin/env bash
# Deployment script for End2EndAutomation Platform (Continuous Deployment CD Gate - G2)
set -e

ENV_TARGET="${1:-staging}"
PORT="${2:-5000}"
DEPLOY_DIR="/tmp/end2end-deploy/${ENV_TARGET}"
PID_FILE="${DEPLOY_DIR}/app.pid"
BACKUP_PID_FILE="${DEPLOY_DIR}/app.pid.bak"

echo "================================================================================"
echo "🚀 [CD Gate G2]: Starting Deployment to Environment: '${ENV_TARGET}'"
echo "================================================================================"
echo "📍 Target Port       : $PORT"
echo "📂 Runtime Directory : $DEPLOY_DIR"

mkdir -p "$DEPLOY_DIR"

# 1. Manage existing active process for zero-downtime reload and rollback
RELOADED=0
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE" 2>/dev/null || true)
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        echo "📦 Found active deployment running with PID: $OLD_PID. Backing up for rollback..."
        cp "$PID_FILE" "$BACKUP_PID_FILE"
        echo "♻️ Reloading active Gunicorn workers gracefully via SIGHUP..."
        kill -HUP "$OLD_PID"
        RELOADED=1
    fi
fi

# 2. Start Application Service using Gunicorn (if not reloaded)
if [ "$RELOADED" -eq 0 ]; then
    PYTHON_BIN=".venv/bin/python"
    GUNICORN_BIN=".venv/bin/gunicorn"

    if [ ! -f "$GUNICORN_BIN" ]; then
        GUNICORN_BIN="gunicorn"
    fi

    echo "⚙️  Starting application with Gunicorn on port $PORT..."
    "$GUNICORN_BIN" --bind "127.0.0.1:${PORT}" --workers 2 --threads 2 app:app \
        --daemon --pid "$PID_FILE" --access-logfile "${DEPLOY_DIR}/access.log" --error-logfile "${DEPLOY_DIR}/error.log"
fi

sleep 1
NEW_PID=$(cat "$PID_FILE" 2>/dev/null || true)
echo "✅ Active instance running with PID: $NEW_PID"

# Function for rollback upon failure
rollback() {
    echo ""
    echo "================================================================================"
    echo "❌ [CD Gate G2]: Deployment FAILED! Initiating Automated Rollback..."
    echo "================================================================================"
    if [ -f "$PID_FILE" ]; then
        FAILED_PID=$(cat "$PID_FILE" 2>/dev/null || true)
        if [ -n "$FAILED_PID" ] && kill -0 "$FAILED_PID" 2>/dev/null; then
            echo "🛑 Terminating unhealthy deployment (PID: $FAILED_PID)..."
            kill -9 "$FAILED_PID" 2>/dev/null || true
            rm -f "$PID_FILE"
        fi
    fi

    if [ -f "$BACKUP_PID_FILE" ]; then
        RESTORE_PID=$(cat "$BACKUP_PID_FILE" 2>/dev/null || true)
        if [ -n "$RESTORE_PID" ] && kill -0 "$RESTORE_PID" 2>/dev/null; then
            echo "♻️ Restored previous stable deployment (PID: $RESTORE_PID)."
            cp "$BACKUP_PID_FILE" "$PID_FILE"
        fi
    fi
    echo "❌ [CD Gate G2]: Fail and Rollback completed. Traffic to broken release blocked."
    echo "================================================================================"
    exit 1
}

# Trap unexpected errors to trigger rollback
trap rollback ERR

# 3. Post-Deployment Smoke Tests & Health Checks
echo "🩺 Running post-deployment smoke tests..."
sleep 2
if ! ./scripts/smoke-test.sh "http://127.0.0.1:${PORT}"; then
    rollback
fi

# 4. Clean up backup PID file upon success
rm -f "$BACKUP_PID_FILE"

echo ""
echo "================================================================================"
echo "🎉 [CD Gate G2]: APPROVE RELEASE!"
echo "   Environment '${ENV_TARGET}' deployment is HEALTHY and ACTIVE."
echo "   All health checks and smoke tests passed successfully."
echo "   Active PID: $NEW_PID on port $PORT"
echo "================================================================================"
exit 0
