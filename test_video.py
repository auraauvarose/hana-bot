#!/usr/bin/env python3
"""Cek alur video Zhipu tanpa jaringan: deteksi prompt, payload, polling, unduh."""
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
    core.ENV.pop("ZHIPU_API_KEY", None)
    assert core.prompt_video("buat video kucing lucu") is None, "tanpa kunci bot tidak boleh janji video"
    core.ENV["ZHIPU_API_KEY"] = "uji"
    assert core.prompt_video("buat video kucing lucu") == "kucing lucu"
    assert core.prompt_video("tolong bikin video: hujan di kota") == "hujan di kota"
    assert core.prompt_video("gapapa kok") is None
    assert core.prompt_video("buat video ini") is None


def test_buat_video():
    core.ENV["ZHIPU_API_KEY"] = "uji"
    panggilan = []
    jumlah_poll = {"n": 0}

    def zhipu_palsu(endpoint, body=None, timeout=60):
        panggilan.append((endpoint, body))
        if body is not None:
            return {"id": "t1", "task_status": "PROCESSING"}
        jumlah_poll["n"] += 1
        if jumlah_poll["n"] == 1:
            return {"task_status": "PROCESSING"}
        return {"task_status": "SUCCESS", "video_result": [{"url": "https://contoh/v.mp4"}]}

    asli = (core._zhipu, core.time.sleep, core.urllib.request.urlopen)
    core._zhipu = zhipu_palsu
    core.time.sleep = lambda _s: None
    core.urllib.request.urlopen = lambda req, timeout=None: Resp(MP4)
    try:
        data, ekst = core.buat_video("kucing lucu")
    finally:
        core._zhipu, core.time.sleep, core.urllib.request.urlopen = asli
    assert (data, ekst) == (MP4, "mp4"), f"hasil aneh: {len(data)} byte {ekst!r}"
    kirim = panggilan[0]
    assert kirim[0] == "videos/generations"
    assert kirim[1]["model"] == "cogvideox-flash"
    assert kirim[1]["prompt"] == "kucing lucu"
    assert panggilan[-1][0] == "async-result/t1", panggilan


def test_buat_video_mati():
    core.ENV["VIDEO_AKTIF"] = "0"
    try:
        assert core.buat_video("apa saja") == (b"", "")
    finally:
        core.ENV.pop("VIDEO_AKTIF", None)


if __name__ == "__main__":
    test_prompt_video_gate()
    test_buat_video()
    test_buat_video_mati()
    print("ok: 3 pemeriksaan video lulus")