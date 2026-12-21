"""K-12: the moderation log (edits, voice, roles) uses the channel configured in the dashboard."""
import asyncio
import tempfile

import discord
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import pulse_db
import webserver as ws
from cogs import advanced_logs
from tests.test_pulse_admin_area import ADMIN, CHANNEL, GUILD, TEAMLER, fake_auth_for


def fake_message(content, guild):
    return SimpleNamespace(content=content, guild=guild, author=SimpleNamespace(bot=False, mention="<@1>"))


class AdvancedLogsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [patch.object(pulse_db, "DB_PATH", str(Path(self.tmp.name) / "pulse.db")),
                        patch.object(ws, "BASE_DIR", Path(self.tmp.name)), patch.object(ws, "DATA_DIR", Path(self.tmp.name)),
                        patch.object(ws, "log_audit", lambda *a, **k: None),
                        patch("builtins.print")]
        for p in self.patches:
            p.start()
        pulse_db.init_db()
        advanced_logs._HINT_SHOWN = False
        self.sent = []

        async def fake_send(channel, **kwargs):
            self.sent.append((channel, kwargs))
        self.send_patch = patch.object(advanced_logs, "send_styled", fake_send)
        self.send_patch.start()

        async def fake_send_many(channel, **kwargs):
            self.sent.append((channel, kwargs))
        self.send_many_patch = patch.object(advanced_logs, "send_styled_many", fake_send_many)
        self.send_many_patch.start()
        self.cog = advanced_logs.AdvancedLogs(SimpleNamespace())

    def tearDown(self):
        self.send_many_patch.stop()
        self.send_patch.stop()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def edit(self):
        # BOT-02: entries are sent in batches a moment later – wait for that inside the same event loop
        async def go():
            with patch("pulse_logcfg.BATCH_SECONDS", 0.01):
                await self.cog.on_message_edit(fake_message("alt", GUILD), fake_message("neu", GUILD))
                await asyncio.sleep(0.05)
        asyncio.run(go())

    def test_configured_channel_receives_logs(self):
        pulse_db.set_setting(advanced_logs.LOG_SETTING_KEY, str(CHANNEL.id))
        self.edit()
        self.assertEqual(len(self.sent), 1)
        self.assertIs(self.sent[0][0], CHANNEL)

    def test_multiple_buffered_entries_use_styled_batch_without_changing_grouping(self):
        pulse_db.set_setting(advanced_logs.LOG_SETTING_KEY, str(CHANNEL.id))
        batch = [
            discord.Embed(title="Eintrag 1", description="Erste Aktion"),
            discord.Embed(title="Eintrag 2", description="Zweite Aktion"),
        ]
        for embed in batch:
            self.cog.buffer.add(CHANNEL.id, embed)

        asyncio.run(self.cog._flush(CHANNEL))

        self.assertEqual(len(self.sent), 1)
        self.assertIs(self.sent[0][0], CHANNEL)
        self.assertEqual(self.sent[0][1]["embeds"], batch)
        self.assertFalse(self.sent[0][1]["allowed_mentions"].users)
        self.assertFalse(self.sent[0][1]["allowed_mentions"].roles)
        self.assertEqual(self.cog.buffer.pending(CHANNEL.id), 0)

    def test_unload_cancels_scheduled_flush(self):
        pulse_db.set_setting(advanced_logs.LOG_SETTING_KEY, str(CHANNEL.id))

        async def go():
            with patch("pulse_logcfg.BATCH_SECONDS", 0.01):
                await self.cog.on_message_edit(fake_message("alt", GUILD), fake_message("neu", GUILD))
                self.assertEqual(len(self.cog._timers), 1)
                self.cog.cog_unload()
                await asyncio.sleep(0.05)
        asyncio.run(go())
        self.assertEqual(self.sent, [])
        self.assertEqual(self.cog._timers, set())

    def test_unconfigured_logs_nothing_and_hints_once(self):
        with patch("builtins.print") as printed:
            self.edit()
            self.edit()
        self.assertEqual(self.sent, [])
        hints = [c for c in printed.call_args_list if "Log-Kanal" in str(c)]
        self.assertEqual(len(hints), 1)
        self.assertIn("nicht eingerichtet", advanced_logs.log_channel_status(GUILD))

    def test_dashboard_saves_channel_and_rp_roles_admin_only(self):
        client = TestClient(ws.app)
        role = SimpleNamespace(id=222222222222222222, name="Leitstelle", position=3, managed=False)
        guild = SimpleNamespace(**dict(vars(GUILD), roles=[role], get_role=lambda rid: role if rid == role.id else None))

        def auth(perms):
            base = fake_auth_for(perms)

            def wrapped(*a, **k):
                ctx = base(*a, **k)
                ctx.guild = guild
                return ctx
            return wrapped

        with patch.object(ws, "auth", auth(ADMIN)):
            self.assertIn("Moderations-Log nicht eingerichtet", client.get("/system").text)
        data = {"log_channel_id": str(CHANNEL.id), "rp_role_ids": [str(role.id), "999"]}
        with patch.object(ws, "auth", auth(TEAMLER)):
            self.assertEqual(client.post("/admin/discord/logs", data=data, follow_redirects=False).status_code, 403)
        self.assertIsNone(pulse_db.get_setting(advanced_logs.LOG_SETTING_KEY, None))
        with patch.object(ws, "auth", auth(ADMIN)):
            bad = client.post("/admin/discord/logs", data={"log_channel_id": "999999999999999999"}, follow_redirects=False)
            self.assertIn("t=err", bad.headers["location"])
            ok = client.post("/admin/discord/logs", data=data, follow_redirects=False)
            self.assertIn("t=ok", ok.headers["location"])
            html = client.get("/admin/discord").text
        self.assertEqual(pulse_db.get_setting(advanced_logs.LOG_SETTING_KEY), str(CHANNEL.id))
        self.assertEqual(pulse_db.get_setting("rp_panel_role_ids"), [str(role.id)])  # unknown role dropped
        self.assertIn("Moderations-Log", html)
        self.assertIn("Leitstelle", html)


if __name__ == "__main__":
    unittest.main()
