#!/usr/bin/env python3
"""Reina — bot Discord pacar-yandere (Gemini).

Konfigurasi: /etc/ai-bot.env   Persona: /etc/ai-bot/persona.md   Inti: reina_core.py
"""
import asyncio
import base64
import io
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import random
import re
import subprocess
import uuid
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks

import reina_core as core
import tts_router

VOICE_STATE_PATH = os.environ.get("HANA_VOICE_STATE", "/var/lib/ai-bot/voice-aktif")
MUTE_PATH = "/var/lib/ai-bot/tts_mute"
EMOJI = ["🩷", "💞", "🥺", "😤", "💌", "🌸"]
GAYA_NAMA = {"tsundere": "Tsundere", "yandere": "Yandere", "deredere": "Deredere"}
BAHASA_NAMA = {"id": "Bahasa Indonesia", "en": "English"}
GAYA_KETERANGAN = {
    "tsundere": "prickly and aloof on the outside, but secretly caring. flusters when praised.",
    "yandere": "sweet and attentive, but possessive and quick to get jealous. anime-style dramatic.",
    "deredere": "cheerful, warm, innocent, and openly affectionate. easily happy, easily moved.",
}

URL_REPO = "https://github.com/auraauvarose/hana-bot"
HAPUS_PESAN = int(os.environ.get("HANA_HAPUS_PESAN", "300"))  # detik; 0 = jangan hapus
COOKIES_YT = os.environ.get("HANA_YTDLP_COOKIES", "/opt/ai-bot/cookies.txt")
JS_RUNTIME = os.environ.get("HANA_JS_RUNTIME", "/opt/ai-bot/bin/deno")


async def kirim_hapus(inter, teks, **kw):
    """followup.send() tidak punya delete_after; kirim lalu suruh hapus sendiri."""
    kw.pop("delete_after", None)
    pesan = await inter.followup.send(teks, wait=True, **kw)
    if HAPUS_PESAN:
        await pesan.delete(delay=HAPUS_PESAN)
    return pesan


def _opsi_ytdlp(opsi):
    """Pakai cookies + JS runtime kalau ada; bot-check butuh keduanya."""
    opsi = dict(opsi)
    if os.path.exists(COOKIES_YT):
        opsi["cookiefile"] = COOKIES_YT
    if os.path.exists(JS_RUNTIME):
        opsi["js_runtimes"] = {"deno": {"path": JS_RUNTIME}}
    # android_vr tidak mendukung cookies, sedangkan client default mendukung.
    if "cookiefile" in opsi and opsi.get("extractor_args", {}).get("youtube", {}).get("player_client") == ["android_vr"]:
        opsi.pop("extractor_args", None)
    return opsi
DESKRIPSI_DASAR = (
    "Hana — a Discord AI bot for chatting, answering questions, searching the internet, "
    "reading images, creating and editing documents, and replying with voice. "
    "Personality and AI model can be changed with /personality and /model. "
    "All settings (greeting channel & times, model, personality, voice) live in /setup. "
    "Type /help for the command list. Made by @aquaaqw"
)

WEB_BOT = "https://hana.auraauvarose.my.id/"
WEB_BASE = WEB_BOT.rstrip("/")
VOICE_REGION = "singapore"
INFO_BOT = (
    "\n\nFacts about you: your name is Hana, a Discord AI bot made by @aquaaqw. "
    f"Official website: {WEB_BOT}"
)
TOPIK_BOT = re.compile(
    r"\b(bot|hana|ai)(?:nya)?\b"
    r"|pen(?:ci|ti|i)pta|pembuat|creator|developer|dibuat (?:oleh|sama)|yang bikin|yang buat"
    r"|\b(web(?:site)?|situs|domain|repo|github|logo?)(?:nya)?\b"
    r"|siapa (kamu|ai|hana|bot)|kamu siapa"
    r"|who (?:are|is) (?:you|hana|the bot)|who (?:made|built|created) (?:you|hana|this)"
    r"|made by|built by|created by|your (?:name|creator|developer|website)",
    re.I,
)


def baca_versi():
    for path in ("/var/lib/ai-bot/version", "/opt/ai-bot/VERSION"):
        try:
            with open(path, encoding="utf-8") as fh:
                isi = fh.read().strip()
            if isi:
                return isi
        except OSError:
            continue
    return os.environ.get("AI_BOT_VERSION", "dev").strip() or "dev"


VERSI = baca_versi()


HARI = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
BULAN = ["January", "February", "March", "April", "May", "June", "July",
         "August", "September", "October", "November", "December"]
KAI = re.compile(
    r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]"
)


def rapikan_sapaan(teks):
    """Buang emoji, kaomoji, spasi dobel; potong kalau kepanjangan."""
    teks = KAI.sub("", teks)
    teks = re.sub(r"\([^)]*[^\x00-\x7F][^)]*\)", "", teks)
    teks = re.sub(r"\s+", " ", teks).strip()
    if len(teks) > 260:
        potong = teks[:260]
        titik = potong.rfind(". ")
        teks = potong[: titik + 1] if titik > 120 else potong.rstrip() + "."
    return teks


def susun_sapaan(label, instruksi, tanggal, sebelumnya="", bahasa="en"):
    """Prompt sapaan bebas: tema dipilih model sendiri, bukan daftar tetap."""
    label_en = "morning" if label == "pagi" else "evening"
    bahasa_teks = "Indonesian (Bahasa Indonesia)" if bahasa == "id" else "English"
    bagian = [
        f"{instruksi}.",
        f"Today is {tanggal}.",
        f"Pick your own angle for this {label_en} greeting: fresh, not cliché, and not always about gratitude. "
        "Do not tell the reader to be grateful. It can be about tiredness, hope, small everyday things, "
        "annoyance, humor, or anything that feels human, as long as it does not belittle anyone or do harm.",
        "If there are internet search results, use one relevant thing as a trigger; do not copy the news.",
        f"Write in {bahasa_teks}. Free style, warm, not preachy. Max two short sentences (200 characters).",
        "No emoji, no kaomoji, no dates or day names, do not mention that you are an AI or bot.",
    ]
    if sebelumnya:
        bagian.append(f'Do not copy the style or theme of the previous message: "{sebelumnya}"')
    return " ".join(bagian)


def pilih_kueri_sapaan(label, model, persona):
    """Model memilih sendiri bahan internet untuk sapaan; "" kalau gagal."""
    label_en = "morning" if label == "pagi" else "evening"
    try:
        kueri = core.ask_llm(
            [{"role": "user", "text": (
                f"For today's {label_en} greeting, pick one fresh topic from the internet "
                "(not a gratitude theme, not a cliché motto). "
                "Reply with only 2-5 search keywords, no quotes, no emoji, no explanation."
            )}],
            "everyone in the server",
            model=model, persona=persona, maks=160,
        )
    except Exception as exc:
        print(f"[!] sapa {label}: kueri web gagal: {type(exc).__name__}: {exc}", flush=True)
        return ""
    kueri = re.sub(r"[^\w\s-]", " ", KAI.sub("", kueri or ""))
    return " ".join(kueri.split())[:120]

def _ekstrak_audio(q):
    """Satu percobaan ekstraksi yt-dlp; error dilempar ke pemanggil."""
    import yt_dlp

    opsi = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "extractor_args": {"youtube": {"player_client": ["android_vr"]}},
    }
    with yt_dlp.YoutubeDL(_opsi_ytdlp(opsi)) as ydl:
        info = ydl.extract_info(q, download=False)
    if not info:
        raise ValueError("empty result")
    if info.get("entries"):
        info = info["entries"][0]
    url = info.get("url")
    if not url:
        for f in reversed(info.get("formats") or []):
            if f.get("acodec") not in (None, "none") and f.get("url"):
                url = f["url"]
                break
    if not url:
        raise ValueError("audio stream not found")
    return {
        "judul": info.get("title") or q,
        "url": url,
        "web": info.get("webpage_url") or "",
        "durasi": info.get("duration") or 0,
        "headers": info.get("http_headers") or {},
        "sumber": info.get("extractor_key") or info.get("extractor") or "yt-dlp",
        "thumb": info.get("thumbnail") or "",
    }


def _ekstrak_ytsp(vid, judul="", durasi=0):
    """Ambil audio official lewat ytsp-api (keyless, proxy audio)."""
    import json
    from urllib.request import Request, urlopen

    url = f"https://ytsp-api.pgwiz.cloud/stream/{vid}?quality=audio"
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=30) as res:
        info = json.load(res)
    proxy = info.get("proxy_url")
    if not proxy:
        raise ValueError("ytsp returned no audio proxy")
    detik = info.get("duration") or durasi or 0
    if isinstance(detik, str) and ":" in detik:
        bagian = [int(x) for x in detik.split(":") if x.isdigit()]
        detik = sum(n * 60 ** i for i, n in enumerate(reversed(bagian)))
    return {
        "judul": info.get("title") or judul or vid,
        "url": "https://ytsp-api.pgwiz.cloud" + proxy,
        "web": f"https://youtu.be/{vid}",
        "durasi": int(detik or 0),
        "headers": {},
        "sumber": "YouTube (ytsp)",
        "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
    }


def _ekstrak_soundcloud(q, batas=8):
    """Ambil hasil SoundCloud pertama yang bukan DRM (DRM bikin queue mati)."""
    import yt_dlp

    opsi = {
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
        "extract_flat": True,
        "skip_download": True,
        "playlistend": batas,
    }
    with yt_dlp.YoutubeDL(opsi) as ydl:
        info = ydl.extract_info(f"scsearch{batas}:{q}", download=False) or {}
    galat = None
    for entry in info.get("entries") or []:
        if not entry:
            continue
        url = entry.get("webpage_url") or entry.get("url")
        if not url:
            continue
        try:
            return _ekstrak_audio(url)
        except Exception as exc:
            galat = exc
    raise galat or ValueError("SoundCloud has no playable stream")


def _id_youtube(q):
    m = re.search(r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", q)
    return m.group(1) if m else ""


def _cari_video_ids(q, batas=5):
    """Cari beberapa kandidat videoId; hasil pertama bisa saja tidak tersedia."""
    import yt_dlp

    opsi = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(_opsi_ytdlp(opsi)) as ydl:
        info = ydl.extract_info(f"ytsearch{batas}:{q}", download=False)
    hasil = []
    for isi in info.get("entries") or []:
        if not isi or not isi.get("id"):
            continue
        hasil.append((isi["id"], isi.get("title") or q, isi.get("duration") or 0))
    return hasil


def _cosmicx(vid, judul="", durasi=0):
    """Ambil audio lewat api.cosmicx.fun (proxy YouTube, tahan Cloudflare)."""
    from curl_cffi import requests as creq

    os.makedirs("/tmp/hana_music", exist_ok=True)
    hdr = {"Origin": "https://music.cosmicx.fun", "Referer": "https://music.cosmicx.fun/"}
    sesi = creq.Session(impersonate="chrome")
    tiket = sesi.post(
        "https://api.cosmicx.fun/api/stream-ticket",
        json={"videoId": vid, "quality": "high"},
        headers=hdr,
        timeout=15,
    )
    tiket.raise_for_status()
    sid = (tiket.json() or {}).get("sid")
    if not sid:
        raise ValueError("empty cosmicx ticket")
    resp = sesi.get(f"https://api.cosmicx.fun/api/s/{sid}", headers=hdr, timeout=45)
    if resp.status_code != 200 or len(resp.content) < 20000:
        raise ValueError(f"cosmicx stream {resp.status_code} ({len(resp.content)} B)")
    path = f"/tmp/hana_music/{vid}.webm"
    with open(path, "wb") as f:
        f.write(resp.content)
    return {"judul": judul or vid, "url": path, "web": "https://music.cosmicx.fun/",
            "durasi": durasi, "headers": {},
            "sumber": "YouTube (cosmicx)", "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"}


def _judul_youtube(url):
    """Ambil judul video tanpa menyentuh stream (buat cadangan SoundCloud)."""
    import json
    import urllib.parse
    import urllib.request

    try:
        oembed = "https://www.youtube.com/oembed?" + urllib.parse.urlencode(
            {"url": url, "format": "json"}
        )
        with urllib.request.urlopen(oembed, timeout=8) as resp:
            return (json.load(resp).get("title") or "").strip()
    except Exception:
        return ""


_SPOTIFY_POLA = re.compile(r"open\.spotify\.com/(playlist|album|track)/([A-Za-z0-9]+)")


def _spotify_daftar(url):
    """Baca daftar track playlist/album Spotify dari halaman embed publik."""
    import json
    from curl_cffi import requests as creq

    m = _SPOTIFY_POLA.search(url)
    if not m:
        return []
    jenis, sid = m.group(1), m.group(2)
    try:
        html = creq.get(
            f"https://open.spotify.com/embed/{jenis}/{sid}",
            impersonate="chrome", timeout=20,
            headers={"Accept-Language": "en"},
        ).text
        mulai = html.find('"trackList":')
        if mulai < 0:
            return []
        tracks, _ = json.JSONDecoder().raw_decode(html, mulai + len('"trackList":'))
    except Exception as exc:
        print(f"[!] spotify {jenis} {sid}: {type(exc).__name__}: {exc}", flush=True)
        return []
    hasil = []
    for t in (tracks or [])[:100]:
        judul = (t.get("title") or "").strip()
        artis = (t.get("subtitle") or "").strip()
        if not judul:
            continue
        hasil.append({
            "judul": f"{judul} - {artis}" if artis else judul,
            "kueri": f"{judul} {artis}".strip(),
            "web": url,
            "durasi": 0,
            "preview": ((t.get("audioPreview") or {}).get("url") or ""),
            "belum": True,
        })
    return hasil


def _daftar_playlist(kueri):
    """Kembalikan daftar lagu kalau URL-nya playlist; selain itu []."""
    q = (kueri or "").strip()
    if "open.spotify.com/" in q:
        return _spotify_daftar(q)
    if not re.match(r"https?://", q, re.I):
        return []
    eksplisit = bool(re.search(r"[?&]list=|/playlist|/sets/|/album/", q, re.I))
    if not eksplisit:
        return []
    import yt_dlp

    opsi = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
        "noplaylist": False,
        "playlistend": 100,
    }
    try:
        with yt_dlp.YoutubeDL(opsi) as ydl:
            info = ydl.extract_info(q, download=False)
    except Exception as exc:
        print(f"[!] playlist {q[:60]}: {type(exc).__name__}: {exc}", flush=True)
        return []
    hasil = []
    for e in (info.get("entries") or [])[:100]:
        if not e:
            continue
        judul = (e.get("title") or "").strip()
        url = e.get("url") or e.get("webpage_url") or ""
        vid = e.get("id")
        if not str(url).startswith("http") and vid:
            url = f"https://www.youtube.com/watch?v={vid}"
        if not url and not judul:
            continue
        hasil.append({
            "judul": judul or url,
            "kueri": url or judul,
            "web": url,
            "durasi": e.get("duration") or 0,
            "belum": True,
        })
    return hasil


def _hapus_lokal(item):
    url = str((item or {}).get("url") or "")
    if url.startswith("/tmp/hana_music/"):
        try:
            os.remove(url)
        except OSError:
            pass


_JUDUL_SAMPAH = re.compile(
    r"\s*[\(\[](?:official|video|audio|lyric|mv|hd|4k|visualizer|topic)[^\)\]]*[\)\]]",
    re.I,
)


def _durasi_teks(detik):
    """Detik → m:ss / h:mm:ss; '?' kalau tidak diketahui."""
    try:
        detik = int(detik or 0)
    except (TypeError, ValueError):
        return "?"
    if detik <= 0:
        return "?"
    menit, sisa = divmod(detik, 60)
    jam, menit = divmod(menit, 60)
    return f"{jam}:{menit:02d}:{sisa:02d}" if jam else f"{menit}:{sisa:02d}"


def _rapikan_judul(judul):
    """Buang embel-embel Official Video/Audio biar kartu rapi."""
    judul = (judul or "").strip()
    return (_JUDUL_SAMPAH.sub("", judul).strip() or judul or "?")[:250]


def _kartu_lagu(item, judul="Now playing", posisi=0):
    """Kartu embed lagu: cover, durasi, sumber, peminta, posisi."""
    thumb = item.get("thumb") or ""
    emb = discord.Embed(title=_rapikan_judul(item.get("judul")), color=0xE8A0C8)
    if thumb:
        emb.set_thumbnail(url=thumb)
        emb.set_author(name=judul, icon_url=thumb)
    else:
        emb.set_author(name=judul)
    if item.get("web"):
        emb.url = item["web"]
    emb.add_field(name="Duration", value=_durasi_teks(item.get("durasi")), inline=True)
    emb.add_field(name="Source", value=item.get("sumber") or "?", inline=True)
    if item.get("oleh"):
        emb.add_field(name="Requested by", value=item["oleh"], inline=True)
    if posisi:
        emb.add_field(name="Queue position", value=str(posisi), inline=True)
    return emb


def _stop_musik(client, guild):
    """Kosongkan antrean + hentikan pemutaran (dipakai /stop dan tombol)."""
    data = getattr(client, "musik", {}).get(guild.id)
    if data:
        data["antrian"].clear()
        data["stop"] = True
        data["lagu_aktif"] = None
    vc = guild.voice_client
    if vc is not None and vc.is_playing():
        vc.stop()
    return data


def embed_list_model(daftar):
    """Kotak (embed) daftar model AI + status online/offline."""
    online = sum(1 for _, ok in daftar if ok)
    baris = [
        f"{'🟢 online' if ok else '🔴 offline'} — `{nama}`" for nama, ok in daftar
    ]
    emb = discord.Embed(
        title="Hana AI Models",
        description="\n".join(baris)[:4096],
        color=0x5865F2,
        timestamp=dt.datetime.now(dt.timezone.utc),
    )
    emb.set_footer(text=f"{online} online · {len(daftar) - online} offline · press Refresh to re-check")
    return emb


class TombolListModel(discord.ui.View):
    """Tombol Refresh di kartu /list-model (persistent, tetap jalan setelah restart)."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Refresh", emoji="🔄", style=discord.ButtonStyle.secondary,
                       custom_id="hana_list_model_refresh")
    async def refresh(self, inter, tombol):
        await inter.response.defer()
        try:
            daftar = await asyncio.wait_for(
                asyncio.to_thread(core.model_gateway_online), timeout=150
            )
        except Exception as exc:
            print(f"[!] list-model refresh gagal: {type(exc).__name__}: {exc}", flush=True)
            try:
                await inter.followup.send(
                    f"failed to refresh the model list: `{type(exc).__name__}: {exc}`", ephemeral=True
                )
            except discord.HTTPException:
                pass
            return
        await inter.edit_original_response(embed=embed_list_model(daftar), view=TombolListModel())


class TombolMusik(discord.ui.View):
    """Tombol lewati/stop di kartu now-playing (persistent, tetap jalan setelah restart)."""

    def __init__(self):
        super().__init__(timeout=None)

    @staticmethod
    def _di_voice(inter):
        """Hanya boleh dipakai orang yang duduk di voice channel yang sama."""
        vc = inter.guild.voice_client if inter.guild else None
        suara = getattr(getattr(inter.user, "voice", None), "channel", None)
        return bool(vc and vc.is_connected() and suara and suara.id == vc.channel.id)

    async def _cek(self, inter):
        if not self._di_voice(inter):
            await inter.response.send_message(
                "join the same voice channel first to use these buttons.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Skip", emoji="⏭️", style=discord.ButtonStyle.secondary,
                       custom_id="hana_musik_skip")
    async def lewati(self, inter, tombol):
        if not await self._cek(inter):
            return
        vc = inter.guild.voice_client
        if not vc.is_playing():
            await inter.response.send_message("Nothing is playing right now.", ephemeral=True)
            return
        vc.stop()
        await inter.response.send_message("Skipping to the next song.", ephemeral=True)

    @discord.ui.button(label="Stop", emoji="⏹️", style=discord.ButtonStyle.danger,
                       custom_id="hana_musik_stop")
    async def stop_tombol(self, inter, tombol):
        if not await self._cek(inter):
            return
        _stop_musik(inter.client, inter.guild)
        await inter.response.send_message("Music stopped.", ephemeral=True)


JAM_SAPAAN = [(5, 21), (6, 22), (7, 23), (7, 0), (8, 0), (9, 0)]
SUARA_NAMA = {
    "google-free": "Google Free (free)",
    "google-pro": "Google Pro (4 rotating APIs)",
    "elevenlabs": "ElevenLabs (3 rotating APIs)",
}
SUMBER_MUSIK = [
    ("auto", "Auto (YouTube first, then fallbacks)"),
    ("youtube", "YouTube (yt-dlp)"),
    ("ytsp", "YouTube (ytsp)"),
    ("cosmicx", "YouTube (cosmicx)"),
    ("soundcloud", "SoundCloud"),
    ("spotify", "Spotify (30s preview)"),
]


def kunci_guild(guild_id):
    """Kunci penyimpanan pengaturan per server."""
    return f"guild:{guild_id}"


def pengaturan_sapaan(con, guild):
    """(kanal, jam_pagi, jam_malam, nyala) untuk satu server."""
    kunci = kunci_guild(guild.id)
    try:
        kanal_id = int(core.get_pengaturan(con, f"{kunci}:kanal_sapaan", "0") or 0)
    except ValueError:
        kanal_id = 0
    return (
        guild.get_channel(kanal_id) if kanal_id else None,
        core.get_pengaturan(con, f"{kunci}:jam_pagi", "7"),
        core.get_pengaturan(con, f"{kunci}:jam_malam", "0"),
        core.get_pengaturan(con, f"{kunci}:sapaan", "on") == "on",
    )


def embed_setup(con, guild):
    """Ringkasan semua pengaturan server buat panel /setup."""
    kunci = kunci_guild(guild.id)
    kanal, jam_pagi, jam_malam, nyala = pengaturan_sapaan(con, guild)
    model = core.get_pilihan_model(con, kunci)
    gaya = core.get_pilihan_gaya(con, kunci)
    bahasa = core.get_pengaturan(con, f"{kunci}:bahasa", "id")
    return discord.Embed(
        title="Hana Settings",
        description=(
            f"**Greeting channel** · {kanal.mention if kanal else 'not set'}\n"
            f"**Greeting times** · {jam_pagi}:00 morning & {jam_malam}:00 night (WIB)\n"
            f"**Daily greetings** · {'on' if nyala else 'off'}\n"
            f"**AI model** · {model or 'gpt-6-luna (default)'}\n"
            f"**Personality** · {GAYA_NAMA.get(gaya, 'Tsundere')}\n"
            f"**Chat language** · {BAHASA_NAMA.get(bahasa, 'Bahasa Indonesia')}"
        ),
        color=0xE8A0C8,
    )


class MenuSuara(discord.ui.View):
    """Pilihan mesin suara (per member) + kembali ke panel utama."""

    def __init__(self, con, guild, user_id):
        super().__init__(timeout=900)
        self.con, self.guild = con, guild
        sekarang = core.get_pilihan_tts(con, user_id) or "google-free"
        pilih = discord.ui.Select(
            placeholder="Voice engine for your replies", custom_id="setup_suara", row=0,
            options=[
                discord.SelectOption(label=nama, value=kode, default=kode == sekarang)
                for kode, nama in SUARA_NAMA.items()
            ],
        )
        pilih.callback = self.simpan
        self.add_item(pilih)
        kembali = discord.ui.Button(label="Back", emoji="↩️", style=discord.ButtonStyle.secondary, row=1)
        kembali.callback = self.kembali
        self.add_item(kembali)

    async def simpan(self, interaction):
        core.set_pilihan_tts(self.con, interaction.user.id, interaction.data["values"][0])
        try:
            os.remove(MUTE_PATH)
        except OSError:
            pass
        await interaction.response.edit_message(embed=embed_setup(self.con, self.guild), view=MenuSetup(self.con, self.guild))

    async def kembali(self, interaction):
        await interaction.response.edit_message(embed=embed_setup(self.con, self.guild), view=MenuSetup(self.con, self.guild))


class MenuSetup(discord.ui.View):
    """Panel /setup: semua pengaturan server dalam satu pesan."""

    def __init__(self, con, guild):
        super().__init__(timeout=900)
        self.con, self.guild = con, guild
        kunci = kunci_guild(guild.id)
        sekarang_model = core.get_pilihan_model(con, kunci)
        sekarang_gaya = core.get_pilihan_gaya(con, kunci)
        _, jam_pagi, jam_malam, nyala = pengaturan_sapaan(con, guild)

        kanal = discord.ui.ChannelSelect(
            placeholder="Morning/night greeting channel", custom_id="setup_kanal",
            channel_types=[discord.ChannelType.text], row=0,
        )
        kanal.callback = self.simpan_kanal
        self.add_item(kanal)

        jam = discord.ui.Select(
            placeholder="Greeting times", custom_id="setup_jam", row=1,
            options=[
                discord.SelectOption(
                    label=f"{p:02d}:00 morning & {m:02d}:00 night (WIB)", value=f"{p}:{m}",
                    default=(str(p), str(m)) == (jam_pagi, jam_malam),
                )
                for p, m in JAM_SAPAAN
            ],
        )
        jam.callback = self.simpan_jam
        self.add_item(jam)

        model = discord.ui.Select(
            placeholder="AI model for this server", custom_id="setup_model", row=2,
            options=[
                discord.SelectOption(label=m, value=m, default=m == sekarang_model)
                for m in core.MODEL_TERSEDIA
            ],
        )
        model.callback = self.simpan_model
        self.add_item(model)

        gaya = discord.ui.Select(
            placeholder="Personality for this server", custom_id="setup_gaya", row=3,
            options=[
                discord.SelectOption(label=GAYA_NAMA[g], value=g, default=g == sekarang_gaya)
                for g in GAYA_NAMA
            ],
        )
        gaya.callback = self.simpan_gaya
        self.add_item(gaya)

        suara = discord.ui.Button(label="My voice", emoji="🗣️", style=discord.ButtonStyle.secondary, row=4)
        suara.callback = self.buka_suara
        self.add_item(suara)
        self.saklar = discord.ui.Button(
            label="Greetings: on" if nyala else "Greetings: off",
            emoji="🔔" if nyala else "🔕",
            style=discord.ButtonStyle.success if nyala else discord.ButtonStyle.secondary,
            row=4,
        )
        self.saklar.callback = self.toggle_sapaan
        self.add_item(self.saklar)
        tutup = discord.ui.Button(label="Close", emoji="✖️", style=discord.ButtonStyle.danger, row=4)
        tutup.callback = self.tutup
        self.add_item(tutup)

    async def _gambar_ulang(self, interaction):
        """Simpan sudah dilakukan; panel digambar ulang dengan pilihan baru."""
        await interaction.response.edit_message(
            embed=embed_setup(self.con, self.guild), view=MenuSetup(self.con, self.guild)
        )

    async def simpan_kanal(self, interaction):
        core.set_pengaturan(self.con, f"{kunci_guild(self.guild.id)}:kanal_sapaan", interaction.data["values"][0])
        await self._gambar_ulang(inter)

    async def simpan_jam(self, interaction):
        pagi, malam = interaction.data["values"][0].split(":")
        kunci = kunci_guild(self.guild.id)
        core.set_pengaturan(self.con, f"{kunci}:jam_pagi", pagi)
        core.set_pengaturan(self.con, f"{kunci}:jam_malam", malam)
        await self._gambar_ulang(inter)

    async def simpan_model(self, interaction):
        core.set_pilihan_model(self.con, kunci_guild(self.guild.id), interaction.data["values"][0])
        await self._gambar_ulang(inter)

    async def simpan_gaya(self, interaction):
        core.set_pilihan_gaya(self.con, kunci_guild(self.guild.id), interaction.data["values"][0])
        await self._gambar_ulang(inter)

    async def toggle_sapaan(self, interaction):
        kunci = kunci_guild(self.guild.id)
        hidup = core.get_pengaturan(self.con, f"{kunci}:sapaan", "on") == "on"
        if hidup and not pengaturan_sapaan(self.con, self.guild)[0]:
            await interaction.response.send_message("Set a greeting channel first.", ephemeral=True)
            return
        core.set_pengaturan(self.con, f"{kunci}:sapaan", "off" if hidup else "on")
        await self._gambar_ulang(inter)

    async def buka_suara(self, interaction):
        await interaction.response.edit_message(view=MenuSuara(self.con, self.guild, interaction.user.id))

    async def tutup(self, interaction):
        await interaction.response.edit_message(
            content="Panel closed. Reopen anytime with `/setup`.", embed=None, view=None
        )


_ACAK_KUERI = [
    "popular pop songs",
    "2000s pop hits",
    "top hits",
    "chill acoustic songs",
    "lofi chill beats",
    "90s popular music",
    "viral songs",
    "indie pop hits",
    "popular anime openings",
    "relaxing jazz music",
    "classic rock hits",
    "popular kpop songs",
    "relaxing piano music",
]


def _lagu_acak(diputar):
    """Pilih satu lagu acak dari hasil pencarian YouTube; None kalau gagal."""
    for _ in range(3):
        kueri = random.choice(_ACAK_KUERI)
        try:
            kandidat = _cari_video_ids(kueri, 15)
        except Exception as exc:
            print(f"[!] acak '{kueri}' gagal: {type(exc).__name__}: {exc}", flush=True)
            continue
        random.shuffle(kandidat)
        for vid, judul, durasi in kandidat:
            if vid in diputar or not (30 <= (durasi or 0) <= 900):
                continue
            diputar.add(vid)
            return {
                "judul": judul,
                "kueri": f"https://www.youtube.com/watch?v={vid}",
                "web": f"https://www.youtube.com/watch?v={vid}",
                "durasi": durasi,
                "belum": True,
                "_mode": "auto",
                "oleh": "auto",
            }
    return None


def _info_lagu(kueri, preview="", judul="", mode="auto"):
    """Cari stream audio; mode: auto/youtube/ytsp/cosmicx/soundcloud/spotify."""
    q = kueri.strip()
    vid = ""
    galat = None
    langsung = re.search(r"\.(?:mp3|m3u8|aac|ogg|opus|flac|webm)(?:\?|$)", q, re.I)
    if re.match(r"https?://", q, re.I) and langsung:
        return {
            "judul": q.rsplit("/", 1)[-1][:80] or q,
            "url": q,
            "web": q,
            "durasi": 0,
            "headers": {},
            "sumber": "Direct URL",
            "thumb": "",
        }
    if mode == "spotify":
        if preview:
            return {
                "judul": (judul or q) + " (30s)",
                "url": preview,
                "web": "",
                "durasi": 30,
                "headers": {},
                "sumber": "Spotify (30s preview)",
                "thumb": "",
            }
        raise ValueError("Spotify preview only covers Spotify playlists/albums; use Auto mode for other songs")

    if re.match(r"https?://", q, re.I) and not re.search(r"(youtube\.com|youtu\.be)/", q, re.I):
        try:
            return _ekstrak_audio(q)
        except Exception as exc:
            galat = exc
    else:
        if mode == "soundcloud":
            cari = _judul_youtube(q) if re.match(r"https?://", q, re.I) else q
            cari = re.sub(
                r"[\(\[]([^\)\]]*(?:official|video|audio|lyric|mv|hd)[^\)\]]*)[\)\]]",
                " ",
                cari,
                flags=re.I,
            ).strip()
            return _ekstrak_soundcloud(cari or q)
        vid = _id_youtube(q)
        if vid:
            judul = _judul_youtube(q) or judul
            kandidat = [(vid, judul, 0)]
        else:
            kandidat = []
        # Cadangan SoundCloud: cari pakai judul lagu (URL YouTube tidak berguna
        # buat scsearch). Jalankan paralel sejak awal karena di VPS YouTube
        # sering kena bot-check dan rantai 5 kandidat butuh ~80 detik.
        cari = judul if judul and not re.match(r"https?://", judul, re.I) else q
        cari = re.sub(
            r"[\(\[]([^\)\]]*(?:official|video|audio|lyric|mv|hd)[^\)\]]*)[\)\]]",
            " ",
            cari,
            flags=re.I,
        ).strip()
        eks = None
        tugas_sc = None
        if mode == "auto" and cari and not re.match(r"https?://", cari, re.I):
            eks = ThreadPoolExecutor(max_workers=1)
            tugas_sc = eks.submit(_ekstrak_soundcloud, cari)
        try:
            if not kandidat:
                kandidat = _cari_video_ids(q)
            if not kandidat:
                raise ValueError(f"no results for: {q[:80]}")
            # Coba beberapa hasil YouTube. Hasil #1 sering tidak tersedia/DRM;
            # yt-dlp dulu (paling cepat gagal), lalu SoundCloud yang sudah jalan
            # paralel, baru ytsp/cosmicx sebagai cadangan.
            for i, (vid, judul, durasi) in enumerate(kandidat):
                if mode in ("auto", "youtube"):
                    try:
                        return _ekstrak_audio(f"https://www.youtube.com/watch?v={vid}")
                    except Exception as exc:
                        galat = exc
                        print(f"[!] yt-dlp {vid} gagal: {type(exc).__name__}: {exc}", flush=True)
                if mode == "auto" and i == 0 and tugas_sc is not None:
                    try:
                        return tugas_sc.result(timeout=20)
                    except Exception as exc:
                        galat = exc
                        print(f"[!] {type(exc).__name__}: {exc}", flush=True)
                        tugas_sc = None
                if mode in ("auto", "ytsp"):
                    try:
                        return _ekstrak_ytsp(vid, judul, durasi)
                    except Exception as exc:
                        galat = exc
                        print(f"[!] ytsp {vid} gagal: {type(exc).__name__}: {exc}", flush=True)
                if mode in ("auto", "cosmicx"):
                    try:
                        return _cosmicx(vid, judul, durasi)
                    except Exception as exc:
                        galat = exc
                        print(f"[!] cosmicx {vid} gagal: {type(exc).__name__}: {exc}", flush=True)
        finally:
            if eks is not None:
                eks.shutdown(wait=False, cancel_futures=True)
    if mode == "auto" and preview:
        return {
            "judul": (judul or q) + " (30 dtk)",
            "url": preview,
            "web": "",
            "durasi": 30,
            "headers": {},
            "sumber": "Spotify (30s preview)",
            "thumb": "",
        }
    raise galat or ValueError("song not found")


def _opsi_ffmpeg(item):
    """Opsi input ffmpeg: reconnect + UA/Referer dari yt-dlp (hanya URL remote)."""
    if str(item.get("url") or "").startswith("/"):
        return ""
    h = item.get("headers") or {}
    ua = (h.get("User-Agent") or "Mozilla/5.0").replace('"', "")
    opsi = [
        "-reconnect 1",
        "-reconnect_streamed 1",
        "-reconnect_delay_max 5",
        "-vn",
        f'-user_agent "{ua}"',
    ]
    ref = (h.get("Referer") or "").replace('"', "")
    if ref:
        opsi.append(f'-headers "Referer: {ref}"')
    return " ".join(opsi)


def _kecilkan_video(path, batas=9_500_000):
    """Perkecil MP4 lewat ffmpeg kalau melebihi batas lampiran Discord (10 MB)."""
    if os.path.getsize(path) <= batas:
        return path
    kecil = path.replace(".mp4", "-kecil.mp4")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", path,
             "-vf", "scale=-2:720", "-crf", "32", "-preset", "veryfast", kecil],
            check=True, timeout=300,
        )
    except Exception as exc:
        print(f"[!] ffmpeg perkecil gagal: {type(exc).__name__}: {exc}", flush=True)
        return path
    if os.path.exists(kecil) and os.path.getsize(kecil) < os.path.getsize(path):
        return kecil
    return path


def cari_anggota(guild, nama):
    """Cocokkan username/display name (case-insensitive, boleh tanpa titik awal)."""
    target = nama.lower().lstrip("@")
    for m in guild.members:
        unik = (getattr(m, "name", "") or "").lower()
        tampil = (getattr(m, "display_name", "") or "").lower()
        if target in (unik, tampil) or target in (unik.lstrip("."), tampil.lstrip(".")):
            return m
    return None


class Reina(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        if core.ENV.get("MESSAGE_CONTENT", "0").strip() == "1":
            intents.message_content = True
        if core.ENV.get("MEMBERS_INTENT", "0").strip() == "1":
            intents.members = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.con = None
        self.chan_id = 0
        self.guild_synced = False
        self._reaksi_terakhir = {}
        self.musik = {}
        self.kanal_voice = {}

    async def setup_hook(self):
        self.con = core.db_init()
        core.pilihan_tts_init(self.con)
        core.pilihan_gaya_init(self.con)
        core.pilihan_model_init(self.con)
        core.pengaturan_init(self.con)
        self.add_view(TombolMusik())  # tombol skip/stop tetap hidup setelah restart
        self.add_view(TombolListModel())  # tombol Refresh di /list-model

        @self.tree.command(name="ask", description="Ask Hana anything")
        @app_commands.describe(question="What you want to ask or talk about")
        async def tanya(inter: discord.Interaction, question: str):
            await inter.response.defer(thinking=True)
            nama = getattr(inter.user, "display_name", inter.user.name)
            await self.jawab(inter.channel, inter.user.id, nama, question, inter=inter)

        @self.tree.command(name="draw", description="Ask Hana to draw something")
        @app_commands.describe(prompt="What to draw")
        async def gambar(inter: discord.Interaction, prompt: str):
            await inter.response.defer(thinking=True)
            nama = getattr(inter.user, "display_name", inter.user.name)
            await self.jawab(inter.channel, inter.user.id, nama, f"draw {prompt}", inter=inter)

        @self.tree.command(name="type-voice", description="Choose Hana's voice engine")
        @app_commands.describe(pilihan="Voice engine used to reply to your messages")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name="Google Free (free)", value="google-free"),
            app_commands.Choice(name="Google Pro (4 rotating APIs)", value="google-pro"),
            app_commands.Choice(name="ElevenLabs (3 rotating APIs)", value="elevenlabs"),
        ])
        async def type_voice(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            core.set_pilihan_tts(self.con, inter.user.id, pilihan.value)
            try:
                os.remove(MUTE_PATH)
            except OSError:
                pass
            await inter.response.send_message(
                f"Okay, from now on my voice uses **{pilihan.name}**. "
                "This choice sticks until you change it."
            )

        @self.tree.command(name="stop-voice", description="Turn off Hana's voice for you")
        async def stop_voice(inter: discord.Interaction):
            core.set_pilihan_tts(self.con, inter.user.id, "off")
            try:
                open(MUTE_PATH, "w").write("off")
            except OSError as exc:
                print(f"[!] gagal tulis mute: {exc}", flush=True)
            await inter.response.send_message(
                "Okay, voice is now off for everyone. Text replies still work. "
                "Use /type-voice to turn it back on."
            )

        @self.tree.command(name="personality", description="Choose Hana's personality for this server")
        @app_commands.describe(pilihan="Personality Hana uses when replying to anyone in this server")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name="Tsundere — prickly outside, caring inside", value="tsundere"),
            app_commands.Choice(name="Yandere — sweet, possessive, dramatic", value="yandere"),
            app_commands.Choice(name="Deredere — cheerful, warm, full of affection", value="deredere"),
        ])
        async def kepribadian(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            kunci = self.kunci_gaya(inter)
            if not kunci:
                await inter.response.send_message("This command only works inside a server.", ephemeral=True)
                return
            core.set_pilihan_gaya(self.con, kunci, pilihan.value)
            await inter.response.send_message(
                f"Okay, from now on my personality on this server is **{GAYA_NAMA[pilihan.value]}** "
                "and it applies to every member.\n"
                f"> {GAYA_KETERANGAN[pilihan.value]}\n"
                "This sticks until someone changes it with /personality."
            )

        @self.tree.command(name="chat-bahasa", description="Choose Hana's reply language for this server")
        @app_commands.describe(pilihan="Language Hana uses when replying to anyone in this server")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name="Bahasa Indonesia", value="id"),
            app_commands.Choice(name="English", value="en"),
        ])
        async def chat_bahasa(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            kunci = self.kunci_gaya(inter)
            if not kunci:
                await inter.response.send_message("This command only works inside a server.", ephemeral=True)
                return
            core.set_pengaturan(self.con, f"{kunci}:bahasa", pilihan.value)
            await inter.response.send_message(
                f"Okay, from now on I reply in **{BAHASA_NAMA[pilihan.value]}** on this server, "
                "including daily greetings.\n"
                "This sticks until changed with /chat-bahasa."
            )

        @self.tree.command(name="model", description="Choose Hana's brain model for this server")
        @app_commands.describe(pilihan="Model Hana uses when replying to anyone in this server")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name=m, value=m)
            for m in core.MODEL_TERSEDIA
        ])
        async def model(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            kunci = self.kunci_gaya(inter)
            if not kunci:
                await inter.response.send_message("This command only works inside a server.", ephemeral=True)
                return
            core.set_pilihan_model(self.con, kunci, pilihan.value)
            await inter.response.send_message(
                f"Okay, from now on I use **{pilihan.value}** "
                "for all replies on this server.\n"
                "This sticks until changed with /model."
            )

        @self.tree.command(name="model-image", description="Choose Hana's image model for this server")
        @app_commands.describe(pilihan="Model Hana uses when making images on this server")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name="Current model", value="sekarang"),
            *[app_commands.Choice(name=m, value=m) for m in core.MODEL_GAMBAR_TERSEDIA],
        ])
        async def model_image(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            kunci = self.kunci_gaya(inter)
            if not kunci:
                await inter.response.send_message("This command only works inside a server.", ephemeral=True)
                return
            nilai = "" if pilihan.value == "sekarang" else pilihan.value
            core.set_pengaturan(self.con, f"{kunci}:model_gambar", nilai)
            nama = nilai or "current model (default)"
            await inter.response.send_message(
                f"Okay, from now on my images use **{nama}** "
                "for this server.\n"
                "This sticks until changed with /model-image."
            )

        @self.tree.command(name="list-model", description="List all Hana AI models + online/offline status")
        async def list_model(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            await self._kirim_list_model(inter)

        @self.tree.command(name="setup", description="Configure Hana: greeting channel & times, model, personality, voice")
        @app_commands.guild_only()
        @app_commands.default_permissions(manage_guild=True)
        async def setup_cmd(inter: discord.Interaction):
            await inter.response.send_message(
                embed=embed_setup(self.con, inter.guild),
                view=MenuSetup(self.con, inter.guild),
                ephemeral=True,
            )

        @self.tree.command(name="join", description="Hana joins your voice channel")
        @app_commands.guild_only()
        async def join_cmd(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            try:
                _, channel = await self._voice(inter)
            except Exception as exc:
                await inter.followup.send(f"Failed to join voice: `{exc}`", ephemeral=True)
                return
            await kirim_hapus(inter, f"Joined {channel.mention}. Use `/play` for music.")

        @self.tree.command(name="volume", description="Set Hana's music volume on this server (percent)")
        @app_commands.describe(persen="Volume 0-100, default 100")
        @app_commands.guild_only()
        async def volume_cmd(inter: discord.Interaction, persen: app_commands.Range[int, 0, 100]):
            core.set_pengaturan(self.con, f"{kunci_guild(inter.guild.id)}:volume", persen)
            vc = inter.guild.voice_client
            if vc and isinstance(vc.source, discord.PCMVolumeTransformer):
                vc.source.volume = persen / 100
            await inter.response.send_message(
                f"Volume set to **{persen}%** for this server.\n"
                "This sticks until changed with /volume."
            )

        @self.tree.command(name="music-source", description="Choose the music source for /play on this server")
        @app_commands.describe(pilihan="Source Hana uses when searching for songs")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name=label, value=val) for val, label in SUMBER_MUSIK
        ])
        @app_commands.guild_only()
        async def sumber_music(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            core.set_pengaturan(self.con, f"{kunci_guild(inter.guild.id)}:sumber_music", pilihan.value)
            await inter.response.send_message(
                f"Okay, from now on music on this server uses **{pilihan.name}**.\n"
                "This sticks until changed with /music-source."
            )

        @self.tree.command(name="play", description="Play music/playlist: title, YouTube/Spotify/SoundCloud link")
        @app_commands.describe(query="Song title or link (type 'auto' for nonstop random radio)")
        @app_commands.guild_only()
        async def play_cmd(inter: discord.Interaction, query: str):
            await inter.response.defer(thinking=True)
            try:
                await asyncio.wait_for(self._voice(inter), timeout=60)
            except Exception as exc:
                await inter.followup.send(f"Failed to join voice: `{exc}`", ephemeral=True)
                return
            data = self.musik.setdefault(
                inter.guild.id,
                {"antrian": [], "tugas": None, "kanal": inter.channel, "sekarang": None,
                 "stop": False, "otomatis": False},
            )
            data["kanal"] = inter.channel
            data["stop"] = False
            if query.strip().lower() in ("otomatis", "auto"):
                data["otomatis"] = True
                if data.get("tugas") is None or data["tugas"].done():
                    data["tugas"] = asyncio.create_task(self._putar_antrian(inter.guild))
                await kirim_hapus(
                    inter, "**auto** mode is on — random songs play nonstop until `/stop`."
                )
                return
            data["otomatis"] = False
            try:
                items = await asyncio.wait_for(
                    self._cari_lagu(query, self.sumber_musik(inter.guild.id)), timeout=90
                )
            except Exception as exc:
                await inter.followup.send(f"Failed to find song: `{type(exc).__name__}: {exc}`", ephemeral=True)
                return
            if not items:
                await inter.followup.send("Song not found.", ephemeral=True)
                return
            nama = getattr(inter.user, "display_name", inter.user.name)
            for it in items:
                it["oleh"] = nama
            if len(items) > 1:
                # Playlist jangan diputar urut nomor; acak sejak masuk antrean.
                random.shuffle(items)
            data["antrian"].extend(items)
            self._siapkan_berikutnya(data)
            if len(items) > 1:
                await kirim_hapus(
                    inter, None, embed=_kartu_lagu(items[0], f"Playlist queued (shuffled) · {len(items)} songs")
                )
            else:
                await kirim_hapus(
                    inter, None, embed=_kartu_lagu(items[0], "Added to queue", len(data["antrian"]))
                )
            if data.get("tugas") is None or data["tugas"].done():
                data["tugas"] = asyncio.create_task(self._putar_antrian(inter.guild))

        @self.tree.command(name="skip", description="Skip the current song")
        @app_commands.guild_only()
        async def skip_cmd(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            vc = inter.guild.voice_client
            if vc is None or not vc.is_playing():
                await inter.followup.send("Nothing is playing right now.", ephemeral=True)
                return
            vc.stop()
            await kirim_hapus(inter, "Skipping to the next song.")

        @self.tree.command(name="shuffle", description="Shuffle the music queue")
        @app_commands.guild_only()
        async def acak_cmd(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            data = self.musik.get(inter.guild.id)
            if not data or len(data["antrian"]) < 2:
                await inter.followup.send("Not enough songs in the queue to shuffle.", ephemeral=True)
                return
            random.shuffle(data["antrian"])
            await kirim_hapus(inter, f"Queue shuffled: **{len(data['antrian'])}** songs.")

        @self.tree.command(name="stop", description="Stop music and clear the queue")
        @app_commands.guild_only()
        async def stop_cmd(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            _stop_musik(self, inter.guild)
            await kirim_hapus(inter, "Music stopped.")

        @self.tree.command(name="leave", description="Hana leaves the voice channel")
        @app_commands.guild_only()
        async def leave_cmd(inter: discord.Interaction):
            await inter.response.defer(thinking=True)
            self.kanal_voice.pop(inter.guild.id, None)
            data = self.musik.pop(inter.guild.id, None)
            if data:
                data["antrian"].clear()
                data["stop"] = True
            vc = inter.guild.voice_client
            if vc is None:
                await inter.followup.send("I'm not in a voice channel.", ephemeral=True)
                return
            if vc.is_playing():
                vc.stop()
            await vc.disconnect()
            await kirim_hapus(inter, "Left the voice channel.")

        @self.tree.command(name="help", description="List Hana's commands")
        async def help_cmd(inter: discord.Interaction):
            await inter.response.send_message(
                "**Hana Commands**\n"
                "`/setup` — configure everything: greeting channel & times, model, personality, voice\n"
                "`/ask` — ask anything\n"
                "`/draw` — ask for an image\n"
                "`/personality` — change the personality for this server\n"
                "`/chat-bahasa` — choose Hana's reply language for this server (Indonesian or English)\n"
                "`/model` — pick the AI brain for this server\n"
                "`/model-image` — pick the image model for this server\n"
                "`/list-model` — list all models + online/offline status\n"
                "`/type-voice` — choose the voice engine\n"
                "`/stop-voice` — turn voice off\n"
                "`/join` — join your voice channel\n"
                "`/play` — play music/playlist; use `auto` for nonstop random radio\n"
                "`/volume` — set music volume in percent (default 100)\n"
                "`/music-source` — choose the music source for /play (auto or manual)\n"
                "`/shuffle` — shuffle the music queue\n"
                "`/skip` — skip the song\n"
                "`/stop` — stop the music\n"
                "`/leave` — leave voice\n"
                "`/help` — this command list\n\n"
                "Outside slash commands: mention Hana to chat, send/reply with a document "
                "to edit it, or add an emoji reaction to her message so she replies again.\n"
                "Made by @aquaaqw",
                ephemeral=True,
            )

        @self.tree.error
        async def on_tree_error(inter: discord.Interaction, error: app_commands.AppCommandError):
            print(f"[!] slash error {getattr(inter.command, 'name', '?')}: "
                  f"{type(error).__name__}: {error}", flush=True)
            pesan = f"An error occurred in Hana: `{type(error).__name__}: {error}`"
            try:
                if inter.response.is_done():
                    await inter.followup.send(pesan, ephemeral=True)
                else:
                    await inter.response.send_message(pesan, ephemeral=True)
            except Exception as exc:
                print(f"[!] gagal lapor error slash: {type(exc).__name__}", flush=True)

        await self.sync_kalau_berubah()
        self.pagi.start()
        self.malam.start()
        self.jaga_voice.start()
        print("[+] watchdog voice aktif (cek tiap 20 detik)", flush=True)

    async def on_ready(self):
        print(f"[+] login sebagai {self.user} (id {self.user.id})", flush=True)
        await self.pasang_status()
        await self.update_deskripsi()
        if not self.cek_sehat.is_running():
            self.cek_sehat.start()
        cmds = [c.name for c in self.tree.get_commands()]
        print(f"[+] slash command tersinkron: {cmds}", flush=True)
        self.chan_id = int(core.ENV.get("CLING_CHANNEL_ID", "0") or 0)
        if not self.chan_id:
            for guild in self.guilds:
                for ch in guild.text_channels:
                    if ch.permissions_for(guild.me).send_messages:
                        self.chan_id = ch.id
                        print(f"[+] channel inisiatif otomatis: #{ch.name} ({ch.id})", flush=True)
                        break
                if self.chan_id:
                    break
        print(f"[+] channel inisiatif: {self.chan_id or 'belum ada'}", flush=True)
        if not self.guild_synced and self.guilds:
            for guild in self.guilds:
                try:
                    # Cukup command global. Salinan guild bikin menu slash dobel di Discord,
                    # jadi daftar guild dikosongkan lalu sync(empty).
                    self.tree.clear_commands(guild=guild)
                    hasil = await self.tree.sync(guild=guild)
                    print(
                        f"[+] slash command guild dibersihkan (pakai global): {guild.name} ({guild.id}) "
                        f"-> {[c.name for c in hasil]}",
                        flush=True,
                    )
                except discord.HTTPException as exc:
                    print(f"[!] sync guild {guild.id} gagal: {exc}", flush=True)
            self.guild_synced = True

    async def pasang_status(self, sehat=True):
        """Pasang activity Competing; saat gangguan tampil offline."""
        if sehat:
            aktivitas = discord.Activity(
                type=discord.ActivityType.competing,
                name="Hana AI",
                details=f"version {VERSI}",
                state="active • " + URL_REPO,
            )
            await self.change_presence(status=discord.Status.online, activity=aktivitas)
        else:
            aktivitas = discord.Activity(
                type=discord.ActivityType.competing,
                name="Hana AI",
                details=f"version {VERSI}",
                state="service issues • " + URL_REPO,
            )
            await self.change_presence(status=discord.Status.invisible, activity=aktivitas)
        self._sehat = sehat

    async def llm_sehat(self):
        """Cek router LLM masih menjawab; False berarti bot sedang bermasalah."""
        base = core.ENV.get("LLM_BASE", "").rstrip("/")
        if not base:
            return True
        key = core.ENV.get("LLM_API_KEY", "").strip()
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as sesi:
                async with sesi.get(
                    base + "/models",
                    headers={"Authorization": f"Bearer {key}"},
                ) as resp:
                    return resp.status < 500
        except Exception:
            return False

    @tasks.loop(minutes=3)
    async def cek_sehat(self):
        sehat = await self.llm_sehat()
        if sehat != getattr(self, "_sehat", None):
            try:
                await self.pasang_status(sehat)
            except discord.HTTPException:
                pass
            print(f"[=] status bot: {'online' if sehat else 'offline'}", flush=True)

    @cek_sehat.before_loop
    async def sebelum_cek_sehat(self):
        await self.wait_until_ready()

    async def update_deskripsi(self):
        """Tulis versi terbaru ke deskripsi profil aplikasi."""
        token = core.ENV.get("DISCORD_BOT_TOKEN", "").strip()
        if not token:
            return
        teks = f"{DESKRIPSI_DASAR} Versi {VERSI}."[:400]
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as sesi:
                await sesi.patch(
                    "https://discord.com/api/v10/applications/@me",
                    headers={"Authorization": f"Bot {token}"},
                    json={"description": teks},
                )
        except Exception as exc:
            print(f"[!] update deskripsi gagal: {type(exc).__name__}: {exc}", flush=True)

    async def sync_kalau_berubah(self):
        """Daftarkan slash command global hanya kalau daftarnya berubah.

        Sinkron berulang membuat Discord menolak dengan "This command is outdated".
        """
        nama = sorted(c.name for c in self.tree.get_commands())
        sig = "|".join(
            f"{c.name}:" + ",".join(
                f"{o.name}=" + "/".join(str(ch.value) for ch in (getattr(o, "choices", None) or []))
                for o in (getattr(c, "parameters", None) or getattr(c, "options", None) or [])
            )
            for c in self.tree.get_commands()
        )
        path = "/var/lib/ai-bot/cmds.sig"
        try:
            with open(path, encoding="utf-8") as fh:
                if fh.read().strip() == sig:
                    print(f"[=] slash command tidak berubah: {nama}", flush=True)
                    return
        except FileNotFoundError:
            pass
        await self.tree.sync()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(sig)
        print(f"[+] slash command didaftarkan: {nama}", flush=True)

    async def baca_gambar(self, message):
        """Kumpulkan gambar dari pesan (dan pesan yang dibalas) jadi data-URL."""
        sumber = list(message.attachments or [])
        acuan_id = getattr(getattr(message, "reference", None), "message_id", None)
        if acuan_id:
            try:
                acuan = await message.channel.fetch_message(acuan_id)
                sumber.extend(acuan.attachments or [])
            except Exception as exc:
                print(f"[!] gagal ambil pesan acuan: {exc}", flush=True)
        hasil = []
        for a in sumber[:3]:
            if not (a.content_type or "").startswith("image/") or a.size > 6_000_000:
                continue
            try:
                hasil.append("data:%s;base64,%s" % (
                    a.content_type, base64.b64encode(await a.read()).decode()))
            except Exception as exc:
                print(f"[!] gagal unduh gambar: {exc}", flush=True)
        if hasil:
            print(f"[~] gambar dilampirkan: {len(hasil)}", flush=True)
        return hasil

    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        if core.ENV.get("MESSAGE_CONTENT", "0").strip() != "1":
            return
        core.catat_aktif(
            self.con, message.author.id,
            getattr(message.author, "display_name", message.author.name),
        )
        if self.user not in message.mentions:
            return
        teks = (
            message.content.replace(f"<@{self.user.id}>", "")
            .replace(f"<@!{self.user.id}>", "")
            .strip()
        )
        nama = getattr(message.author, "display_name", message.author.name)
        dok = await self.baca_dokumen(message)
        if dok:
            await self.jawab_dokumen(message.channel, message.author.id, nama, teks, dok)
            return
        teks = teks or "hmm?"
        if self.minta_dokumen(teks):
            await self.buat_dokumen(message.channel, message.author.id, nama, teks)
            return
        gambar = await self.baca_gambar(message)
        async with message.channel.typing():
            await self.jawab(message.channel, message.author.id, nama, teks, gambar=gambar)

    async def baca_dokumen(self, message):
        """Ambil satu lampiran dokumen dari pesan (atau pesan yang dibalas), lalu ekstrak teksnya."""
        sumber = list(message.attachments or [])
        acuan_id = getattr(getattr(message, "reference", None), "message_id", None)
        if acuan_id:
            try:
                acuan = await message.channel.fetch_message(acuan_id)
                sumber.extend(acuan.attachments or [])
            except Exception as exc:
                print(f"[!] gagal ambil dokumen acuan: {exc}", flush=True)
        for a in sumber[:2]:
            ext = os.path.splitext(a.filename or "")[1].lower()
            if ext not in (".docx", ".txt", ".md", ".csv") or a.size > 15_000_000:
                continue
            try:
                data = await a.read()
                path = f"/tmp/hana-dok-{uuid.uuid4().hex[:8]}{ext}"
                with open(path, "wb") as fh:
                    fh.write(data)
                if ext == ".docx":
                    from docx import Document
                    d = Document(path)
                    bagian = [p.text for p in d.paragraphs]
                    for t in d.tables:
                        for baris in t.rows:
                            bagian.append(" | ".join(c.text for c in baris.cells))
                    teks = "\n".join(bagian)
                else:
                    teks = data.decode("utf-8", "replace")
                print(f"[~] dokumen dibaca: {a.filename} ({len(teks)} karakter)", flush=True)
                return {"nama": os.path.basename(a.filename), "ext": ext, "path": path, "teks": teks}
            except Exception as exc:
                print(f"[!] gagal baca dokumen {a.filename}: {type(exc).__name__}: {exc}", flush=True)
        return None

    def minta_dokumen(self, teks):
        """Deteksi permintaan membuat dokumen baru tanpa lampiran."""
        t = teks.lower()
        return bool(
            re.search(r"\b(dokumen|docx?|file doc|file word|word|microsoft word|makalah|laporan|surat"
                      r"|document|doc file|word file|essay|report|letter)\b", t)
            and re.search(r"\b(buat|buatkan|tulis|susun|generate|bikin|make|create|write|draft|build)\b", t)
        )

    def tulis_dokumen(self, nama, ext, teks, isi, sumber_path=None):
        """Tulis hasil edit ke file baru; pertahankan paragraf asli bila jumlahnya cocok."""
        from docx import Document
        paragraf = [p.strip() for p in isi.split("\n\n") if p.strip()]
        dasar = os.path.splitext(nama or "document")[0].replace("/", "-") or "document"
        if ext == ".docx" and sumber_path:
            d = Document(sumber_path)
            asli = [p for p in d.paragraphs if p.text.strip()]
            if len(asli) == len(paragraf):
                for p, baru in zip(asli, paragraf):
                    p.text = baru
                out = f"/tmp/{dasar}-revised.docx"
                d.save(out)
                return out
        if ext in (".txt", ".md", ".csv"):
            out = f"/tmp/{dasar}-revised{ext}"
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(isi)
            return out
        d = Document()
        for baris in paragraf:
            d.add_paragraph(baris)
        out = f"/tmp/{dasar}-revised.docx"
        d.save(out)
        return out

    async def jawab_dokumen(self, channel, user_id, nama, teks, dok):
        """Edit dokumen kiriman user, balas dengan file hasil."""
        permintaan = teks or "clean up and edit this document"
        prompt = (
            f"{nama} sent a document named '{dok['nama']}'. Its content:\n"
            f"<<<DOCUMENT\n{dok['teks'][:14000]}\nDOCUMENT>>>\n\n"
            f"Request from {nama}: {permintaan}\n\n"
            "Write the ENTIRE document after editing. Reply with only the final document text, "
            "no explanations, no markdown fences, no opening sentence. "
            "Write in the document's own language. Separate paragraphs with one blank line."
        )
        core.ingat(self.con, user_id, nama, "user", f"[dokumen {dok['nama']}] {permintaan}")
        async with channel.typing():
            hasil = await asyncio.to_thread(
                core.ask_llm,
                [{"role": "user", "text": prompt}], nama,
                model=self.model_server(channel),
                persona=self.persona_server(channel),
                maks=4000,
            )
        if not hasil:
            await channel.send("Sorry, I couldn't read that document. Try sending it again?")
            return
        hasil = hasil.strip().strip("`").strip()
        if hasil.lower().startswith("markdown"):
            hasil = hasil[8:].strip()
        out = self.tulis_dokumen(dok["nama"], dok["ext"], dok["teks"], hasil, dok["path"])
        core.ingat(self.con, user_id, nama, "model", f"(mengirim dokumen: {os.path.basename(out)})")
        await channel.send(
            content=f"Here's your edited document, {nama}.",
            file=discord.File(out, filename=os.path.basename(out)),
        )

    async def buat_dokumen(self, channel, user_id, nama, teks):
        """Buat dokumen baru dari instruksi teks."""
        prompt = (
            f"{nama} asked for a document: {teks}\n\n"
            "Write the full document (title on the first line, then the content). "
            "Reply with only the final document text, no explanations, no markdown fences. "
            "Write in English unless the request names another language. "
            "Separate paragraphs with one blank line."
        )
        core.ingat(self.con, user_id, nama, "user", teks)
        async with channel.typing():
            hasil = await asyncio.to_thread(
                core.ask_llm,
                [{"role": "user", "text": prompt}], nama,
                model=self.model_server(channel),
                persona=self.persona_server(channel),
                maks=4000,
            )
        if not hasil:
            await channel.send("Sorry, I couldn't create the document. Try again?")
            return
        hasil = hasil.strip().strip("`").strip()
        if hasil.lower().startswith("markdown"):
            hasil = hasil[8:].strip()
        out = self.tulis_dokumen("document.docx", ".docx", "", hasil)
        core.ingat(self.con, user_id, nama, "model", f"(mengirim dokumen: {os.path.basename(out)})")
        await channel.send(
            content=f"Here's the document you asked for, {nama}.",
            file=discord.File(out, filename=os.path.basename(out)),
        )

    async def kirim_suara(self, kirim, teks, user_id=None):
        """Kirim balasan sebagai catatan suara, sesuai mesin yang dipilih user."""
        if core.ENV.get("TTS_AKTIF", "1").strip() != "1":
            return
        if len(teks) > 400 or "```" in teks:
            return
        if os.path.exists(MUTE_PATH):
            print("[~] suara dilewati: mute global aktif", flush=True)
            return
        if not user_id:
            print("[~] suara dilewati: user_id kosong", flush=True)
            return
        mesin = core.get_pilihan_tts(self.con, user_id) or core.ENV.get(
            "TTS_ENGINE_DEFAULT", "google-free"
        )
        print(f"[~] suara: user={user_id} mesin={mesin} len={len(teks)}", flush=True)
        if mesin == "off":
            print(f"[~] suara dilewati: {user_id} pilih off", flush=True)
            return
        path, dipakai = None, None
        try:
            path, dipakai = await asyncio.to_thread(tts_router.buat, mesin, teks)
        except Exception as exc:
            print(f"[!] tts {mesin} gagal total: {type(exc).__name__}: {exc}", flush=True)
        if path:
            try:
                await kirim(file=discord.File(path, filename=os.path.basename(path)))
                return
            except Exception as exc:
                print(f"[!] kirim suara gagal: {type(exc).__name__}: {exc}", flush=True)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        print(f"[!] suara {mesin} kosong, pakai edge-tts", flush=True)
        try:
            import edge_tts
        except ImportError:
            return
        path = f"/tmp/reina-{uuid.uuid4().hex}.mp3"
        try:
            await edge_tts.Communicate(
                teks, core.ENV.get("EDGE_VOICE", "en-US-AriaNeural")
            ).save(path)
            await kirim(file=discord.File(path, filename="reina.mp3"))
        except Exception as exc:
            print(f"[!] suara gagal: {type(exc).__name__}: {exc}", flush=True)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    async def _kirim_list_model(self, inter):
        """Daftar semua model gateway + status online/offline. Publik, dilihat semua member."""
        try:
            daftar = await asyncio.wait_for(
                asyncio.to_thread(core.model_gateway_online), timeout=150
            )
        except Exception as exc:
            print(f"[!] list-model gagal: {type(exc).__name__}: {exc}", flush=True)
            await inter.followup.send(f"Failed to check the model list: `{type(exc).__name__}: {exc}`")
            return
        await inter.followup.send(embed=embed_list_model(daftar), view=TombolListModel())

    def kunci_gaya(self, sasaran):
        """Kunci penyimpanan kepribadian: satu nilai per server, bukan per member."""
        gid = getattr(sasaran, "guild_id", None) or getattr(getattr(sasaran, "guild", None), "id", None)
        return f"guild:{gid}" if gid else None

    def model_server(self, sasaran):
        pilihan = core.get_pilihan_model(self.con, self.kunci_gaya(sasaran))
        if pilihan == "qwen3.8-flash-abliterated":
            pilihan = "qwen4-35b-abliterated"
        return pilihan if pilihan in core.MODEL_TERSEDIA else None

    def model_gambar_server(self, sasaran):
        pilihan = core.get_pengaturan(self.con, f"{self.kunci_gaya(sasaran)}:model_gambar", "")
        return pilihan if pilihan in core.MODEL_GAMBAR_TERSEDIA else None

    def persona_server(self, sasaran):
        return core.load_gaya(core.get_pilihan_gaya(self.con, self.kunci_gaya(sasaran)))

    def bahasa_server(self, sasaran):
        pilihan = core.get_pengaturan(self.con, f"{self.kunci_gaya(sasaran)}:bahasa", "id")
        return pilihan if pilihan in BAHASA_NAMA else "id"

    async def _voice(self, inter):
        """Pastikan Hana masuk voice channel yang sama dengan pemanggil."""
        channel = getattr(getattr(inter.user, "voice", None), "channel", None)
        if channel is None:
            raise ValueError("You're not in a voice channel yet")
        if getattr(channel, "rtc_region", None) != VOICE_REGION:
            try:
                await channel.edit(rtc_region=VOICE_REGION)
            except discord.HTTPException as exc:
                print(f"[!] region voice {VOICE_REGION} gagal diset: HTTP {exc.status}", flush=True)
        vc = inter.guild.voice_client
        if vc is not None and vc.is_connected():
            if vc.channel != channel:
                await vc.move_to(channel)
        else:
            vc = await channel.connect(self_deaf=True, timeout=20)
        self.kanal_voice[inter.guild.id] = channel
        return vc, channel

    def volume_server(self, guild_id):
        try:
            persen = int(core.get_pengaturan(self.con, f"{kunci_guild(guild_id)}:volume", "100"))
        except ValueError:
            persen = 100
        return max(0, min(100, persen))

    def sumber_musik(self, guild_id):
        pilihan = core.get_pengaturan(self.con, f"{kunci_guild(guild_id)}:sumber_music", "auto")
        return pilihan if pilihan in dict(SUMBER_MUSIK) else "auto"

    async def _cari_lagu(self, kueri, mode="auto"):
        """Kembalikan list lagu; URL playlist diurai dulu."""
        daftar = await asyncio.to_thread(_daftar_playlist, kueri)
        if daftar:
            for it in daftar:
                it["_mode"] = mode
            return daftar
        if "open.spotify.com/" in kueri:
            try:
                timeout = aiohttp.ClientTimeout(total=10)
                async with aiohttp.ClientSession(timeout=timeout) as sesi:
                    async with sesi.get("https://open.spotify.com/oembed", params={"url": kueri}) as resp:
                        if resp.status == 200:
                            data = await resp.json(content_type=None)
                            judul = (data.get("title") or "").strip()
                            artis = (data.get("author_name") or "").strip()
                            if judul:
                                kueri = f"{judul} {artis}".strip()
            except Exception as exc:
                print(f"[!] spotify oembed gagal: {type(exc).__name__}: {exc}", flush=True)
        return [await asyncio.to_thread(_info_lagu, kueri, "", "", mode)]

    def _siapkan_berikutnya(self, data):
        """Resolve lagu 'belum' berikutnya di latar belakang biar ganti lagu tanpa jeda."""
        for it in data["antrian"]:
            if it.get("belum") and it.get("_siap") is None:
                it["_siap"] = asyncio.create_task(
                    asyncio.to_thread(
                        _info_lagu, it["kueri"], it.get("preview", ""), it.get("judul", ""),
                        it.get("_mode", "auto"),
                    )
                )
                break

    async def _putar_antrian(self, guild):
        data = self.musik.get(guild.id)
        if not data:
            return
        try:
            gagal_otomatis = 0
            while (data["antrian"] or data.get("otomatis")) and not data["stop"]:
                vc = guild.voice_client
                if vc is None or not vc.is_connected():
                    break
                if not data["antrian"]:
                    diputar = data.setdefault("diputar", set())
                    berikut = await asyncio.to_thread(_lagu_acak, diputar)
                    if not berikut:
                        break
                    data["antrian"].append(berikut)
                item = data["antrian"].pop(0)
                kanal = data.get("kanal")
                oleh = item.get("oleh")
                if item.get("belum"):
                    try:
                        tugas = item.pop("_siap", None)
                        if tugas is not None:
                            item = await tugas
                        else:
                            item = await asyncio.to_thread(
                                _info_lagu, item["kueri"], item.get("preview", ""),
                                item.get("judul", ""), item.get("_mode", "auto"),
                            )
                        item["oleh"] = oleh
                    except Exception as exc:
                        if oleh == "auto":
                            gagal_otomatis += 1
                            if gagal_otomatis >= 3:
                                break
                        if kanal:
                            try:
                                alasan = " ".join(str(exc).split())[:160]
                                await kanal.send(f"⏭️ Skipped **{item.get('judul')}** — `{alasan}`", delete_after=HAPUS_PESAN or None)
                            except Exception:
                                pass
                        continue
                data["sekarang"] = item
                data["lagu_aktif"] = item
                data["coba"] = 0
                gagal_otomatis = 0
                if kanal:
                    try:
                        await kanal.send(embed=_kartu_lagu(item), view=TombolMusik(), delete_after=HAPUS_PESAN or None)
                    except Exception:
                        pass
                kesalahan = {}
                selesai = asyncio.Event()
                loop = asyncio.get_running_loop()

                def setelah(err):
                    if err:
                        kesalahan["err"] = err
                    loop.call_soon_threadsafe(selesai.set)

                try:
                    audio = discord.FFmpegPCMAudio(
                        item["url"], before_options=_opsi_ffmpeg(item), options="-vn"
                    )
                    audio = discord.PCMVolumeTransformer(
                        audio, volume=self.volume_server(guild.id) / 100
                    )
                    vc.play(audio, after=setelah)
                except Exception as exc:
                    _hapus_lokal(item)
                    if kanal:
                        try:
                            await kanal.send(f"Failed to play **{item['judul']}**: `{exc}`", delete_after=HAPUS_PESAN or None)
                        except Exception:
                            pass
                    continue
                self._siapkan_berikutnya(data)
                while not selesai.is_set() and not data["stop"]:
                    try:
                        await asyncio.wait_for(selesai.wait(), timeout=1)
                    except asyncio.TimeoutError:
                        pass
                _hapus_lokal(item)
                if data["stop"]:
                    break
                if kesalahan.get("err") and kanal:
                    try:
                        await kanal.send(f"Stream disconnected: `{kesalahan['err']}`", delete_after=HAPUS_PESAN or None)
                    except Exception:
                        pass
        finally:
            _hapus_lokal(data.get("sekarang") or {})
            data["sekarang"] = None
            data["lagu_aktif"] = None
            data["tugas"] = None
            data["stop"] = False
            data["otomatis"] = False

    async def jawab(self, channel, user_id, nama, teks, inter=None, gambar=None):
        # Lewat /tanya: kirim sebagai followup supaya "Reina is thinking..." selesai.
        kirim = inter.followup.send if inter is not None else channel.send
        prompt = core.prompt_gambar(teks)
        if prompt:
            data, ext = await asyncio.to_thread(
                core.buat_gambar, prompt, model=self.model_gambar_server(channel)
            )
            core.ingat(self.con, user_id, nama, "user", teks)
            if not data:
                await kirim("Sorry, I couldn't create the image. Try again?")
                return
            await kirim(
                file=discord.File(io.BytesIO(data), filename=f"hana-{uuid.uuid4().hex[:6]}.{ext}"),
                content=f"Here's the image: {prompt[:150]}",
            )
            core.ingat(self.con, user_id, nama, "model", f"(mengirim gambar: {prompt[:200]})")
            return
        prompt_video = core.prompt_video(teks)
        if prompt_video:
            core.ingat(self.con, user_id, nama, "user", teks)
            await kirim(f"One moment {nama}, rendering your video. This can take 1-4 minutes.")
            data, ekst = await asyncio.to_thread(core.buat_video, prompt_video)
            if not data:
                await kirim(
                    "Sorry, my video credits are used up. Top up the Magic Hour credits first."
                    if ekst == "kredit"
                    else "Sorry, I couldn't create the video. Try again?"
                )
                return
            path = f"/tmp/hana-video-{uuid.uuid4().hex[:6]}.{ekst or 'mp4'}"
            with open(path, "wb") as fh:
                fh.write(data)
            path = _kecilkan_video(path)
            await kirim(
                file=discord.File(path, filename=os.path.basename(path)),
                content=f"Here's the video: {prompt_video[:150]}",
            )
            core.ingat(self.con, user_id, nama, "model", f"(mengirim video: {prompt_video[:200]})")
            for sisa in {path, path.replace("-kecil.mp4", ".mp4")}:
                try:
                    os.remove(sisa)
                except OSError:
                    pass
            return
        if random.random() < 0.15:
            try:
                await channel.send(random.choice(EMOJI))
            except discord.HTTPException:
                pass
        core.ingat(self.con, user_id, nama, "user", teks)
        sumber = await asyncio.to_thread(core.cari_web, teks) if len(teks) >= 12 else ""
        persona = (self.persona_server(channel) or core.load_persona()) + INFO_BOT
        try:
            balas = await asyncio.to_thread(
                core.ask_gemini,
                core.riwayat(self.con, user_id),
                nama,
                model=self.model_server(channel),
                persona=persona,
                gambar=gambar,
                sumber=sumber,
                bahasa=self.bahasa_server(channel),
            )
        except Exception as exc:
            print(f"[!] gemini gagal: {type(exc).__name__}: {exc}", flush=True)
            balas = ""
        if not balas:
            balas = "Sorry, I got confused for a moment. Try again?"
        baris_akhir = balas.rstrip().splitlines()[-1] if balas.strip() else ""
        if TOPIK_BOT.search(teks) and WEB_BASE not in baris_akhir:
            balas = f"{balas.rstrip()}\n\n{WEB_BOT}"
        core.ingat(self.con, user_id, nama, "model", balas)
        for i in range(0, len(balas), 1900):
            await kirim(balas[i : i + 1900])
        await self.kirim_suara(kirim, balas, user_id)

    async def on_reaction_add(self, reaction, user):
        """Balas lagi kalau ada orang memberi reaksi emoji ke pesan bot."""
        pesan = reaction.message
        if user.bot or pesan.guild is None or pesan.author.id != self.user.id:
            return
        kini = dt.datetime.now().timestamp()
        if kini - self._reaksi_terakhir.get(pesan.id, 0) < 8:
            return
        self._reaksi_terakhir[pesan.id] = kini
        nama = getattr(user, "display_name", user.name)
        asli = (pesan.content or "").strip()[:400] or "hmm?"
        async with pesan.channel.typing():
            await self.jawab(
                pesan.channel, user.id, nama,
                f"{nama} reacted with {reaction.emoji} to your message: \"{asli}\". "
                "Respond to that reaction briefly; don't repeat your previous answer.",
            )

    def pilih_tag_pagi(self, channel, sekarang):
        """Satu orang per hari dari SAPA_KANDIDAT, tanpa pengulangan 7 hari; kosong -> pakai aktivitas."""
        daftar = core.daftar_kandidat()
        if not daftar:
            return core.aktif_teratas(self.con, 2)
        guild = getattr(channel, "guild", None)
        if guild is None:
            return []
        kandidat = []
        for nama in daftar:
            anggota = cari_anggota(guild, nama)
            if anggota is None:
                print(f"[!] sapaan: member '{nama}' tidak ditemukan", flush=True)
                continue
            kandidat.append((str(anggota.id), getattr(anggota, "display_name", anggota.name)))
        if not kandidat:
            print("[!] sapaan: tidak ada kandidat yang cocok", flush=True)
            return []
        hari_ini = sekarang.strftime("%Y-%m-%d")
        hari_mulai = (sekarang - dt.timedelta(days=7)).strftime("%Y-%m-%d")
        terpilih = core.pilih_undian(self.con, kandidat, hari_ini, hari_mulai)
        return [terpilih] if terpilih else []

    def _tujuan_sapaan(self, label, env_jam, env_tz, state_lama):
        """Kanal sapaan dari /setup tiap server; kalau belum ada yang atur, pakai kanal inisiatif."""
        try:
            bawaan_jam = int(core.ENV.get(env_jam, "7" if label == "pagi" else "0"))
        except ValueError:
            bawaan_jam = 7 if label == "pagi" else 0
        tz_nama = core.ENV.get(env_tz, "Asia/Jakarta")
        tujuan = []
        ada_aturan = False
        for guild in self.guilds:
            kunci = kunci_guild(guild.id)
            kanal = pengaturan_sapaan(self.con, guild)[0]
            if kanal is None:
                continue
            # server ini sudah diatur lewat /setup -> jangan pakai kanal inisiatif lagi
            ada_aturan = True
            if core.get_pengaturan(self.con, f"{kunci}:sapaan", "on") != "on":
                continue
            try:
                jam = int(core.get_pengaturan(self.con, f"{kunci}:jam_{label}", str(bawaan_jam)))
            except ValueError:
                jam = bawaan_jam
            tujuan.append((kanal, jam, tz_nama, f"/var/lib/ai-bot/sapa-{guild.id}-{label}.date"))
        if not ada_aturan and self.chan_id:
            kanal = self.get_channel(self.chan_id)
            if kanal is not None:
                tujuan.append((kanal, bawaan_jam, tz_nama, state_lama))
        return tujuan

    async def sapa(self, label, env_jam, env_tz, state_file, prompt):
        """Sapa sekali sehari di setiap kanal yang diatur lewat /setup."""
        for kanal, jam, tz_nama, path in self._tujuan_sapaan(label, env_jam, env_tz, state_file):
            try:
                await self._sapa_kanal(label, kanal, jam, tz_nama, path, prompt)
            except Exception as exc:
                print(f"[!] sapa {label} gagal: {type(exc).__name__}: {exc}", flush=True)

    async def _sapa_kanal(self, label, channel, jam, tz_nama, state_file, prompt):
        """Isi sapaan di satu kanal; lewat kalau hari ini sudah dikirim atau di luar jendela jam."""
        try:
            tz = ZoneInfo(tz_nama)
        except Exception:
            tz = ZoneInfo("Asia/Jakarta")
        sekarang = dt.datetime.now(tz)
        hari = sekarang.strftime("%Y-%m-%d")
        try:
            with open(state_file, encoding="utf-8") as fh:
                if fh.read().strip() == hari:
                    return
        except OSError:
            pass
        # pagi: sekali lewat jam 7 tetap kirim (mis. bot baru hidup siang); malam: maksimal sampai 06:00
        jam_akhir = jam + (6 if label == "malam" else 21)
        if not (jam <= sekarang.hour < jam_akhir):
            print(
                f"[~] sapa {label} #{getattr(channel, 'name', '?')} dilewati: jam {sekarang.hour} "
                f"di luar {jam}-{jam_akhir - 1}",
                flush=True,
            )
            return
        tag, tag_ids, pilih = "", [], []
        try:
            if label == "pagi":
                pilih = self.pilih_tag_pagi(channel, sekarang)
                tag_ids = [str(uid) for uid, _ in pilih]
                tag = " ".join(f"<@{uid}>" for uid in tag_ids)
            last_path = state_file.replace(".date", ".last")
            try:
                with open(last_path, encoding="utf-8") as fh:
                    sebelumnya = fh.read().strip()[:900]
            except OSError:
                sebelumnya = ""
            tanggal = f"{HARI[sekarang.weekday()]}, {sekarang.day} {BULAN[sekarang.month - 1]} {sekarang.year}"
            model = self.model_server(channel)
            persona = self.persona_server(channel)
            kueri = (
                await asyncio.to_thread(pilih_kueri_sapaan, label, model, persona)
            ) or "light interesting news today"
            sumber = await asyncio.to_thread(core.cari_web, kueri)
            if sumber:
                print(f"[~] sapa {label}: bahan web '{kueri}' ({len(sumber)} karakter)", flush=True)
            else:
                print(f"[!] sapa {label}: pencarian web kosong/gagal ('{kueri}')", flush=True)
            bahasa = self.bahasa_server(channel)
            penuh = susun_sapaan(label, prompt, tanggal, sebelumnya, bahasa)
            if tag:
                penuh += (
                    " Greet the following person warmly, and include their mention exactly like this:"
                    f" {tag}."
                )
            pesan = await asyncio.to_thread(
                core.ask_gemini,
                [{"role": "user", "text": penuh}],
                "everyone in the server",
                model=model,
                persona=persona,
                sumber=sumber,
                sitasi=False,
                bahasa=bahasa,
            )
            if pesan:
                pesan = rapikan_sapaan(pesan)
                kurang = [f"<@{uid}>" for uid in tag_ids if f"<@{uid}>" not in pesan]
                if kurang:
                    pesan = f"{pesan}\n\n{' '.join(kurang)}"
                await channel.send(
                    pesan,
                    allowed_mentions=discord.AllowedMentions(
                        users=True, everyone=False, roles=False
                    ),
                )
                if pilih:
                    core.simpan_undian(self.con, hari, pilih[0][0], pilih[0][1])
                for path, isi in ((state_file, hari), (last_path, (sebelumnya + "\n" + pesan).strip()[-900:])):
                    try:
                        with open(path, "w", encoding="utf-8") as fh:
                            fh.write(isi)
                    except OSError:
                        pass
                print(f"[+] sapa {label} terkirim ({hari}): {pesan[:60]}", flush=True)
            else:
                print(f"[!] sapa {label}: model balas kosong, dicoba lagi menit berikutnya", flush=True)
        except Exception as exc:
            print(f"[!] sapa {label} gagal: {type(exc).__name__}: {exc}", flush=True)

    @tasks.loop(minutes=1)
    async def pagi(self):
        await self.sapa(
            "pagi", "MORNING_HOUR", "MORNING_TZ", "/var/lib/ai-bot/pagi.date",
            "write a short good-morning message to cheer everyone on the server up "
            "for the day ahead. one or two sentences, warm, no excessive emoji",
        )

    @tasks.loop(minutes=1)
    async def malam(self):
        await self.sapa(
            "malam", "MALAM_HOUR", "MALAM_TZ", "/var/lib/ai-bot/malam.date",
            "write a short good-night message for everyone on the server: it is past midnight, "
            "tell them to get some rest; one or two sentences, gentle and affectionate, no excessive emoji",
        )

    def _tandai_voice(self):
        """Tulis/hapus penanda 'musik jalan' supaya auto-deploy menunda restart saat voice aktif."""
        jalan = any((self.musik.get(gid) or {}).get("lagu_aktif") for gid in self.kanal_voice)
        try:
            if jalan:
                os.makedirs(os.path.dirname(VOICE_STATE_PATH), exist_ok=True)
                with open(VOICE_STATE_PATH, "w") as fh:
                    fh.write(str(int(dt.datetime.now().timestamp())))
            elif os.path.exists(VOICE_STATE_PATH):
                os.remove(VOICE_STATE_PATH)
        except OSError as exc:
            print(f"[!] penanda voice gagal: {type(exc).__name__}: {exc}", flush=True)

    @tasks.loop(seconds=20)
    async def jaga_voice(self):
        """Kalau sesi voice putus saat musik jalan, Hana balik ke voice dan ulangi lagunya."""
        self._tandai_voice()
        for guild_id, kanal in list(self.kanal_voice.items()):
            data = self.musik.get(guild_id) or {}
            lagu = data.get("lagu_aktif")
            if not lagu or data.get("tugas") is not None:
                continue
            guild = self.get_guild(guild_id)
            if guild is None:
                continue
            vc = guild.voice_client
            if vc is not None and vc.is_connected():
                continue
            if data.get("coba", 0) >= 3:
                print("[!] voice: menyerah sambung ulang setelah 3 percobaan", flush=True)
                data["lagu_aktif"] = None
                continue
            data["coba"] = data.get("coba", 0) + 1
            try:
                if vc is not None:
                    await vc.disconnect(force=True)
                await kanal.connect(self_deaf=True, timeout=20, reconnect=True)
                print(f"[~] voice: sambung ulang ke {kanal.name}, ulangi '{lagu.get('judul')}'", flush=True)
            except Exception as exc:
                print(f"[!] voice: gagal sambung ulang: {type(exc).__name__}: {exc}", flush=True)
                continue
            data["antrian"].insert(0, lagu)
            data["tugas"] = asyncio.create_task(self._putar_antrian(guild))


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    core.load_env()
    token = core.ENV.get("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_BOT_TOKEN kosong")
    Reina().run(token, log_handler=None)


if __name__ == "__main__":
    main()
