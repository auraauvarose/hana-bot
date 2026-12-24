"""Tes /chat-bahasa: pilihan bahasa server (id/en) sampai ke prompt balasan & sapaan."""
import reina_core as core

bot = open("bot.py", encoding="utf-8").read()
assert 'name="chat-bahasa"' in bot, "command /chat-bahasa belum terdaftar"
assert 'Choice(name="Bahasa Indonesia", value="id")' in bot
assert 'Choice(name="English", value="en")' in bot
assert '`/chat-bahasa`' in bot.split("def help_cmd")[1], "/chat-bahasa belum ada di /help"
assert "Indonesian (Bahasa Indonesia)" in core.BAHASA_ARAHAN["id"]
assert "This overrides any earlier instruction" in core.BAHASA_ARAHAN["id"]
assert "English" in core.BAHASA_ARAHAN["en"]
assert "bahasa=self.bahasa_server(channel)" in bot, "jawab() belum meneruskan bahasa server"
assert 'bahasa="en"' in bot.split("def susun_sapaan")[1].split(")")[0], "susun_sapaan belum punya parameter bahasa"
assert "Write in {bahasa_teks}" in bot, "prompt sapaan masih hardcode bahasa"
assert 'f"{kunci}:bahasa"' in bot, "bahasa server belum disimpan per server"
print("ok: 10 pemeriksaan bahasa lulus")
