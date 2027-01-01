# Workflow prompts

Choose a phase and copy its prompt into your coding assistant. Replace bracketed text with the specific change you want. Run commands from the repository root. Phase 1 prepares the environment for the other phases.

| Phase | Guide | Request |
| --- | --- | --- |
| 1 | [Local environment](01-setup/instruction.md) | Prepare this checkout for local development. Preserve my existing environment and show which prerequisites are ready. |
| 2 | [Application development](02-development/instruction.md) | Implement [requested behavior] for [endpoint]. Preserve existing response fields and add success and invalid-input tests. |
| 3 | [Code quality](03-quality/instruction.md) | Check the working tree for lint, formatting and whitespace problems. Fix only issues introduced by my change. |
| 4 | [Pre-commit blocking](04-pre-commit/instruction.md) | Diagnose why my commit was blocked. Identify the failing check and suggest the smallest safe fix without committing. |
| 5 | [Enterprise push readiness](05-pre-push/instruction.md) | Check whether the current feature branch is ready for the enterprise remote. Leave the remote unchanged. |
| 6 | [Testing and rebuilding](06-tests/instruction.md) | Rebuild the local Python project and run every test under tests/. Build the Docker image and report each result separately. |
| 7 | [Continuous integration (G1)](07-ci/instruction.md) | Review the G1 workflow and reproduce its checks locally. Explain any failure and how it affects the gate. |
| 8 | [Deployment verification (G2)](08-cd/instruction.md) | Check release readiness locally. Explain what G2 validates and what would happen on failure. Leave shared environments unchanged. |
| 9 | [Operations and observability](09-observability/instruction.md) | Verify that API requests can be traced through logs and metrics and that the health probes respond correctly. |

For the full workflow, see the [developer guide](../../instruction.md).
