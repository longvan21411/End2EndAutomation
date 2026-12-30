#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
project="rag-test-$("$python_bin" -c 'import uuid; print(uuid.uuid4().hex)')"
export POSTGRES_HOST=127.0.0.1 POSTGRES_USER=ai_agent POSTGRES_DB=ai_agent CHROMA_HOST=127.0.0.1
POSTGRES_PASSWORD=$("$python_bin" -c 'import secrets; print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
AI_ORIGINALS_DIR=$(mktemp -d)
export AI_ORIGINALS_DIR AI_REPOSITORY_READERS=alice AI_CHUNK_SIZE=360 AI_CHUNK_OVERLAP=60
export AI_MAX_DISTANCE=1.30
compose() {
    POSTGRES_PORT=0 CHROMA_PORT=0 docker compose --env-file /dev/null -p "$project" -f compose.yaml "$@"
}
cleanup() {
    compose down --volumes
    "$python_bin" -c 'import shutil,os; shutil.rmtree(os.environ["AI_ORIGINALS_DIR"])'
}
trap cleanup EXIT
start() {
    compose up -d --wait --wait-timeout 100 postgres chromadb
    local address
    address=$(compose port postgres 5432)
    export POSTGRES_PORT=${address##*:}
    address=$(compose port chromadb 8000)
    export CHROMA_PORT=${address##*:}
}
start
"$python_bin" -m services.ai_agent.migrate
if [[ ${RUN_AI_WEB:-0} == 1 ]]; then
    npm --prefix web run build
    "$python_bin" -m tests.web_fixture
    exit 0
fi
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_ai_web_profile tests.test_ai_official tests.test_ui_knowledge tests.test_ui_profile tests.test_git_search tests.test_git_index
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_ai_rag.Integration.test_upload tests.test_ai_explorer tests.test_ai_rag.Integration.test_project_sources tests.test_ai_rag.Integration.test_git_inventory tests.test_ai_rag.Integration.test_git_lessons
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_knowledge.Policy tests.test_requirement_knowledge.Knowledge.test_upgrade_rollback tests.test_requirement_knowledge.Knowledge.test_replacement tests.test_requirement_knowledge.Knowledge.test_withdrawal tests.test_requirement_knowledge.Knowledge.test_before_restart
compose down
start
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_knowledge.Knowledge.test_after_restart
RUN_AI_RAG=1 RUN_CHAT_POSTGRES=1 "$python_bin" -m unittest tests.test_ai_rag.Integration.test_restart tests.test_ai_chat
"$python_bin" -m services.ai_agent.index_repository README.md
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_ai_rag.Integration.test_repository tests.test_ai_team.Integration
"$python_bin" -m services.ai_agent.index_repository --action delete README.md
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_ai_decision
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_profile
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_sources
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_extraction
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_classification
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_quality
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_conflicts
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_clarifications
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_specifications
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_stories
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_traceability
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_changes
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_cases
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_compliance
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_workspace
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_report
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_handoffs
