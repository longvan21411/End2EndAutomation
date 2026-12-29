# Trace a React request to an Express response

## Run a report

1. Follow [repository setup](PROJECT_PROFILES.md#setup) for a project containing the client and server at the same Git revision. In **Agent Management → User Agents**, grant `api_contract_review`, `git_repository_tree` and `git_file_read`. The repository must permit source reads. Include the relevant config files to see proxy evidence.
2. Grant `express_route_analysis` for server matches and socket pairings. Without it the report returns client calls with `backend_grant_missing` and excludes the server graph. Removing the contract grant denies the report entirely.
3. Send an authenticated `POST /api/ai-agent/agents/{id}/react-node/api_contract_review` with the User Agent ID and the authorized repository UUID. For the first request omit `revision`. Keep the returned SHA for subsequent requests.

```json
{
  "repo": "<repository UUID>",
  "ref": "main",
  "revision": "<40-character SHA>"
}
```

A 403 indicates missing access. A 409 indicates a stale revision. Refresh the snapshot before comparing further results. The endpoint uses the same scoped PostgreSQL cache and final permission and branch checks as [other analysis skills](PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision). It does not trigger inference, launch a browser or send the discovered requests.

## Read one trace

Start with the returned repository ID, revision and `profile.traces`. IDs are local to this report. Each trace identifies a client call and contains its possible render paths. Each render links the initiating event, handler spans, decoder, consumed keys, state write and JSX read. Client spans use the trace path. Server spans identify their own files. Lines start at one. UTF-8 byte offsets start at zero and exclude the ending byte.

Follow each `candidates` key to `profile.routes[key]`. Inspect mounts, ordered handlers, body keys and possible responses. A response's `handler` indexes that route's handlers. Follow local redirect candidates in the same route map. Compare `renders[].findings[key]` for each candidate. When rendering cannot be linked, request-level findings remain on the trace. Check `partial` and `profile.limitations` before drawing conclusions. Empty findings alone cannot establish that a response rendered.

## Annotated blank-reply scenario

The [test fixtures](../../../tests/test_ai_web_profile.py) define a small React Chat and an Express router for static analysis. This example is separate from the running BMF Chat service.

| Hop | Fixture evidence | Expected browser check in Phase 09 |
|---|---|---|
| Enter or click | Chat.tsx line 8 invokes send on line 3 through either event | Submit separately and count one request for each trigger |
| Client request | Line 4 sends POST /api/chat with a string message | Check the normalized method, path and body shape without retaining the message |
| Middleware and route | server.js line 8 mounts /api and authorize, line 9 registers POST /chat | Verify authorization precedes the handler |
| API return | Lines 5–6 read message and send 201 JSON with a reply field | Verify status, content type and returned field names |
| Decode and update | Chat.tsx lines 5–6 decode JSON and assign body.answer | Confirm the field is absent and the reply area stays empty |
| Render | Line 8 reads answer | With body.reply, assert the reply appears and the workspace remains mounted |

Both failing paths should report `response_field_missing`. Both corrected paths should have no contract finding. In the overlapping-route fixture, inspect each candidate separately for an authentication failure, HTML instead of JSON or an external redirect. No runtime event was observed. Keep the revision, trace ID and source ranges with any future browser evidence.

## Limits and missing links

- Static candidates use fetch and Axios method calls, local variable bindings, literal paths, simple template parameters, Axios base URLs and recognized local Vite proxy prefixes. Plain local proxies preserve paths. A literal anchored prefix removal can strip the prefix. Dynamic methods, rewrites, unavailable files, separate repositories, arbitrary wrappers and unresolved state flows can leave gaps.
- Matching uses the HTTP method and path segments. Multiple candidates stay visible. Status, content type, nested object keys, payload types and error shapes are inferred from literal evidence. Signal, cancellation token, retry options and loops indicate possible behavior. They cannot establish actual cancellation, retry counts or runtime ordering.
- The project's `/api/ai-agent` prefix terminates at the [Flask blueprint](../../../services/ai_agent/routes.py). External origins and unsupported dynamic targets stop the join. Redirects retain local candidate IDs when resolvable. No external location is fetched. Socket event names can pair emits with listeners, without establishing an actual connection.
- The analyzer drops query strings, fragments, external origins and payload values. It keeps local path templates, field names, types and source positions. Existing file restrictions and snapshot limits apply. Additional limits include 128 requests, 32 render links per request, 512 shared route matches and comparisons, 128 redirect edges and 128 socket events.
