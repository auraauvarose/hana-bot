#!/usr/bin/env python3
"""Cek alur video Magic Hour tanpa jaringan: deteksi prompt, payload, polling, kredit habis."""
import io

import reina_core as core

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"x" * 20000


class Resp:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_prompt_video_gate():
    core.VIDEO_MATI.clear()
    core.ENV.pop("MAGICHOUR_API_KEY", None)
    core.ENV.pop("MAGIC_HOUR_API_KEY", None)
    core.ENV.pop("MAGICHOUR_API_KEYS", None)
    core.ENV.pop("MAGICHOUR_API_KEY_2", None)
    assert core.prompt_video("buat video kucing lucu") is None, "tanpa kunci bot tidak boleh janji video"
    core.ENV["MAGICHOUR_API_KEY"] = "uji"
    assert core.prompt_video("buat video kucing lucu") == "kucing lucu"
    assert core.prompt_video("tolong bikin video: hujan di kota") == "hujan di kota"
    assert core.prompt_video("gapapa kok") is None
    assert core.prompt_video("buat video ini") is None
    assert core.prompt_video("make a video of a happy cat") == "a happy cat"
    assert core.prompt_video("generate a video: rainy city") == "rainy city"


def test_buat_video():
    core.VIDEO_MATI.clear()
    core.ENV["MAGICHOUR_API_KEY"] = "uji"
    panggilan = []
    jumlah_poll = {"n": 0}

    def magichour_palsu(endpoint, body=None, timeout=60, kunci=None):
        panggilan.append((endpoint, body, kunci))
        if body is not None:
            return {"id": "p1", "status": "queued", "credits_charged": 72}
        jumlah_poll["n"] += 1
        if jumlah_poll["n"] == 1:
            return {"id": "p1", "status": "rendering"}
        return {"id": "p1", "status": "complete", "downloads": [{"url": "https://contoh/v.mp4"}]}

    asli = (core._magichour, core.time.sleep, core.urllib.request.urlopen)
    core._magichour = magichour_palsu
    core.time.sleep = lambda _s: None
    core.urllib.request.urlopen = lambda req, timeout=None: Resp(MP4)
    try:
        data, ekst = core.buat_video("kucing lucu")
    finally:
        core._magichour, core.time.sleep, core.urllib.request.urlopen = asli
    assert (data, ekst) == (MP4, "mp4"), f"hasil aneh: {len(data)} byte {ekst!r}"
    kirim = panggilan[0]
    assert kirim[0] == "/v1/text-to-video"
    assert kirim[1]["model"] == "ltx-2.5"
    assert kirim[1]["resolution"] == "480p"
    assert kirim[1]["end_seconds"] == 3.0
    assert kirim[1]["style"]["prompt"] == "kucing lucu"
    assert kirim[2] == "uji", "kunci dari env harus dipakai"
    assert panggilan[-1][0] == "/v1/video-projects/p1", panggilan
    assert panggilan[-1][2] == "uji", "polling harus pakai kunci yang sama"


def test_rotasi_kunci():
    """Kunci 1 kena 402 -> pindah kunci 2, dan polling tetap di kunci 2."""
    core.VIDEO_MATI.clear()
    core.ENV["MAGICHOUR_API_KEYS"] = "kunci-satu,kunci-dua"
    dipakai = []
    jumlah_poll = {"n": 0}

    def rotasi_palsu(endpoint, body=None, timeout=60, kunci=None):
        dipakai.append(kunci)
        if body is not None and kunci == "kunci-satu":
            raise core.urllib.error.HTTPError(
                endpoint, 402, "Payment Required", {},
                io.BytesIO(b'{"code":"insufficient_credits","credits_required":72}'),
            )
        if body is not None:
            return {"id": "p9", "status": "queued", "credits_charged": 72}
        jumlah_poll["n"] += 1
        if jumlah_poll["n"] == 1:
            return {"id": "p9", "status": "rendering"}
        return {"id": "p9", "status": "complete", "downloads": [{"url": "https://contoh/v9.mp4"}]}

    asli = (core._magichour, core.time.sleep, core.urllib.request.urlopen)
    core._magichour = rotasi_palsu
    core.time.sleep = lambda _s: None
    core.urllib.request.urlopen = lambda req, timeout=None: Resp(MP4)
    try:
        data, ekst = core.buat_video("ombak pantai")
    finally:
        core._magichour, core.time.sleep, core.urllib.request.urlopen = asli
        core.ENV.pop("MAGICHOUR_API_KEYS", None)
    assert (data, ekst) == (MP4, "mp4")
    assert "kunci-satu" in core.VIDEO_MATI, "kunci 402 harus ditandai mati"
    assert dipakai[0] == "kunci-satu" and dipakai[1] == "kunci-dua", dipakai
    assert dipakai[-1] == "kunci-dua", "polling pakai kunci kedua"
    core.VIDEO_MATI.clear()


def test_kredit_habis():
    core.VIDEO_MATI.clear()
    core.ENV["MAGICHOUR_API_KEY"] = "uji"

    def kredit_palsu(endpoint, body=None, timeout=60, kunci=None):
        raise core.urllib.error.HTTPError(
            endpoint, 402, "Payment Required", {},
            io.BytesIO(b'{"code":"insufficient_credits","credits_required":120}'),
        )

    asli = core._magichour
    core._magichour = kredit_palsu
    try:
        assert core.buat_video("apa saja") == (b"", "kredit"), "402 di kunci terakhir harus jadi sinyal kredit habis"
    finally:
        core._magichour = asli
        core.VIDEO_MATI.clear()


def test_video_mati():
    core.ENV["VIDEO_AKTIF"] = "0"
    try:
        assert core.buat_video("apa saja") == (b"", "")
    finally:
        core.ENV.pop("VIDEO_AKTIF", None)


if __name__ == "__main__":
    test_prompt_video_gate()
    test_buat_video()
    test_rotasi_kunci()
    test_kredit_habis()
    test_video_mati()
    print("ok: 5 pemeriksaan video lulus")