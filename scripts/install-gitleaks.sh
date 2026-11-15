#!/usr/bin/env bash
# Script to install Gitleaks locally into .venv/bin or ~/.local/bin
set -e

VERSION="8.24.0"
OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"

case "$ARCH" in
    x86_64)
        ARCH="x64"
        ;;
    aarch64|arm64)
        ARCH="arm64"
        ;;
    *)
        echo "❌ Unsupported architecture: $ARCH"
        exit 1
        ;;
esac

TARGET_DIR=".venv/bin"
if [ ! -d "$TARGET_DIR" ]; then
    TARGET_DIR="$HOME/.local/bin"
    mkdir -p "$TARGET_DIR"
fi

echo "📥 Installing Gitleaks v${VERSION} (${OS}_${ARCH}) to ${TARGET_DIR}..."
DOWNLOAD_URL="https://github.com/gitleaks/gitleaks/releases/download/v${VERSION}/gitleaks_${VERSION}_${OS}_${ARCH}.tar.gz"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

curl -sSL "$DOWNLOAD_URL" -o "$TMP_DIR/gitleaks.tar.gz"
tar -xzf "$TMP_DIR/gitleaks.tar.gz" -C "$TMP_DIR" gitleaks
mv "$TMP_DIR/gitleaks" "$TARGET_DIR/gitleaks"
chmod +x "$TARGET_DIR/gitleaks"

echo "✅ Gitleaks installed successfully to $TARGET_DIR/gitleaks:"
"$TARGET_DIR/gitleaks" version
