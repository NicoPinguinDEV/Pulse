"""Regression tests for the office system's styled Discord messages."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source_tree():
    return (ROOT / "cogs" / "buero_system.py").read_text(encoding="utf-8")


class OfficeMessageStyleTests(unittest.TestCase):
    def test_all_office_embed_messages_use_the_central_style_helper(self):
        source = source_tree()
        tree = ast.parse(source)
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "send_styled"
        ]
        self.assertEqual(len(calls), 3)
        self.assertNotIn("await ping_channel.send(", source)
        self.assertNotIn("await member.send(embed=embed", source)

    def test_staff_role_ping_allowlist_is_preserved(self):
        source = source_tree()
        self.assertIn("roles=office_roles", source)
        self.assertIn("roles=[arrival_role] if arrival_role else []", source)
        self.assertEqual(source.count("users=False"), 2)
        self.assertEqual(source.count("everyone=False"), 2)
        self.assertEqual(source.count("replied_user=False"), 2)
        self.assertIn("allowed_mentions=discord.AllowedMentions.none()", source)

    def test_message_identity_and_interactive_controls_remain_unchanged(self):
        source = source_tree()
        self.assertIn("message_id=ping_message.id", source)
        self.assertIn('custom_id="buero_uebernehmen_btn"', source)
        self.assertIn("class DMSelectView(PulseView)", source)
        self.assertIn("DMSelectView(office_channels, member.guild.id)", source)


if __name__ == "__main__":
    unittest.main()
