"""Regression tests for the modular webserver composition root."""

import unittest
from pathlib import Path

import webserver


EXPECTED_MODULES = (
    "pulse_web.ui",
    "pulse_web.dashboard",
    "pulse_web.tickets",
    "pulse_web.team",
    "pulse_web.applications",
    "pulse_web.backups",
    "pulse_web.administration",
    "pulse_web.team_actions",
    "pulse_web.action_dispatch",
)

EXPECTED_LEGACY_EXPORTS = (
    "home",
    "dashboard_main",
    "pulse_tickets_dashboard",
    "team_list_page",
    "applications_page",
    "backups_page",
    "settings_page",
)


class WebserverDomainModuleTests(unittest.TestCase):
    def test_domain_modules_load_in_the_previous_registration_order(self):
        actual = tuple(module.__name__ for module in webserver._PULSE_WEB_MODULES)
        from tests.source_catalog import WEB_PARTS
        expected = tuple("pulse_web." + part for module in EXPECTED_MODULES
                         for part in WEB_PARTS.get(module.rsplit(".", 1)[-1], [module.rsplit(".", 1)[-1]]))
        self.assertEqual(actual, expected)

    def test_legacy_webserver_exports_remain_available(self):
        for name in EXPECTED_LEGACY_EXPORTS:
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(webserver, name, None)))

    def test_composition_root_stays_below_four_thousand_lines(self):
        line_count = len(Path(webserver.__file__).read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(line_count, 4_000)

    def test_each_domain_module_stays_below_twenty_five_hundred_lines(self):
        for module in webserver._PULSE_WEB_MODULES:
            with self.subTest(module=module.__name__):
                line_count = len(Path(module.__file__).read_text(encoding="utf-8").splitlines())
                self.assertLessEqual(line_count, 2_500)

    def test_domain_handlers_have_their_own_namespace_and_use_live_services(self):
        for name in EXPECTED_LEGACY_EXPORTS:
            handler = getattr(webserver, name)
            with self.subTest(handler=name):
                self.assertIsNot(handler.__globals__, vars(webserver))
                self.assertIs(handler.__globals__.get("ws"), webserver)

    def test_domain_routers_are_registered_on_the_existing_application(self):
        registered = {(getattr(r, "path", None), method) for r in webserver.app.router.routes for method in (getattr(r, "methods", None) or ())}
        for module in webserver._PULSE_WEB_MODULES:
            router = getattr(module, "router", None)
            if router is not None:
                with self.subTest(module=module.__name__):
                    for route in router.routes:
                        for method in route.methods:
                            self.assertIn((route.path, method), registered)


if __name__ == "__main__":
    unittest.main()
