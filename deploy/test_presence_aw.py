"""Tes presence Hana AI: asset harus ID snowflake, bukan nama kunci.

Jalankan di VPS:
  cd /opt/ai-bot/deploy && set -a; . /etc/ai-presence.env; set +a
  /opt/ai-presence/venv/bin/python test_presence_aw.py
"""
import asyncio
import unittest

import presence_aw


class AssetTest(unittest.TestCase):
    def test_id_is_snowflake(self):
        aid = asyncio.run(presence_aw.asset_id())
        self.assertTrue(aid.isdigit(), aid)

    def test_asset_mp_uses_id(self):
        aid = asyncio.run(presence_aw.asset_id())
        self.assertEqual(asyncio.run(presence_aw.asset_mp()), aid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
