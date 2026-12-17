"""Tes daftar model: /list-model & /model sinkron dengan gateway hex (tanpa jaringan)."""
import reina_core as core

assert len(core.MODEL_TERSEDIA) <= 25, f"Discord maksimal 25 pilihan, sekarang {len(core.MODEL_TERSEDIA)}"
assert len(set(core.MODEL_TERSEDIA)) == len(core.MODEL_TERSEDIA), "ada model duplikat di MODEL_TERSEDIA"
assert core.MODEL_TERSEDIA[0] == "gpt-6-luna", "model bawaan harus tetap gpt-6-luna"
assert len(core.MODEL_GATEWAY) == len(set(core.MODEL_GATEWAY)), "ada model duplikat di MODEL_GATEWAY"
for m in core.MODEL_GATEWAY:
    assert "image" in m or m in core.MODEL_TERSEDIA, f"{m} ada di gateway tapi tidak bisa dipilih di /model"

bot = open("bot.py", encoding="utf-8").read()
assert 'name="list-model"' in bot, "command /list-model belum terdaftar"
assert 'name="model-image"' in bot, "command /model-image belum terdaftar"
assert core.MODEL_GAMBAR_TERSEDIA == ("gpt-image-2.6-flare", "gpt-image-2.6-sunburst")
assert "Model sekarang" in bot, "pilihan Model sekarang belum ada"
assert "_kirim_list_model" in bot and "not in (400, 403)" in open("reina_core.py", encoding="utf-8").read()

import base64, json
class _Respon:
    def __init__(self, payload): self._payload = payload
    def read(self): return json.dumps(self._payload).encode()
    def __enter__(self): return self
    def __exit__(self, *a): pass

core.urllib.request.urlopen = lambda req, timeout=None: _Respon(
    {"data": [{"b64_json": base64.b64encode(b"x" * 6000).decode()}]}
)
data, ext = core.buat_gambar_gateway("kucing", "gpt-image-2.6-flare")
assert data == b"x" * 6000 and ext == "png", "decode gambar gateway salah"
print("ok: daftar model lulus")
