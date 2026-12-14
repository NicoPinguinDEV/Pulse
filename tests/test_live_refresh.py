"""Audit #70/#117: global event notification on the shared dashboard shell and polling fallback."""
import json
import re
import unittest
from types import SimpleNamespace

import pulse_live_refresh as lr
import pulse_pro


class ScriptTests(unittest.TestCase):
    def test_every_shared_shell_page_gets_the_global_listener(self):
        for page in ("me", "wiki", "tickets", "tasks", "dashboard", "settings", "admin", "unknown", ""):
            with self.subTest(page=page):
                html = lr.script_for(page)
                self.assertIn("pulseLiveBanner", html)
                self.assertIn("/api/events/stream", html)
                self.assertIn("/api/events/poll", html)

    def test_script_uses_all_non_admin_event_domains(self):
        import pulse_events
        html = lr.script_for("wiki")
        match = re.search(r"var domains=(\[[^\]]*\])", html)
        self.assertIsNotNone(match)
        self.assertEqual(tuple(json.loads(match.group(1))), lr.LIVE_DOMAINS)
        self.assertEqual(set(lr.LIVE_DOMAINS), set(pulse_events.DOMAINS))

    def test_sse_cursor_and_poll_fallback_are_present(self):
        html = lr.script_for("*")
        for marker in ("ready", "pulse", "reset", "expired", "setInterval(poll,15000)"):
            with self.subTest(marker=marker):
                self.assertIn(marker, html)
        self.assertIn("document.hidden", html)
        self.assertIn("credentials:'same-origin'", html)
        self.assertIn("errors>=2", html)

    def test_clean_views_refresh_automatically_but_dirty_forms_are_preserved(self):
        html = lr.script_for("tickets")
        self.assertEqual(html.count("location.reload()"), 2)  # guarded automatic refresh plus explicit button
        self.assertIn("function safeRefresh()", html)
        self.assertIn("if(dirty||document.hidden)return", html)
        self.assertIn("setTimeout(function(){refreshTimer=null", html)
        self.assertIn("sessionStorage.setItem(scrollKey", html)
        self.assertIn("addEventListener('input'", html)
        self.assertIn("addEventListener('change'", html)
        self.assertIn("addEventListener('click'", html)

    def test_global_listener_is_injected_by_the_shared_shell_hook(self):
        html = pulse_pro.pro_body_extra()
        self.assertIn("pulseLiveBanner", html)
        self.assertIn("/api/events/poll", html)

    def test_clean_views_patch_safe_live_regions_before_using_the_reload_fallback(self):
        html = lr.script_for("me")
        for marker in (
            "function refreshRegions()",
            "[data-pulse-live-region]",
            "new DOMParser()",
            "document.importNode",
            "replaceWith",
            "pulse:live-updated",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, html)
        self.assertLess(html.index("refreshRegions().then"), html.index("location.reload()"))
        self.assertIn("if(dirty||document.hidden)return false", html)
        self.assertLess(html.index("var pageUrl=location.href"), html.index("return fetch(pageUrl"))
        self.assertIn("location.href!==pageUrl", html)

    def test_personal_home_marks_only_selected_server_rendered_regions(self):
        from pathlib import Path

        source = (Path(__file__).resolve().parents[1] / "pulse_home.py").read_text(encoding="utf-8")
        self.assertIn('data-pulse-live-region="me-stats"', source)
        for region in ("me-week", "me-tickets", "me-status", "me-inbox"):
            with self.subTest(region=region):
                self.assertIn(f'live_region("{region}"', source)

    def test_leadership_dashboard_marks_read_only_live_regions(self):
        from pathlib import Path

        source = (Path(__file__).resolve().parents[1] / "pulse_pro.py").read_text(encoding="utf-8")
        for region in ("dashboard-stats", "dashboard-duty", "dashboard-inbox", "dashboard-activity"):
            with self.subTest(region=region):
                self.assertIn(f'data-pulse-live-region="{region}"', source)


class IntegrationTests(unittest.TestCase):
    def render(self, page):
        ws = SimpleNamespace(esc=lambda v: str(v), render_page=lambda title, ctx, active, body, extra="": body)
        ctx = SimpleNamespace(perms={})
        return pulse_pro.render_pro_page(ws, "T", ctx, page, "<p>Inhalt</p>")

    def test_render_pro_page_does_not_add_a_second_page_specific_listener(self):
        html = self.render("tickets")
        self.assertNotIn("pulseLiveBanner", html)
        self.assertIn("<p>Inhalt</p>", html)


if __name__ == "__main__":
    unittest.main()
