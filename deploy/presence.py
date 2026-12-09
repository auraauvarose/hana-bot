#!/usr/bin/env python3
"""Pasang activity Competing di akun kedua (bot AI) untuk menandai Hana aktif.

Status: online + versi saat bot sehat, invisible saat bot/LLM bermasalah.
"""
import asyncio
import json
import os
import subprocess
import time

import aiohttp
import discord

URL_REPO = "https://github.com/auraauvarose/hana-bot"
TOKEN = os.environ["PRESENCE_TOKEN"].strip()
APP_ID = os.environ.get("PRESENCE_APP_ID", "1580135849012633732").strip()
BIO_DASAR = "Hana AI aktif — bot Discord Hana. Repo: " + URL_REPO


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
            async with sesi.get(
                base + "/models", headers={"Authorization": f"Bearer {key}"}
            ) as resp:
                return resp.status < 500
    except Exception:
        return False


async def tulis_bio():
    teks = f"{BIO_DASAR} • versi {versi()}"[:190]
    timeout = aiohttp.ClientTimeout(total=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as sesi:
            await sesi.patch(
                "https://discord.com/api/v10/users/@me",
                headers={"Authorization": f"Bot {TOKEN}"},
                json={"bio": teks},
            )
    except Exception:
        pass


class Presence(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.none())
        self.sehat = None

    async def on_ready(self):
        print(f"[+] presence login sebagai {self.user}", flush=True)
        await tulis_bio()
        await self.atualisasi()
        self.loop.create_task(self.pantau())

    async def atualisasi(self):
        v = versi()
        if self.sehat is False:
            aktivitas = discord.Activity(
                type=discord.ActivityType.competing,
                name="Hana AI",
                details=f"versi {v}",
                state="ada gangguan • " + URL_REPO,
                buttons=["GitHub", "Hana AI"],
            )
            await self.change_presence(status=discord.Status.invisible, activity=aktivitas)
        else:
            aktivitas = discord.Activity(
                type=discord.ActivityType.competing,
                name="Hana AI",
                details=f"versi {v}",
                state="aktif • " + URL_REPO,
                buttons=["GitHub", "Hana AI"],
            )
            await self.change_presence(status=discord.Status.online, activity=aktivitas)

    async def pantau(self):
        await self.wait_until_ready()
        while not self.is_closed():
            sehat = bot_sehat() and await llm_sehat()
            if sehat != self.sehat:
                self.sehat = sehat
                try:
                    await self.atualisasi()
                except discord.HTTPException:
                    pass
                print(f"[=] presence: {'online' if sehat else 'offline'}", flush=True)
            await asyncio.sleep(120)


if __name__ == "__main__":
    Presence().run(TOKEN)
