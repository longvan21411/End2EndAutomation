# Trace a Node.js or Express request

## Run a report

1. Follow [repository setup](PROJECT_PROFILES.md#setup). In **Agent Management → User Agents** grant the project the individual report skill, `git_repository_tree` and `git_file_read`. The repository policy must allow source reads. Permit the relevant package manifests for version evidence.
2. Send an authenticated `POST /api/ai-agent/agents/{id}/react-node/express_route_analysis` with `{"repo":"<authorized repository UUID>"}`. Use the User Agent ID. The configured branch is the default.
3. Read `profile.routes`, `profile.observations`, `profile.findings` and `profile.limitations`. Each source span gives one-based lines and zero-based UTF-8 byte offsets with an exclusive end. Check `partial` before relying on the result.
4. Repeat with another permitted skill in the URL. Include the same `repo`, optional `ref` and the returned SHA as `revision` to compare the same code. A 409 means the head moved. Refresh the snapshot and repeat the related reports.

Agent Management shows the registered skills. These reports run through the API. Selecting a project in Chat does not trigger a scan. The service performs no model calls, executes no project code and opens no connection to the target application's database. The existing PostgreSQL snapshot cache stores scoped results.

## Choose evidence

| Skill | Static evidence | Suggested runtime check in a controlled environment |
|---|---|---|
| `node_runtime_analysis` | Server creation and listen calls, scheduling, selected synchronous filesystem, process and crypto calls, global fetch compatibility | Compare deployed Node with the manifest and measure event-loop delay under representative load |
| `node_async_analysis` | Await, promise chains, async forEach, stream error handling, next and Express rejection behavior | Inject rejected promises and stream failures and count delivered errors |
| `node_memory_analysis` | Listener registration and removal, intervals and cleanup, stream lifetimes and collection growth candidates | Repeat requests and disconnects and compare listener counts, active timers and retained objects |
| `express_route_analysis` | Mounted paths, handler definitions, request property names, response calls, early returns, possible duplicate sends and socket events | Exercise each success and failure branch and assert one response |
| `express_middleware_review` | Ordered prefix middleware, authorization and validation name hints, four-parameter error handlers and async forwarding | Verify malformed and unauthorized requests stop before data access |
| `database_query_review` | Handler data calls, named helpers and inline callbacks, loop fan-out, transaction boundaries, rollback and cache operations | Count queries for increasing input sizes and check rollback and invalidation after failures |

## Coverage and uncertainty

The [labeled fixtures](../../../tests/test_ai_web_profile.py) trace POST `/api/v1/users/:id` through a default import and CommonJS router, authorization, validation, a TypeScript handler and a data helper. A conditional 400 without a return can reach a second send. Returning the first response removes the warning. A query inside a map is a fan-out candidate. A single bulk call is the control. Socket observations cover conventional receivers such as io and socket. They do not establish client-to-server correspondence.

The nearest visible package.json supplies declared engines.node and dependencies.express. Express 4 and 5 accept simple major, minor or patch forms, including x or star components and a single caret, tilde or v prefix. Express 4 async handlers need a forwarding check. Express 5 can forward rejected returned promises. A catch calling next is a candidate for explicit handling. Missing evidence, conflicting majors and broad ranges such as `>=4` leave behavior unknown. The fetch check flags simple Node declarations below 18 for review. These are declarations, not installed versions.

Literal router paths and direct method calls are supported. Dynamic paths, ambiguous functions, inaccessible modules and unresolved handlers can leave a partial trace. The analyzer cannot prove runtime bindings, authorization, callback identity or transaction atomicity. It uses source order and simple if/else branches. Loops, switch and try blocks limit response-path analysis. A missing warning cannot establish safe behavior. Reports always set `runtime_observed` to false and include a recommended check. No latency or memory leak is measured.

[Snapshot limits](PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision) apply. The server pass also caps expansion at 5,000 work units, eight mount levels, 64 inherited middleware entries and 16 visited functions per data trace. Inspect the limitations for truncated results.
