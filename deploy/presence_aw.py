#!/usr/bin/env python3
"""Activity Competing di akun aw (selfbot) + versi & status offline otomatis."""
import asyncio
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

import aiohttp
import discord

REPO = "https://github.com/auraauvarose/hana-bot"
TOKEN = os.environ["AW_TOKEN"].strip()
APP_ID = int(os.environ.get("PRESENCE_APP_ID", "1580135849012633732"))
ASSET = os.environ.get("ACTIVITY_ASSET", "").strip()
ASSET_URL = "https://raw.githubusercontent.com/auraauvarose/hana-bot/main/assets/profile.png"
BIO = "Hana AI aktif • bot Discord Hana • repo: " + REPO
MULAI = datetime.now(timezone.utc) - timedelta(hours=1000)


def versi():
    try:
        with open("/var/lib/ai-bot/version", encoding="utf-8") as fh:
            return fh.read().strip() or "dev"
    except OSError:
        return "dev"


def bot_sehat():
    try:
        out = subprocess.run(
            ["systemctl", "is-active", "ai-discord-bot"],
            capture_output=True, text=True, timeout=10,
        )
        return out.stdout.strip() == "active"
    except Exception:
        return False


async def llm_sehat():
    base = os.environ.get("LLM_BASE", "").rstrip("/")
    if not base:
        return True
    key = (os.environ.get("LLM_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as sesi:
            async with sesi.get(base + "/models", headers={"Authorization": f"Bearer {key}"}) as resp:
                return resp.status < 500
    except Exception:
        return False


async def tulis_bio(client, sehat: bool):
    v = versi()
    teks = (f"{BIO} • versi {v}" if sehat else f"Hana AI sedang gangguan • versi {v}")[:190]
    try:
        await client.user.edit(bio=teks)
    except Exception:
        pass


async def asset_id() -> str:
    """Rich presence butuh ID asset (snowflake), bukan nama kuncinya."""
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as sesi:
            async with sesi.get(
                f"https://discord.com/api/v10/oauth2/applications/{APP_ID}/assets",
                headers={"Authorization": TOKEN},
            ) as resp:
                data = await resp.json()
                return str(data[0]["id"]) if data else ""
    except Exception:
        return ""


async def asset_mp() -> str:
    if ASSET:
        return ASSET
    aid = await asset_id()
    if aid:
        return aid
    url = ASSET_URL
    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as sesi:
            async with sesi.post(
                f"https://discord.com/api/v10/applications/{APP_ID}/external-assets",
                headers={"Authorization": TOKEN},
                json={"urls": [url]},
            ) as resp:
                data = await resp.json()
                return "mp:" + data[0]["external_asset_path"]
    except Exception:
        return url


class Presence(discord.Client):
    def __init__(self):
        super().__init__()
        self.sehat = None
        self.versi_terakhir = None
        self.asset = None

    async def on_ready(self):
        print(f"[+] login sebagai {self.user} ({self.user.id})", flush=True)
        self.loop.create_task(self.pantau())
        await self.atualisasi()

    async def atualisasi(self):
        v = versi()
        sehat = self.sehat is not False
        if sehat:
            status = discord.Status.online
            state = "aktif • discord.gg/fa"
            detail = f"versi {v}"
        else:
            status = discord.Status.invisible
            state = "ada gangguan • discord.gg/fa"
            detail = f"versi {v}"

        kwargs = dict(
            type=discord.ActivityType.competing,
            name="Hana AI",
            details=detail,
            state=state,
            details_url=REPO,
            state_url=REPO,
            application_id=APP_ID,
            timestamps=discord.ActivityTimestamps(start=MULAI),
            buttons=[
                discord.ActivityButton(label="GitHub", url=REPO),
                discord.ActivityButton(label="Hana", url="https://discord.com/users/1573994306413404190"),
            ],
        )
        if self.asset is None:
            self.asset = await asset_mp()
        kwargs["assets"] = {"large_image": self.asset, "large_text": "Hana AI"}
        aktivitas = discord.Activity(**kwargs)
        await self.change_presence(status=status, activity=aktivitas)
        await tulis_bio(self, sehat)

    async def pantau(self):
        await self.wait_until_ready()
        while not self.is_closed():
            sehat = bot_sehat() and await llm_sehat()
            v = versi()
            if sehat != self.sehat or v != self.versi_terakhir:
                self.versi_terakhir = v
                self.sehat = sehat
                try:
                    await self.atualisasi()
                except discord.HTTPException:
                    pass
                print(f"[=] presence: {'online' if sehat else 'offline'}", flush=True)
            await asyncio.sleep(120)


if __name__ == "__main__":
    Presence().run(TOKEN)
