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
    # Jangan restart saat Hana memutar musik di voice: timer akan coba lagi siklus berikutnya.
    if ! "$(dirname "$0")/voice-sibuk.sh"; then
        echo "tunda deploy $(git rev-parse --short "$baru"): bot sedang memutar musik di voice"
        exit 0
    fi
    git reset --hard origin/main
    mkdir -p /var/lib/ai-bot
    git describe --tags --always > /var/lib/ai-bot/version 2>/dev/null || git rev-parse --short HEAD > /var/lib/ai-bot/version
    systemctl restart ai-discord-bot
    echo "deploy $(git rev-parse --short HEAD)"
fi
