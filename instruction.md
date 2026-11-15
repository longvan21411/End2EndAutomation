# End2EndAutomation Platform — Developer Instructions & Pipeline Guide

Welcome to the **End2EndAutomation Platform**. This instruction manual provides a comprehensive, step-by-step operational guide for developers to set up their local environment, develop micro-services, enforce code quality, pass local security blocking gates, securely push clean code to **GitHub Enterprise**, satisfy the **Continuous Integration (CI Gate - G1)** automated verification gate, and deploy safely through **Continuous Deployment (CD Gate - G2)**.

---

## Table of Contents

1. [Pipeline & Architecture Overview](#1-pipeline--architecture-overview)
2. [Phase 1: Local Environment Setup & Prerequisites](#phase-1-local-environment-setup--prerequisites)
3. [Phase 2: Local Development Workflow (Newt AI & FinQ)](#phase-2-local-development-workflow-newt-ai--finq)
4. [Phase 3: Code Quality, Linting & Formatting](#phase-3-code-quality-linting--formatting)
5. [Phase 4: Local Blocking & Security Enforcement (Pre-Commit)](#phase-4-local-blocking--security-enforcement-pre-commit)
6. [Phase 5: Secure Remote Push to GitHub Enterprise (Pre-Push)](#phase-5-secure-remote-push-to-github-enterprise-pre-push)
7. [Phase 6: Testing & Quality Verification](#phase-6-testing--quality-verification)
8. [Phase 7: Continuous Integration (CI Gate - G1)](#phase-7-continuous-integration-ci-gate---g1)
9. [Phase 8: Continuous Deployment (CD Gate - G2)](#phase-8-continuous-deployment-cd-gate---g2)
10. [Quick Reference Command Cheat Sheet](#quick-reference-command-cheat-sheet)

---

## 1. Pipeline & Architecture Overview

The End2EndAutomation platform enforces a strict **Shift-Left Security**, **Local Accident Prevention**, **CI Quality Boundary (G1)**, and **CD Safe Delivery (G2)** pipeline:

```mermaid
flowchart TD
    A["Developer Working Tree"] -->|"git add & git commit"| B["Pre-Commit Hook (.githooks/pre-commit)"]

    subgraph LocalBlocking["1. Local Blocking Gate (Pre-Commit)"]
        B --> B1{"Direct Commit to main/master?"}
        B1 -- "Yes" --> B1_Fail["❌ ABORT: Must use feature branch"]
        B1 -- "No" --> B2{".env File Staged?"}
        B2 -- "Yes" --> B2_Fail["❌ ABORT: Secrets in .env cannot be committed"]
        B2 -- "No" --> B3{"Gitleaks / JWT / Secret Detection"}
        B3 -- "Secret / JWT Found" --> B3_Fail["❌ ABORT: Sanitize code before retrying"]
        B3 -- "Clean" --> B4{"Trailing Whitespace?"}
        B4 -- "Found" --> B4_Fail["❌ ABORT: Clean whitespace"]
        B4 -- "Clean" --> B5{"Ruff Lint & Unit Tests"}
        B5 -- "Fail" --> B5_Fail["❌ ABORT: Fix code/tests"]
        B5 -- "Pass" --> B_Pass["✅ Commit Recorded"]
    end

    B_Pass -->|"git push / remote-push.sh"| C["Pre-Push Hook (.githooks/pre-push)"]

    subgraph PrePushGate["2. Secure Remote Push Gate (Pre-Push)"]
        C --> C1{"Gitleaks Commit Range Scan"}
        C1 -- "Leaks Found" --> C1_Fail["❌ ABORT: Hardcoded credential in commit range"]
        C1 -- "Clean" --> C2{"Ruff Linter & Full Test Suite"}
        C2 -- "Fail" --> C2_Fail["❌ ABORT: Tests or Linter failed"]
        C2 -- "Pass" --> C_Pass["✅ Remote Push Authorized"]
    end

    C_Pass -->|"Authenticated via GITHUB_ENTERPRISE_TOKEN"| D["GitHub Enterprise Remote"]

    D -->|"PR Opened / Synchronized"| E["3. Continuous Integration (CI Gate - G1)"]

    subgraph CIGateG1["Continuous Integration (CI Gate - G1)"]
        E --> E1["Trigger CI (PR / Push)"]
        E1 --> E2["Checkout Repository (actions/checkout)"]
        E2 --> E3["Reusable Environment Setup (Python 3.12 + Pip Cache)"]
        E3 --> E4["Unit Tests Execution (27+ Tests)"]
        E3 --> E5["Compliance Check (Trivy & OSV-Scanner)"]
        E4 & E5 --> E6{"Gate Evaluation Criteria"}
        E6 -- "Vulnerabilities or Failures" --> E6_Fail["❌ Fail and Block (PR Blocked)"]
        E6 -- "All Checks Passed" --> E6_Pass["✅ Approve Merge (PR Ready to Merge)"]
    end

    E6_Pass -->|"PR Merged into main / Release Tag"| F["4. Continuous Deployment (CD Gate - G2)"]

    subgraph CDGateG2["Continuous Deployment (CD Gate - G2)"]
        F --> F1["Trigger CD (main Push / Tag / Dispatch)"]
        F1 --> F2["Artifact Packaging (Dockerfile & Gunicorn)"]
        F2 --> F3["Container Security Gate (Trivy Scan)"]
        F3 --> F4["Deploy to Target Environment (Staging / Prod)"]
        F4 --> F5["Post-Deployment Smoke Tests (smoke-test.sh)"]
        F5 --> F6{"Health Check Verification"}
        F6 -- "Smoke Tests Failed" --> F6_Fail["❌ Fail and Rollback (Restore Stable Instance)"]
        F6 -- "Smoke Tests Passed" --> F6_Pass["🎉 Approve Release (Deployment Healthy & Active)"]
    end
```

---

## Phase 1: Local Environment Setup & Prerequisites

Follow these steps once when setting up a new development environment.

### 1.1 Python Virtual Environment
1. Open terminal at the project root:
   ```bash
   cd /home/tvv2hc/topics/EndtoEndAutomation
   ```
2. Create and activate a Python 3.12 virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. Install required Python packages:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

### 1.2 Configure Git Hooks
Enforce the local safety hooks by instructing Git to use the repository's [`.githooks`](file:///home/tvv2hc/topics/EndtoEndAutomation/.githooks) directory:
```bash
git config core.hooksPath .githooks
chmod +x .githooks/pre-commit .githooks/pre-push
```

### 1.3 Install Gitleaks Locally
Gitleaks is required for detecting credentials and active JWT tokens before committing:
```bash
./scripts/install-gitleaks.sh
```
Verify the installation:
```bash
gitleaks version
# Output should display: 8.24.0 or higher
```

### 1.4 Environment File Setup
Copy the template [`.env.example`](file:///home/tvv2hc/topics/EndtoEndAutomation/.env.example) to `.env` for local execution:
```bash
cp .env.example .env
```
> [!IMPORTANT]
> Never commit `.env` to Git. The `.gitignore` file and pre-commit hooks strictly forbid staging `.env`.

---

## Phase 2: Local Development Workflow (Newt AI & FinQ)

### 2.1 Always Work on a Feature Branch
Direct commits to `main` or `master` are blocked. Always create a feature branch:
```bash
git checkout -b feature/<feature-name>
# Example:
git checkout -b feature/newt-enhancement
```

### 2.2 Developing Micro-Modules

The platform is structured into modular micro-services registered via Flask Blueprints:

```text
services/
├── newt_ai/
│   ├── config.json         # Model hyperparameters & prompt configs
│   └── routes.py           # /api/newt-ai endpoints
└── finq/
    ├── config.json         # Risk metrics, currency & portfolio configs
    └── routes.py           # /api/finq endpoints
```

#### A. Newt AI Service
- **Status Endpoint**: `GET /api/newt-ai/status`
- **Config Management**:
  - `GET /api/newt-ai/config` — View active configuration.
  - `POST /api/newt-ai/config` — Update temperature or model parameters.
- **Inference**:
  ```bash
  curl -X POST http://127.0.0.1:5000/api/newt-ai/infer \
       -H "Content-Type: application/json" \
       -d '{"prompt": "Analyze market trends for Q4"}'
  ```

#### B. FinQ Analytics Service
- **Status Endpoint**: `GET /api/finq/status`
- **Risk Analysis**:
  ```bash
  curl -X POST http://127.0.0.1:5000/api/finq/analyze \
       -H "Content-Type: application/json" \
       -d '{"asset": "EQUITY", "amount": 25000}'
  ```

### 2.3 Running the Application Locally
```bash
.venv/bin/python app.py
```
Application will listen on `http://127.0.0.1:5000`.

---

## Phase 3: Code Quality, Linting & Formatting

Before committing code, maintain code hygiene using **Ruff** and `.editorconfig`.

### 3.1 Check Linting Rules
Run Ruff to find styling, import, or syntax issues:
```bash
.venv/bin/ruff check .
```
To automatically fix safe issues:
```bash
.venv/bin/ruff check --fix .
```

### 3.2 Check Code Formatting
Format files according to project standards (double quotes, 100 char line limit, space indentation):
```bash
.venv/bin/ruff format .
```
Verify formatting without modifying files:
```bash
.venv/bin/ruff format --check .
```

### 3.3 Trailing Whitespace
All trailing whitespace is stripped automatically by VS Code settings ([`.vscode/settings.json`](file:///home/tvv2hc/topics/EndtoEndAutomation/.vscode/settings.json)) and [`.editorconfig`](file:///home/tvv2hc/topics/EndtoEndAutomation/.editorconfig). Commits with trailing whitespace are blocked by Git hooks.

---

## Phase 4: Local Blocking & Security Enforcement (Pre-Commit)

### 4.1 How Local Blocking Operates
Whenever you run `git commit`, [`.githooks/pre-commit`](file:///home/tvv2hc/topics/EndtoEndAutomation/.githooks/pre-commit) executes the following security checks:
1. **Branch Check**: Verifies that you are not on `main`/`master`.
2. **File Check**: Verifies `.env` is not staged.
3. **Gitleaks Scan**: Runs `gitleaks protect --staged --verbose --redact` against [`.gitleaks.toml`](file:///home/tvv2hc/topics/EndtoEndAutomation/.gitleaks.toml).
   - Scans for **Active JWT tokens** (`eyJhbGci...`).
   - Scans for **Hardcoded credentials** (API keys, Stripe secrets, AWS tokens, private keys, database passwords).
4. **Fallback Pattern Scanner**: Guarantees protection even if Gitleaks binary is temporarily unavailable.

### 4.2 Handling an Aborted Commit (Developer Sanitization Workflow)

If Gitleaks detects a secret or JWT token, your commit will be **aborted immediately**:

```text
❌ [Local Blocking]: Commit ABORTED by Gitleaks!
   Hardcoded credential(s) or active JWT token(s) detected in staged files.
   The developer must sanitize the code before trying again.
```

**Step-by-Step Sanitization:**
1. **Extract Secret to Environment Variables**:
   ```python
   # ❌ NON-COMPLIANT (Will be aborted):
   AUTH_TOKEN = "<raw_jwt_token_header_payload_signature>"
   API_KEY = "<raw_secret_api_key>"

   # ✅ COMPLIANT (Passes Local Blocking):
   import os

   AUTH_TOKEN = os.getenv("AUTH_TOKEN")
   API_KEY = os.getenv("API_KEY")
   ```
2. **Revoke and Rotate**: If an active credential was staged, rotate it immediately in the upstream provider.
3. **Unstage Offending File**:
   ```bash
   git restore --staged <offending-file>
   ```
4. **Re-stage Sanitized File**:
   ```bash
   git add <offending-file>
   ```
5. **Retry Commit**:
   ```bash
   git commit -m "feat: implement service using environment variables"
   ```

---

## Phase 5: Secure Remote Push to GitHub Enterprise (Pre-Push)

### 5.1 Remote Repository & Authentication
- **Remote Host**: GitHub Enterprise (`https://github.boschdevcloud.com`)
- **Remote URL**: `https://github.boschdevcloud.com/TVV2HC/End2EndAutomation.git`
- **Remote Name**: `enterprise` (or `ghe`)

#### Secure Credential Helper (Zero Plaintext Secrets)
Never write personal access tokens into `.git/config` or remote URLs. Authentication is handled dynamically through the environment variable `$GITHUB_ENTERPRISE_TOKEN`:
```bash
git config credential."https://github.boschdevcloud.com".helper \
  '!f() { echo "username=x-access-token"; echo "password=${GITHUB_ENTERPRISE_TEST_TOKEN:-$GITHUB_ENTERPRISE_TOKEN}"; }; f'
```

### 5.2 Pre-Push Hook Gates
When executing `git push`, [`.githooks/pre-push`](file:///home/tvv2hc/topics/EndtoEndAutomation/.githooks/pre-push) runs automatically:
- Scans all commits in the push range with Gitleaks (`gitleaks detect --log-opts="$RANGE"`).
- Runs Ruff formatting and linting checks.
- Runs the full automated test suite.
- If any check fails, the push is **aborted locally before any data leaves your workstation**.

### 5.3 Executing Remote Push
Use standard Git or the bundled helper script:

```bash
# Option A: Using the remote push script (Recommended)
./scripts/remote-push.sh enterprise

# Option B: Using standard Git command
git push -u enterprise feature/<feature-name>
```

Output upon success:
```text
✅ Clean code successfully pushed to GitHub Enterprise!
🔗 Repository: https://github.boschdevcloud.com/TVV2HC/End2EndAutomation
🔀 Create PR : https://github.boschdevcloud.com/TVV2HC/End2EndAutomation/pull/new/feature/<feature-name>
```

---

## Phase 6: Testing & Quality Verification

Always verify your changes by executing the test suite locally.

### 6.1 Run All Tests
To discover and run all unit, security, and gate tests:
```bash
.venv/bin/python -m unittest discover -s . -p "test_*.py"
```

### 6.2 Test Suite Breakdown
| Test File | Description | Focus Areas |
|:---|:---|:---|
| [`test_app.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_app.py) | Application API tests | REST endpoints, Newt AI inference, FinQ risk evaluation |
| [`test_local_blocking.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_local_blocking.py) | Pre-commit security tests | Active JWT blocking, credential blocking, sanitization workflow, `.env` file protection |
| [`test_remote_push.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_remote_push.py) | Pre-push security tests | Pre-push JWT blocking, credential blocking, clean push authorization, credential helper security |
| [`test_ci_gate.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_ci_gate.py) | CI Gate (G1) validation tests | Workflow structure, reusable composite action, compliance check scripts, G1 function coverage |
| [`test_cd_gate.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_cd_gate.py) | CD Gate (G2) validation tests | CD workflow YAML, Dockerfile rootless spec, deployment script, smoke test execution |

---

## Phase 7: Continuous Integration (CI Gate - G1)

The **Continuous Integration Gate (G1)** acts as the automated quality and security boundary in GitHub Enterprise. It runs automatically on Pull Requests and commits across 7 core functions:

1. **Trigger CI**: Automatically runs on PRs (opened, synchronized, reopened) targeting `main` and pushes to `main` and `feature/**`.
2. **Checkout**: Securely checks out repository source tree (`actions/checkout@v4`).
3. **Reusable Environment Setup**: Uses composite action ([`.github/actions/setup-env`](file:///home/tvv2hc/topics/EndtoEndAutomation/.github/actions/setup-env)) with Python 3.12 and pip cache.
4. **Unit Tests**: Executes complete automated test suite (`python -m unittest discover -s . -p "test_*.py"`).
5. **Compliance Check (Trivy / OSV)**:
   - **Trivy**: Scans filesystem and dependencies for `HIGH` and `CRITICAL` vulnerabilities.
   - **OSV-Scanner**: Scans `requirements.txt` against open-source vulnerability databases.
   - Local command: `./scripts/compliance-check.sh`
6. **Fail and Block**: If any test, linter, or compliance check fails, the gate fails and blocks PR merge into `main`.
7. **Approve Merge**: When all quality, test, and compliance requirements pass, the gate issues the G1 Approval certificate and marks the PR ready for merge.

---

## Phase 8: Continuous Deployment (CD Gate - G2)

The **Continuous Deployment Gate (G2)** governs the safe delivery of merged code into target environments (**Staging** and **Production**). It enforces automated packaging, container vulnerability scanning, environment deployment, smoke tests, and automated rollback upon failure.

### 8.1 Function 1: Trigger CD
The CD workflow ([`.github/workflows/cd-gate-g2.yml`](file:///home/tvv2hc/topics/EndtoEndAutomation/.github/workflows/cd-gate-g2.yml)) triggers under the following conditions:
- **Merge to Main**: Triggered on push to `main` (when a PR is approved and merged from CI Gate G1).
- **Release Tags**: Pushing tags matching `v*.*.*`.
- **Manual Dispatch**: Via `workflow_dispatch` with target environment selection (`staging` or `production`).

```yaml
on:
  push:
    branches: [main]
    tags: ['v*.*.*']
  workflow_dispatch:
    inputs:
      environment:
        description: 'Target Deployment Environment'
        required: true
        default: 'staging'
        type: choice
        options: [staging, production]
```

### 8.2 Function 2: Artifact Packaging & Container Build
The platform uses a rootless, multi-stage production [`Dockerfile`](file:///home/tvv2hc/topics/EndtoEndAutomation/Dockerfile):
- **Builder Stage**: Installs production dependencies in an isolated build cache.
- **Runner Stage**: Creates a non-root system user (`appuser:appgroup`), copies runtime libraries, and configures a built-in Docker `HEALTHCHECK`.
- **Production Server**: Runs Gunicorn WSGI with worker concurrency.
- **[`.dockerignore`](file:///home/tvv2hc/topics/EndtoEndAutomation/.dockerignore)**: Excludes `.git`, `.venv`, `.env`, tests, and development caches.

### 8.3 Function 3: Container Security & Compliance Gate
Prior to deployment, the release artifact is scanned with **Trivy**:
- Scans for OS and application package vulnerabilities.
- Fails with exit code `1` if any `HIGH` or `CRITICAL` vulnerability is detected.

### 8.4 Function 4: Deploy to Target Environment
Deployment is orchestrated via [`scripts/deploy.sh`](file:///home/tvv2hc/topics/EndtoEndAutomation/scripts/deploy.sh):
```bash
./scripts/deploy.sh staging 5000
# or for production:
./scripts/deploy.sh production 5000
```
- Creates an isolated runtime directory (`/tmp/end2end-deploy/<env>`).
- Preserves the previous active process ID (`app.pid.bak`) for instant rollback.
- Spawns the new Gunicorn application service daemon.

### 8.5 Function 5: Post-Deployment Smoke Tests & Health Checks
Immediately following process launch, [`scripts/smoke-test.sh`](file:///home/tvv2hc/topics/EndtoEndAutomation/scripts/smoke-test.sh) executes live verification against all micro-services:
1. **Service Responsiveness**: Probes root endpoint until server is ready.
2. **Root Endpoint**: Verifies metadata and micro-service routing index (`GET /`).
3. **Newt AI Status & Inference**: Probes health (`GET /api/newt-ai/status`) and runs inference (`POST /api/newt-ai/infer`).
4. **FinQ Status & Analytics**: Probes health (`GET /api/finq/status`) and runs risk assessment (`POST /api/finq/analyze`).
5. **Items CRUD API**: Verifies item store retrieval (`GET /api/items`).

### 8.6 Function 6: Fail and Rollback
If any smoke test fails, the deployment script triggers an immediate automated rollback:
- Traps failure signals (`trap rollback ERR`).
- Terminates the newly launched unhealthy process (`kill -9`).
- Restores the previous stable revision from `app.pid.bak`.
- Blocks traffic from reaching the corrupted deployment.

```bash
❌ [CD Gate G2]: FAIL AND ROLLBACK!
   Deployment or smoke test verification failed.
   Traffic to broken release is blocked.
   Rollback executed to protect production reliability.
```

### 8.7 Function 7: Approve Release & Certification
When packaging, container security scans, deployment, and all smoke tests succeed:
- Emits the **G2 Release Certificate**.
- Confirms the environment is active, responsive, and healthy.

```bash
🎉 [CD Gate G2]: APPROVE RELEASE!
   Packaging: PASSED
   Trivy Security Gate: PASSED
   Deployment Execution: PASSED
   Post-Deployment Smoke Tests: PASSED
   Target Environment is HEALTHY and ACTIVE.
```

---

## Quick Reference Command Cheat Sheet

```bash
# 1. Setup & Environment
source .venv/bin/activate
git config core.hooksPath .githooks
./scripts/install-gitleaks.sh

# 2. Branching & Development
git checkout -b feature/<feature-name>

# 3. Linting & Formatting
.venv/bin/ruff check --fix .
.venv/bin/ruff format .

# 4. Compliance Check Locally (Trivy & OSV)
./scripts/compliance-check.sh

# 5. Automated Tests (Unit, Security, CI Gate & CD Gate)
.venv/bin/python -m unittest discover -s . -p "test_*.py"

# 6. Local Commit (triggers pre-commit Local Blocking)
git add <files>
git commit -m "feat: description of work"

# 7. Remote Push to GitHub Enterprise (triggers pre-push security)
./scripts/remote-push.sh enterprise

# 8. Local Deployment & Smoke Test (CD Gate G2)
./scripts/deploy.sh staging 5000
./scripts/smoke-test.sh http://127.0.0.1:5000
```
