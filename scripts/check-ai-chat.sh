#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
project="chat-test-$("$python_bin" -c 'import uuid; print(uuid.uuid4().hex)')"
export POSTGRES_PORT=0 POSTGRES_HOST=127.0.0.1 POSTGRES_USER=ai_agent POSTGRES_DB=ai_agent
POSTGRES_PASSWORD=$("$python_bin" -c 'import secrets; print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
compose() {
    docker compose --env-file /dev/null -p "$project" -f compose.yaml "$@"
}
trap 'compose down --volumes' EXIT
compose up -d --wait --wait-timeout 90 postgres
address=$(compose port postgres 5432)
export POSTGRES_PORT=${address##*:}
"$python_bin" -m services.ai_agent.migrate
"$python_bin" -m services.ai_agent.migrate
RUN_GIT_UPGRADE=1 "$python_bin" -m unittest tests.test_git_upgrade
RUN_CHAT_POSTGRES=1 "$python_bin" -m unittest tests.test_ai_chat tests.test_ai_workflows tests.test_ai_mcp tests.test_ai_domains tests.test_git_agent tests.test_git_managed tests.test_cfw_policy tests.test_cfw_git.Inputs tests.test_cfw_git.Reads
