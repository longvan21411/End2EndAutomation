#!/usr/bin/env bash
# Securely push clean code to GitHub Enterprise
set -e

REMOTE_NAME="${1:-enterprise}"
REMOTE_URL="https://github.boschdevcloud.com/TVV2HC/End2EndAutomation.git"
CURRENT_BRANCH="$(git symbolic-ref --short HEAD 2>/dev/null || echo 'main')"

echo "================================================================================"
echo "🚀 Secure Remote Push to GitHub Enterprise"
echo "================================================================================"
echo "📍 Target Remote : $REMOTE_NAME ($REMOTE_URL)"
echo "🌿 Current Branch: $CURRENT_BRANCH"
echo ""

# 1. Ensure remote is configured
if ! git remote get-url "$REMOTE_NAME" >/dev/null 2>&1; then
    echo "⚙️  Adding remote '$REMOTE_NAME' -> $REMOTE_URL"
    git remote add "$REMOTE_NAME" "$REMOTE_URL"
fi

# 2. Ensure credential helper is configured securely via environment variable
AUTH_TOKEN="${GITHUB_ENTERPRISE_TEST_TOKEN:-$GITHUB_ENTERPRISE_TOKEN}"
if [ -n "$AUTH_TOKEN" ]; then
    echo "🔑 Configuring secure authentication via GITHUB_ENTERPRISE_TOKEN..."
    git config credential."https://github.boschdevcloud.com".helper '!f() { echo "username=x-access-token"; echo "password=${GITHUB_ENTERPRISE_TEST_TOKEN:-$GITHUB_ENTERPRISE_TOKEN}"; }; f'
else
    echo "⚠️  GITHUB_ENTERPRISE_TOKEN not set in environment. Standard credential prompts will apply."
fi

# 3. Check for uncommitted working tree changes
if [ -n "$(git status --porcelain)" ]; then
    echo "⚠️  Working tree has uncommitted changes. Please commit or stash them before pushing."
    exit 1
fi

# 4. Perform secure remote push (triggers .githooks/pre-push)
echo "📤 Pushing branch '$CURRENT_BRANCH' to $REMOTE_NAME..."
git push -u "$REMOTE_NAME" "$CURRENT_BRANCH"

echo ""
echo "================================================================================"
echo "✅ Clean code successfully pushed to GitHub Enterprise!"
echo "🔗 Repository: https://github.boschdevcloud.com/TVV2HC/End2EndAutomation"
echo "🔀 Create PR : https://github.boschdevcloud.com/TVV2HC/End2EndAutomation/pull/new/$CURRENT_BRANCH"
echo "================================================================================"
