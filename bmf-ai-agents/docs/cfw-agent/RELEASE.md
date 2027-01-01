# CFW release decision · 2027-01-01

**NO-GO · Phase 20 blocked.** The local rehearsal passed recovery checks but all three runtime scans failed. Independent evaluation, operational ownership and approval are outstanding. Keep production disabled. This is an engineering assessment with no independent signature.

## Frozen rehearsal scope

Base 33c51fd783d204e76151eb0ad95eb8e9e474ecdc plus local work through Phase 19, schema 055. Docker local image IDs below identify the tested artifacts. No registry push, production digest, compatible rollback image or approved pilot exists in this record.

| Component | Local SHA-256 | Trivy 0.76.2 high | Critical |
|---|---|---:|---:|
| bmf-cfw-candidate | 3790fde94db290b34778fadfd9e04743a7d2afcde5a9d2d6a27a500220b1e4f5 | 82 | 0 |
| postgres:16-alpine | f67ed0fd71923a18e1e67a6a1a3592056b3b85616fdff9c8dc17ef2ea0ebc729 | 32 | 1 |
| chromadb/chroma:1.5.9 | a221f3391b5eabc5b0b293b65958a28f10d7015be67e4d8cc33a5e4e60e6f3ca | 120 | 3 |

Counts are scanner findings across packages. PostgreSQL includes the bundled gosu binary. Run `trivy image --image-src docker --scanners vuln --severity HIGH,CRITICAL --exit-code 1 IMAGE` for each local image. The [CI gate](../../../.github/workflows/ci-gate-g1.yml), [shared checks](../../../.github/actions/verify-ai/action.yml) and [CD gate](../../../.github/workflows/cd-gate-g2.yml) also require clean builds and scans, including the separate catalog image. Hosted results and catalog scan remain unverified.

Only the disposable tester could approve its synthetic workflow and use health, liveness, readiness and calculate. BMF credentials were empty. No production project grants, live adapters or shared database changes. Reconcile the [target discrepancy](AUDIT.md#scope-and-reproducibility) before any pilot.

## Evidence and next checks

| Gate | Result | Responsible role and next check |
|---|---|---|
| R01–R13 | [Development register](IMPLEMENTATION_STATUS.md) and same-source Phase 19 regressions only | QA repeats the [matrix](TESTING.md) against candidate and restore, including owner, reviewer, restricted reader, second account, General and FLeaT. Confirm revocation before delivery and disabled UI. |
| Packaging and scans | Local build and filesystem Trivy and OSV passed. Runtime scans failed. | Platform and security owners remediate runtime findings, rebuild and rescan all images. Freeze replacement digests and rerun the gates. |
| Recovery | Storage recreation passed. [Release script](../../../scripts/check-ai-release.sh) passed in 73.174 s including startup and teardown. | Operator records actual recovery time and data loss window against approved limits, then completes [CFW rehearsal](OPERATIONS.md#cfw-rehearsal). |
| Accessibility and quality | Phase 18 walkthrough reported passed. Documentation and Phase 19 independent evidence deferred for development. | Accessibility lead records walkthrough details. Evaluation owner and independent reviewer approve [workload and budgets](EVALUATION.md), compare frozen builds on reviewed holdout and investigate regressions. |
| Authorization | No named operational owners, approved scope, independent review or go decision | Project owner freezes grants, sources, adapters, retention and rollback profile. Appoint operator, independent reviewer and release owner. Obtain signed decision before seeking deployment authorization. |

The [fixture](../../../tests/release_fixture.py) checked non-root startup, smoke and pending approval, stopped writers, copied PostgreSQL, Chroma and originals into a second Compose project, then verified approval replay, search, reindex, cited chat, probes and metrics. Both projects and volumes were removed. It exercised a General workflow. CFW-specific restore parity remains open.

Recheck after remediation and evidence collection. A changed image, policy or fixture requires a new decision.
