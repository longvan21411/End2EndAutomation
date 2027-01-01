#!/usr/bin/env bash
# Exercise only a fresh Compose project, never the developer's database volumes.
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
"$python_bin" -c 'import chromadb'
project="bmf-test-$("$python_bin" -c 'import uuid; print(uuid.uuid4().hex)')"
export POSTGRES_PORT=0 CHROMA_PORT=0 POSTGRES_USER=ai_agent POSTGRES_DB=ai_agent
POSTGRES_PASSWORD=$("$python_bin" -c 'import secrets; print(secrets.token_hex(24))')
export POSTGRES_PASSWORD
compose() {
    docker compose --env-file /dev/null -p "$project" -f compose.yaml "$@"
}
sql() {
    compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -At -U ai_agent -d ai_agent -c "$1"
}
vector() {
    NO_PROXY=127.0.0.1 no_proxy=127.0.0.1 "$python_bin" - "$1" "$(compose port chromadb 8000)" <<'PY'
import sys
import chromadb

mode, address = sys.argv[1:]
host, port = address.rsplit(":", 1)
client = chromadb.HttpClient(host=host, port=int(port))
client.heartbeat()
if mode == "write":
    collection = client.create_collection("persistence-test", embedding_function=None)
    collection.add(ids=["sample"], embeddings=[[1.0, 0.0]], documents=["retained"])
else:
    collection = client.get_collection("persistence-test", embedding_function=None)
    result = collection.query(query_embeddings=[[1.0, 0.0]], n_results=1)
    if result["ids"] != [["sample"]] or result["documents"] != [["retained"]]:
        raise SystemExit("Chroma failed to retrieve the saved vector and document")
PY
}

echo "Testing disposable project $project"
compose config -q
trap 'compose down --volumes' EXIT
compose up -d --wait --wait-timeout 100
sql "CREATE TABLE probe (value text); INSERT INTO probe VALUES ('retained')"
vector write
echo "Recreating both services with their original volumes"
compose down
compose up -d --wait --wait-timeout 100
if [[ $(sql 'SELECT value FROM probe') != retained ]]; then
    echo "PostgreSQL record missing" >&2
    exit 1
fi
vector read
echo "PASS: PostgreSQL row and Chroma vector search survived recreation"
