#!/usr/bin/env bash
# Exercise a built API image with isolated credentials, volumes and a second restore project.
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
export AI_TEST_IMAGE=${1:?Pass the locally built API image tag}
docker image inspect "$AI_TEST_IMAGE" >/dev/null
project="accept-$("$python_bin" -c 'import uuid; print(uuid.uuid4().hex)')"
source_project=$project
export PORT=0 POSTGRES_PORT=0 CHROMA_PORT=0 POSTGRES_USER=ai_agent POSTGRES_DB=ai_agent
export BMF_ENDPOINT='' BMF_API_KEY='' BMF_DEPLOYMENT='' AI_AGENT_TOKEN='' AI_AGENT_APPROVERS=tester
export AI_AGENT_TOOL_PERMISSIONS='{"tester":["health","liveness","readiness","calculate"]}'
POSTGRES_PASSWORD=$("$python_bin" -c 'import secrets;print(secrets.token_hex(24))')
AI_AGENT_USER_TOKENS=$("$python_bin" -c 'import secrets,json;print(json.dumps({"tester":secrets.token_hex(24)}))')
export POSTGRES_PASSWORD AI_AGENT_USER_TOKENS
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
umask 077
work=$(mktemp -d)
echo 'services:
  api:
    image: ${AI_TEST_IMAGE}' > "$work/image.yaml"
compose() {
    docker compose --env-file /dev/null -p "$project" --profile ai -f compose.yaml -f "$work/image.yaml" "$@"
}
cleanup() {
    for project in "$source_project" "$source_project-restore"; do
        compose down --volumes || echo "Cleanup failed for $project" >&2
    done
    "$python_bin" -c 'import shutil,sys;shutil.rmtree(sys.argv[1])' "$work"
}
trap cleanup EXIT
start() {
    compose up --no-build -d --wait --wait-timeout 180
    base="http://$(compose port api 5000)"
    test "$(compose exec -T api id -u)" = 10001
    compose exec -T api sh -ec 'mkdir -p "$HOME/.cache/chroma/onnx_models/all-MiniLM-L6-v2"
      cat > "$HOME/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx.tar.gz"' < "$model"
}
model=$("$python_bin" -c 'from services.ai_agent.rag.embeddings import archive;print(archive())')
start
REQUIRE_AI_WEB=1 scripts/smoke-test.sh "$base"
"$python_bin" -m tests.release_fixture "$base" seed "$work/state.json"

# Freeze writers, dump the database and capture cold vector and original file volumes.
compose stop api chromadb
compose exec -T postgres pg_dump -Fc -U ai_agent -d ai_agent > "$work/postgres.dump"
volume_tar() {
    docker run --rm -i --volumes-from "$(compose ps -aq "$1")" --entrypoint tar postgres:16-alpine -C "$2" "$3" - ${4:-}
}
volume_tar chromadb /data -cf . > "$work/chroma.tar"
volume_tar api /app/.ai-originals -cf . > "$work/originals.tar"
project="$source_project-restore"
compose up -d --wait postgres
compose exec -T postgres pg_restore --exit-on-error --no-owner -U ai_agent -d ai_agent < "$work/postgres.dump"
compose create --no-build chromadb api
volume_tar chromadb /data -xf < "$work/chroma.tar"
volume_tar api /app/.ai-originals -xf < "$work/originals.tar"
start
"$python_bin" -m tests.release_fixture "$base" verify "$work/state.json"
echo "PASS: non-root API, recovery, search, reindex, approval replay and metrics"
