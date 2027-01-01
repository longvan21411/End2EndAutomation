# Read a React/Node.js project profile

Phase 04 provides a read-only Flask API for project discovery. It inspects a committed tree through the existing Git Agent. No checkout, package install, build, test runner, model call or repository write is needed. The request must explicitly identify the repository. Ordinary Chat remains independent of these reads.

## Setup

1. Apply [migration 028](../../../services/ai_agent/storage/migrations/028_project_profiles.sql) with the normal AI migrations. Select an enabled project User Agent and grant the skills below. General Assistant's default review grants do not include live repository reads.
2. [Connect an approved repository](../WEB.md#connect-an-approved-repository) for that project and subject. Include the intended refs and paths. Save the repository access policy again if it predates newly added Git grants.
3. Use an individual credential for `GET /api/ai-agent/agents/{id}/git/repositories`. Copy a permitted repository UUID. For indexed evidence, ensure an authorized operator has indexed the current head.
4. Send JSON to `POST /api/ai-agent/agents/{id}/react-node/profile`. Replace the placeholder with the returned ID.

```json
{
  "repo": "<repository UUID>",
  "ref": "main"
}
```

Omit `ref` for the assigned default branch. Include `revision` with a previously returned 40-character commit SHA to require the same head. If no longer current, refresh explicitly. The API never silently changes a requested revision.

## Permission matrix

| Observation | Required User Agent grants | Other requirements |
|---|---|---|
| Profile | `react_express/web_review`, `git/git_repository_tree`, `git/git_file_read` | Accessible connected repository, approved provider target and subject, authorized ref, and source or configuration access |
| Manifest, npm lock, Node runtime pins | Profile grants | Configuration paths must be visible. Existing Git file categories apply to other file types. |
| Entry and route candidates | Profile grants | Permitted source paths |
| Convention files | Profile grants | Corresponding documentation, configuration or source category |
| Commit history | Profile grants and `git_commit_history` | History permission. Supply an eligible file path for restricted trees. |
| Indexed search | Profile grants and the requested `git_symbol_search`, `git_code_search` or `git_architecture_analysis` | Current authorized index and query |
| Dependency and change impact | Profile grants and `git_dependency_analysis` or `git_impact_analysis` respectively | Current index. Dependency reads require an indexed path. Change impact requires an approved base and history access. |
| Supplied-text review in Chat | `web_review` plus an assistant policy allowing text-only chat | No Git grant. A project configured to require evidence retains that requirement. |

Every requested Git operation must also be granted on the connection and supported by the provider. Project IDs, repository names and deployment targets are never interchangeable. A repository UUID assigned to another project is denied even if the caller can use both projects.

## Optional evidence

Add up to three operations to the same request. Use only paths and symbols from the permitted project. For example, the test monorepo uses the following requests.

```json
{
  "repo": "<repository UUID>",
  "ref": "main",
  "evidence": [
    {"skill": "git_commit_history", "path": "apps/ui/src/main.tsx", "limit": 3},
    {"skill": "git_symbol_search", "query": "RenderApp"},
    {"skill": "git_dependency_analysis", "path": "apps/ui/src/main.tsx"}
  ]
}
```

Each operation uses the server's repository, ref and head. Nested overrides are rejected. A stale index produces a `stale` evidence slot and a partial result. Optional reads use the original Git services and their metering. Results can include authorized excerpts, and are never placed in the profile cache. The profile itself incurs no inference or embedding usage.

## Understanding the response

- Use `project`, `repository_id`, `ref` and `revision` with each `profile.files` path as the evidence locator. Inspected files include SHA-256 and file-level line bounds. Version facts point to the manifest or lock field. Literal route candidates include their line number.
- A manifest value such as `^18.0.0` is a range. An exact declaration or runtime pin is labeled `exact`. An npm lock record such as `18.3.1` is labeled `resolved`. The profile describes recorded dependencies. It cannot establish which runtime is actually deployed. Multiple versions may coexist in one workspace.
- Package manifests list permitted entry files, matched workspace manifests, selected framework dependencies and test script names. Script bodies are excluded. Simple workspace globs are supported. Conventional test, configuration and documentation paths are inventoried. Literal Express calls in entry and route candidates are hints pending deeper analysis.
- `captured_at` dates the analysis. `checked_at` dates the latest policy and head verification. `cached` reports reuse. On each call the server rechecks the assistant, subject, connection, target, grants and ref, including cache hits. Policy replacement removes old profiles. A new head triggers fresh analysis.
- Inspect `partial`, `profile.limitations`, per-file `omitted` reasons and evidence warnings. Restricted trees never enumerate forbidden paths. Generated directories, symlinks and submodules are ignored. npm JSON lockfiles are parsed. Yarn, pnpm and Bun locks are identified without resolving their contents. Files over 256 KiB, binary, malformed and sensitive content cannot supply version evidence. The scan is bounded to 10,000 files, 256 inventory records and 32 content reads. Providers can impose tighter response and time limits.
- Local Git reads use committed objects only. GitHub and GitLab use read-only provider APIs. Provider contract tests use simulated responses. Availability and access in a particular deployment require a separately configured connection.

Invalid input returns 400. Unavailable grants, paths, targets or provider reads can return 403 without disclosing their contents. A moved head or mismatched requested revision returns 409. A timeout can return 504. Correct scope or refresh the profile before retrying.

## Static analysis at a pinned revision

Phase 05 adds two independent read operations. In **Agent Management → User Agents**, edit an authorized project and select the required React/Node.js skills. Grant Git tree and file reads to the project and connect an approved repository with source access. Include configuration access for package metadata. Save the revision. The backend rechecks the individual subject, project, repository, profile version, path policy and current branch tip for each response. Chat review continues to use only `web_review`.

Use the same authenticated JSON request as the profile operation. Obtain the UUID, ref and revision from the project profile. To compare the two views, pin both requests to that same revision. An outdated revision returns HTTP 409. The endpoints also work independently of the profile operation.

| POST under `/api/ai-agent/agents/{id}/react-node/` | Required specialist skill | Result inside `profile` |
|---|---|---|
| `typescript_analysis` | `typescript_analysis` | Per-file digest and nodes for declarations, imports, exports, calls and references |
| `dependency_analysis` | `dependency_analysis` | Files with nearest visible manifest, static edges, declared package ranges when known, unresolved count and reverse consumers with shortest depth |

Use the repository, revision, path and zero-based byte offset to join observations. Byte ends are exclusive. Line numbers start at 1. A lexical `target_byte` points to a declaration or import statement within that file. Match the import statement's starting byte with an edge in the dependency view. Treat a lexical match as a candidate. This syntax pass does not type-check, evaluate shadowing in every block or infer runtime dispatch.

The [parser](../../../services/ai_agent/git/javascript.py) uses pinned TypeScript and TSX grammars, including TSX for JS and JSX. It recognizes ES imports, aliases, type-only bindings, re-exports, CommonJS require calls and literal dynamic imports. The [resolver](../../../services/ai_agent/agents/web_graph.py) checks visible relative paths, extension and index candidates, and unique local package names including scoped workspace packages. It uses package subpaths, module, main or index. It does not load tsconfig plugins, execute build scripts, resolve conditional exports or install external dependencies. Computed, ambiguous, missing and inaccessible module targets remain unresolved. The response omits unresolved paths. A declared package range is separate from the lockfile evidence available through the profile operation.

Each operation considers up to 10,000 tree entries, reads up to 64 files and analyzes up to 2 MiB total, with 256 KiB per file. Tree-sitter has a 250 ms parse budget within the Git provider deadline. A timeout returns HTTP 504 without storing a new graph. The traversal caps are 30,000 visited syntax nodes per file, 2,000 observations per file, 5,000 across the graph and eight reverse hops. Check `partial`, `limitations` and file errors before interpreting a missing result.

Migration 028 already supports separate analyzer keys. The analyzer includes the skill, graph format and Git parser version. A new SHA rebuilds the bounded view, replacing old paths and edges. A parser upgrade selects a fresh cache key. The shared Git parser version changed to `chunks-v2`. Refresh existing Git indexes through the authorized Git synchronization or indexing operation before using indexed search or impact. These two static operations read the approved snapshot directly and do not require embedding or inference.
