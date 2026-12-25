# AI Phase 01 — Persistent Docker infrastructure

Start with the root Dockerfile, environment example and RAG dependency pins.

## Implementation

Provide Compose services for compatible ChromaDB and PostgreSQL images with named volumes, health checks, restart policies and configurable loopback ports. Document local and container hostnames, credentials via environment variables, startup, connectivity, backup and restore. Preserve existing volumes.

## Verification

Validate Compose, start an isolated test project and check both services. Write disposable records to both databases, recreate the containers with their volumes attached and read the records back. Record any unavailable Docker checks.

See the [storage runbook](../STORAGE.md) for setup, recovery and the isolated test command.
