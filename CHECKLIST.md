# Developer Daily Workflow & Startup Checklist

A step-by-step checklist to follow whenever opening the **End2EndAutomation Platform** repository for development.

---

## ⚡ Quick Start: Automated Checklist Execution

You can automate all checks and setup with a single command:

```bash
# Option A (Recommended): Execute all checks and keep .venv activated in your shell:
source ./dev.sh

# Option B: Run all checklist checks and tests in subshell:
./dev.sh

# Option C: Run checklist verification and immediately launch the application:
./dev.sh --start

# Option D: Run checklist verification and execute staging CD deployment & smoke tests:
./dev.sh --deploy
```

---

## 📋 Manual Step-by-Step Checklist

- [ ] **1. Open Project & Activate Virtual Environment**
  ```bash
  cd /home/tvv2hc/topics/EndtoEndAutomation
  source .venv/bin/activate
  ```
  *Verify active environment:*
  ```bash
  which python
  # Expected: .../.venv/bin/python (Python 3.12)
  ```

- [ ] **2. Verify Git Hooks & Tooling Setup**
  Ensure local security hooks and Gitleaks are active:
  ```bash
  # Enforce repository git hooks
  git config core.hooksPath .githooks
  chmod +x .githooks/pre-commit .githooks/pre-push

  # Check Gitleaks installation
  gitleaks version || ./scripts/install-gitleaks.sh
  ```

- [ ] **3. Environment & Secrets Setup (`.env`)**
  Ensure `.env` exists and contains your credentials:
  ```bash
  # Create .env from template if missing
  [ -f .env ] || cp .env.example .env

  # Export your GitHub Enterprise token for remote operations
  export GITHUB_ENTERPRISE_TOKEN="<your-ghe-pat-token>"
  ```
  > [!IMPORTANT]
  > Never commit `.env`. It is strictly blocked by `.gitignore` and `.githooks/pre-commit`.

- [ ] **4. Branch Safety Check (Always Use Feature Branches)**
  Direct commits to `main` or `master` are blocked by pre-commit hooks:
  ```bash
  # Check current branch
  git branch --show-current

  # Create or switch to your feature branch
  git checkout -b feature/<feature-name>
  ```

- [ ] **5. Start Local Application & Verify Health**
  ```bash
  python app.py
  ```
  *In a second terminal, verify the service is running:*
  ```bash
  curl -s http://127.0.0.1:5000/healthz | jq .
  ```

- [ ] **6. Development in Micro-Modules**
  Make your code or configuration modifications:
  - **Newt AI**: [`services/newt_ai/config.json`](services/newt_ai/config.json) & [`services/newt_ai/routes.py`](services/newt_ai/routes.py)
  - **FinQ**: [`services/finq/config.json`](services/finq/config.json) & [`services/finq/routes.py`](services/finq/routes.py)
  - **Core API & Observability**: [`app.py`](app.py) & [`observability/`](observability/)

- [ ] **7. Code Quality & Pre-Commit Testing**
  Before committing, format code and run the test suite:
  ```bash
  # Check and format code with Ruff
  ruff check --fix .
  ruff format .

  # Run all 34 automated unit and security tests
  python -m unittest discover -s tests -p "test_*.py"
  ```

- [ ] **8. Local Commit (Local Blocking Gate)**
  Stage and commit your changes:
  ```bash
  git add <files-to-commit>
  git commit -m "feat: description of work"
  ```
  *The pre-commit hook automatically verifies:*
  1. Branch check (non-main)
  2. `.env` file protection
  3. Gitleaks staged scan (blocks active JWT tokens & hardcoded secrets)
  4. Trailing whitespace detection
  5. Ruff linting & automated test suite

- [ ] **9. Push Clean Code to GitHub Enterprise**
  Push using the secure remote-push script:
  ```bash
  ./scripts/remote-push.sh enterprise
  # Or standard git push:
  # git push -u enterprise feature/<feature-name>
  ```
  *The pre-push hook scans commit ranges and authorizes push to:*
  `https://github.boschdevcloud.com/TVV2HC/End2EndAutomation.git`

- [ ] **10. Local CD Deployment & Smoke Verification (Optional)**
  Test deployment and smoke tests locally:
  ```bash
  ./scripts/deploy.sh staging 5000
  ./scripts/smoke-test.sh http://127.0.0.1:5000
  ```

---

## 🚨 Troubleshooting & Quick Fixes

| Issue | Cause | Fix |
|:---|:---|:---|
| **Direct commit to main/master aborted** | Branch protection hook | Run `git checkout -b feature/<name>` then retry commit. |
| **Commit aborted: Staged .env detected** | Secret safety blocker | Run `git restore --staged .env`. |
| **Commit aborted: Gitleaks detected secret/JWT** | Hardcoded token or JWT | Sanitize token to `os.getenv(...)`, unstage with `git restore --staged <file>`, and retry. |
| **Push rejected by pre-push hook** | Hardcoded leak in commits or test failure | Sanitize commits (`git rebase -i` or amend) and fix failing tests. |
| **Port 5000 already in use** | Background instance running | Run `./scripts/deploy.sh staging 5000` (auto graceful reload) or `kill -15 $(cat /tmp/end2end-deploy/staging/app.pid)`. |
