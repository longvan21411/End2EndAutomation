# Phase 8 · Deployment verification (G2)

## Prompt

> Check release readiness locally. Explain what G2 validates and what would happen on failure. Leave shared environments unchanged.

## Instructions

Read `.github/workflows/cd-gate-g2.yml`, `Dockerfile`, `scripts/deploy.sh` and `scripts/smoke-test.sh`. G2 checks the Dockerfile exists and scans the filesystem. It runs Gunicorn on the runner. Inspect the PID backup and recovery logic before claiming that a previous release can be restored.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
source .venv/bin/activate
bash -n scripts/deploy.sh
bash -n scripts/smoke-test.sh
python -m unittest -v tests.test_cd_gate
```

## Expected response

Report packaging checks and the live smoke test on port 5058 separately. State whether an image was built, a target was deployed or a previous version was actually restored.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
