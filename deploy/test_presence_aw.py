"""Tes presence Hana AI: asset harus ID snowflake, bukan nama kunci.

Jalankan di VPS:
  cd /opt/ai-bot/deploy && set -a; . /etc/ai-presence.env; set +a
  /opt/ai-presence/venv/bin/python test_presence_aw.py
"""
import asyncio
import unittest
from datetime import datetime, timezone

import presence_aw


class AssetTest(unittest.TestCase):
    def test_id_is_snowflake(self):
        aid = asyncio.run(presence_aw.asset_id())
        self.assertTrue(aid.isdigit(), aid)

    def test_asset_mp_uses_id(self):
        aid = asyncio.run(presence_aw.asset_id())
        self.assertEqual(asyncio.run(presence_aw.asset_mp()), aid)


class TimerTest(unittest.TestCase):
    def test_mulai_1000_jam_lalu(self):
        jam = (datetime.now(timezone.utc) - presence_aw.MULAI).total_seconds() / 3600
        self.assertAlmostEqual(jam, 1000, delta=0.01)


if __name__ == "__main__":
    unittest.main(verbosity=2)
