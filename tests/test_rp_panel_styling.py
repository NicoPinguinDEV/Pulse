"""Regression tests for the persistent RP management panel presentation."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_method(path: str, name: str) -> str:
    source = (ROOT / path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    matches = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    if not matches:
        raise AssertionError(f"Method {name!r} missing in {path}")
    return ast.get_source_segment(source, matches[0]) or ""


class RPPanelStyleTests(unittest.TestCase):
    def test_setup_uses_styled_helper_without_changing_persistent_select(self):
        source = (ROOT / "cogs" / "rp_verwaltung.py").read_text(encoding="utf-8")
        setup = read_method("cogs/rp_verwaltung.py", "setup_rp")
        load = read_method("cogs/rp_verwaltung.py", "cog_load")
        self.assertIn("await send_styled(", setup)
        self.assertIn("allowed_mentions=discord.AllowedMentions.none()", setup)
        self.assertNotIn("interaction.channel.send(embed=embed, view=RPView())", setup)
        self.assertIn('custom_id="rp_verwaltung_select"', source)
        self.assertIn("self.add_item(RPSelect())", source)
        self.assertIn("self.bot.add_view(RPView())", load)

    def test_management_permission_gate_is_still_on_setup_command(self):
        source = (ROOT / "cogs" / "rp_verwaltung.py").read_text(encoding="utf-8")
        self.assertIn('@app_commands.checks.has_permissions(administrator=True)', source)
        self.assertIn("can_use_rp_panel(interaction.guild, interaction.user)", source)


if __name__ == "__main__":
    unittest.main()
