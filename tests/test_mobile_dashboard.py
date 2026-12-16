"""Tests for mobile dashboard navigation and its isolated PWA shell."""
import unittest

from pulse_mobile_dashboard import (
    MOBILE_ICON_SVG,
    MOBILE_ICON_PNG_192,
    MOBILE_ICON_PNG_512,
    mobile_manifest_payload,
    mobile_navigation,
    mobile_service_worker_source,
    can_view_mobile_shifts,
)


class MobileNavigationTests(unittest.TestCase):
    def test_home_and_team_are_always_available(self):
        items = mobile_navigation({}, False, False)
        self.assertEqual([item[0] for item in items], ["home", "team"])

    def test_shift_navigation_is_permission_gated(self):
        allowed = mobile_navigation({}, False, True)
        denied = mobile_navigation({}, False, False)
        self.assertIn("shifts", [item[0] for item in allowed])
        self.assertNotIn("shifts", [item[0] for item in denied])

    def test_shift_visibility_matches_team_status_permission_rule(self):
        self.assertTrue(can_view_mobile_shifts({"can_view_team_status": True}))
        self.assertTrue(can_view_mobile_shifts({"can_promote": True}))
        self.assertTrue(can_view_mobile_shifts({"is_admin": True}))
        self.assertFalse(can_view_mobile_shifts({}))

    def test_melonly_navigation_is_only_rendered_when_allowed(self):
        denied = mobile_navigation({}, False, False)
        allowed = mobile_navigation({}, True, False)
        self.assertNotIn("melonly", [item[0] for item in denied])
        self.assertIn("melonly", [item[0] for item in allowed])

    def test_mobile_manifest_is_independent_from_desktop_pwa(self):
        manifest = mobile_manifest_payload()
        self.assertEqual(manifest["id"], "/mobile")
        self.assertEqual(manifest["start_url"], "/mobile")
        self.assertEqual(manifest["scope"], "/mobile")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual([item["sizes"] for item in manifest["icons"][:2]], ["192x192", "512x512"])
        self.assertEqual(manifest["icons"][0]["src"], "/mobile/icon-192.png")
        self.assertEqual(MOBILE_ICON_PNG_192[:8], bytes((137, 80, 78, 71, 13, 10, 26, 10)))
        self.assertEqual(MOBILE_ICON_PNG_512[:8], bytes((137, 80, 78, 71, 13, 10, 26, 10)))
        self.assertEqual(
            (int.from_bytes(MOBILE_ICON_PNG_192[16:20], "big"),
             int.from_bytes(MOBILE_ICON_PNG_192[20:24], "big")),
            (192, 192),
        )
        self.assertEqual(
            (int.from_bytes(MOBILE_ICON_PNG_512[16:20], "big"),
             int.from_bytes(MOBILE_ICON_PNG_512[20:24], "big")),
            (512, 512),
        )
        self.assertFalse(manifest["prefer_related_applications"])

    def test_mobile_worker_is_scoped_and_never_caches_private_pages(self):
        source = mobile_service_worker_source()
        self.assertIn('const CACHE_NAME = "pulse-mobile-offline-v1"', source)
        self.assertIn('url.pathname === "/mobile"', source)
        self.assertIn('request.method !== "GET" || request.mode !== "navigate"', source)
        self.assertIn("cache.put(OFFLINE_KEY", source)
        self.assertNotIn("cache.put(request", source)
        self.assertNotIn("pulse-v5", source)

    def test_mobile_app_icon_is_a_scalable_svg(self):
        self.assertIn('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">', MOBILE_ICON_SVG)
        self.assertIn("</svg>", MOBILE_ICON_SVG)


if __name__ == "__main__":
    unittest.main()
