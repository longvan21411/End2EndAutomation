# Phase 6 · Testing and rebuilding

## Prompt

> Rebuild the local Python project and run every test under tests/. Build the Docker image and report each result separately.

## Instructions

Use the project virtual environment. The live test in `tests/test_cd_gate.py` starts Gunicorn on loopback port 5058. The compliance test may contact external services. Check Docker availability and registry connectivity if the image build fails.

## Verification

Run these commands from the repository root. Record each outcome and explain any blocked checks.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m compileall -fq app.py services observability tests
python -m unittest discover -s tests -p 'test_*.py' -v
docker build -t endtoendautomation:local .
```

## Expected response

Report the number of tests discovered, failures, errors and skips. Treat zero discovered tests as a discovery problem. Include the image tag and build result, even when the Python suite passes.

[All prompts](../README.md) · [Developer guide](../../../instruction.md)
