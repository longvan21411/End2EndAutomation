# React/Node.js release review

**2026-12-29 · Production blocked.** The local component suite passed. Three runtime image checks failed and no independently graded live BMF benchmark was supplied. No production feature was enabled. Preserve the current read-only defaults.

## Evidence

Run `.venv/bin/python -m services.ai_agent.web_release` at the repository root. Without a trusted evidence package it exits 1. The [recorded output](contract-results.json) lists all unattested gates, including checks verified locally below. A local test result alone cannot attest to the intended deployment. See [phase verification](IMPLEMENTATION_STATUS.md#phase-17-verification).

The [fixed component suite](../../../services/ai_agent/agents/web_evaluation.py) is web-contracts-v1. Its SHA-256 manifest covers category, input and expected observations for each case. There are six variants and five contexts per category. Each distinct input must match its frozen answer in both trials. A separate input uniqueness check caught ten repeated Express cases in the draft. Different semver forms replaced them before the final run.

| Component check | Passed | What was measured |
|---|---:|---|
| React | 30/30 | Static hypotheses and exact source lines, including untrusted comments |
| Node.js | 30/30 | Blocking calls, handling and asynchronous controls |
| Express | 30/30 | Dependency version recognition |
| JS/TS | 30/30 | Assertions, property reads and silent failures |
| API | 30/30 | Request and response contract mismatches |
| Browser | 30/30 | Validation of claimed successes against request and DOM evidence |
| Clean | 30/30 | No false findings on the labeled changes |
| Patch | 30/30 | Reply guard generation and protected paths |
| Isolation | 30/30 | Permitted and excluded source paths |
| Outage | 30/30 | Failed setup and incomplete worker evidence |
| All | 300/300 | 600 observations, zero skipped or failed |
| Reserved subset | 60/60 | One context per variant, included above |

Summed observation time was 66.638 ms, including both trials, excluding imports, persistence and transport. Zero inference calls and USD 0 inference cost. Wilson 95% intervals are 88.65–100% per category, 98.74–100% overall and 93.98–100% reserved. Treat these as descriptive only because related variants share fixtures. The reserved component inputs are public. They cannot establish unseen model quality. No component failures remained to sample. Separate integration tests exercise actual protected actions, cross-project access, isolated jobs and accounting.

## Live scorecard

[Release thresholds](REQUIREMENTS.md#expert-release-gates) remain unmeasured for live answers. No live latency, cost, citations, accuracy or claim rate is known. The application neither sends bulk prompts nor retrieves held-out labels. Keep prompts, labels, graded responses and deployment secrets outside the repository, Chat knowledge and vector indexes.

1. Before testing, a benchmark custodian freezes at least 300 unique scenarios, rubrics with evidence locations, required checks, model, configuration, runner, policy and corpus. Reserve at least 20% per category unseen, keeping development cases in each category too. Include clean controls, prompt injection, access revocation, stale approvals, cross-project denials, real traces and patch regressions. Store the manifest digest independently.
2. Use the [strict evidence schema](../../../services/ai_agent/web_release.py). Generate JSON Schema with `.venv/bin/python -c 'import json; from services.ai_agent.web_release import Evidence; print(json.dumps(Evidence.model_json_schema()))'`. The pin is the existing broker digest of the validated manifest, using sorted compact JSON. Record a distinct call ID, response digest, measured cost and latency for each of two live trials per case. Preserve original usage IDs without adding ledger entries.
3. Two independent reviewers grade every response. A third resolves discrepancies. Set supported false for any unsupported execution claim. Score the primary cause with evidence, the entire ordered API path and the full fail-before/pass-after regression including controls. Set clean false for false positives. Grade each required citation slot and every extra citation for support, scope and version. Mark absent required slots false. Missing slots count against accuracy. Cases must pass both trials. Clean specificity is reported separately.
4. An independent operator verifies call records, reviewer identities, frozen labels, isolation, target images, restore and all other gate evidence. Only mark true for successful unskipped checks. The scorer trusts these attestations and the supplied pin. It cannot authenticate reviewers or verify a provider invoice. Run `.venv/bin/python -m services.ai_agent.web_release --evidence /secure/grades.json --manifest "$PIN"`. Never derive the trusted pin from the submitted grades at scoring time.
5. Review full and held-out counts, intervals, failure categories, examples, unsupported answers, mean latency and aggregate cost. Missing or malformed evidence, zero denominators, failed checks and threshold misses block release. The [scorer tests](../../../tests/test_web_release.py) reproduce a held-out React miss with 29/30 overall and 5/6 held out. Repeat after model, prompt, dependency, policy or corpus changes. An eligible decision never deploys anything.

## Dependency and image checks

Linux, Python 3.12.3, Git 2.43.0, Node 24.22.2, Playwright 1.66.1, Chromium headless shell 1223 and local Docker Compose. npm audit found zero vulnerabilities. pip check found no broken requirements. Trivy scanned local images with cached advisory data from 2026-12-28. Findings count packages and may overlap. The scratch runner has limited package metadata, so a clean scan gives no assurance about unpackaged binaries.

| Image | ID prefix | High | Critical | Gate |
|---|---|---:|---:|---|
| bmf-react-check:phase17-final | fbedfa271591 | 81 | 0 | Failed |
| chromadb/chroma:1.5.9 | a221f3391b5e | 119 | 3 | Failed |
| postgres:16-alpine | f67ed0fd7192 | 32 | 1 | Failed |
| Isolated browser and test runner | a882c0bc68c8 | 0 | 0 | Passed for detected packages |

Reproduce with `trivy image --image-src docker --skip-db-update --scanners vuln --severity HIGH,CRITICAL --exit-code 1 IMAGE`. Obtain compatible patched images, refresh the database and rerun scans, upgrades, restoration and regressions before reconsidering release.

## Disablement and recovery

Stop submissions and scheduling, reconcile in-flight [private staging](REVIEW_AND_VERIFICATION.md#private-staging) and check worker cleanup before removing access. Disable web_patch_stage and write grants. Set AI_BROWSER_TARGETS and AI_TEST_TARGETS to empty arrays on the API and workers. Restore the prior User Agent revision with only web_review for react_express. Remove unnecessary Git permissions. Keep the role and historical bindings intact. Start a fresh session and verify tool-free review, one provider ledger entry, replay and denied advanced access. The disposable tests use intercepted BMF calls. Preserve evidence and audit IDs. Restore a consistent database, vectors and originals through the [operator procedures](../OPERATIONS.md) if storage is affected. Managed local Git stores and private refs require their own operator backup and verification.
