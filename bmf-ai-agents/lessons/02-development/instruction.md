# Phase 2 · Application development

## Prompt

> Implement [requested behavior] for [endpoint]. Preserve existing response fields and add success and invalid-input tests.

## Instructions

Start at `app.py`. Follow the relevant blueprint into `services/newt_ai/routes.py` or `services/finq/routes.py`. Keep test configuration isolated from the tracked JSON files. Check `tests/test_app.py` for the existing API contract.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
.venv/bin/python -m unittest -v tests.test_app
git diff -- services/
```

## Expected response

Show one request and expected response, including the status code. Identify any changes to configuration or API compatibility.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
