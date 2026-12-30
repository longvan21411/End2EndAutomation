# Persistent document search and cited chat

[UI/UX design guidance](ui-ux-agent/KNOWLEDGE.md) uses explicitly assigned, versioned Markdown sections and separate project and global policies.

For approved React/Node.js documentation, use the [versioned section import](react-node-agent/KNOWLEDGE.md). Regular uploads retain their existing access rules.

Phase 05 uses PostgreSQL for ownership, extracted text and active revisions, Chroma HTTP for similarity search, and private file storage for originals. Local ONNX Runtime embeds both passages and questions with all-MiniLM-L6-v2. Only cited chat calls BMF. Treat uploads as private data and confirm which excerpts may go to BMF before enabling it.

## Start locally

Configure [individual chat credentials](CHAT.md) and [storage](STORAGE.md) in the ignored root .env, including POSTGRES_PASSWORD. Keep all services private. From the project root, run the following for a host application and Docker storage.

```bash
.venv/bin/python -m pip install -r requirements.txt
docker compose up -d --wait postgres chromadb
.venv/bin/python -m services.ai_agent.migrate
.venv/bin/gunicorn --bind 127.0.0.1:5000 --timeout 180 app:app
```

For a containerized app, use `docker compose --profile ai up -d --build --wait` instead. The api service applies migrations on startup and publishes on loopback (PORT defaults to 5000). It uses the ai_originals and ai_models volumes. Run operator commands in that service with `docker compose --profile ai exec api python -m ...`.

Choose one originals location per database. Host processes default to .ai-originals under the working directory. Set AI_ORIGINALS_DIR to an absolute private path outside the checkout for shared host deployments. Keep this directory available to every worker and operator command. Copy the originals before switching between host and Docker storage.

On first use the worker downloads a checksum-verified model archive. For offline operation pre-populate `~/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx.tar.gz` under the app user's home from a trusted cache. The app reuses the notebook archive. To prewarm the container from a host cache, run

```bash
docker compose --profile ai exec -T api sh -ec '
  dir="$HOME/.cache/chroma/onnx_models/all-MiniLM-L6-v2"
  mkdir -p "$dir"
  cat > "$dir/onnx.tar.gz"
' < ~/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx.tar.gz
```

## Try page 1

Use one individual credential. Upload and search do not need a BMF key.

```bash
read -rs -p 'User token: ' token
base=http://127.0.0.1:5000/api/ai-agent
auth=(-H "Authorization: Bearer $token")
json=(-H 'Content-Type: application/json')
curl -fsS "${auth[@]}" -F 'file=@bmf-ai-agents/data/platform-guide.pdf' "$base/documents"
curl -fsS "${auth[@]}" "${json[@]}" "$base/search" \
  -d '{"query":"Where can I collect Prometheus counters?","top_k":1}'
```

Expect GET /metrics in the excerpt and page 1 in the citation. To send the question and matching passages to the configured BMF deployment, run

```bash
sid=$(curl -fsS "${auth[@]}" "${json[@]}" "$base/sessions" -d '{}' |
  .venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
curl -fsS "${auth[@]}" "${json[@]}" "$base/chat" \
  -d "{\"session_id\":\"$sid\",\"message\":\"Where can I collect Prometheus counters?\",\"use_documents\":true}"
```

- Set use_documents to true for an evidence-only answer. No matching excerpt produces an explicit evidence gap without a model call. An answer missing numeric references or citing an out-of-range reference also returns an evidence gap. The service verifies reference membership. It cannot guarantee that each claim follows from its source.
- Omit use_documents for [automatic routing](AGENTIC_RAG.md). Set it to false to bypass retrieval. A grounded turn sends the question, optional previous user question for context and numbered excerpts. Tools are disabled for that turn. The full exchange remains in session history.
- top_k defaults to 4 and accepts 1–20. AI_MAX_DISTANCE defaults to 1.30 for squared Euclidean distance on normalized vectors. Lower values filter more aggressively. This is a relevance heuristic.
- The owner can list, inspect, reindex and delete via the [knowledge API](API_DESIGN.md#knowledge). A repeated file hash returns the existing document. Upload changed content with the same filename to replace a revision. Keep filenames distinct for independent documents. During reindexing or a failed replacement the previous good revision stays searchable.

## Index approved repository files

The operator command accepts only README.md, CHECKLIST.md and bmf-ai-agents/docs/API_DESIGN.md. Review their contents before publishing. Symlinks and arbitrary paths are rejected. Set AI_REPOSITORY_READERS to comma-separated stable subject IDs, then restart workers. By default no user can read repository results. Readers have no HTTP write access to this collection.

```bash
.venv/bin/python -m services.ai_agent.index_repository README.md CHECKLIST.md
.venv/bin/python -m services.ai_agent.index_repository --action reindex README.md
.venv/bin/python -m services.ai_agent.index_repository --action delete CHECKLIST.md
```

## Limits, recovery and verification

- Upload one .pdf, UTF-8 .txt or .md file up to 20 MiB. Limits are 500 PDF pages, two million extracted characters and 2,000 chunks. Encrypted and image-only PDFs need preprocessing. AI_CHUNK_SIZE defaults to 360 characters (64–1,000) and AI_CHUNK_OVERLAP to 60 (zero to size minus one). Reindex after changing these values. Embedding inputs truncate at 256 tokens. Indexing is synchronous. Allow time for model startup and large uploads.
- The active revision changes only after verifying the staged vectors. Failed attempts may leave pending cleanup. Reissue DELETE after 202 or run `.venv/bin/python -m services.ai_agent.reconcile_documents` to retry pending work. If the initial original is missing or incomplete, upload it again. Reindex from originals if Chroma data is lost. Old citations disappear from history and replay when sources are deleted or superseded. Existing answer text stays until session deletion.
- Back up originals and PostgreSQL together while writers are stopped. Preserve the ai_originals volume or the host directory with matching file names. Restore both before reindexing. Never use `docker compose down -v` on a stack containing data you need.
- Run `scripts/check-ai-rag.sh` to test the sample, restart, access controls, recovery and repository ingestion in an isolated Docker project. The script uses real storage and embeddings with a mock chat model. It removes only its test volumes and temporary originals.
