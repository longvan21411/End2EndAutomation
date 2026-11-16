#!/usr/bin/env bash
# Root quick-launcher for developer startup & workflow automation
# Usage:
#   source ./dev.sh    # Run checklist and activate .venv in current shell
#   ./dev.sh           # Run checklist verification
#   ./dev.sh --start   # Run checklist and start app locally
#   ./dev.sh --deploy  # Run checklist and deploy to staging
#   ./dev.sh --test    # Run tests only

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${BASH_SOURCE[0]}" != "${0}" ]]; then
    # shellcheck source=/dev/null
    source "${SCRIPT_DIR}/scripts/dev-setup.sh" "$@"
else
    exec "${SCRIPT_DIR}/scripts/dev-setup.sh" "$@"
fi
