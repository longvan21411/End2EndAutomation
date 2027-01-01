# Phase 3 · Code quality

## Prompt

> Check the working tree for lint, formatting and whitespace problems. Fix only issues introduced by my change.

## Instructions

Read `pyproject.toml` for Ruff settings. Inspect both staged and unstaged changes. Limit any automated fixes to the relevant files and review their diff.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
git diff --cached --check
```

## Expected response

List the checks that passed and any remaining findings by file and line. Separate existing issues from new ones.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
