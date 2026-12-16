"""Tests for mobile dashboard navigation permission filtering."""
import unittest

from pulse_mobile_dashboard import mobile_navigation


class MobileNavigationTests(unittest.TestCase):
    def test_home_and_team_are_always_available(self):
        items = mobile_navigation({}, False, False)
        self.assertEqual([item[0] for item in items], ["home", "team"])

    def test_shift_navigation_is_permission_gated(self):
        allowed = mobile_navigation({}, False, True)
        denied = mobile_navigation({}, False, False)
        self.assertIn("shifts", [item[0] for item in allowed])
        self.assertNotIn("shifts", [item[0] for item in denied])

    def test_melonly_navigation_is_only_rendered_when_allowed(self):
        denied = mobile_navigation({}, False, False)
        allowed = mobile_navigation({}, True, False)
        self.assertNotIn("melonly", [item[0] for item in denied])
        self.assertIn("melonly", [item[0] for item in allowed])


if __name__ == "__main__":
    unittest.main()
