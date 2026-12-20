# Phase 1 · Local environment

## Prompt

> Prepare this checkout for local development. Preserve my existing environment and show which prerequisites are ready.

## Instructions

Review `dev.sh` and `scripts/dev-setup.sh` before running `./dev.sh`. The launcher can install tools, configure the local Git hooks and create `.env` from `.env.example`. Keep existing values private.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
python3 --version
.venv/bin/python -m pip check
git config --get core.hooksPath
test -x .githooks/pre-commit && test -x .githooks/pre-push
```

## Expected response

Report the Python version against the 3.12 CI target, missing dependencies and whether both hooks are enabled under `.githooks`.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
