# Phase 9 · Operations and observability

## Prompt

> Verify that API requests can be traced through logs and metrics and that the health probes respond correctly.

## Instructions

Follow `setup_observability` from `app.py` into `observability/`. Review `middleware.py`, `logging.py` and `metrics.py`. Check request ID generation and propagation, JSON log fields, HTTP metrics, and the Newt AI and FinQ counters.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
.venv/bin/python -m unittest -v tests.test_observability
```

## Expected response

Summarize the evidence for `X-Request-ID`, `/metrics`, `/health`, `/healthz`, `/livez` and `/readyz`. Identify any behavior that still needs verification against a running deployment.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
