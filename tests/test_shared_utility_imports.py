"""Compatibility checks for canonical shared packages and their legacy import paths."""
from __future__ import annotations

import importlib
import unittest


SHARED_MODULES = {
    "pulse_activity_utils": "pulse_shared.utils.activity",
    "pulse_cockpit_utils": "pulse_shared.utils.cockpit",
    "pulse_home_utils": "pulse_shared.utils.home",
    "pulse_nickname_utils": "pulse_shared.utils.nickname",
    "pulse_role_utils": "pulse_shared.utils.roles",
    "pulse_social_utils": "pulse_shared.utils.social",
    "pulse_shift_utils": "pulse_shared.utils.shifts",
    "pulse_voice_support_utils": "pulse_shared.utils.voice_support",
    "pulse_channel_rename_utils": "pulse_shared.utils.channel_rename",
    "pulse_time": "pulse_shared.utils.time",
    "pulse_safe_path": "pulse_shared.utils.safe_path",
    "pulse_scheduled_announcements": "pulse_shared.services.scheduled_announcements",
    "pulse_training_assignments": "pulse_shared.services.training_assignments",
    "pulse_application_duplicates": "pulse_shared.utils.application_duplicates",
    "pulse_shift_reminders": "pulse_shared.utils.shift_reminders",
    "pulse_schedule_rules": "pulse_shared.utils.schedule_rules",
    "pulse_staffing_forecast": "pulse_shared.utils.staffing_forecast",
}

CANONICAL_ONLY_MODULES = ("pulse_shared.services.wiki",)


class SharedModuleImportCompatibilityTests(unittest.TestCase):
    def test_legacy_import_names_resolve_to_the_canonical_module_objects(self):
        for legacy_name, canonical_name in SHARED_MODULES.items():
            with self.subTest(legacy_name=legacy_name):
                legacy_module = importlib.import_module(legacy_name)
                canonical_module = importlib.import_module(canonical_name)
                self.assertIs(legacy_module, canonical_module)

    def test_canonical_modules_are_importable_without_discord_integrations(self):
        for canonical_name in (*SHARED_MODULES.values(), *CANONICAL_ONLY_MODULES):
            with self.subTest(canonical_name=canonical_name):
                module = importlib.import_module(canonical_name)
                self.assertEqual(module.__name__, canonical_name)


if __name__ == "__main__":
    unittest.main()
