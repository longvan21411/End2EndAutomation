# Phase 4 · Pre-commit blocking

## Prompt

> Diagnose why my commit was blocked. Identify the failing check and suggest the smallest safe fix without committing.

## Instructions

Check the branch and staged filenames. Compare the failure with `.githooks/pre-commit` and `.gitleaks.toml`. Keep credentials redacted. Use the temporary repositories in `tests/test_local_blocking.py` to reproduce hook behavior.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
git branch --show-current
git diff --cached --name-only
.venv/bin/python -m unittest -v tests.test_local_blocking
```

## Expected response

Identify the blocking rule and explain how to verify the fix with the hook enabled. Flag a missing scanner separately.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
