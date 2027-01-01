# End2EndAutomation Platform

A modular RESTful automation platform containing **Newt AI** and **FinQ** micro-modules, supporting full local development, local blocking security enforcement, secure remote pushing to GitHub Enterprise, **Continuous Integration (CI Gate - G1)**, and **Continuous Deployment (CD Gate - G2)** pipelines.

---

Open the [BMF Agent web workspace](bmf-ai-agents/docs/WEB.md) at `/ai/` for chat, document search and workflow approvals. See [AI operations](bmf-ai-agents/docs/OPERATIONS.md) and [acceptance results](bmf-ai-agents/docs/ACCEPTANCE_TEST_REPORT.md) before deployment.

## Architecture & Project Structure

```text
EndtoEndAutomation/
├── .github/
│   ├── actions/
│   │   └── setup-env/action.yml # Reusable Python environment composite action
│   └── workflows/
│       ├── ci-gate-g1.yml       # Continuous Integration (CI Gate - G1) pipeline
│       └── cd-gate-g2.yml       # Continuous Deployment (CD Gate - G2) pipeline
├── .githooks/
│   ├── pre-commit              # Accident prevention & Local Blocking pre-commit hook
│   └── pre-push                # Clean code & security enforcement pre-push hook
├── .vscode/
│   └── settings.json           # VS Code auto-format, whitespace trimming & venv
├── scripts/
│   ├── compliance-check.sh     # Local Trivy & OSV-Scanner compliance auditor
│   ├── deploy.sh               # Local & automated deployment orchestrator with rollback
│   ├── dev-setup.sh            # All-in-one developer startup & checklist verification script
│   ├── install-gitleaks.sh     # Local installer for Gitleaks binary
│   ├── remote-push.sh          # Helper script for secure push to GitHub Enterprise
│   └── smoke-test.sh           # Post-deployment live API smoke test suite
├── observability/
│   ├── __init__.py             # Observability blueprint & app setup
│   ├── logging.py              # Structured JSON logging formatter
│   ├── metrics.py              # Prometheus metrics registry & collectors
│   └── middleware.py           # Correlation ID & request timing middleware
├── services/
│   ├── newt_ai/
│   │   ├── __init__.py
│   │   ├── config.json         # Newt AI model parameters & feature flags
│   │   └── routes.py           # Newt AI routes (status, config, infer)
│   └── finq/
│       ├── __init__.py
│       ├── config.json         # FinQ analytics parameters & risk thresholds
│       └── routes.py           # FinQ routes (status, config, analyze)
├── .dockerignore               # Container build exclusions
├── .editorconfig               # Editor whitespace & formatting rules
├── .env.example                # Environment variables template
├── .gitleaks.toml              # Gitleaks rule configuration (JWT & credential rules)
├── Dockerfile                  # Multi-stage rootless production container build
├── app.py                      # Main Flask application registering service blueprints
├── CHECKLIST.md                # Step-by-step developer startup & workflow checklist
├── dev.sh                      # Developer startup launcher (automates all checklist steps)
├── instruction.md              # Complete developer manual & pipeline instruction guide
├── pyproject.toml              # Ruff linter and code formatter settings
├── requirements.txt            # Python dependencies
└── tests/                      # Automated test suite
    ├── __init__.py
    ├── test_app.py                 # Application unit tests
    ├── test_cd_gate.py             # Automated tests for CD Gate (G2) deployment & rollback
    ├── test_ci_gate.py             # Automated tests for CI Gate (G1) functions
    ├── test_local_blocking.py      # Automated tests for Local Blocking & sanitization
    ├── test_observability.py       # Automated tests for observability & metrics
    └── test_remote_push.py         # Automated tests for pre-push security & Remote Push
```

---

## 1. Local Development (Newt AI & FinQ)

Developers can modify code or configuration files locally for each service:

### A. Newt AI
- **Configuration**: Edit [`services/newt_ai/config.json`](services/newt_ai/config.json) (e.g. `model`, `temperature`, `max_tokens`).
- **Endpoints**:
  - `GET  /api/newt-ai/status` — Service health and metadata.
  - `GET  /api/newt-ai/config` — View current configuration.
  - `POST /api/newt-ai/config` — Update configuration dynamically.
  - `POST /api/newt-ai/infer` — Run inference with prompt payload:
    ```bash
    curl -X POST http://127.0.0.1:5000/api/newt-ai/infer \
         -H "Content-Type: application/json" \
         -d '{"prompt": "Analyze dataset variance"}'
    ```

### B. FinQ (Financial Analytics)
- **Configuration**: Edit [`services/finq/config.json`](services/finq/config.json) (e.g. `risk_tolerance_threshold`, `supported_assets`, `default_currency`).
- **Endpoints**:
  - `GET  /api/finq/status` — Service health and metadata.
  - `GET  /api/finq/config` — View current configuration.
  - `POST /api/finq/config` — Update configuration dynamically.
  - `POST /api/finq/analyze` — Run financial risk evaluation:
    ```bash
    curl -X POST http://127.0.0.1:5000/api/finq/analyze \
         -H "Content-Type: application/json" \
         -d '{"asset": "EQUITY", "amount": 10000}'
    ```

---

## Code Quality, Accident Prevention & Local Blocking

### 1. Integrated Linters & Formatters
- Uses **Ruff** for sub-millisecond linting and code formatting:
  ```bash
  .venv/bin/ruff check .
  .venv/bin/ruff format .
  ```

### 2. Automatic Cleanup (Trailing Whitespace)
- Configured in [`.editorconfig`](.editorconfig) (`trim_trailing_whitespace = true`) and [`.vscode/settings.json`](.vscode/settings.json) (`files.trimTrailingWhitespace: true`).

### 3. Local Blocking (Gitleaks & Active JWT / Credential Prevention)
- The Git pre-commit hook ([`.githooks/pre-commit`](.githooks/pre-commit)) automatically triggers before every commit:
  - 🚫 **Blocks direct commits to `main`/`master`** (requires working on a feature branch).
  - 🚫 **Blocks committing `.env` files** (while allowing safe `.env.example`).
  - 🚫 **Runs Gitleaks staged protection (`gitleaks protect --staged`)**:
    - If Gitleaks detects a **hardcoded credential** (e.g., AWS, GitHub, Stripe, API keys, private keys) or an **active JWT token** (`eyJ...`), the **commit is immediately aborted**.
    - A dual-layer fallback regex scanner ensures active JWT tokens and credentials are also caught even if Gitleaks binary is temporarily unavailable.
  - 🚫 **Rejects commits with trailing whitespace**.
  - 🚫 **Runs Ruff linter/formatter and full automated test suite**.

#### Developer Sanitization Workflow:
When a commit is aborted due to a secret or JWT token:
1. **Sanitize code**: Replace hardcoded tokens/credentials with environment variables (e.g., `os.getenv("JWT_TOKEN")` or `os.getenv("API_KEY")`).
2. **Rotate secrets**: If an active production credential was staged or exposed, revoke and rotate it immediately.
3. **Unstage offending file**:
   ```bash
   git restore --staged <offending-file>
   ```
4. **Stage sanitized file**:
   ```bash
   git add <offending-file>
   ```
5. **Retry commit**:
   ```bash
   git commit -m "<commit message>"
   ```

---

## Remote Push to GitHub Enterprise

Clean code is securely pushed to the remote repository on **GitHub Enterprise** (`https://github.boschdevcloud.com/TVV2HC/End2EndAutomation.git`).

### 1. Pre-Push Security & Quality Gate ([`.githooks/pre-push`](.githooks/pre-push))
Every `git push` invocation automatically executes `.githooks/pre-push`:
- 🔒 **Gitleaks Commit Range Scan**: Scans all commits being pushed for hardcoded secrets, credentials, or active JWT tokens.
- 🎨 **Linter & Formatting Gate**: Runs Ruff checks to guarantee code formatting.
- 🧪 **Automated Test Suite**: Executes all unit and security test suites.
- 🚫 **Push Aborted**: If any credential, token, lint failure, or test failure is found, the push is **aborted locally** before any data reaches the remote server.

### 2. Secure Authentication (Zero Secret Leakage)
Credentials are not stored in `.git/config` or URLs. Authentication is handled dynamically through Git's credential helper utilizing the `$GITHUB_ENTERPRISE_TOKEN` environment variable:
```bash
git config credential."https://github.boschdevcloud.com".helper \
  '!f() { echo "username=x-access-token"; echo "password=${GITHUB_ENTERPRISE_TEST_TOKEN:-$GITHUB_ENTERPRISE_TOKEN}"; }; f'
```

### 3. Pushing Clean Code to GitHub Enterprise
You can push directly using standard Git or the bundled helper script:

```bash
# Using standard git push:
git push -u enterprise feature/local-development

# Or using the remote push helper script:
./scripts/remote-push.sh
```

---

## Continuous Integration (CI Gate - G1)

The **Continuous Integration Gate (G1)** ([`.github/workflows/ci-gate-g1.yml`](.github/workflows/ci-gate-g1.yml)) executes automatically in GitHub Enterprise on Pull Requests targeting `main` and pushes across 7 core functions:

1. **Trigger CI**: Automatically runs on PRs (opened, synchronized, reopened) and pushes to `main` and `feature/**`.
2. **Checkout**: Securely checks out repository source tree (`actions/checkout@v4`).
3. **Reusable Environment Setup**: Uses composite action ([`.github/actions/setup-env`](.github/actions/setup-env)) with Python 3.12 and pip cache.
4. **Unit Tests**: Executes complete automated test suite (`python -m unittest discover -s tests -p "test_*.py"`).
5. **Compliance Check (Trivy / OSV)**:
   - **Trivy**: Scans filesystem and dependencies for `HIGH` and `CRITICAL` vulnerabilities.
   - **OSV-Scanner**: Scans the installed dependency tree of `requirements.txt` via a CycloneDX inventory. The inventory checks version constraints and verifies direct archive URLs and SHA-256 hashes against pip installation metadata.
   - Local command: `./scripts/compliance-check.sh`
6. **Fail and Block**: If any test, linter, or compliance check fails, the gate fails and blocks PR merge into `main`.
7. **Approve Merge**: When all quality, test, and compliance requirements pass, the gate issues the G1 Approval certificate and marks the PR ready for merge.

---

## Continuous Deployment (CD Gate - G2)

The **Continuous Deployment Gate (G2)** ([`.github/workflows/cd-gate-g2.yml`](.github/workflows/cd-gate-g2.yml)) automates safe delivery to target environments (`staging` and `production`):

1. **Trigger CD**: Runs on push to `main` (when PRs merge after G1 approval), release tags (`v*.*.*`), or via manual dispatch.
2. **Artifact Packaging**: Builds rootless container image using multi-stage [`Dockerfile`](Dockerfile) with Gunicorn WSGI.
3. **Container Security Gate**: Scans release artifact using Trivy for vulnerabilities.
4. **Deployment Orchestration**: Executes [`scripts/deploy.sh`](scripts/deploy.sh) with automatic process tracking.
5. **Post-Deployment Smoke Tests**: Runs [`scripts/smoke-test.sh`](scripts/smoke-test.sh) against live endpoints (`/`, `/api/newt-ai/status`, `/api/finq/status`, inference and risk endpoints).
6. **Fail and Rollback**: Automatically terminates unhealthy containers and restores previous revision upon failure.
7. **Approve Release**: Emits the G2 Deployment Certificate confirming environment health.

---

## Operations & Observability

The platform provides end-to-end runtime observability across logs, traces, and metrics:

1. **Structured JSON Logging**: Standardized JSON logs emitted to stdout (`timestamp`, `level`, `logger`, `message`, `request_id`, `event`, `method`, `path`, `status_code`, `duration_ms`).
2. **Request Tracing (`X-Request-ID`)**: Ingests or generates unique UUID correlation IDs per request and propagates them across response headers and log records.
3. **Prometheus Telemetry (`GET /metrics`)**: Exposes request counters, duration histograms, active request gauges, and business telemetry (`newt_ai_inferences_total`, `finq_analyses_total`).
4. **Health & Liveness Probes**: Implements Kubernetes-ready probes (`/healthz`, `/livez`, `/readyz`).

---

## How to Run & Test Locally

### 1. Run Automated Tests
Run all 33 unit, security, CI, CD gate, and observability tests:
```bash
python3 -m unittest discover -s tests -p "test_*.py"
# or with virtual environment:
.venv/bin/python -m unittest discover -s tests -p "test_*.py"
```

### 2. Run Local Compliance Check (Trivy & OSV)
```bash
./scripts/compliance-check.sh
```

### 3. Deploy & Run Smoke Tests Locally (CD Gate G2)
```bash
./scripts/deploy.sh staging 5000
./scripts/smoke-test.sh http://127.0.0.1:5000
```

### 4. Inspect Observability & Telemetry Endpoints
```bash
# Health & readiness probe:
curl -s http://127.0.0.1:5000/healthz

# Prometheus metrics exposition:
curl -s http://127.0.0.1:5000/metrics

# Request tracing with correlation ID:
curl -i -H "X-Request-ID: test-trace-001" http://127.0.0.1:5000/api/newt-ai/status
```

### 5. Start Application Locally
```bash
python3 app.py
# or with virtual environment:
.venv/bin/python app.py
```
Server runs at `http://127.0.0.1:5000`.
