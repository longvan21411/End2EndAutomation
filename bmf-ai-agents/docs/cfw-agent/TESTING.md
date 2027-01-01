# Verification playbook

Run from the repository root. The commands below are existing entry points. Read their setup and environment variables before use. Use synthetic identities, local model doubles, random ports, temporary volumes and an approved browser binary. Use the registered `tests.test_cfw_*` modules and [built CFW journeys](../../../web/tests/cfw.spec.ts). Register new cases in the relevant harness in the same phase as the behavior. A green run without the new cases does not verify the phase.

| Scope | Existing command | What it covers |
|---|---|---|
| Static | `.venv/bin/ruff check .` and `.venv/bin/ruff format --check .` | Python hygiene |
| Focused | `.venv/bin/python -m unittest tests.test_ai_domains tests.test_ai_team` | Routing, typed contracts, partial reads and false citations. Database cases skip outside fixtures. |
| Chat | `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | Disposable PostgreSQL, upgrades, workflows, management and domain checks |
| Retrieval | `bash scripts/check-ai-rag.sh` | PostgreSQL, Chroma, restarts, project documents, specialist profiles and Requirement workflows |
| Storage | `bash scripts/check-ai-storage.sh` | Persistence across service recreation. Also require populated migration and forced failure tests. |
| Browser jobs | `bash scripts/check-browser-jobs.sh` | Controlled worker and inspection fixtures with `CHROMIUM_PATH` or reviewed test image |
| Web | `npm --prefix web run build` and `RUN_AI_WEB=1 AI_WEB_GREP='CFW' bash scripts/check-ai-rag.sh` | Built app under [web fixture](../../../tests/web_fixture.py). Use the approved Chromium executable and verify positive test counts. |
| Pre-push | `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` and `bash scripts/compliance-check.sh` | Standard tests and scanners. Inspect skips and missing tools. |
| Release | `docker build -t bmf-cfw-candidate .` then `bash scripts/check-ai-release.sh bmf-cfw-candidate` | Non-root API, smoke, restore, search, metrics and replay. Run the repository image scans separately. |

## Required fixtures

Use a project owner A, second account B, designated reviewer, administrator and disabled reader. Seed CFW and FLeaT with the same filename and distinct canary values plus a General-only memory. Pin two builds, an old and current requirement, renamed symbol, ambiguous alias, expired design, disconnected service, failed run and approved correction. Start with a successful authorized outcome. Change one grant, version, actor or deadline at a time. Verify denied work makes zero unauthorized provider calls and leaves no cached project data.

Use [chat tests](../../../tests/test_ai_chat.py), [source isolation](../../../tests/test_ai_rag.py), [graph recovery](../../../tests/test_ai_workflows.py), [handoffs](../../../tests/test_requirement_handoffs.py) and [built workspace](../../../web/tests/requirements.spec.ts) as patterns. Exercise replay in a fresh worker, interrupt during publication and verify cancellation while a job is running. Use independent SQL or native service reads as the oracle. Expand shared changes to affected upstream suites. Never run rollback tests against shared data.

## Per-phase evidence

Record code and fixture digests, command, time, tool versions, passed/failed/skipped counts, original request or test IDs, expected and actual outcomes, authorization boundary, cleanup and rollback. A required skip stays blocked until covered. Record browser, assistive technology, reviewer, focus order and actual announcements separately. Link sanitized evidence in [status](IMPLEMENTATION_STATUS.md).

For the planning-only audit use `git status --short`, `git rev-parse HEAD` and read-only source and profile inspection. Validate Markdown paths, cross-references and phase numbering. Do not run migrations, change profile grants or claim a live test.
