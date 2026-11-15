# End2EndAutomation Platform

A modular RESTful automation platform containing **Newt AI** and **FinQ** micro-modules, supporting full local development and end-to-end automation pipelines.

---

## Architecture & Project Structure

```text
EndtoEndAutomation/
├── .githooks/
│   └── pre-commit              # Accident prevention & quality enforcement hook
├── .vscode/
│   └── settings.json           # VS Code auto-format, whitespace trimming & venv
├── services/
│   ├── newt_ai/
│   │   ├── __init__.py
│   │   ├── config.json         # Newt AI model parameters & feature flags
│   │   └── routes.py           # Newt AI routes (status, config, infer)
│   └── finq/
│       ├── __init__.py
│       ├── config.json         # FinQ analytics parameters & risk thresholds
│       └── routes.py           # FinQ routes (status, config, analyze)
├── app.py                      # Main Flask application registering service blueprints
├── pyproject.toml              # Ruff linter and code formatter settings
├── .editorconfig               # Editor whitespace & formatting rules
├── test_app.py                 # Automated test suite
├── requirements.txt            # Python dependencies
└── .env.example                # Environment variables template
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

## Code Quality & Local Accident Prevention

### 1. Integrated Linters & Formatters
- Uses **Ruff** for sub-millisecond linting and code formatting:
  ```bash
  .venv/bin/ruff check .
  .venv/bin/ruff format .
  ```

### 2. Automatic Cleanup (Trailing Whitespace)
- Configured in [`.editorconfig`](.editorconfig) (`trim_trailing_whitespace = true`) and [`.vscode/settings.json`](.vscode/settings.json) (`files.trimTrailingWhitespace: true`).

### 3. Preventing Local Accidents
- A Git pre-commit hook ([`.githooks/pre-commit`](.githooks/pre-commit)) automatically triggers before every commit:
  - 🚫 **Blocks direct commits to `main`/`master`** (requires a feature branch).
  - 🚫 **Blocks committing `.env` secrets or detected API tokens**.
  - 🚫 **Rejects commits with trailing whitespace**.
  - 🚫 **Runs Ruff and unit tests** before allowing the commit to proceed.

---

## How to Run & Test Locally

### 1. Run Automated Tests
```bash
python3 test_app.py
# or with virtual environment:
.venv/bin/python test_app.py
```

### 2. Start Application Locally
```bash
python3 app.py
# or with virtual environment:
.venv/bin/python app.py
```
Server runs at `http://127.0.0.1:5000`.
