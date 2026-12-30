#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
BROWSER_TEST_IMAGE=${BROWSER_TEST_IMAGE:-$(bash scripts/build-browser-runner.sh)}
export BROWSER_TEST_IMAGE
test -n "$BROWSER_TEST_IMAGE"
project="browser-test-$("$python_bin" -c 'import uuid; print(uuid.uuid4().hex)')"
export POSTGRES_HOST=127.0.0.1 POSTGRES_USER=ai_agent POSTGRES_DB=ai_agent
POSTGRES_PASSWORD=$("$python_bin" -c 'import secrets; print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
compose(){
    POSTGRES_PORT=0 docker compose --env-file /dev/null -p "$project" -f compose.yaml "$@"
}
trap 'compose down --volumes' EXIT
compose up -d --wait --wait-timeout 90 postgres
address=$(compose port postgres 5432)
export POSTGRES_PORT=${address##*:}
"$python_bin" -m services.ai_agent.migrate
if (($# == 0)); then set -- tests.test_ai_browser tests.test_ui_media tests.test_ui_accessibility tests.test_ui_responsive tests.test_ui_journey tests.test_ui_visual tests.test_ui_proposals tests.test_ui_memory tests.test_ui_monitor tests.test_ui_workspace.Workspace.test_workspace; fi
RUN_BROWSER_JOBS=1 "$python_bin" -m unittest -v "$@"
