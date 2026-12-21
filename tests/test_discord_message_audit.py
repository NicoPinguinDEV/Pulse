"""Read-only Discord-message audit regression tests."""
import tempfile
import unittest
from pathlib import Path

from tools.discord_message_audit import audit_source, build_inventory


class DiscordMessageAuditTests(unittest.TestCase):
    def test_detects_raw_send_and_edit_with_embeds(self):
        source = '''
import discord

async def update(channel, message):
    await channel.send(
        content="Status",
        embed=discord.Embed(title="Live"),
    )
    await message.edit(
        embed=discord.Embed(title="Updated"),
        view=some_view,
    )
'''
        hits = audit_source(source)
        kinds = [hit["kind"] for hit in hits]
        self.assertEqual(kinds.count("discord_embed"), 2)
        self.assertEqual(kinds.count("raw_send_embed"), 1)
        self.assertEqual(kinds.count("raw_edit_embed"), 1)

    def test_recognises_shared_style_helpers_and_modern_layouts(self):
        source = '''
from pulse_discord_style import send_styled, edit_styled, upsert_styled
from pulse_embed_design import build_embed_spec, layout_from_spec

async def post(channel, message):
    spec = build_embed_spec("success", title="Done")
    layout = layout_from_spec(spec)
    await send_styled(channel, layout=layout)
    await edit_styled(message, layout=layout)
    await upsert_styled(channel, message, embed=make_embed())
'''
        kinds = {hit["kind"] for hit in audit_source(source)}
        self.assertTrue({"brand_build_spec", "modern_layout", "styled_send", "styled_edit", "styled_upsert"} <= kinds)

    def test_does_not_count_plain_text_messages_as_embed_sends(self):
        source = '''
async def post(channel):
    await channel.send("Hello")
    await channel.send(content="No embed")
    await message.edit(content="Updated")
'''
        kinds = {hit["kind"] for hit in audit_source(source)}
        self.assertFalse({"raw_send_embed", "raw_edit_embed"} & kinds)

    def test_inventory_scans_nested_python_sources_and_skips_tests(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "cogs").mkdir()
            (root / "tests").mkdir()
            (root / "cogs" / "sample.py").write_text(
                "async def f(channel):\n    await channel.send(embed=discord.Embed())\n",
                encoding="utf-8",
            )
            (root / "tests" / "ignored.py").write_text(
                "discord.Embed(title='test')\n", encoding="utf-8"
            )
            inventory = build_inventory(root)
            self.assertEqual(inventory["files_scanned"], 1)
            self.assertEqual(inventory["files_with_discord_design_calls"], 1)
            self.assertIn("cogs/sample.py", inventory["files"])
            self.assertNotIn("tests/ignored.py", inventory["files"])


if __name__ == "__main__":
    unittest.main()
