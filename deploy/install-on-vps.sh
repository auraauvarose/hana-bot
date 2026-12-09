#!/bin/bash
# Jalankan SEKALI di VPS setelah repo GitHub berisi kode ini:
#   bash install-on-vps.sh git@github.com:USER/REPO.git
set -euo pipefail
export HOME="${HOME:-/root}"
git config --global --add safe.directory /opt/ai-bot 2>/dev/null || true
URL="${1:?pakai: install-on-vps.sh <git-remote-url>}"
cd /opt/ai-bot
git config --global --add safe.directory /opt/ai-bot

tar czf /root/ai-bot-code-$(date +%F-%H%M).tgz --exclude=venv --exclude=__pycache__ \
    bot.py reina_core.py tts_router.py 2>/dev/null || true

if [ ! -d .git ]; then
    git init -q
    git remote add origin "$URL"
fi
git fetch -q origin main
git reset --hard origin/main
mkdir -p /var/lib/ai-bot
git describe --tags --always > /var/lib/ai-bot/version 2>/dev/null || git rev-parse --short HEAD > /var/lib/ai-bot/version

install -m 644 deploy/ai-bot-deploy.service /etc/systemd/system/
install -m 644 deploy/ai-bot-deploy.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now ai-bot-deploy.timer
systemctl restart ai-discord-bot
systemctl is-active ai-discord-bot ai-bot-deploy.timer
