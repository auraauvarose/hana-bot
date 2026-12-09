#!/usr/bin/env python3
"""Reina — bot Discord pacar-yandere (Gemini).

Konfigurasi: /etc/ai-bot.env   Persona: /etc/ai-bot/persona.md   Inti: reina_core.py
"""
import base64
import io
import datetime as dt
import os
import random
import re
import uuid
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks

import reina_core as core
import tts_router

MUTE_PATH = "/var/lib/ai-bot/tts_mute"
EMOJI = ["🩷", "💞", "🥺", "😤", "💌", "🌸"]
GAYA_NAMA = {"tsundere": "Tsundere", "yandere": "Yandere", "deredere": "Deredere"}
MODEL_NAMA = {
    "gpt-6-luna": "GPT-6 Luna",
    "qwen4-35b-abliterated": "Qwen 4 35B Abliterated (bisa baca gambar)",
    "muse-spark-1.3-contributor": "Muse Spark 1.3 Contributor",
    "deepseek-v4.1-flash-eco": "DeepSeek V4.1 Flash Eco",
}
GAYA_KETERANGAN = {
    "tsundere": "jutek dan gengsian di luar, tapi sebenarnya perhatian dan peduli. kalau dipuji jadi salah tingkah.",
    "yandere": "manis dan penuh perhatian, tapi posesif dan gampang cemburu. dramatis ala anime.",
    "deredere": "ceria, hangat, polos, dan terang-terangan menyayangi. gampang senang, gampang terharu.",
}

URL_REPO = "https://github.com/auraauvarose/hana-bot"
DESKRIPSI_DASAR = (
    "Hana — bot AI Discord untuk ngobrol, menjawab pertanyaan, mencari info di internet, "
    "membaca gambar, membuat dan mengedit dokumen, serta membalas dengan suara. "
    "Kepribadian dan model AI bisa diganti lewat /kepribadian dan /model. "
    "Ketik /help untuk daftar perintah. Dibuat oleh @aquaaqw"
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


HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
TEMA = {
    "pagi": [
        "bersyukur untuk hal kecil yang sering terlewat",
        "lelah kemarin tidak menghapus usaha yang sudah kamu lakukan",
        "langkah kecil hari ini lebih berharga dari rencana besar yang tak pernah dimulai",
        "memberi ruang untuk diri sendiri sebelum memberi untuk orang lain",
        "harapan yang tidak menuntut hasil instan",
        "keberanian memulai lagi setelah gagal",
        "waktu yang terasa cepat dan hal yang benar-benar penting",
        "memaafkan diri atas hari yang belum sempurna",
        "kekuatan yang tumbuh diam-diam saat tidak ada yang melihat",
        "menjaga arah sendiri, bukan membandingkan kecepatan dengan orang lain",
    ],
    "malam": [
        "melepas hal yang belum selesai hari ini",
        "berterima kasih pada tubuh yang sudah bekerja seharian",
        "ketenangan yang datang saat berhenti mengendalikan semuanya",
        "tidur sebagai bentuk percaya bahwa besok masih ada",
        "memaafkan diri atas kata dan keputusan yang kurang tepat",
        "hal-hal kecil yang membuat hari ini tetap layak dijalani",
        "keberanian beristirahat tanpa rasa bersalah",
        "pikiran yang terlalu ramai dan cara menenangkannya",
        "orang yang sedang berjuang sendirian malam ini",
        "cukup untuk hari ini, besok boleh dimulai lagi",
    ],
}
GAYA = [
    "puitis tapi sederhana",
    "jujur dan dekat, seperti kakak yang peduli",
    "reflektif dan tenang",
    "hangat, tidak menggurui",
    "sedikit nakal tapi perhatian",
    "lembut dan menenangkan",
]
DETAIL = [
    "kopi atau teh yang masih hangat",
    "jadwal yang menumpuk hari ini",
    "hujan di luar jendela",
    "perjalanan ke kantor atau sekolah",
    "notifikasi yang tidak ada habisnya",
    "kasur yang menunggu untuk dipakai tidur",
    "langit sebelum matahari terbit",
    "lampu kamar yang sudah diredupkan",
    "musik yang diputar pelan",
    "pesan yang belum sempat dibalas",
]


BENTUK = {
    "pagi": [
        "sapaan singkat lalu satu renungan",
        "tanpa kata 'selamat pagi', langsung ke renungan",
        "satu pertanyaan lembut untuk pembaca",
        "cuplikan suasana pagi lalu pesan singkat",
    ],
    "malam": [
        "sapaan singkat lalu ajakan istirahat",
        "tanpa kata 'selamat malam', langsung ke renungan",
        "satu pertanyaan lembut sebelum tidur",
        "cuplikan suasana malam lalu pesan singkat",
    ],
}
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


def susun_sapaan(label, instruksi, tanggal, sebelumnya=""):
    """Prompt sapaan dengan tema, gaya, bentuk, dan detail acak supaya tidak berulang."""
    tema = random.sample(TEMA.get(label, TEMA["pagi"]), 2)
    penuh = (
        f"{instruksi}. "
        f"Renungkan: {tema[0]}; lalu {tema[1]}. "
        f"Gaya: {random.choice(GAYA)}. "
        f"Bentuk: {random.choice(BENTUK.get(label, BENTUK['pagi']))}. "
        f"Sisipkan satu detail keseharian yang nyata: {random.choice(DETAIL)}. "
        "Tulis maksimal dua kalimat pendek (200 karakter), hangat, dalam, dan relate dengan hidup orang biasa. "
        "Jangan menulis tanggal atau nama hari. Tanpa emoji, tanpa kaomoji, tanpa emotikon. "
        "Jangan menyebut dirimu AI atau bot, jangan mengulang pembuka dan kalimat lama."
    )
    if sebelumnya:
        penuh += f' Jangan meniru gaya pesan sebelumnya: "{sebelumnya}"'
    return penuh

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
        self.pagi_terakhir = ""
        self.guild_synced = False
        self._reaksi_terakhir = {}

    async def setup_hook(self):
        self.con = core.db_init()
        core.pilihan_tts_init(self.con)
        core.pilihan_gaya_init(self.con)
        core.pilihan_model_init(self.con)

        @self.tree.command(name="tanya", description="Tanya Reina apa saja")
        @app_commands.describe(pertanyaan="Yang mau kamu tanyakan atau ceritakan")
        async def tanya(inter: discord.Interaction, pertanyaan: str):
            await inter.response.defer(thinking=True)
            nama = getattr(inter.user, "display_name", inter.user.name)
            await self.jawab(inter.channel, inter.user.id, nama, pertanyaan, inter=inter)

        @self.tree.command(name="gambar", description="Minta Reina menggambar sesuatu")
        @app_commands.describe(prompt="Apa yang mau digambar")
        async def gambar(inter: discord.Interaction, prompt: str):
            await inter.response.defer(thinking=True)
            nama = getattr(inter.user, "display_name", inter.user.name)
            await self.jawab(inter.channel, inter.user.id, nama, f"gambar {prompt}", inter=inter)

        @self.tree.command(name="type-voice", description="Pilih mesin suara Reina")
        @app_commands.describe(pilihan="Mesin suara yang dipakai untuk membalas pesanmu")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name="Google Free (gratis)", value="google-free"),
            app_commands.Choice(name="Google Pro (4 API bergiliran)", value="google-pro"),
            app_commands.Choice(name="ElevenLabs (3 API bergiliran)", value="elevenlabs"),
        ])
        async def type_voice(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            core.set_pilihan_tts(self.con, inter.user.id, pilihan.value)
            try:
                os.remove(MUTE_PATH)
            except OSError:
                pass
            await inter.response.send_message(
                f"oke, mulai sekarang suaraku pakai **{pilihan.name}**. "
                "pilihan ini nempel sampai kamu ganti lagi ya."
            )

        @self.tree.command(name="stop-voice", description="Matikan suara Reina untukmu")
        async def stop_voice(inter: discord.Interaction):
            core.set_pilihan_tts(self.con, inter.user.id, "off")
            try:
                open(MUTE_PATH, "w").write("off")
            except OSError as exc:
                print(f"[!] gagal tulis mute: {exc}", flush=True)
            await inter.response.send_message(
                "oke, suara aku matikan untuk semua orang ya. balasan teks tetap jalan. "
                "kalau mau nyala lagi, pakai /type-voice."
            )

        @self.tree.command(name="kepribadian", description="Pilih kepribadian Reina untuk satu server")
        @app_commands.describe(pilihan="Kepribadian Reina waktu balas siapa pun di server ini")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name="Tsundere — jutek di luar, perhatian di dalam", value="tsundere"),
            app_commands.Choice(name="Yandere — manis, posesif, dramatis", value="yandere"),
            app_commands.Choice(name="Deredere — ceria, hangat, penuh sayang", value="deredere"),
        ])
        async def kepribadian(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            kunci = self.kunci_gaya(inter)
            if not kunci:
                await inter.response.send_message("command ini cuma bisa dipakai di dalam server.", ephemeral=True)
                return
            core.set_pilihan_gaya(self.con, kunci, pilihan.value)
            await inter.response.send_message(
                f"oke, mulai sekarang kepribadian aku di server ini **{GAYA_NAMA[pilihan.value]}** "
                "dan berlaku buat semua member ya.\n"
                f"> {GAYA_KETERANGAN[pilihan.value]}\n"
                "sifat ini nempel sampai ada yang ganti lagi lewat /kepribadian."
            )

        @self.tree.command(name="model", description="Pilih model otak Reina untuk satu server")
        @app_commands.describe(pilihan="Model yang dipakai Reina waktu balas siapa pun di server ini")
        @app_commands.choices(pilihan=[
            app_commands.Choice(name=MODEL_NAMA.get(m, m), value=m)
            for m in core.MODEL_TERSEDIA
        ])
        async def model(inter: discord.Interaction, pilihan: app_commands.Choice[str]):
            kunci = self.kunci_gaya(inter)
            if not kunci:
                await inter.response.send_message("command ini cuma bisa dipakai di dalam server.", ephemeral=True)
                return
            core.set_pilihan_model(self.con, kunci, pilihan.value)
            await inter.response.send_message(
                f"oke, mulai sekarang otak aku pakai **{MODEL_NAMA[pilihan.value]}** "
                "buat semua balasan di server ini ya.\n"
                "belum ada yang ganti = tetap GPT-6 Luna. pilihan nempel sampai diganti lagi lewat /model."
            )

        @self.tree.command(name="help", description="Lihat daftar perintah Hana")
        async def help_cmd(inter: discord.Interaction):
            await inter.response.send_message(
                "**Perintah Hana**\n"
                "`/tanya` — tanya apa saja\n"
                "`/gambar` — minta gambar\n"
                "`/kepribadian` — ganti sifat untuk server ini\n"
                "`/model` — pilih otak AI untuk server ini\n"
                "`/type-voice` — pilih mesin suara\n"
                "`/stop-voice` — matikan suara\n"
                "`/help` — daftar perintah ini\n\n"
                "Di luar slash command: mention Hana untuk ngobrol, kirim/balas dokumen "
                "untuk diedit, atau beri reaksi emoji ke pesannya agar ia membalas lagi.\n"
                "Dibuat oleh @aquaaqw",
                ephemeral=True,
            )

        await self.sync_kalau_berubah()
        await self.on_ready_pagi()
        self.pagi.start()
        self.malam.start()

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
                    self.tree.copy_global_to(guild=guild)
                    hasil = await self.tree.sync(guild=guild)
                    print(
                        f"[+] slash command guild tersinkron: {guild.name} ({guild.id}) "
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
                details=f"versi {VERSI}",
                state="aktif • " + URL_REPO,
            )
            await self.change_presence(status=discord.Status.online, activity=aktivitas)
        else:
            aktivitas = discord.Activity(
                type=discord.ActivityType.competing,
                name="Hana AI",
                details=f"versi {VERSI}",
                state="ada gangguan • " + URL_REPO,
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
                for o in (getattr(c, "options", None) or [])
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
            re.search(r"\b(dokumen|docx?|file doc|file word|word|microsoft word|makalah|laporan|surat)\b", t)
            and re.search(r"\b(buat|buatkan|tulis|susun|generate|bikin)\b", t)
        )

    def tulis_dokumen(self, nama, ext, teks, isi, sumber_path=None):
        """Tulis hasil edit ke file baru; pertahankan paragraf asli bila jumlahnya cocok."""
        from docx import Document
        paragraf = [p.strip() for p in isi.split("\n\n") if p.strip()]
        dasar = os.path.splitext(nama or "dokumen")[0].replace("/", "-") or "dokumen"
        if ext == ".docx" and sumber_path:
            d = Document(sumber_path)
            asli = [p for p in d.paragraphs if p.text.strip()]
            if len(asli) == len(paragraf):
                for p, baru in zip(asli, paragraf):
                    p.text = baru
                out = f"/tmp/{dasar}-revisi.docx"
                d.save(out)
                return out
        if ext in (".txt", ".md", ".csv"):
            out = f"/tmp/{dasar}-revisi{ext}"
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(isi)
            return out
        d = Document()
        for baris in paragraf:
            d.add_paragraph(baris)
        out = f"/tmp/{dasar}-revisi.docx"
        d.save(out)
        return out

    async def jawab_dokumen(self, channel, user_id, nama, teks, dok):
        """Edit dokumen kiriman user, balas dengan file hasil."""
        permintaan = teks or "rapikan dan edit dokumen ini"
        prompt = (
            f"{nama} mengirim dokumen bernama '{dok['nama']}'. Isinya:\n"
            f"<<<DOKUMEN\n{dok['teks'][:14000]}\nDOKUMEN>>>\n\n"
            f"Permintaan {nama}: {permintaan}\n\n"
            "Tulis SELURUH isi dokumen setelah diedit. Balas hanya teks dokumen final, "
            "tanpa penjelasan, tanpa pagar markdown, tanpa kalimat pembuka. "
            "Pisahkan paragraf dengan satu baris kosong."
        )
        core.ingat(self.con, user_id, nama, "user", f"[dokumen {dok['nama']}] {permintaan}")
        async with channel.typing():
            hasil = core.ask_llm(
                [{"role": "user", "text": prompt}], nama,
                model=self.model_server(channel),
                persona=self.persona_server(channel),
                maks=4000,
            )
        if not hasil:
            await channel.send("maaf, aku gagal membaca dokumennya. coba kirim ulang ya?")
            return
        hasil = hasil.strip().strip("`").strip()
        if hasil.lower().startswith("markdown"):
            hasil = hasil[8:].strip()
        out = self.tulis_dokumen(dok["nama"], dok["ext"], dok["teks"], hasil, dok["path"])
        core.ingat(self.con, user_id, nama, "model", f"(mengirim dokumen: {os.path.basename(out)})")
        await channel.send(
            content=f"ini dokumen yang sudah aku edit ya, {nama}.",
            file=discord.File(out, filename=os.path.basename(out)),
        )

    async def buat_dokumen(self, channel, user_id, nama, teks):
        """Buat dokumen baru dari instruksi teks."""
        prompt = (
            f"{nama} minta dibuatkan dokumen: {teks}\n\n"
            "Tulis dokumennya lengkap (judul di baris pertama, lalu isi). "
            "Balas hanya teks dokumen final, tanpa penjelasan, tanpa pagar markdown. "
            "Pisahkan paragraf dengan satu baris kosong."
        )
        core.ingat(self.con, user_id, nama, "user", teks)
        async with channel.typing():
            hasil = core.ask_llm(
                [{"role": "user", "text": prompt}], nama,
                model=self.model_server(channel),
                persona=self.persona_server(channel),
                maks=4000,
            )
        if not hasil:
            await channel.send("maaf, dokumennya gagal dibuat. coba lagi ya?")
            return
        hasil = hasil.strip().strip("`").strip()
        if hasil.lower().startswith("markdown"):
            hasil = hasil[8:].strip()
        out = self.tulis_dokumen("dokumen.docx", ".docx", "", hasil)
        core.ingat(self.con, user_id, nama, "model", f"(mengirim dokumen: {os.path.basename(out)})")
        await channel.send(
            content=f"ini dokumen yang kamu minta ya, {nama}.",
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
            path, dipakai = tts_router.buat(mesin, teks)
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
                teks, core.ENV.get("EDGE_VOICE", "id-ID-GadisNeural")
            ).save(path)
            await kirim(file=discord.File(path, filename="reina.mp3"))
        except Exception as exc:
            print(f"[!] suara gagal: {type(exc).__name__}: {exc}", flush=True)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def kunci_gaya(self, sasaran):
        """Kunci penyimpanan kepribadian: satu nilai per server, bukan per member."""
        gid = getattr(sasaran, "guild_id", None) or getattr(getattr(sasaran, "guild", None), "id", None)
        return f"guild:{gid}" if gid else None

    def model_server(self, sasaran):
        pilihan = core.get_pilihan_model(self.con, self.kunci_gaya(sasaran))
        if pilihan == "qwen3.8-flash-abliterated":
            pilihan = "qwen4-35b-abliterated"
        return pilihan if pilihan in core.MODEL_TERSEDIA else None

    def persona_server(self, sasaran):
        return core.load_gaya(core.get_pilihan_gaya(self.con, self.kunci_gaya(sasaran)))

    async def jawab(self, channel, user_id, nama, teks, inter=None, gambar=None):
        # Lewat /tanya: kirim sebagai followup supaya "Reina is thinking..." selesai.
        kirim = inter.followup.send if inter is not None else channel.send
        prompt = core.prompt_gambar(teks)
        if prompt:
            data, ext = core.buat_gambar(prompt)
            core.ingat(self.con, user_id, nama, "user", teks)
            if not data:
                await kirim("maaf, gambar gagal dibuat. coba lagi ya?")
                return
            await kirim(
                file=discord.File(io.BytesIO(data), filename=f"hana-{uuid.uuid4().hex[:6]}.{ext}"),
                content=f"ini gambar {prompt[:150]}",
            )
            core.ingat(self.con, user_id, nama, "model", f"(mengirim gambar: {prompt[:200]})")
            return
        if random.random() < 0.15:
            try:
                await channel.send(random.choice(EMOJI))
            except discord.HTTPException:
                pass
        core.ingat(self.con, user_id, nama, "user", teks)
        sumber = core.cari_web(teks) if len(teks) >= 12 else ""
        try:
            balas = core.ask_gemini(
                core.riwayat(self.con, user_id),
                nama,
                model=self.model_server(channel),
                persona=self.persona_server(channel),
                gambar=gambar,
                sumber=sumber,
            )
        except Exception as exc:
            print(f"[!] gemini gagal: {type(exc).__name__}: {exc}", flush=True)
            balas = ""
        if not balas:
            balas = "maaf sayang, aku bingung sebentar tadi. coba ulang ya?"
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
                f"{nama} memberi reaksi {reaction.emoji} pada pesanmu: \"{asli}\". "
                "tanggapi reaksi itu dengan singkat, jangan ulangi jawabanmu yang tadi.",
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

    async def sapa(self, label, env_jam, env_tz, state_file, prompt):
        """Sapa sekali sehari: jendela jam..jam+3 supaya tetap terkirim kalau bot baru hidup."""
        if not self.chan_id:
            return
        default_jam = "7" if label == "pagi" else "0"
        try:
            tz = ZoneInfo(core.ENV.get(env_tz, "Asia/Jakarta"))
            jam = int(core.ENV.get(env_jam, default_jam))
        except Exception:
            tz, jam = ZoneInfo("Asia/Jakarta"), int(default_jam)
        sekarang = dt.datetime.now(tz)
        hari = sekarang.strftime("%Y-%m-%d")
        if getattr(self, f"{label}_terakhir", "") == hari:
            return
        if not self.chan_id:
            print(f"[~] sapa {label} dilewati: channel belum siap", flush=True)
            return
        # pagi: sekali lewat jam 7 tetap kirim (mis. bot baru hidup siang); malam: maksimal sampai 06:00
        jam_akhir = jam + (6 if label == "malam" else 21)
        if not (jam <= sekarang.hour < jam_akhir):
            print(f"[~] sapa {label} dilewati: jam {sekarang.hour} di luar {jam}-{jam_akhir - 1}", flush=True)
            return
        channel = self.get_channel(self.chan_id)
        if channel is None:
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
            penuh = susun_sapaan(label, prompt, tanggal, sebelumnya)
            if tag:
                penuh += (
                    " Sapa satu orang berikut dengan hangat, dan tulis tag-nya persis seperti ini:"
                    f" {tag}."
                )
            pesan = core.ask_gemini(
                [{"role": "user", "text": penuh}],
                "semua orang di server",
                model=self.model_server(channel),
                persona=self.persona_server(channel),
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
                setattr(self, f"{label}_terakhir", hari)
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
            "tulis satu pesan selamat pagi untuk menyemangati semua orang di server "
            "memulai aktivitas hari ini. satu-dua kalimat, hangat, tanpa emoji berlebihan",
        )

    @tasks.loop(minutes=1)
    async def malam(self):
        await self.sapa(
            "malam", "MALAM_HOUR", "MALAM_TZ", "/var/lib/ai-bot/malam.date",
            "tulis satu pesan selamat tidur untuk semua orang di server: sudah tengah malam, "
            "ajak mereka istirahat, satu-dua kalimat, lembut dan manja, tanpa emoji berlebihan",
        )

    async def on_ready_pagi(self):
        for label in ("pagi", "malam"):
            try:
                with open(f"/var/lib/ai-bot/{label}.date", encoding="utf-8") as fh:
                    setattr(self, f"{label}_terakhir", fh.read().strip())
            except OSError:
                setattr(self, f"{label}_terakhir", "")


def main():
    core.load_env()
    token = core.ENV.get("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_BOT_TOKEN kosong")
    Reina().run(token, log_handler=None)


if __name__ == "__main__":
    main()
