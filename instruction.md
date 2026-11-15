# End2EndAutomation Platform — Developer Instructions & Pipeline Guide

Welcome to the **End2EndAutomation Platform**. This instruction manual provides a comprehensive, step-by-step operational guide for developers to set up their local environment, develop micro-services, enforce code quality, pass local security blocking gates, and securely push clean code to **GitHub Enterprise**.

---

## Table of Contents

1. [Pipeline & Architecture Overview](#1-pipeline--architecture-overview)
2. [Phase 1: Local Environment Setup & Prerequisites](#phase-1-local-environment-setup--prerequisites)
3. [Phase 2: Local Development Workflow (Newt AI & FinQ)](#phase-2-local-development-workflow-newt-ai--finq)
4. [Phase 3: Code Quality, Linting & Formatting](#phase-3-code-quality-linting--formatting)
5. [Phase 4: Local Blocking & Security Enforcement (Pre-Commit)](#phase-4-local-blocking--security-enforcement-pre-commit)
6. [Phase 5: Secure Remote Push to GitHub Enterprise (Pre-Push)](#phase-5-secure-remote-push-to-github-enterprise-pre-push)
7. [Phase 6: Testing & Quality Verification](#phase-6-testing--quality-verification)
8. [Quick Reference Command Cheat Sheet](#quick-reference-command-cheat-sheet)

---

## 1. Pipeline & Architecture Overview

The End2EndAutomation platform enforces a strict **Shift-Left Security** and **Quality-First** pipeline. No hardcoded secrets, active tokens, or unverified changes can enter the remote repository.

```mermaid
flowchart TD
    A["Developer Working Tree"] -->|"git add & git commit"| B["Pre-Commit Hook (.githooks/pre-commit)"]

    subgraph LocalBlocking["Local Blocking Gate"]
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

    subgraph PrePushGate["Pre-Push Security & Quality Gate"]
        C --> C1{"Gitleaks Commit Range Scan"}
        C1 -- "Leaks Found" --> C1_Fail["❌ ABORT: Hardcoded credential in commit range"]
        C1 -- "Clean" --> C2{"Ruff Linter & Full Test Suite"}
        C2 -- "Fail" --> C2_Fail["❌ ABORT: Tests or Linter failed"]
        C2 -- "Pass" --> C_Pass["✅ Remote Push Authorized"]
    end

    C_Pass -->|"Authenticated via GITHUB_ENTERPRISE_TOKEN"| D["GitHub Enterprise Remote (https://github.boschdevcloud.com)"]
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
  '!f() { echo "username=x-access-token"; echo "password=$GITHUB_ENTERPRISE_TOKEN"; }; f'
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
To discover and run all unit and security tests:
```bash
.venv/bin/python -m unittest discover -s . -p "test_*.py"
```

### 6.2 Test Suite Breakdown
| Test File | Description | Focus Areas |
|:---|:---|:---|
| [`test_app.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_app.py) | Application API tests | REST endpoints, Newt AI inference, FinQ risk evaluation |
| [`test_local_blocking.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_local_blocking.py) | Pre-commit security tests | Active JWT blocking, credential blocking, sanitization workflow, `.env` file protection |
| [`test_remote_push.py`](file:///home/tvv2hc/topics/EndtoEndAutomation/test_remote_push.py) | Pre-push security tests | Pre-push JWT blocking, credential blocking, clean push authorization, credential helper security |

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

# 4. Testing
.venv/bin/python -m unittest discover -s . -p "test_*.py"

# 5. Local Commit (triggers pre-commit Local Blocking)
git add <files>
git commit -m "feat: description of work"

# 6. Remote Push to GitHub Enterprise (triggers pre-push security)
./scripts/remote-push.sh enterprise
```
