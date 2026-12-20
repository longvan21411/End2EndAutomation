# Phase 7 · Continuous integration (G1)

## Prompt

> Review the G1 workflow and reproduce its checks locally. Explain any failure and how it affects the gate.

## Instructions

Trace `.github/workflows/ci-gate-g1.yml` through `.github/actions/setup-env/action.yml` and the three jobs feeding the gate. Compare the runner environment with the local `.venv` used by the smoke test. Check scanner output for skipped tools and connection errors.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
source .venv/bin/activate
ruff check .
ruff format --check .
python -m unittest discover -s tests -p 'test_*.py' -v
./scripts/compliance-check.sh
```

## Expected response

Give separate results for code quality, tests, Trivy and OSV. A local pass alone leaves the hosted Actions result unverified.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
