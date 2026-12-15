"""Versioned, guild-scoped moderation reason templates and case references."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pulse_db
import pulse_mod_cases
import pulse_mod_reason_templates as templates


class VersionedReasonTemplateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_patch = patch.object(pulse_db, "DB_PATH", str(Path(self.tmp.name) / "pulse.db"))
        self.db_patch.start()
        pulse_db.init_db()
        self.actor = SimpleNamespace(id=100, display_name="Leitung")

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_create_update_keeps_immutable_versions_and_resolves_exact_version(self):
        first = templates.create_template(
            1,
            "warn",
            "Beleidigung",
            "Wiederholte Beleidigungen im öffentlichen Chat.",
            self.actor.id,
            self.actor.display_name,
        )
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["title"], "Beleidigung")

        second = templates.update_template(
            1,
            first["id"],
            "Wiederholte Beleidigung",
            "Wiederholte Beleidigungen trotz vorheriger Ermahnung im öffentlichen Chat.",
            self.actor.id,
            self.actor.display_name,
        )
        self.assertEqual(second["version"], 2)
        self.assertEqual(templates.get_template(1, first["id"], 1)["body"], "Wiederholte Beleidigungen im öffentlichen Chat.")
        self.assertEqual(templates.get_template(1, first["id"], 2)["body"], second["body"])

        token = templates.selection_token(first["id"], 1)
        reason, template_id, version = templates.resolve_reason(1, "warn", token)
        self.assertEqual(reason, "Wiederholte Beleidigungen im öffentlichen Chat.")
        self.assertEqual((template_id, version), (first["id"], 1))
        self.assertEqual(templates.resolve_reason(1, "warn", "Freie eigene Begründung."), ("Freie eigene Begründung.", None, None))

        versions = templates.list_versions(1, first["id"])
        self.assertEqual([item["version"] for item in versions], [2, 1])
        self.assertEqual(len(templates.list_templates(1, "warn")), 1)

    def test_templates_are_scoped_by_guild_and_action(self):
        first = templates.create_template(
            1, "ban", "Betrugsversuch", "Nachweisbarer Betrugsversuch im Spielbetrieb.",
            self.actor.id, self.actor.display_name,
        )
        self.assertIsNone(templates.get_template(2, first["id"]))
        with self.assertRaises(ValueError):
            templates.resolve_reason(1, "warn", templates.selection_token(first["id"], 1))
        self.assertEqual(templates.list_templates(1, "warn"), [])
        self.assertEqual(len(templates.list_templates(1, "ban")), 1)

    def test_archive_removes_template_from_autocomplete_but_preserves_history(self):
        first = templates.create_template(
            1, "timeout", "Spam", "Wiederholter Spam im öffentlichen Textkanal.",
            self.actor.id, self.actor.display_name,
        )
        self.assertTrue(templates.archive_template(1, first["id"], self.actor.id, "Leitung"))
        self.assertFalse(templates.archive_template(1, first["id"], self.actor.id, "Leitung"))
        self.assertEqual(templates.list_templates(1), [])
        self.assertEqual(templates.list_versions(1, first["id"])[0]["version"], 1)
        with self.assertRaises(ValueError):
            templates.resolve_reason(1, "timeout", templates.selection_token(first["id"], 1))
        with self.assertRaises(ValueError):
            templates.update_template(1, first["id"], "Neue Version", "Ein neuer Begründungstext.", 100, "Leitung")

    def test_invalid_template_input_and_tokens_fail_closed(self):
        with self.assertRaises(ValueError):
            templates.create_template(1, "unknown", "Titel", "Eine gültige Begründung.", 100, "Leitung")
        with self.assertRaises(ValueError):
            templates.create_template(1, "warn", "", "Eine gültige Begründung.", 100, "Leitung")
        with self.assertRaises(ValueError):
            templates.create_template(1, "warn", "Titel", "Kurz", 100, "Leitung")
        with self.assertRaises(ValueError):
            templates.resolve_reason(1, "warn", "@modtpl:kaputt")
        with self.assertRaises(ValueError):
            templates.resolve_reason(1, "warn", "@modtpl:MRT-ABCDEF12:999")

    def test_autocomplete_hides_templates_for_actions_without_both_permission_layers(self):
        import cogs.mod_cases as cog
        warn_template = templates.create_template(
            1, "warn", "Verwarnung", "Wiederholte Beleidigungen im öffentlichen Chat.",
            self.actor.id, self.actor.display_name,
        )
        ban_template = templates.create_template(
            1, "ban", "Ban", "Nachgewiesener Betrugsversuch im Spielbetrieb.",
            self.actor.id, self.actor.display_name,
        )
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=1),
            user=SimpleNamespace(
                id=self.actor.id,
                guild_permissions=SimpleNamespace(
                    moderate_members=True, kick_members=True, ban_members=True, administrator=False
                ),
            ),
        )
        pulse_rights = {"can_moderate_kicks": True, "can_moderate_bans": False}
        with patch.object(cog, "pulse_perms", return_value=pulse_rights):
            choices = cog._reason_template_choices(interaction, "warn", "")
            self.assertEqual([item.name.split(" · v")[0] for item in choices], [warn_template["title"]])
            self.assertEqual(
                cog._reason_template_choices(interaction, "ban", ""),
                [],
            )
        self.assertEqual(templates.list_templates(1, "ban")[0]["id"], ban_template["id"])

    def test_central_library_templates_are_visible_and_resolve_without_migrating_legacy_ids(self):
        import pulse_templates

        central = pulse_templates.create(
            {"is_admin": True},
            1,
            "moderation_reason",
            "warn",
            "Zentrale Verwarnung",
            "{user} erhält eine {aktion}.",
            self.actor.id,
            self.actor.display_name,
        )
        self.assertEqual(central["id"][:4], "TPL-")
        combined = templates.list_templates(1, "warn")
        self.assertIn(central["id"], [item["id"] for item in combined])
        self.assertEqual(
            [item["id"] for item in templates.list_templates(1, "warn", include_central=False)],
            [],
        )
        token = templates.selection_token(central["id"], 1)
        reason, template_id, version = templates.resolve_reason(
            1,
            "warn",
            token,
            values={"user": "Max", "aktion": "Verwarnung"},
        )
        self.assertEqual(reason, "Max erhält eine Verwarnung.")
        self.assertEqual((template_id, version), (central["id"], 1))
        with self.assertRaises(ValueError):
            templates.resolve_reason(1, "ban", token, values={"user": "Max", "aktion": "Ban"})
        self.assertTrue(pulse_templates.archive({"is_admin": True}, 1, central["id"], "900", "Leitung"))
        with self.assertRaises(ValueError):
            templates.resolve_reason(1, "warn", token, values={"user": "Max", "aktion": "Verwarnung"})
        # The existing MRT store and its IDs remain untouched.
        legacy = templates.create_template(1, "warn", "Legacy", "Ein bisheriger Begründungstext.", 100, "Leitung")
        self.assertEqual(templates.get_template(1, legacy["id"])["id"], legacy["id"])

    def test_legacy_moderation_editor_wrappers_write_and_archive_central_tpl_versions(self):
        import pulse_templates

        item = pulse_templates.create(
            {"is_admin": True},
            1,
            "moderation_reason",
            "warn",
            "Vorher",
            "{user} erhält {aktion}.",
            self.actor.id,
            self.actor.display_name,
        )
        updated = templates.update_template(
            1,
            item["id"],
            "Aktualisiert",
            "{user} erhält {aktion} nach erneuter Prüfung.",
            self.actor.id,
            self.actor.display_name,
        )
        self.assertEqual(updated["id"], item["id"])
        self.assertEqual(updated["title"], "Aktualisiert")
        self.assertEqual(updated["version"], 2)
        versions = templates.list_versions(1, item["id"])
        self.assertEqual([row["version"] for row in versions], [2, 1])
        self.assertTrue(templates.archive_template(1, item["id"], self.actor.id, self.actor.display_name))
        self.assertEqual(templates.list_templates(1, "warn"), [])
        self.assertTrue(templates.get_template(1, item["id"])["archived_at"])

    def test_tpl_case_references_remain_readable_through_the_legacy_case_reader(self):
        import pulse_templates

        item = pulse_templates.create(
            {"is_admin": True},
            1,
            "moderation_reason",
            "warn",
            "Zentrale Begründung",
            "{user} erhält {aktion} aufgrund eines nachvollziehbaren Regelverstoßes.",
            self.actor.id,
            self.actor.display_name,
        )
        # Existing case storage keeps the same (id, version) fields for MRT and TPL.
        target = SimpleNamespace(id=200, display_name="Betroffene Person")
        case = pulse_mod_cases.create_case(
            1,
            target,
            "warn",
            "Betroffene Person erhält Verwarnung aufgrund eines nachvollziehbaren Regelverstoßes.",
            "",
            None,
            self.actor,
            reason_template_id=item["id"],
            reason_template_version=item["current_version"],
        )
        stored = pulse_mod_cases.get_case(case["id"])
        self.assertEqual(stored["reason_template_id"], item["id"])
        self.assertEqual(stored["reason_template_version"], item["current_version"])

        # Case-history consumers using the old adapter can resolve the immutable TPL version.
        detail = templates.get_template(1, stored["reason_template_id"], stored["reason_template_version"])
        self.assertTrue(detail["central_library"])
        self.assertEqual(detail["body"], item["body"])
        versions = templates.list_versions(1, item["id"])
        self.assertEqual([(row["version"], row["body"]) for row in versions], [
            (item["current_version"], item["body"])
        ])

    def test_moderation_reader_combines_central_library_and_legacy_templates_by_action(self):
        import pulse_templates

        old = templates.create_template(
            1, "warn", "Alter Speicher", "Bestehender MRT-Begründungstext.",
            self.actor.id, self.actor.display_name,
        )
        central = pulse_templates.create(
            {"is_admin": True},
            1,
            "moderation_reason",
            "warn",
            "Zentrale Vorlage",
            "{user} erhält {aktion}.",
            self.actor.id,
            self.actor.display_name,
        )
        warn_rows = templates.list_templates(1, "warn")
        self.assertEqual({row["id"] for row in warn_rows}, {old["id"], central["id"]})
        self.assertTrue(next(row for row in warn_rows if row["id"] == central["id"])["central_library"])
        self.assertEqual(
            [row["id"] for row in templates.list_templates(1, "warn", include_central=False)],
            [old["id"]],
        )
        self.assertEqual(
            [row["id"] for row in templates.list_templates(1, "ban")],
            [],
        )
        token = templates.selection_token(central["id"], 1)
        self.assertEqual(
            templates.resolve_reason(
                1, "warn", token, values={"user": "Max", "aktion": "Verwarnung"}
            ),
            ("Max erhält Verwarnung.", central["id"], 1),
        )
        self.assertTrue(
            pulse_templates.archive({"is_admin": True}, 1, central["id"], self.actor.id, self.actor.display_name)
        )
        self.assertNotIn(
            central["id"],
            [row["id"] for row in templates.list_templates(1, "warn")],
        )
        with self.assertRaises(ValueError):
            templates.resolve_reason(
                1, "warn", token, values={"user": "Max", "aktion": "Verwarnung"}
            )
        # Legacy versions and identifiers remain addressable after central use is enabled.
        self.assertEqual(templates.get_template(1, old["id"])["id"], old["id"])

    def test_archived_central_moderation_entry_does_not_reactivate_matching_legacy_entry(self):
        import pulse_templates

        old = templates.create_template(
            1, "warn", "Zentrale Verwarnung", "Alter MRT-Text.",
            self.actor.id, self.actor.display_name,
        )
        central = pulse_templates.create(
            {"is_admin": True},
            1,
            "moderation_reason",
            "warn",
            "Zentrale Verwarnung",
            "{user} erhält {aktion}.",
            self.actor.id,
            self.actor.display_name,
        )
        self.assertEqual(
            [row["id"] for row in templates.list_templates(1, "warn")],
            [central["id"]],
        )
        self.assertTrue(
            pulse_templates.archive(
                {"is_admin": True}, 1, central["id"], self.actor.id, self.actor.display_name
            )
        )
        self.assertEqual(templates.list_templates(1, "warn"), [])
        self.assertEqual(templates.get_template(1, old["id"])["id"], old["id"])

    def test_selected_version_is_stored_in_moderation_case_and_backup(self):
        template = templates.create_template(
            1, "warn", "Beleidigung", "Wiederholte Beleidigungen im öffentlichen Chat.",
            self.actor.id, self.actor.display_name,
        )
        reason, template_id, version = templates.resolve_reason(
            1, "warn", templates.selection_token(template["id"], 1)
        )
        target = SimpleNamespace(id=200, display_name="Bürger")
        case = pulse_mod_cases.create_case(
            1, target, "warn", reason, "", None, self.actor,
            reason_template_id=template_id,
            reason_template_version=version,
        )
        stored = pulse_mod_cases.get_case(case["id"])
        self.assertEqual(stored["reason"], reason)
        self.assertEqual(stored["reason_template_id"], template["id"])
        self.assertEqual(stored["reason_template_version"], 1)

        state = pulse_db.export_state()
        self.assertIn("mod_cases", state)
        self.assertEqual(len(state["mod_cases"]), 1)
        self.assertEqual(state["mod_cases"][0]["id"], case["id"])
        self.assertEqual(len(state["mod_reason_templates"]), 1)
        self.assertEqual(len(state["mod_reason_template_versions"]), 1)

        with pulse_db.connect() as db:
            db.execute("DELETE FROM mod_cases")
            db.execute("DELETE FROM mod_reason_templates")
        pulse_db.import_state(state)
        restored_case = pulse_mod_cases.get_case(case["id"])
        self.assertEqual(restored_case["reason_template_id"], template["id"])
        self.assertEqual(restored_case["reason_template_version"], 1)
        self.assertEqual(templates.get_template(1, template["id"], 1)["body"], reason)


if __name__ == "__main__":
    unittest.main()
