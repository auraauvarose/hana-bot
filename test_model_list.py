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
assert "_kirim_list_model" in bot and "not in (400, 403)" in open("reina_core.py", encoding="utf-8").read()
print("ok: daftar model lulus")
