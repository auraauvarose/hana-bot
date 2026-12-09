"""Router suara Reina: google-free, google-pro, elevenlabs.

Setiap mesin punya daftar API key. Kalau satu key kena limit/ditolak,
key itu ditidurkan dan permintaan pindah ke key berikutnya.
"""
import json
import os
import time
import urllib.error
import urllib.request
import uuid

import reina_core as core

STATE = "/var/lib/ai-bot/keys.json"
TIDUR_LIMIT = 3600
TIDUR_MATI = 86400


def daftar_key(engine):
    if engine == "google-free":
        satu = core.ENV.get("GEMINI_API_KEY", "").strip()
        return [satu] if satu else []
    awalan, jumlah = ("GEMINI_PRO_KEY_", 4) if engine == "google-pro" else ("ELEVEN_KEY_", 3)
    return [
        core.ENV.get(f"{awalan}{i}", "").strip()
        for i in range(1, jumlah + 1)
        if core.ENV.get(f"{awalan}{i}", "").strip()
    ]


def _muat():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _simpan(st):
    try:
        with open(STATE, "w", encoding="utf-8") as fh:
            json.dump(st, fh)
    except OSError:
        pass


def key_hidup(engine):
    st, kini, hasil = _muat(), time.time(), []
    for i, k in enumerate(daftar_key(engine)):
        if st.get(engine, {}).get(str(i), 0) <= kini:
            hasil.append((i, k))
    return hasil


def tidurkan(engine, idx, detik):
    st = _muat()
    st.setdefault(engine, {})[str(idx)] = time.time() + detik
    _simpan(st)


def _gemini(teks, key):
    return core.tts_gemini(teks, core.ENV.get("TTS_VOICE", "Aoede"), key=key)


def _elevenlabs(teks, key):
    voice = core.ENV.get("ELEVEN_VOICE", "EXAVITQu4vr4xnSDxMaL")
    isi = json.dumps({
        "text": teks,
        "model_id": core.ENV.get("ELEVEN_MODEL", "eleven_multilingual_v2"),
        "voice_settings": {"stability": 0.32, "similarity_boost": 0.8, "style": 0.6},
    }).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
        data=isi,
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    if not data:
        raise RuntimeError("audio kosong")
    path = f"/tmp/reina-{uuid.uuid4().hex}.mp3"
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def buat(engine, teks):
    """Coba mesin yang diminta, lalu mesin cadangan. Return (path, mesin) atau (None, None)."""
    urut = [engine] + [e for e in ("google-pro", "google-free", "elevenlabs") if e != engine]
    for e in urut:
        for idx, key in key_hidup(e):
            try:
                path = _elevenlabs(teks, key) if e == "elevenlabs" else _gemini(teks, key)
                if path:
                    return path, e
            except Exception as exc:  # noqa: BLE001 - semua kegagalan diperlakukan sama
                kode = getattr(exc, "code", 0) or 0
                print(f"[!] tts {e} key{idx + 1} gagal ({type(exc).__name__} {kode})", flush=True)
                tidurkan(e, idx, TIDUR_MATI if kode in (401, 402, 403) else TIDUR_LIMIT)
    return None, None
