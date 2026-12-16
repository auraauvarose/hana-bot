#!/bin/bash
# Keluar 0 = boleh restart. Keluar 1 = bot sedang memutar musik di voice, tunda deploy.
# Penanda ditulis bot.py (jaga_voice, tiap 20 detik) ke /var/lib/ai-bot/voice-aktif.
set -u
F="${HANA_VOICE_STATE:-/var/lib/ai-bot/voice-aktif}"
UMUR="${HANA_VOICE_UMUR:-300}"
[ -f "$F" ] || exit 0
umur=$(( $(date +%s) - $(stat -c %Y "$F" 2>/dev/null || echo 0) ))
[ "$umur" -lt "$UMUR" ] && exit 1
exit 0