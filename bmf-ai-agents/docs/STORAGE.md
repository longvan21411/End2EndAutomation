# Local AI storage

Run commands at the repository root with Docker Compose v2 or newer. [compose.yaml](../../compose.yaml) runs storage by default. The optional [ai profile](RAG.md) also starts the API and mounts separate ai_originals and ai_models volumes. Flask, notebooks and BMF are independent of this startup. No notebook automatically connects to these services.

## Start and connect

Merge the storage entries from [.env.example](../../.env.example) into your ignored .env. Set POSTGRES_PASSWORD to a private random value before first startup. Preserve existing settings. Use the same Compose project name and database settings on subsequent starts. PostgreSQL initializes credentials only for an empty volume. Changing .env alone will not rotate an existing password.

```bash
docker compose config -q
docker compose up -d --wait
docker compose ps
curl -fsS "http://$(docker compose port chromadb 8000)/api/v2/heartbeat"
docker compose exec -T postgres sh -ec 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT current_database()"'
```

| Service | Host default | Same Compose network | Volume mount |
| --- | --- | --- | --- |
| ChromaDB 1.5.9 | 127.0.0.1 port 8000 (CHROMA_PORT) | chromadb port 8000 | chroma_data at /data |
| PostgreSQL 16 | 127.0.0.1 port 5432 (POSTGRES_PORT) | postgres port 5432 | postgres_data at /var/lib/postgresql/data |

PostgreSQL defaults to database and user ai_agent. The optional API service receives database connection settings on the Compose network. Keep Chroma on a trusted local network as this stack has no Chroma authentication. Use separate least-privilege application credentials before shared deployment.

Use `docker compose stop` to pause or `docker compose down` to remove containers while keeping project volumes. Avoid `down -v` on persistent projects. Restart with the startup command above.

## Isolated verification

Install [RAG dependencies](../requirements-rag.txt) in the project virtual environment. Run [scripts/check-ai-storage.sh](../../scripts/check-ai-storage.sh) with Docker access. Set PYTHON to override .venv/bin/python. The script uses a unique project, temporary credentials and dynamic loopback ports. It inserts a row and a document with a supplied vector, recreates both containers, performs SQL and similarity queries and removes only that test project's volumes. It needs neither BMF nor a MiniLM download.

For the full API stack use the [three-part backup and restore procedure](OPERATIONS.md#backup-and-recovery), including originals.

## Back up both stores

For Phase 05, include the [matching originals](RAG.md#limits-recovery-and-verification) in backups and restores. Pause all writers first. Use Bash and a private backup location outside Git. Dump PostgreSQL and archive Chroma while stopped. The helper reuses the PostgreSQL image for its tar utility.

```bash
umask 077
backup=$(mktemp -d "$HOME/bmf-backup.XXXXXXXX")
echo "$backup"
docker compose exec -T postgres sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$backup/postgres.dump"
chroma=$(docker compose ps -q chromadb)
docker compose stop chromadb
docker run --rm --volumes-from "$chroma:ro" --entrypoint tar postgres:16-alpine -C /data -cf - . > "$backup/chroma.tar"
docker compose up -d --wait chromadb
```

Check each exit status. Restart Chroma even if archiving fails. Retain the matching image versions, encrypted backups and any original documents separately.

## Restore into a fresh project

Use trusted archives and the original image versions. Set backup to the directory above. Run this in Bash with the same .env. Dynamic ports keep the original project available.

```bash
restore_project="bmf-restore-$(date +%s)-$$"
restore_stack() {
    POSTGRES_PORT=0 CHROMA_PORT=0 docker compose -p "$restore_project" "$@"
}
restore_stack up -d --wait postgres
restore_stack exec -T postgres sh -ec 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$backup/postgres.dump"
restore_stack create chromadb
target=$(restore_stack ps -aq chromadb)
docker run --rm -i --volumes-from "$target" --entrypoint tar postgres:16-alpine -C /data -xf - < "$backup/chroma.tar"
restore_stack up -d --wait
restore_stack ps
```

Compare known rows, collection counts and a sample search using the restored ports before switching clients. Keep the original project intact until recovery is verified.
