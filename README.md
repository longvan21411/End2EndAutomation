# End2EndAutomation Platform

A modular RESTful automation platform containing **Newt AI** and **FinQ** micro-modules, supporting full local development, local blocking security enforcement, and end-to-end automation pipelines.

---

## Architecture & Project Structure

```text
EndtoEndAutomation/
├── .githooks/
│   └── pre-commit              # Accident prevention & Local Blocking pre-commit hook
├── .vscode/
│   └── settings.json           # VS Code auto-format, whitespace trimming & venv
├── scripts/
│   └── install-gitleaks.sh     # Local installer for Gitleaks binary
├── services/
│   ├── newt_ai/
│   │   ├── __init__.py
│   │   ├── config.json         # Newt AI model parameters & feature flags
│   │   └── routes.py           # Newt AI routes (status, config, infer)
│   └── finq/
│       ├── __init__.py
│       ├── config.json         # FinQ analytics parameters & risk thresholds
│       └── routes.py           # FinQ routes (status, config, analyze)
├── .editorconfig               # Editor whitespace & formatting rules
├── .env.example                # Environment variables template
├── .gitleaks.toml              # Gitleaks rule configuration (JWT & credential rules)
├── app.py                      # Main Flask application registering service blueprints
├── pyproject.toml              # Ruff linter and code formatter settings
├── requirements.txt            # Python dependencies
├── test_app.py                 # Application unit tests
└── test_local_blocking.py      # Automated tests for Local Blocking & sanitization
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

#### Installing Gitleaks Locally:
Run the bundled installer script to install Gitleaks into `.venv/bin/` or `~/.local/bin/`:
```bash
./scripts/install-gitleaks.sh
```
Verify installation:
```bash
gitleaks version
```

---

## How to Run & Test Locally

### 1. Run Automated Tests
Run all unit and security tests (including local blocking tests):
```bash
python3 -m unittest discover -s . -p "test_*.py"
# or with virtual environment:
.venv/bin/python -m unittest discover -s . -p "test_*.py"
```

### 2. Start Application Locally
```bash
python3 app.py
# or with virtual environment:
.venv/bin/python app.py
```
Server runs at `http://127.0.0.1:5000`.
