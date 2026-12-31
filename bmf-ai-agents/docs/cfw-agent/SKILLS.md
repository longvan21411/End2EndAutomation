# Skills and permission model

A System Agent implements registered operations. A User Agent selects a subset. Inspect [registry](../../../services/ai_agent/agents/registry.py), [catalogue](../../../services/ai_agent/agents/skills.py), [contracts](../../../services/ai_agent/agents/contracts.py) and [dispatcher](../../../services/ai_agent/agents/execution.py). A registered skill, visible menu item or matching intent alone never authorizes execution.

| Role | Existing operation examples | CFW baseline and proposed use |
|---|---|---|
| planner, reviewer, response | `route`, `verify`, `compose` | Enabled core. Planner proposes, reviewer checks evidence, response renders. No human approvals. |
| research | `knowledge`, `repository` | Enabled with zero assigned documents at baseline. Repository retrieval uses indexed documents. |
| git | `git_review`, `git_file_read`, `git_symbol_search`, `git_commit_history`, `git_diff_analysis`, `git_impact_analysis` | Off. Prefer explicit bounded reads under repository policy. |
| requirement | `requirement_review`, `requirement_extract`, `traceability_analysis`, `coverage_analysis`, `requirement_report` | Off. Use only grants needed by each native service. A grant for review alone cannot export, freeze or approve. |
| react_express | `web_review`, `react_component_analysis`, `express_route_analysis`, `api_contract_review` | Off. Review text and deterministic analysis have separate contracts. |
| ui_ux | `ui_review`, `ui_accessibility_audit`, `ui_visual_regression` | Off. Use existing approved evidence before requesting any controlled job. |
| cicd, excel | `pipeline_review`, `formula_review` | Off. Advisory reviews only. No pipeline runs or spreadsheet writes. |
| cpp, csharp, dotnet | `cpp_review`, `csharp_review`, `dotnet_review` | Off. Review supplied authorized evidence. No implied compiler, repository or runtime access. |
| api, tool | `health`, `liveness`, `readiness` and individually assigned tools | Off. Local probes are distinct from API contract analysis. Do not grant unrestricted chat, mutation or generic network access. |

## Proposed policy operations

The phase guides name policy actions such as `sources.publish` and `plan.execute`. They are new server-side authorization checks within a project. Do not insert them into `AI_USER_AGENTS` as if registered. If a new callable skill is necessary, define its role, schema, effect, dependencies, handler, limits, cost, manifest version, permission checks and tests before registration. Deny by default. A workspace action cannot become a chat tool by registration alone.

At runtime intersect the active actor, project membership, current User Agent grants, policy action, owning service permissions, source ACL and applicable approval. Reapply at delivery. Return only permitted capabilities with safe explanations for disabled actions. Preserve General-only `chat_memory` and `lessons_learned` restrictions.

## Source and interface reads

| Workspace operation | Project policy | Native grants |
|---|---|---|
| [Explain source](phases/08.md#implemented-contract) | code.read, repository.read | git_file_read, git_symbol_search, git_dependency_analysis, current assigned index |
| Compare a reviewed component | Also sources.search and architecture.read | Existing architecture source access |
| [Inspect a contract](phases/09.md#implemented-contract) | interfaces.read, sources.search | knowledge, api_contract_review, approved API source access |
| Include implementation | Also repository.read | express_route_analysis, git_repository_tree, git_file_read and source visibility |

Keep all four operations read-only. Source denial during interface comparison removes implementation evidence. Contract denial removes the entire answer. Neither flow requires a live endpoint probe.
