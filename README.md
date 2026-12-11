# Hana Bot

Bot AI Discord (Hana#7232) — ngobrol, cari info, baca gambar, dokumen, voice, dan reaksi emoji.

## Website

- Situs profil & dasbor log: https://hana.auraauvarose.my.id
- Kode situs: https://github.com/auraauvarose/hana-web

Situs menampilkan kemampuan bot, daftar perintah, cara pasang, statistik, dan log layanan secara langsung. Repo ini hanya berisi bot Discord-nya.

## Alur

- Kode di laptop → `git push`.
- VPS `/opt/ai-bot` menarik `origin/main` tiap 3 menit lewat `ai-bot-deploy.timer`, lalu restart `ai-discord-bot` kalau ada commit baru.
- Secret TIDAK masuk repo: `/etc/ai-bot.env` (token Discord, LLM API key), persona `/etc/ai-bot/persona.md`, state `/var/lib/ai-bot/`.

## Deploy pertama

Repo kosong dibuat di GitHub, lalu dari laptop:

    cd ~/hana-bot
    git remote add origin <url-repo>
    git push -u origin main

Di VPS:

    bash /opt/ai-bot/deploy/install-on-vps.sh <url-repo>

Setelah itu cukup push; VPS menyusul sendiri.

## Dev lokal

    python3 -m venv venv && . venv/bin/activate
    pip install -r requirements.txt

> Deploy otomatis: VPS cek `origin/main` tiap 3 menit.

## Musik & cookies YouTube

- Cookies Netscape opsional di `/opt/ai-bot/cookies.txt`, mode `600`, owner `aibot` (jangan commit).
- Path bisa diganti lewat `HANA_YTDLP_COOKIES`.
- yt-dlp butuh JS runtime untuk challenge YouTube: Deno di `/opt/ai-bot/bin/deno` (bisa diganti lewat `HANA_JS_RUNTIME`).
- Tanpa cookies/Deno, bot tetap memakai ytsp-api; cookies dipakai untuk fallback yt-dlp.
