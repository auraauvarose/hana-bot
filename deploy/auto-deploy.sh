#!/bin/bash
# Auto-deploy: tarik origin/main, restart bot kalau ada commit baru.
set -euo pipefail
export HOME="${HOME:-/root}"
git config --global --add safe.directory /opt/ai-bot 2>/dev/null || true
cd /opt/ai-bot
git config --global --add safe.directory /opt/ai-bot
[ -d .git ] || exit 0

git fetch --quiet origin main
baru=$(git rev-parse origin/main)
lama=$(git rev-parse HEAD)
if [ "$baru" != "$lama" ]; then
    git reset --hard origin/main
    mkdir -p /var/lib/ai-bot
    git describe --tags --always > /var/lib/ai-bot/version 2>/dev/null || git rev-parse --short HEAD > /var/lib/ai-bot/version
    systemctl restart ai-discord-bot
    echo "deploy $(git rev-parse --short HEAD)"
fi
