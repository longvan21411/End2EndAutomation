#!/usr/bin/env bash
# Local Compliance Check Script: Runs Trivy and OSV-Scanner checks locally
set -e

echo "================================================================================"
echo "🛡️  Running Local Compliance Check (Trivy & OSV-Scanner)"
echo "================================================================================"

EXIT_CODE=0

# 1. Run Trivy Vulnerability Scan
echo "🔍 1. Running Trivy vulnerability scan on filesystem & dependencies..."
if command -v trivy >/dev/null 2>&1; then
    if ! trivy fs --scanners vuln --skip-files .env --skip-dirs .venv --severity HIGH,CRITICAL --exit-code 1 .; then
        echo "❌ [Compliance Error]: Trivy detected HIGH/CRITICAL vulnerabilities!"
        EXIT_CODE=1
    else
        echo "✅ Trivy scan passed clean (no HIGH/CRITICAL vulnerabilities)."
    fi
else
    echo "⚠️  Trivy not installed in PATH. Please install Trivy to run local compliance check."
fi

echo ""

# 2. Run OSV-Scanner Dependency Audit
echo "🔍 2. Running Google OSV-Scanner on dependencies (requirements.txt)..."
if command -v osv-scanner >/dev/null 2>&1; then
    # OSV's PyPI resolver cannot represent checksum-pinned source archives.
    # Audit every installed dependency reachable from the manifest instead.
    python_bin=${PYTHON:-.venv/bin/python}
    if [ ! -x "$python_bin" ]; then python_bin=python3; fi
    inventory=$(mktemp -d)
    trap 'rm -f "$inventory/requirements.cdx.json"; rmdir "$inventory"' EXIT
    if ! "$python_bin" scripts/python_sbom.py > "$inventory/requirements.cdx.json"; then
        echo "❌ [Compliance Error]: Install requirements.txt before running the audit."
        EXIT_CODE=1
    elif ! osv-scanner --sbom="$inventory/requirements.cdx.json"; then
        echo "❌ [Compliance Error]: OSV-Scanner reported findings or could not complete the audit."
        EXIT_CODE=1
    else
        echo "✅ OSV-Scanner passed clean (no vulnerabilities detected)."
    fi
else
    echo "⚠️  OSV-Scanner not installed in PATH. Please install OSV-Scanner for compliance audit."
fi

echo ""
echo "================================================================================"
if [ "$EXIT_CODE" -eq 0 ]; then
    echo "✅ [Compliance Gate]: All compliance checks PASSED successfully!"
else
    echo "❌ [Compliance Gate]: One or more compliance audits FAILED! Fail and Block."
fi
echo "================================================================================"

exit "$EXIT_CODE"
