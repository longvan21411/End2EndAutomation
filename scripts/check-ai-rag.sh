#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
project="rag-test-$("$python_bin" -c 'import uuid; print(uuid.uuid4().hex)')"
export POSTGRES_HOST=127.0.0.1 POSTGRES_USER=ai_agent POSTGRES_DB=ai_agent CHROMA_HOST=127.0.0.1
POSTGRES_PASSWORD=$("$python_bin" -c 'import secrets; print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
AI_ORIGINALS_DIR=$(mktemp -d)
work=$AI_ORIGINALS_DIR
source_project=$project
export AI_ORIGINALS_DIR AI_REPOSITORY_READERS=alice AI_CHUNK_SIZE=360 AI_CHUNK_OVERLAP=60
export AI_MAX_DISTANCE=1.30
compose() {
    POSTGRES_PORT=0 CHROMA_PORT=0 docker compose --env-file /dev/null -p "$project" -f compose.yaml "$@"
}
cleanup() {
    compose down --volumes
    if [[ $project != "$source_project" ]]; then
        project=$source_project
        compose down --volumes
    fi
    "$python_bin" -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$work"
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
if [[ ${1:-} == research-recovery ]]; then
    umask 077
    export AI_ORIGINALS_DIR="$work/source" RUN_RESEARCH_RECOVERY=1
    export KB_RECOVERY_MANIFEST="$work/recovery.sha256"
    mkdir "$work/source" "$work/restored"
    fixture=tests.test_research_recovery.Recovery
    "$python_bin" -m unittest "$fixture.test_legacy"
    "$python_bin" -m services.ai_agent.migrate
    "$python_bin" -m services.ai_agent.migrate
    "$python_bin" -m unittest "$fixture.test_seed"
    compose stop chromadb
    compose exec -T postgres pg_dump -Fc -U ai_agent ai_agent > "$work/db.dump"
    vector_archive() {
        docker run --rm -i --volumes-from "$(compose ps -aq chromadb)" \
            --entrypoint tar postgres:16-alpine -C /data "$@"
    }
    vector_archive -cf - . > "$work/vectors.tar"
    tar -C "$work/source" -cf - . | tar -C "$work/restored" -xf -
    restore_start=$SECONDS
    project="$source_project-restore"
    export AI_ORIGINALS_DIR="$work/restored"
    compose up -d --wait postgres
    compose exec -T postgres pg_restore --exit-on-error --no-owner -U ai_agent -d ai_agent < "$work/db.dump"
    compose create chromadb
    vector_archive -xf - < "$work/vectors.tar"
    start
    "$python_bin" -m unittest "$fixture.test_restore"
    echo "PASS research upgrade and recovery ($((SECONDS - restore_start)) seconds)"
    exit 0
fi
"$python_bin" -m services.ai_agent.migrate
if [[ ${1:-} == website-crawl-scale ]]; then
    RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_website_crawl_scale
    exit 0
fi
if [[ ${1:-} == tests.test_website_crawl* || ${1:-} == tests.test_cfw_* || ${1:-} == tests.test_research_collections* ]]; then
    RUN_AI_RAG=1 "$python_bin" -m unittest "$@"
    exit 0
fi
if [[ ${RUN_AI_WEB:-0} == 1 ]]; then
    npm --prefix web run build
    "$python_bin" -m tests.web_fixture
    exit 0
fi
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_website_crawl tests.test_research_collections tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_ai_web_profile tests.test_ai_official tests.test_ui_knowledge tests.test_ui_profile tests.test_git_search tests.test_git_index
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_ai_rag.Integration.test_upload tests.test_ai_explorer tests.test_ai_rag.Integration.test_project_sources tests.test_ai_rag.Integration.test_git_inventory tests.test_ai_rag.Integration.test_git_lessons
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_knowledge.Policy tests.test_requirement_knowledge.Knowledge.test_upgrade_rollback tests.test_requirement_knowledge.Knowledge.test_replacement tests.test_requirement_knowledge.Knowledge.test_withdrawal tests.test_requirement_knowledge.Knowledge.test_before_restart
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_knowledge.Ranking tests.test_cfw_knowledge.Knowledge tests.test_cfw_terms tests.test_cfw_architecture tests.test_cfw_git.Indexed
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_lessons.Validation tests.test_cfw_lessons.Lifecycle tests.test_cfw_lessons.Persistence.test_before_restart
compose down
start
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_lessons.Persistence.test_after_restart
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_requirement_knowledge.Knowledge.test_after_restart tests.test_cfw_knowledge.Restart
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
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_requirements
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_code
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_interfaces
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_experience
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_trace
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_impact
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_incidents
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_tests
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_plans
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_workspace
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_reports
RUN_AI_RAG=1 "$python_bin" -m unittest tests.test_cfw_builds
