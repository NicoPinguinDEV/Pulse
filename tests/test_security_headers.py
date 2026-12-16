"""U-13: one consistent set of security headers, same-origin check with Referer fallback, logout via POST."""
import unittest

from fastapi.testclient import TestClient

import pulse_security
import webserver as ws


class HeaderTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(ws.app, raise_server_exceptions=False)

    def test_headers_are_set_once_and_consistently(self):
        response = self.client.get("/team-login", follow_redirects=False)  # "/" is the public site: test_public_site
        headers = response.headers
        self.assertEqual(headers.get("Content-Security-Policy"), pulse_security.CSP)
        self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers.get("Referrer-Policy"), "same-origin")
        self.assertEqual(headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(headers.get("X-Robots-Tag"), "noindex, nofollow")
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertEqual(len(headers.get_list("Referrer-Policy")), 1)

    def test_static_like_files_may_be_cached(self):
        self.assertNotEqual(self.client.get("/sw.js").headers.get("Cache-Control"), "no-store")

    def test_mobile_pwa_assets_are_publicly_cacheable_and_scope_limited(self):
        manifest = self.client.get("/mobile/manifest.webmanifest")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.json()["start_url"], "/mobile")
        self.assertEqual(manifest.headers.get("Cache-Control"), "public, max-age=3600")

        worker = self.client.get("/mobile/sw.js")
        self.assertEqual(worker.status_code, 200)
        self.assertEqual(worker.headers.get("Service-Worker-Allowed"), "/mobile")
        self.assertNotEqual(worker.headers.get("Cache-Control"), "no-store")

        icon = self.client.get("/mobile/icon.svg")
        self.assertEqual(icon.status_code, 200)
        self.assertTrue(icon.headers.get("content-type", "").startswith("image/svg+xml"))

        for path in ("/mobile/icon-192.png", "/mobile/icon-512.png"):
            with self.subTest(path=path):
                raster_icon = self.client.get(path)
                self.assertEqual(raster_icon.status_code, 200)
                self.assertEqual(raster_icon.content[:8], bytes((137, 80, 78, 71, 13, 10, 26, 10)))
                self.assertNotEqual(raster_icon.headers.get("Cache-Control"), "no-store")

    def test_foreign_origin_and_foreign_referer_are_refused(self):
        evil = self.client.post("/logout", headers={"Origin": "https://evil.example"}, follow_redirects=False)
        self.assertEqual(evil.status_code, 403)
        referer_only = self.client.post("/logout", headers={"Referer": "https://evil.example/page"}, follow_redirects=False)
        self.assertEqual(referer_only.status_code, 403)  # before: no Origin header → no check at all
        same = self.client.post("/logout", headers={"Referer": "http://testserver/me"}, follow_redirects=False)
        self.assertEqual(same.status_code, 303)

    def test_same_origin_rules(self):
        h = {"host": "pulse.example"}
        self.assertTrue(pulse_security.same_origin_ok("GET", {**h, "origin": "https://evil.example"}))
        self.assertTrue(pulse_security.same_origin_ok("POST", h))  # API clients without browser headers
        self.assertTrue(pulse_security.same_origin_ok("POST", {**h, "origin": "https://pulse.example"}))
        self.assertFalse(pulse_security.same_origin_ok("POST", {**h, "origin": "null", "referer": "https://x.example/"}))
        # Audit H1: "Origin: null" without Referer (no-referrer page) used to pass
        self.assertFalse(pulse_security.same_origin_ok("POST", {**h, "origin": "null"}))
        self.assertFalse(pulse_security.same_origin_ok("POST", {**h, "origin": "null", "referer": "https://pulse.example/x"}))
        # a session cookie without any source header is a forged browser request; API clients have no cookie
        self.assertFalse(pulse_security.same_origin_ok("POST", {**h, "cookie": "theme=dark; user_session=abc"}))
        self.assertTrue(pulse_security.same_origin_ok("POST", {**h, "cookie": "theme=dark"}))
        self.assertTrue(pulse_security.same_origin_ok("POST", {**h, "cookie": "user_session=abc", "referer": "https://pulse.example/me"}))


class BackRedirectTests(unittest.TestCase):
    def test_message_goes_before_the_anchor(self):
        # before: /admin/discord#logs?msg=… – the browser treated the message as part of the anchor
        self.assertEqual(ws.back("/admin/discord#logs", "Fehler", False).headers["location"],
                         "/admin/discord?msg=Fehler&t=err#logs")
        self.assertEqual(ws.back("/x?a=1#s", "ok").headers["location"], "/x?a=1&msg=ok&t=ok#s")
        self.assertEqual(ws.back("/plain").headers["location"], "/plain")


class LogoutTests(unittest.TestCase):
    def test_get_only_asks_post_logs_out(self):
        client = TestClient(ws.app, raise_server_exceptions=False)
        client.cookies.set("user_session", "abc")
        page = client.get("/logout")
        self.assertEqual(page.status_code, 200)
        self.assertIn('method="post" action="/logout"', page.text)
        self.assertNotIn("user_session=", page.headers.get("set-cookie", ""))
        # browsers always send Origin/Referer on a form POST; a cookie without both is refused (audit H1)
        self.assertEqual(client.post("/logout", follow_redirects=False).status_code, 403)
        done = client.post("/logout", headers={"Referer": "http://testserver/logout"}, follow_redirects=False)
        self.assertEqual(done.status_code, 303)
        self.assertIn('user_session=""', done.headers.get("set-cookie", ""))


if __name__ == "__main__":
    unittest.main()
