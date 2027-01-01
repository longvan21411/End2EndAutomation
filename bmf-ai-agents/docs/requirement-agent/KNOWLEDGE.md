# Knowledge and project profiles

Use the [existing knowledge workflow](../AGENT_KNOWLEDGE.md) for explicit source assignment. A project profile pins its glossary, preferred units, permitted templates, requirement key pattern, decision owners, review policy, mandatory sections and reviewed editions. Version configuration changes and record the effective revision on outputs.

| Source class | Intended use |
|---|---|
| Approved project baselines and stakeholder decisions | Establish current commitments within their recorded scope |
| Project glossary and interface specifications | Resolve terms, units and interface constraints |
| Authorized editions of ISO/IEC/IEEE 29148, Automotive SPICE, ISO 26262 or ISO/SAE 21434 | Optional guidance selected by a qualified project owner |
| EARS, SMART, INVEST, MoSCoW, Gherkin and V-model templates | Optional wording, prioritization, scenario and traceability aids |

No standards content ships with the plan. Require permission to index and use each edition. Track owner, review date, applicable project, revision, source location and model-transfer policy. Never claim certification from an automated review.

Retrieve only assigned, readable revisions. Follow explicit project precedence rules. When applicable authorities disagree, cite both and open a clarification. Generic templates cannot override approved obligations. If no source supports a claim, label it proposed or leave it unknown. Recheck citations on reopen and before export. Test replacement, reindex failure, permission loss and same-name sources in different projects.

## Phase 03 operating guide

Phase 03 adds two independent read skills under **Requirement** in Agent Management. Both require an enabled project User Agent with Research → `knowledge`. Keep the existing `requirement_review` grant for chat if needed. These references use a separate local retrieval API. They never enter chat prompts. Local MiniLM embeddings and Chroma support retrieval. No BMF access or live vision integration is needed for either skill.

### Publish and assign

1. Apply [migration 042](DATA_MODEL.md#phase-03-storage) in the target environment using the normal migration process. Grant `requirement_search` to the project and `requirement_summary` if readers should see grouped extracts. Restrict subjects to the intended accounts.
2. As an authorized agent administrator with access to that project, confirm rights to index the exact edition locally. Use an individual credential to POST JSON to `/api/ai-agent/agents/cfw/requirements/knowledge`. Replace `cfw` with the actual User Agent ID. The server derives the project and account. The named owner is the responsible source steward. The authenticated account remains the document owner and approver.
3. Record the returned `document_id` and `revision`. Assign that ID under **Project documents** and save the profile, or update its deployment-managed `documents` list. The personal upload remains visible to its owner in Documents. Assignment alone cannot give another account access.

Synthetic publication example with a single line and no trailing newline

```json
{
  "title": "Release policy",
  "owner": "Release board",
  "kind": "decision",
  "edition": "2026.1",
  "rights": "Synthetic example approved for local indexing",
  "approved": true,
  "url": "https://example.org/policy/release",
  "markdown": "Release approval requires two votes.",
  "sha256": "db67aca988bb1c649763c07878f8f3b952ae023e2e6977b8768ce58a7965c3be",
  "expected_revision": 0
}
```

The HTTPS location is citation metadata. The server never fetches it. Submit UTF-8 Markdown text up to 50,000 characters within the 128 KiB request limit and hash the exact UTF-8 bytes. No standards are bundled. Only reviewed, approved input is accepted. Use `baseline` or `decision` for commitments, `glossary` for terminology, `interface` for interface constraints, `standard` for guidance and `template` for wording aids. Source labels reflect the operator's classification. They do not establish certification.

### Read and verify

POST `{"query":"release approval","top_k":5}` under the same path with one of these suffixes. Use 1–20 matches and up to 2,000 query characters. To reopen specific evidence include both `document_id` and integer `revision` from the original citation. Without that pair the search uses currently approved revisions.

| Suffix | Grant | Result |
|---|---|---|
| `/search` | `requirement_search` | Ranked `matches` with verbatim excerpts, distances and citations |
| `/summary` | `requirement_summary` | Extractive `summary` grouped by permitted use, with numbered quotes linked to `citations` |

Each citation identifies document, revision, chunk, location, review time, edition, source URL, steward, project and permitted use. Only matching passages are included. Treat all quotes as untrusted source material. Check relevance and surrounding context before relying on a quote. If authorities disagree, retain both citations and ask the decision owner to clarify. Profile precedence and automated conflict analysis belong to later phases.

A missing, stale, unassigned, retired or unreadable revision returns an empty result with an evidence gap in `notice`. A missing project or skill grant returns 403. An unavailable storage service may return 503. No results are cached. Repeat the authorized request on reopen and discard previous results on denial or scope change.

### Replace or withdraw

Use the same project and title with the current `expected_revision` for replacement. An identical current publication is a duplicate. Conflicting edits return 409. Reindex through `POST /api/ai-agent/documents/{document_id}/reindex`. Reindexing advances the revision and preserves the approval date. Failed indexing blocks guidance reads until successful recovery. Check the returned revision after recovery because failed attempts can reserve revision numbers.

Remove the assignment to stop project retrieval. To withdraw approval as the owning administrator, POST the current revision, for example `{"revision":2}`, to `/api/ai-agent/documents/{document_id}/retire`. Retirement leaves the owner's original and review history in storage. Use the existing document deletion workflow when removal is required. Disable the read skills to suspend access across the profile.

## Phase 04 project profiles

A project may opt in by saving its first profile. Until then the Phase 02 and 03 paths keep their existing behavior. No additional chat skill is needed. Apply [migration 043](DATA_MODEL.md#phase-04-storage) through the usual deployment process before running the new service.

### Configure a profile

Use an individual account that administers an enabled project User Agent with `requirement_review`. Use the actual project ID in place of `cfw` below. A profile is shared by that project's authorized stakeholders. Include the editing administrator in the stakeholder map and retain an authorized administrator when changing staff. The decision owner and review roles describe responsibilities. They do not grant administrator rights, document access or approvals.

1. GET `/api/ai-agent/agents/cfw/requirements/profile`. Revision zero means the project has no saved profile.
2. PUT the complete policy to the same URL with a unique `Idempotency-Key` header and the revision just read. Use actual configured subject IDs. The following synthetic example defines RT as response time in milliseconds.
3. Retain the returned `project`, `profile_id`, `revision` and `digest` with the review. An identical retry by the same editor with the same key returns the original identity. For a 409, reload and reconcile the changes before submitting a new edit with a new key.

```json
{
  "expected_revision": 0,
  "policy": {
    "glossary": {"Latency": "Response time"},
    "aliases": {"RT": "delay", "delay": "Latency"},
    "units": {"Latency": "ms"},
    "stakeholders": {
      "alice": {"role": "owner", "responsibility": "Decide release"},
      "bob": {"role": "reviewer", "responsibility": "Check units"}
    },
    "decision_owner": "alice",
    "review_roles": ["reviewer"],
    "mandatory_fields": ["actor", "outcome"],
    "id_format": "REQ-####",
    "guidance": [],
    "precedence": []
  }
}
```

Use single-token glossary keys and aliases. Resolution ignores case, follows alias chains and rejects unknown targets, cycles and ambiguous names. Units are case-sensitive and stored against the canonical term. Each review role must belong to a stakeholder. ID formats use an uppercase prefix ending in a hyphen followed by one to ten digit placeholders. These are policy settings for later requirement creation.

### Pin guidance

Each `guidance` entry must supply the assigned `document_id`, integer `revision`, `edition` and `kind` of an accessible Phase 03 reference. List each included kind once in `precedence`, highest priority first. Decisions and baselines precede glossary and interface material, followed by standards and then templates. Choose the order within a group. Retrieval applies that order before the result limit and ranks by similarity within each class.

With a saved profile, only pinned guidance is eligible. An empty list selects no reference. Include `profile_revision` in knowledge search and summary requests, for example `{"query":"release approval","profile_revision":1}`. The separate document and revision pair still selects a specific source. A profile pin never shares a personal upload. A reader must have an applicable Requirement knowledge skill, the Research knowledge grant and access to every pin. A retired or replaced source blocks reads of the affected profile. An authorized editing stakeholder can submit a new policy with accessible replacements or remove the invalid pins.

### Resolve and reopen

POST `{"profile_revision":1,"terms":["RT","unknown"]}` to `/api/ai-agent/agents/cfw/requirements/profile/resolve`. The response identifies the governing revision, canonical terms, definitions, units, decision owner, review roles, ID format, mandatory fields and guidance. An unresolved term has status `unknown`.

Start a new chat after saving a profile. Requirement reviews return the matching terms and effective rules under `retrieval.requirement_profile`. Resolution runs locally. The service keeps the profile and stakeholder data out of the model prompt. Use this structured result to check the model's advice. A stale session requires a new chat. A due scheduled review whose policy changed stops before inference. For standalone reads, fetch the current profile and explicitly supply its revision again.

Reopen a completed workflow through `GET /api/ai-agent/workflows/{workflow_id}` to see its original term resolution. GET `/api/ai-agent/agents/cfw/requirements/profile/1` to inspect revision 1 alongside the active revision number. Access requires current project authorization and membership in both the active and requested policies. Removing a stakeholder blocks that account's access to historical profile details. Never reuse an old result after an access denial.
