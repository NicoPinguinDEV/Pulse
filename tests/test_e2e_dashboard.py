"""E2E: Dashboard im echten Browser (Playwright) – Navigation, Formulare speichern, Ergebnis/Persistenz prüfen,
ungültige Eingaben, Serverfehler, Rechte sowie Lade-, Fehler- und Leerzustände, Scrollposition, Desktop und Mobil.

Startet tools/preview_server.py (127.0.0.1, Fake-Login, Fake-Guild, temporäre Daten – kein Discord, kein OAuth,
GitHub-Abgleich abgeschaltet) und steuert Chromium headless. Externe Requests (Tailwind-CDN, Discord-CDN …) werden
blockiert, damit der Test hermetisch bleibt. Serverfehler werden über die nur mit --e2e-hooks registrierten
/__preview/-Schalter des Preview-Prozesses ausgelöst (echter Wartungsmodus bzw. echte Fehlerseite).

Ohne Playwright/Chromium wird der Test übersprungen. Mit PULSE_E2E=1 (CI-Job „e2e“) ist ein fehlendes Playwright
ein Fehler statt eines Skips.

    python -m pip install -r requirements-dev.txt
    python -m playwright install chromium
    python -m unittest tests.test_e2e_dashboard -v
"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = os.environ.get("PULSE_E2E") == "1"

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # optional dev dependency
    sync_playwright = None
    PlaywrightError = Exception
    PlaywrightTimeoutError = TimeoutError


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _wait_for_port(port: int, proc: subprocess.Popen, log: Path, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Preview-Server beendet (Exit {proc.returncode}):\n{log.read_text(encoding='utf-8', errors='replace')[-4000:]}")
        if _port_open(port):
            return
        time.sleep(0.2)
    raise TimeoutError(f"Preview-Server auf Port {port} nicht erreichbar")


def _block_external(route):
    url = route.request.url
    if url.startswith("http://127.0.0.1"):
        route.continue_()
    else:
        route.abort()


@unittest.skipIf(sync_playwright is None and not REQUIRED, "Playwright nicht installiert (requirements-dev.txt)")
class _PreviewE2EBase(unittest.TestCase):
    ROLE = "admin"
    EXTRA_ARGS: tuple = ()

    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            raise RuntimeError("PULSE_E2E=1, aber Playwright ist nicht installiert")
        cls.tmp = tempfile.TemporaryDirectory(prefix="pulse-e2e-")
        cls.port = _free_port()
        env = dict(os.environ, PYTHONUTF8="1", TMP=cls.tmp.name, TEMP=cls.tmp.name, TMPDIR=cls.tmp.name,
                   PULSE_GITHUB_REPO="")  # Server Control Center: kein Request an api.github.com
        for secret in ("DISCORD_TOKEN", "PULSE_HOST_AGENT_URL", "PULSE_HOST_AGENT_TOKEN"):
            env.pop(secret, None)
        # Ausgabe in eine Datei, nicht in eine PIPE: eine nie gelesene PIPE läuft bei vielen Log-/Traceback-Zeilen
        # voll und blockiert dann den Server (Tests liefen danach in Timeouts).
        cls.log = Path(cls.tmp.name) / "preview-server.log"
        cls.log_handle = cls.log.open("w", encoding="utf-8")
        cls.server = subprocess.Popen(
            [sys.executable, str(ROOT / "tools" / "preview_server.py"), "--port", str(cls.port), "--role", cls.ROLE,
             "--e2e-hooks", *cls.EXTRA_ARGS],
            cwd=ROOT, env=env, stdout=cls.log_handle, stderr=subprocess.STDOUT)
        try:
            _wait_for_port(cls.port, cls.server, cls.log)
            cls.pw = sync_playwright().start()
            try:
                cls.browser = cls.pw.chromium.launch()
            except PlaywrightError as exc:
                cls.pw.stop()
                if REQUIRED:
                    raise
                raise unittest.SkipTest(f"Chromium fehlt (python -m playwright install chromium): {exc}") from exc
        except BaseException:
            cls._stop_server()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls._stop_server()

    @classmethod
    def _stop_server(cls):
        cls.server.terminate()
        try:
            cls.server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.server.kill()
            cls.server.wait(timeout=10)
        cls.log_handle.close()
        cls.tmp.cleanup()
        # Kein Prozess darf den Port weiter belegen (sonst laufen Folgetests gegen einen alten Server).
        if _port_open(cls.port):
            raise RuntimeError(f"Preview-Server lauscht nach dem Beenden noch auf Port {cls.port}")

    def _page(self, **context_args):
        show_tutorial = bool(context_args.pop("show_tutorial", False))
        context = self.browser.new_context(**context_args)
        self.addCleanup(context.close)
        context.route("**/*", _block_external)
        page = context.new_page()
        if not show_tutorial:
            # Keep the existing dashboard E2E flows focused on their own feature.
            # Dedicated tutorial tests opt in to the real first-run experience below.
            page.add_init_script(
                """document.addEventListener('DOMContentLoaded', () => {
                  const account = document.getElementById('pulseTutorialAccount');
                  if (!account) return;
                  // Suppress onboarding in unrelated E2E cases without triggering the
                  // legacy localStorage-to-server migration request.
                  account.dataset.pulseTutorialCompleted = '1';
                }, {once: true});"""
            )
        page.set_default_timeout(15_000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        return page, errors

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def _config(self) -> dict:
        """Gespeicherte Config der Preview-Instanz (liegt im temporären Datenordner des Servers)."""
        files = list(Path(self.tmp.name).glob("pulse-preview-*/config.json"))
        self.assertEqual(len(files), 1, files)
        return json.loads(files[0].read_text(encoding="utf-8"))

    def _toast(self, page, role: str) -> str:
        return page.locator(f'#toast[role="{role}"]').inner_text()


class SeasonalDesignE2ETests(_PreviewE2EBase):
    def test_light_design_can_disable_effects_and_reset_to_original(self):
        page, errors = self._page(viewport={"width": 1440, "height": 900})
        page.clock.set_fixed_time(datetime(2026, 12, 26, 12, tzinfo=timezone.utc))
        self.assertEqual(page.goto(self._url("/dashboard")).status, 200)
        settings = page.get_by_role("button", name="Persönliche Einstellungen")
        settings.click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        for field, value in (("theme", "light"), ("backdrop", "plain"), ("motion", "off"),
                             ("particles", "off"), ("cursor", "system")):
            dialog.locator(f"select[name={field}]").select_option(value)
        dialog.get_by_label("Schneeflocken und Konfetti anzeigen").uncheck()
        dialog.get_by_role("button", name="Einstellungen schließen").click()
        page.reload()
        html = page.locator("html")
        self.assertEqual(html.evaluate("(el) => getComputedStyle(el).backgroundColor"), "rgb(244, 244, 245)")
        self.assertEqual(html.get_attribute("data-appearance-motion"), "off")
        self.assertFalse(page.evaluate("window.PulseParticles.stats().running"))
        self.assertEqual(page.locator(".pulse-season-particles").count(), 0)
        self.assertEqual(page.evaluate("document.getAnimations().length"), 0)
        self.assertNotEqual(settings.evaluate("(el) => getComputedStyle(el).cursor"), "none")

        settings.click()
        dialog.get_by_role("button", name="Design zurücksetzen").click()
        dialog.get_by_role("button", name="Einstellungen schließen").click()
        self.assertTrue(page.evaluate("window.PulseParticles.stats().running"))
        self.assertTrue(page.get_by_text("Frohe Weihnachten!", exact=True).is_visible())
        self.assertEqual(errors, [])

    def test_snow_toggle_persists_and_berlin_midnight_changes_the_design(self):
        page, errors = self._page(timezone_id="America/Los_Angeles")
        # December 30 in Berlin, still afternoon in the browser's timezone.
        page.clock.install(time=datetime(2026, 12, 30, 22, 58, 50, tzinfo=timezone.utc))
        self.assertEqual(page.goto(self._url("/dashboard")).status, 200)
        snow = page.get_by_role("button", name="Schneeflocken", exact=True)
        self.assertEqual(snow.get_attribute("aria-pressed"), "true")
        particles = page.locator(".pulse-season-particles")
        self.assertEqual(particles.locator("span").count(), 24)
        self.assertTrue(page.evaluate("window.PulseParticles.stats().running"))
        self.assertEqual(page.locator("#pulseParticles").evaluate("(el) => getComputedStyle(el).visibility"), "visible")
        snow.click()
        self.assertEqual(snow.get_attribute("aria-pressed"), "false")
        self.assertEqual(particles.count(), 0)
        self.assertTrue(page.evaluate("window.PulseParticles.stats().running"))
        page.reload()
        self.assertEqual(snow.get_attribute("aria-pressed"), "false")

        page.clock.fast_forward(85_000)
        page.get_by_text("Guten Rutsch!", exact=True).wait_for()
        confetti = page.get_by_role("button", name="Konfetti", exact=True)
        self.assertEqual(confetti.get_attribute("aria-pressed"), "false")
        confetti.click()
        self.assertEqual(confetti.get_attribute("aria-pressed"), "true")
        self.assertEqual(particles.locator("span").count(), 24)
        self.assertEqual(errors, [])

    def test_new_year_mobile_reduced_motion_and_return_to_regular_design(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, reduced_motion="reduce")
        page.clock.set_fixed_time(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
        self.assertEqual(page.goto(self._url("/dashboard")).status, 200)
        page.get_by_text("Frohes neues Jahr!", exact=True).wait_for()
        self.assertTrue(page.get_by_role("button", name="Konfetti", exact=True).is_disabled())
        self.assertEqual(page.locator(".pulse-season-particles").count(), 0)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 1)

        page.clock.set_fixed_time(datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc))
        page.reload()
        self.assertEqual(page.locator(".pulse-season-banner").count(), 0)
        self.assertIsNone(page.locator("html").get_attribute("data-pulse-season"))
        self.assertEqual(errors, [])


class DashboardSaveE2ETests(_PreviewE2EBase):
    def test_voice_support_saves_one_waiting_music_file(self):
        page, errors = self._page()
        self.assertEqual(page.goto(self._url("/voice-support")).status, 200)
        settings = page.locator('form[action="/voice-support/save"]')
        self.assertEqual(settings.locator('input[type="file"]').count(), 1)
        self.assertIn("auch außerhalb der Supportzeiten", page.locator("#waiting-music").inner_text())

        upload = settings.locator('input[name="waiting_music_file"]')
        upload.set_input_files(str(ROOT / "assets" / "waiting_lounge.mp3"))
        with page.expect_navigation():
            settings.get_by_role("button", name="Support-System speichern").click()
        self.assertIn("gespeichert", self._toast(page, "status"))
        self.assertIn("waiting_lounge.mp3", page.locator("#waiting-music").inner_text())

        upload.set_input_files({"name": "kaputt.mp3", "mimeType": "audio/mpeg", "buffer": b"not audio" * 25})
        with page.expect_navigation():
            settings.get_by_role("button", name="Support-System speichern").click()
        self.assertIn("beschädigt", self._toast(page, "alert"))
        self.assertIn("waiting_lounge.mp3", page.locator("#waiting-music").inner_text())
        self.assertEqual(errors, [])

    def _goal_input(self, page):
        # Aktiver Handler: pulse_pro überschreibt /settings, Formular postet an /settings/pro-goal
        return page.locator('form[action="/settings/pro-goal"] input[name="weekly_goal"]')

    def _submit(self, page, field):
        with page.expect_navigation():
            field.locator("xpath=ancestor::form").locator('button:not([type="button"])').first.click()

    def _save_weekly_goal(self, page, value: str):
        response = page.goto(self._url("/settings"))
        self.assertEqual(response.status, 200)
        goal = self._goal_input(page)
        goal.fill(value)
        self._submit(page, goal)

    def _assert_ok_toast(self, page):
        self.assertIn("Wochenziel gespeichert.", self._toast(page, "status"))

    def test_weekly_goal_save_roundtrip_desktop(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self._save_weekly_goal(page, "4.5")

        self.assertTrue(page.url.endswith("/settings"), page.url)  # ?msg=… entfernt das Frontend per replaceState
        self._assert_ok_toast(page)
        self.assertEqual(self._goal_input(page).input_value(), "4.5")
        # Persistenz: frische Seite liest den gespeicherten Wert aus der Config
        page.goto(self._url("/settings"))
        self.assertEqual(self._goal_input(page).input_value(), "4.5")
        self.assertEqual(self._config().get("weekly_goal_hours"), 4.5)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_weekly_goal_save_mobile(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        self._save_weekly_goal(page, "6")
        self._assert_ok_toast(page)
        self.assertEqual(self._goal_input(page).input_value(), "6")
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        self.assertLessEqual(overflow, 1, "Horizontaler Überlauf auf Mobilgerät")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_out_of_range_weekly_goal_is_clamped_server_side(self):
        page, _ = self._page()
        page.goto(self._url("/settings"))
        # Browser-Validierung (min/max) umgehen: der Server muss den Bereich selbst erzwingen (0,5–100)
        self._goal_input(page).evaluate("el => { el.removeAttribute('min'); el.removeAttribute('max'); }")
        self._goal_input(page).fill("500")
        self._submit(page, self._goal_input(page))
        page.goto(self._url("/settings"))
        self.assertEqual(self._goal_input(page).input_value(), "100")

    def test_dashboard_profile_invalid_then_saved_with_scroll_restore(self):
        """Zwischenrolle: leerer Name wird serverseitig abgelehnt (nichts gespeichert), gültiger Name wird
        gespeichert und nach Neuladen angezeigt; nach dem Speichern bleibt die Scrollposition erhalten."""
        page, errors = self._page(viewport={"width": 1366, "height": 800})
        page.goto(self._url("/settings"))
        form = page.locator('form[action="/settings/dashboard-profile/save"]').first
        name = form.locator('input[name="dashboard_profile_name"]')
        before = len(self._config().get("dashboard_roles", {}))

        # Ungültig: Browser-"required" entfernen, Server muss selbst ablehnen
        name.evaluate("el => el.removeAttribute('required')")
        name.fill("   ")
        self._submit(page, name)
        self.assertIn("Bitte gib einen Namen", self._toast(page, "alert"))
        self.assertEqual(len(self._config().get("dashboard_roles", {})), before, "Ungültige Eingabe wurde gespeichert")

        # Gültig: Formular in die Mitte scrollen, speichern, Scrollposition und Ergebnis prüfen
        form = page.locator('form[action="/settings/dashboard-profile/save"]').first
        name = form.locator('input[name="dashboard_profile_name"]')
        name.scroll_into_view_if_needed()
        y_before = page.evaluate("window.scrollY")
        self.assertGreater(y_before, 100, "Formular liegt nicht unterhalb des ersten Bildschirms – Test sinnlos")
        name.fill("E2E Support-Rechte")
        form.locator('input[name="dashboard_discord_roles"][value="100"]').check()
        self._submit(page, name)
        self.assertIn("E2E Support-Rechte", self._toast(page, "status"))
        page.wait_for_function(f"Math.abs(window.scrollY - {y_before}) < 150")

        profiles = self._config().get("dashboard_roles", {})
        self.assertEqual(len(profiles), before + 1)
        saved = next(p for p in profiles.values() if p.get("name") == "E2E Support-Rechte")
        self.assertEqual(saved.get("discord_role_ids"), [100])
        page.goto(self._url("/settings"))
        self.assertEqual(page.evaluate("window.scrollY"), 0, "Normale Navigation darf keine alte Scrollposition setzen")
        self.assertGreater(page.get_by_text("E2E Support-Rechte").count(), 0)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_save_during_maintenance_shows_error_and_keeps_data(self):
        """Serverseitiger Speicherfehler (echter Wiederherstellungs-Sperrmodus): 503-Seite, Wert unverändert."""
        page, _ = self._page()
        page.goto(self._url("/settings"))
        old = self._goal_input(page).input_value()
        new = "7.5" if old != "7.5" else "8"

        def maintenance(on: bool):
            result = page.evaluate(
                "on => fetch('/__preview/maintenance', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                " body: JSON.stringify({on})}).then(r => r.json())", on)
            self.assertEqual(result.get("maintenance"), on)

        maintenance(True)
        self.addCleanup(lambda: page.is_closed() or maintenance(False))
        self._goal_input(page).fill(new)
        with page.expect_navigation():
            self._goal_input(page).locator("xpath=ancestor::form").locator("button").first.click()
        self.assertIn("Änderung nicht gespeichert", page.content())
        maintenance(False)

        page.goto(self._url("/settings"))
        self.assertEqual(self._goal_input(page).input_value(), old, "Wert trotz Schreibsperre geändert")

    def test_unexpected_server_error_and_unknown_route_pages(self):
        page, _ = self._page()
        response = page.goto(self._url("/__preview/fail"))
        self.assertEqual(response.status, 500)
        self.assertIn("Da ist etwas schiefgelaufen", page.content())
        self.assertIn("Fehler-ID", page.content())
        self.assertNotIn("Traceback", page.content())  # Details nur im Log

        response = page.goto(self._url("/gibt-es-nicht"))
        self.assertEqual(response.status, 404)
        self.assertGreater(page.get_by_role("link", name="Zum Dashboard").count(), 0)


class DashboardNavigationE2ETests(_PreviewE2EBase):
    def test_sidebar_navigation_desktop(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        response = page.goto(self._url("/me"))
        self.assertEqual(response.status, 200)
        sidebar = page.locator("#pulseSidebar")
        group_for_href = {
            "/team": "Team",
            "/tickets": "Support",
            "/stats": "Auswertung",
            "/me": "Mein Bereich",
        }
        for href, title in (("/team", "Teamliste"), ("/tickets", "Ticket-Zentrale"), ("/stats", "Team-Analytics"),
                            ("/me", "Mein Pulse")):
            with self.subTest(href=href):
                # Main navigation groups are intentionally collapsed unless they
                # contain the active page. Open the requested group before clicking.
                group = sidebar.locator("details.pulse-primary-group").filter(
                    has_text=group_for_href[href]
                ).first
                self.assertEqual(group.count(), 1, f"Navigationsgruppe fehlt: {group_for_href[href]}")
                if group.get_attribute("open") is None:
                    group.locator("summary").click()
                with page.expect_navigation() as nav:
                    sidebar.locator(f'a[href="{href}"]').first.click()
                self.assertEqual(nav.value.status, 200, href)
                self.assertTrue(page.url.endswith(href), page.url)
                self.assertIn(title, page.content())
                self.assertEqual(page.evaluate("window.scrollY"), 0)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_sidebar_groups_and_desktop_collapse_controls(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        sidebar = page.locator("#pulseSidebar")

        for name in ("Mein Bereich", "Team", "Support", "Recruiting", "Planung", "Auswertung"):
            with self.subTest(group=name):
                group = sidebar.locator("details.pulse-primary-group").filter(has_text=name)
                self.assertEqual(group.count(), 1, f"Navigationsgruppe fehlt: {name}")
                self.assertTrue(group.locator("summary").is_visible())

        collapse = page.locator("#pulseSidebarCollapseBtn")
        self.assertTrue(collapse.is_visible(), "Desktop-Klappbutton fehlt")
        self.assertEqual(collapse.get_attribute("aria-pressed"), "false")
        collapse.click()
        self.assertIn("pulse-sidebar-collapsed", sidebar.get_attribute("class"))
        self.assertEqual(collapse.get_attribute("aria-pressed"), "true")
        self.assertEqual(page.evaluate("localStorage.getItem('pulse.sidebar.collapsed')"), "1")

        page.reload()
        sidebar = page.locator("#pulseSidebar")
        collapse = page.locator("#pulseSidebarCollapseBtn")
        self.assertIn("pulse-sidebar-collapsed", sidebar.get_attribute("class"))
        self.assertEqual(collapse.get_attribute("aria-pressed"), "true")
        collapse.click()
        self.assertNotIn("pulse-sidebar-collapsed", sidebar.get_attribute("class"))
        self.assertEqual(collapse.get_attribute("aria-pressed"), "false")
        self.assertEqual(page.evaluate("localStorage.getItem('pulse.sidebar.collapsed')"), "0")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_empty_states_render(self):
        page, _ = self._page()
        page.goto(self._url("/tickets"))
        self.assertGreater(page.locator(".pulse-empty").count(), 0, "Ticket-Zentrale ohne Leerzustand")
        page.goto(self._url("/warns"))
        self.assertIn("Keine passenden Verwarnungen gefunden.", page.locator(".pulse-empty").first.inner_text())

    def test_mobile_layout_without_horizontal_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        for path in ("/me", "/team", "/tickets", "/settings", "/admin/server"):
            with self.subTest(path=path):
                self.assertEqual(page.goto(self._url(path)).status, 200)
                overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                self.assertLessEqual(overflow, 1, f"Horizontaler Überlauf auf {path}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_server_control_center_loading_loaded_and_error_states(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        page.goto(self._url("/admin/server"))
        diagnose = page.locator("#scc-diagnose")
        self.assertIn("Wird geladen", diagnose.inner_text())  # Ladezustand vor dem ersten Abruf

        page.locator('.scc-tab[data-tab="diagnose"]').click()
        page.wait_for_function("!document.querySelector('#scc-diagnose').innerText.includes('Wird geladen')")
        self.assertGreater(diagnose.locator(".scc-finding, .scc-banner").count(), 0, diagnose.inner_html())

        # Fehlerzustände: API antwortet mit 500 bzw. ist nicht erreichbar
        page.route("**/admin/server/api/diagnose", lambda r: r.fulfill(
            status=500, content_type="application/json", body='{"detail": "Interner Fehler", "error_id": "E2E001"}'))
        page.locator('[data-refresh="diagnose"]').click()
        page.wait_for_function("document.querySelector('#scc-diagnose').innerText.includes('Nicht verfügbar')")
        self.assertIn("Interner Fehler", diagnose.inner_text())

        page.unroute("**/admin/server/api/diagnose")
        page.route("**/admin/server/api/diagnose", lambda r: r.abort())
        page.locator('[data-refresh="diagnose"]').click()
        page.wait_for_function("document.querySelector('#scc-diagnose').innerText.includes('Laden fehlgeschlagen')")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class MyPulseE2ETests(_PreviewE2EBase):
    def test_live_refresh_preserves_input_started_while_fetching(self):
        page, errors = self._page()
        page.add_init_script("""
            window.EventSource = class extends EventTarget {
                constructor() { super(); window.liveEvents = this; }
                close() {}
            };
            const fetchPage = window.fetch.bind(window);
            window.fetch = (url, options) => {
                if (url === location.href && options?.headers?.Accept === 'text/html') {
                    return new Promise(resolve => {
                        window.finishLiveRefresh = () => resolve(new Response('', {status: 503}));
                    });
                }
                return fetchPage(url, options);
            };
        """)
        page.goto(self._url("/me"))
        page.wait_for_function("window.liveEvents !== undefined")
        page.evaluate("window.liveEvents.dispatchEvent(new MessageEvent('pulse', {data: '{\"domain\":\"team\"}'}))")
        page.wait_for_function("window.finishLiveRefresh !== undefined")
        reason = page.get_by_label("Grund", exact=True)
        reason.fill("Noch nicht gespeicherter Entwurf")
        page.evaluate("""() => {
            window.finishLiveRefresh();
            return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        }""")
        self.assertEqual(reason.input_value(), "Noch nicht gespeicherter Entwurf")
        self.assertTrue(page.get_by_role("button", name="Aktualisieren", exact=True).is_visible())
        self.assertEqual(errors, [])

    def test_melonly_opens_selected_player_when_exact_lookup_fails(self):
        page, errors = self._page()
        page.route("**/api/roblox-search?*", lambda route: route.fulfill(json={
            "success": True, "users": [{"id": "123456", "name": "TestPlayer", "displayName": "Test Player"}],
        }))
        page.route("**/api/roblox-user?*", lambda route: route.fulfill(json={
            "success": False, "message": "Roblox ist gerade nicht erreichbar",
        }))
        page.goto(self._url("/me"))
        page.get_by_label("Roblox-Spieler suchen").fill("Te")
        page.locator("#melonlySuggestions").get_by_role("button", name="TestPlayer", exact=False).click()
        player_file = page.locator("#melonlyFileCard")
        player_file.wait_for(state="visible", timeout=5_000)
        self.assertIn("123456", player_file.inner_text())
        self.assertEqual(page.locator("#melonlyId").input_value(), "123456")
        self.assertEqual(errors, [])

    def test_three_column_layout_and_expanded_recent_history(self):
        logs_file = next(Path(self.tmp.name).glob("pulse-preview-*")) / "logs.json"
        logs_file.write_text(json.dumps([
            {"id": f"log_{i}", "target_user": f"PreviewPlayer{i:02}", "type": "Warn"}
            for i in range(15)
        ]), encoding="utf-8")
        for width in (1600, 390):
            with self.subTest(width=width):
                page, errors = self._page(viewport={"width": width, "height": 900}, has_touch=width < 500)
                self.assertEqual(page.goto(self._url("/me")).status, 200)
                hero = page.get_by_role("region", name="Schichtsteuerung").bounding_box()
                form = page.get_by_role("region", name="Melonly", exact=True).bounding_box()
                history = page.locator("#melonlyGlobal").bounding_box()
                entries = page.locator("#melonlyGlobal").get_by_role("listitem")
                self.assertEqual(entries.count(), 8)
                self.assertIn("PreviewPlayer14", entries.first.inner_text())
                self.assertIn("PreviewPlayer07", entries.last.inner_text())
                chart = page.get_by_role("list", name="Schichtdauer je Tag")
                self.assertEqual(chart.get_by_role("listitem").count(), 7)
                self.assertGreater(chart.bounding_box()["y"], history["y"] + history["height"])
                if width > 1120:
                    self.assertAlmostEqual(form["y"], hero["y"], delta=1)
                    self.assertAlmostEqual(form["y"], history["y"], delta=1)
                    self.assertGreater(form["x"], hero["x"] + hero["width"])
                    self.assertGreater(history["x"], form["x"] + form["width"])
                else:
                    self.assertGreater(form["y"], hero["y"] + hero["height"])
                    self.assertGreater(history["y"], form["y"] + form["height"])
                    self.assertAlmostEqual(form["width"], history["width"], delta=1)
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 1)
                if width > 1120:
                    with page.expect_navigation():
                        page.get_by_role("link", name="Ältere").click()
                    self.assertIn("Seite 2 von 2", page.get_by_role("navigation", name="Seiten im Melonly-Verlauf").inner_text())
                    self.assertEqual(entries.count(), 7)
                    self.assertIn("PreviewPlayer06", entries.first.inner_text())
                    self.assertIn("PreviewPlayer00", entries.last.inner_text())
                    with page.expect_navigation():
                        page.get_by_role("link", name="Neuere").click()
                    self.assertIn("PreviewPlayer14", entries.first.inner_text())
                self.assertEqual(errors, [])

    def test_shift_profile_hover_keyboard_touch_and_end(self):
        started = datetime.now(timezone.utc) - timedelta(minutes=75)
        shift_file = next(Path(self.tmp.name).glob("pulse-preview-*")) / "shifts.json"
        shift_file.write_text(json.dumps({
            "active_shifts": {
                "2": {"status": "online", "started_at_iso": started.isoformat(), "date": started.date().isoformat()},
            },
            "history": [],
        }), encoding="utf-8")

        page, errors = self._page(viewport={"width": 1366, "height": 900})
        page.goto(self._url("/me"))
        avatar = page.get_by_role("button", name="Schicht von Max Muster")
        detail = page.locator("#meShiftProfile2")
        self.assertTrue(page.locator(".pulse-hero-box").locator(avatar).is_visible())
        self.assertFalse(detail.is_visible())
        avatar.hover()
        detail.wait_for(state="visible")
        timer = detail.locator(".pulse-time")
        initial = timer.inner_text()
        self.assertRegex(initial, r"^1h 15m \d{2}s$")
        page.wait_for_function(
            "(initial) => document.querySelector('#meShiftProfile2 .pulse-time').textContent !== initial",
            arg=initial,
            timeout=2000,
        )
        avatar.focus()
        page.keyboard.press("Escape")
        self.assertFalse(detail.is_visible())
        page.keyboard.press("Enter")
        self.assertTrue(detail.is_visible())

        mobile, mobile_errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        mobile.goto(self._url("/me"))
        mobile.get_by_role("button", name="Schicht von Max Muster").tap()
        mobile.locator("#meShiftProfile2").wait_for(state="visible")
        self.assertLessEqual(mobile.evaluate("document.documentElement.scrollWidth - innerWidth"), 1)

        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_navigation():
            detail.get_by_role("button", name="Schicht beenden").click()
        self.assertEqual(urlparse(page.url).path, "/me")
        self.assertIn("Schicht von Max Muster wurde beendet", self._toast(page, "status"))
        self.assertEqual(avatar.count(), 0)
        self.assertEqual(errors + mobile_errors, [])

    def test_melonly_suggestions_open_and_close_player_file_on_home(self):
        logs_file = next(Path(self.tmp.name).glob("pulse-preview-*")) / "logs.json"
        logs_file.write_text(json.dumps([
            {"id": "log_selected", "target_user": "TestPlayer", "roblox_id": "123456", "type": "Warn",
             "reason": "Eintrag des gesuchten Spielers"},
            {"id": "log_other", "target_user": "OtherPlayer", "roblox_id": "123457", "type": "Kick",
             "reason": "Eintrag eines anderen Spielers"},
        ]), encoding="utf-8")
        page, errors = self._page()
        page.route("**/api/roblox-search?*", lambda route: route.fulfill(json={
            "success": True, "users": [{"id": "123456", "name": "TestPlayer", "displayName": "Test Player"}],
        }))
        page.route("**/api/roblox-user?*", lambda route: route.fulfill(json={
            "success": True, "id": "123456", "username": "TestPlayer", "displayName": "Test Player",
        }))
        page.goto(self._url("/me"))
        search = page.get_by_label("Roblox-Spieler suchen")
        search.fill("Te")
        page.locator("#melonlySuggestions").get_by_role("button", name="TestPlayer", exact=False).click()
        player_file = page.locator("#melonlyFileCard")
        player_file.wait_for(state="visible")
        self.assertIn("Spielerakte", player_file.inner_text())
        self.assertIn("123456", player_file.inner_text())
        self.assertIn("Eintrag des gesuchten Spielers", player_file.inner_text())
        self.assertNotIn("Eintrag eines anderen Spielers", player_file.inner_text())
        self.assertEqual(page.locator("#melonlyId").input_value(), "123456")
        self.assertTrue(page.locator("#melonlyPreview").is_visible())
        self.assertFalse(page.locator("#melonlyGlobal").is_visible())
        self.assertTrue(page.get_by_role("complementary", name="Melonly-Verlauf").locator(player_file).is_visible())
        player_file.get_by_role("link", name="Akte schließen").click()
        self.assertEqual(search.input_value(), "")
        self.assertEqual(page.locator("#melonlyId").input_value(), "")
        self.assertTrue(page.locator("#melonlyGlobal").is_visible())
        self.assertEqual(urlparse(page.url).path, "/me")

        search.fill("TestPlayer")
        player_file.wait_for(state="visible")
        page.get_by_label("Grund", exact=True).fill("Synthetischer Testeintrag")
        with page.expect_navigation():
            page.get_by_role("button", name="Melonly-Eintrag speichern").click()
        self.assertEqual(urlparse(page.url).path, "/me")
        self.assertIn("Synthetischer Testeintrag", page.locator("#melonlyGlobal").inner_text())
        self.assertEqual(errors, [])


class TeamDashboardTutorialE2ETests(_PreviewE2EBase):
    """The onboarding is dismissed account-wide after completion; later tours are versioned separately."""

    def test_first_run_tour_is_persisted_for_the_account_across_browser_contexts(self):
        page, errors = self._page(show_tutorial=True, viewport={"width": 1366, "height": 900})
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        card = page.locator("#pulseTutorialCard")
        card.wait_for(state="visible")
        self.assertIn("Willkommen bei Pulse TeamOS", card.inner_text())

        user_id = page.locator("#pulseTutorialAccount").get_attribute("data-pulse-user")
        storage_key = "pulse.team-intro.v1:" + (user_id or "browser")
        self.assertIsNone(page.evaluate("(key) => localStorage.getItem(key)", storage_key))

        page.locator("#pulseTutorialNext").click()
        self.assertIn("So ist das Dashboard aufgebaut", card.inner_text())
        self.assertTrue(page.locator("#pulseSidebar nav").evaluate("el => el.classList.contains('pulse-tour-highlight')"))

        page.locator("#pulseTutorialNext").click()
        self.assertIn("Mein Pulse", card.inner_text())
        self.assertTrue(page.locator('#pulseSidebar a[aria-label="Mein Pulse"]').evaluate("el => el.classList.contains('pulse-tour-highlight')"))
        with page.expect_popup() as popup_info:
            page.locator("#pulseTutorialOpen").click()
        popup = popup_info.value
        popup.wait_for_load_state("domcontentloaded")
        self.assertTrue(popup.url.endswith("/me"), popup.url)

        with page.expect_response("**/api/tutorials/team-intro/complete") as saved_completion:
            page.locator("#pulseTutorialSkip").click()
        self.assertEqual(saved_completion.value.status, 200)
        self.assertTrue(card.is_hidden())
        self.assertTrue(page.locator("#pulseTutorialLauncher").is_hidden())
        self.assertEqual(page.evaluate("(key) => localStorage.getItem(key)", storage_key), "1")

        page.reload()
        self.assertTrue(page.locator("#pulseTutorialCard").is_hidden(), "Abgeschlossene Einführung darf nicht erneut starten")
        self.assertTrue(page.locator("#pulseTutorialLauncher").is_hidden(), "Der Einführungsknopf muss für das Konto verschwinden")

        # A fresh browser context has no localStorage; the server-side account record must still hide the tour.
        fresh_page, fresh_errors = self._page(show_tutorial=True, viewport={"width": 1366, "height": 900})
        self.assertEqual(fresh_page.goto(self._url("/me")).status, 200)
        self.assertEqual(
            fresh_page.locator("#pulseTutorialAccount").get_attribute("data-pulse-tutorial-completed"),
            "1",
        )
        self.assertTrue(fresh_page.locator("#pulseTutorialCard").is_hidden())
        self.assertTrue(fresh_page.locator("#pulseTutorialLauncher").is_hidden())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")
        self.assertEqual(fresh_errors, [], f"JavaScript-Fehler im neuen Browser: {fresh_errors}")

    def test_permission_gated_steps_follow_the_rendered_sidebar(self):
        page, errors = self._page(show_tutorial=True, viewport={"width": 1366, "height": 900})
        # Use a unique synthetic marker so this test stays independent of the completed admin account.
        page.add_init_script("""
          document.addEventListener('DOMContentLoaded', () => {
            const account = document.getElementById('pulseTutorialAccount');
            if (account) {
              account.dataset.pulseUser = 'tutorial-permission-test';
              account.dataset.pulseTutorialCompleted = '0';
            }
          }, {once: true});
        """)
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        page.locator("#pulseTutorialCard").wait_for(state="visible")
        selectors = page.evaluate("""() => ({
          steps: window.PulseTeamTutorial.steps(),
          hasWarns: !!document.querySelector('#pulseSidebar a[href="/warns"]'),
          hasMelonly: !!document.querySelector('#pulseSidebar a[href="/melonly"]'),
          hasAnalytics: !!document.querySelector('#pulseSidebar a[href="/stats"]')
        })""")
        self.assertGreaterEqual(selectors["steps"], 8)
        titles = page.evaluate("() => window.PulseTeamTutorial.titles()")
        self.assertEqual("Melonly & Verwarnungen" in titles, selectors["hasWarns"] or selectors["hasMelonly"])
        self.assertEqual("Analytics – Entwicklungen erkennen" in titles, selectors["hasAnalytics"])
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class BackupFlowE2ETests(_PreviewE2EBase):
    """Phase 8: Komplett-Backup erstellen → Probelauf → Wiederherstellung nur mit Bestätigungswort (Desktop + Mobil)."""

    def _backups(self) -> list[str]:
        return sorted(p.name for p in Path(self.tmp.name).glob("pulse-preview-*/backups/pulse_full_*.zip"))

    def test_create_preview_and_guarded_restore(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self.assertEqual(page.goto(self._url("/backups")).status, 200)
        before = set(self._backups())
        page.get_by_role("button", name="Komplett-Backup jetzt erstellen").click()
        page.wait_for_load_state()
        self.assertIn("Komplett-Backup erstellt", self._toast(page, "status"))
        created = self._backups()
        new = sorted(set(created) - before)
        self.assertEqual(len(new), 1, created)

        page.locator(f'a[href="/backup/full/preview/{new[0]}"]').click()
        page.wait_for_load_state()
        self.assertIn("Probelauf", page.locator("h1").inner_text())
        confirm = page.locator('form[action="/backup/full/restore"] input[name="confirm"]')
        self.assertEqual(confirm.get_attribute("required"), "")

        # Sicherheitsdialog muss erscheinen (früher verdeckte das Feld name="confirm" window.confirm → TypeError,
        # das Formular wurde ohne Dialog abgeschickt). Abbrechen sendet nichts.
        dialogs = []
        page.once("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        confirm.fill("WIEDERHERSTELLEN")
        page.locator('form[action="/backup/full/restore"] button').click()
        page.wait_for_timeout(300)
        self.assertEqual(len(dialogs), 1, "Kein Bestätigungsdialog vor der Wiederherstellung")
        self.assertIn("/backup/full/preview/", page.url)
        self.assertEqual(self._backups(), created, "Abgebrochener Dialog hat trotzdem etwas ausgelöst")

        # Falsches Bestätigungswort: Fehlermeldung, keine Sicherheitskopie, also auch keine Wiederherstellung.
        page.once("dialog", lambda dialog: dialog.accept())
        confirm.fill("ja")
        page.locator('form[action="/backup/full/restore"] button').click()
        page.wait_for_load_state()
        self.assertIn("WIEDERHERSTELLEN", self._toast(page, "alert"))
        self.assertEqual(self._backups(), created, "Ohne Bestätigung wurde trotzdem etwas geschrieben")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_backup_pages_on_mobile_without_horizontal_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        page.goto(self._url("/backups"))
        page.get_by_role("button", name="Komplett-Backup jetzt erstellen").click()
        page.wait_for_load_state()
        name = self._backups()[-1]
        for path in ("/backups", f"/backup/full/preview/{name}"):
            with self.subTest(path=path):
                self.assertEqual(page.goto(self._url(path)).status, 200)
                overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                self.assertLessEqual(overflow, 1, f"Horizontaler Überlauf auf {path}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class TeamMemberPermissionE2ETests(_PreviewE2EBase):
    """Ein normales Teammitglied darf Admin-Bereiche weder sehen noch per direktem POST ändern."""
    ROLE = "team"

    def test_personal_appearance_on_mobile_persists_across_pages(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True)
        page.clock.set_fixed_time(datetime(2026, 12, 24, 12, tzinfo=timezone.utc))
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        page.get_by_role("button", name="Navigation öffnen").click()
        page.get_by_role("button", name="Persönliche Einstellungen").click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        for label, option in [
            ("Helligkeit", "light"), ("Akzentfarbe", "ocean"), ("Kartenstil", "flat"),
            ("Seitenbreite", "focused"), ("Abstände", "compact"),
        ]:
            dialog.get_by_label(label).select_option(option)
        dialog.get_by_label("Seitenhintergrund (Hex)", exact=True).fill("#E3EAF1")
        dialog.get_by_label("Schneeflocken und Konfetti anzeigen").uncheck()
        self.assertEqual(page.locator(".pulse-season-particles").count(), 0)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 1)

        with page.expect_navigation() as navigation:
            dialog.get_by_role("link", name="Startseiten-Module anordnen").click()
        self.assertEqual(navigation.value.status, 200)
        self.assertTrue(page.url.endswith("/me/layouts"))
        html = page.locator("html")
        self.assertNotIn("dark", (html.get_attribute("class") or "").split())
        self.assertEqual(html.get_attribute("data-appearance-accent"), "ocean")
        self.assertEqual(html.get_attribute("data-appearance-cards"), "flat")
        self.assertEqual(html.get_attribute("data-appearance-width"), "focused")
        self.assertEqual(html.get_attribute("data-appearance-density"), "compact")
        self.assertEqual(html.evaluate("(el) => getComputedStyle(el).backgroundColor"), "rgb(227, 234, 241)")
        self.assertEqual(page.get_by_role("button", name="Schneeflocken").get_attribute("aria-pressed"), "false")

        page.get_by_role("button", name="Navigation öffnen").click()
        page.get_by_role("button", name="Persönliche Einstellungen").click()
        dialog.get_by_role("button", name="Design zurücksetzen").click()
        self.assertEqual(dialog.get_by_label("Helligkeit").input_value(), "dark")
        self.assertEqual(html.get_attribute("data-appearance-colors"), "")
        self.assertTrue(dialog.get_by_label("Schneeflocken und Konfetti anzeigen").is_checked())
        self.assertEqual(page.locator(".pulse-season-particles span").count(), 10)
        page.keyboard.press("Escape")
        self.assertFalse(dialog.is_visible())
        self.assertEqual(errors, [])

    def test_selected_accent_is_visible_on_desktop_with_automatic_theme(self):
        page, errors = self._page(viewport={"width": 1440, "height": 900}, color_scheme="light")
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        page.get_by_role("button", name="Persönliche Einstellungen").click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        dialog.get_by_label("Helligkeit").select_option("system")
        page.wait_for_function("!document.documentElement.classList.contains('dark')")
        page.emulate_media(color_scheme="dark")
        page.wait_for_function("document.documentElement.classList.contains('dark')")
        dialog.get_by_label("Akzentfarbe").select_option("forest")
        dialog.get_by_label("Seitenbreite").select_option("focused")
        dialog.get_by_label("Kartenstil").select_option("flat")
        dialog.get_by_role("button", name="Einstellungen schließen").click()
        self.assertEqual(page.locator(".pulse-brand-mark").evaluate("(el) => getComputedStyle(el).backgroundColor"),
                         "rgb(25, 81, 55)")
        self.assertLessEqual(page.locator("#main-content > .pulse-shell").first.evaluate("(el) => el.offsetWidth"), 1056)
        self.assertEqual(page.locator(".pulse-card").first.evaluate("(el) => getComputedStyle(el).borderRadius"), "6.4px")
        self.assertEqual(errors, [])

    def test_appearance_search_compare_and_saved_templates(self):
        page, errors = self._page(viewport={"width": 1440, "height": 900})
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        settings = page.get_by_role("button", name="Persönliche Einstellungen")
        settings.click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        self.assertEqual(dialog.bounding_box(), {"x": 0, "y": 0, "width": 1440, "height": 900})
        search = dialog.get_by_role("searchbox", name="Einstellungen suchen")
        search.fill("waldgrün")
        self.assertFalse(dialog.get_by_label("Kartenstil").is_visible())
        dialog.get_by_label("Akzentfarbe").select_option("forest")

        demo = dialog.locator("[data-appearance-demo]")
        self.assertEqual(demo.get_attribute("data-accent"), "forest")
        dialog.get_by_role("button", name="Vorher").click()
        self.assertEqual(demo.get_attribute("data-accent"), "pulse")
        self.assertEqual(page.locator("html").get_attribute("data-appearance-accent"), "forest")
        dialog.get_by_role("button", name="Aktuell").click()
        self.assertEqual(demo.get_attribute("data-accent"), "forest")
        search.fill("zzzzz")
        self.assertTrue(dialog.get_by_text("Keine passenden Einstellungen gefunden.").is_visible())
        search.clear()

        dialog.get_by_label("Name für die aktuelle Auswahl").fill("Mein Wald")
        dialog.get_by_role("button", name="Vorlage speichern").click()
        dialog.get_by_role("button", name="Design zurücksetzen").click()
        self.assertEqual(demo.get_attribute("data-accent"), "pulse")
        page.reload()
        settings.click()
        own = dialog.get_by_label("Eigene Vorlagen")
        own.select_option(label="Mein Wald")
        self.assertEqual(demo.get_attribute("data-accent"), "forest")
        dialog.get_by_role("button", name="Löschen", exact=True).click()
        self.assertFalse(own.is_visible())
        self.assertEqual(demo.get_attribute("data-accent"), "forest")
        self.assertEqual(errors, [])

    def test_native_pointer_is_visible_in_the_appearance_dialog(self):
        page, errors = self._page(viewport={"width": 1440, "height": 900})
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        settings = page.get_by_role("button", name="Persönliche Einstellungen")
        self.assertEqual(settings.evaluate("(el) => getComputedStyle(el).cursor"), "none")
        settings.click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        choice = dialog.get_by_label("Akzentfarbe")
        choice.hover()
        self.assertNotEqual(choice.evaluate("(el) => getComputedStyle(el).cursor"), "none")
        self.assertEqual(page.locator("#pulseCustomCursor").evaluate("(el) => getComputedStyle(el).visibility"), "hidden")
        page.keyboard.press("Escape")
        self.assertFalse(dialog.is_visible())
        self.assertEqual(settings.evaluate("(el) => getComputedStyle(el).cursor"), "none")
        self.assertEqual(errors, [])

    def test_original_design_modules_are_independent_and_saved(self):
        page, errors = self._page(viewport={"width": 1440, "height": 900})
        page.clock.set_fixed_time(datetime(2026, 5, 5, 12, tzinfo=timezone.utc))
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        html = page.locator("html")
        self.assertEqual(html.evaluate("(el) => getComputedStyle(el).getPropertyValue('--p')"), "#FF6879")
        sidebar = page.locator("#pulseSidebar")
        card = page.locator(".pulse-card").first
        original_sidebar = sidebar.evaluate("(el) => getComputedStyle(el).background")
        settings = page.get_by_role("button", name="Persönliche Einstellungen")
        settings.click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        self.assertTrue(dialog.get_by_role("heading", name="Pulse Original").is_visible())
        self.assertEqual(dialog.get_by_label("Designvorlage").count(), 0)
        dialog.get_by_label("Kartenfläche").select_option("solid")
        dialog.get_by_label("Fläche der Kopfzeile").select_option("glass")
        dialog.get_by_label("Seitenleiste am Desktop").select_option("right")
        dialog.locator("select[name=bannerSurface]").select_option("solid")
        dialog.locator("select[name=backdrop]").select_option("plain")
        dialog.get_by_label("Schriftstil").select_option("serif")
        dialog.get_by_label("Mauszeiger").select_option("dot")
        self.assertEqual(sidebar.evaluate("(el) => getComputedStyle(el).background"), original_sidebar)
        self.assertGreater(sidebar.bounding_box()["x"], page.locator("#main-content").bounding_box()["x"])
        self.assertEqual(card.evaluate("(el) => getComputedStyle(el).backgroundImage"), "none")
        self.assertEqual(page.locator(".pulse-hero").first.evaluate("(el) => getComputedStyle(el).backgroundImage"), "none")
        self.assertEqual(page.locator("body").evaluate("(el) => getComputedStyle(el).backgroundImage"), "none")
        self.assertTrue(page.locator("#pulseParticles").is_visible())
        dialog.get_by_label("Hintergrundpartikel").select_option("off")
        self.assertFalse(page.locator("#pulseParticles").is_visible())
        self.assertIn("Georgia", page.locator("body").evaluate("(el) => getComputedStyle(el).fontFamily"))
        dialog.get_by_role("button", name="Einstellungen schließen").click()
        self.assertEqual(page.locator("#pulseCustomCursor .pulse-cursor-ring").evaluate(
            "(el) => getComputedStyle(el).display"), "none")

        page.reload()
        for field, value in (("cursor", "dot"), ("type", "serif"), ("sidebar", "right"),
                             ("card-surface", "solid"), ("header-surface", "glass"), ("particles", "off")):
            self.assertEqual(html.get_attribute(f"data-appearance-{field}"), value)
        self.assertEqual(page.goto(self._url("/me/layouts")).status, 200)
        self.assertEqual(page.locator(".pulse-topbar").first.evaluate(
            "(el) => getComputedStyle(el).backdropFilter"), "blur(12px)")
        settings.click()
        dialog.get_by_role("button", name="Flächen zurücksetzen").click()
        self.assertEqual(html.get_attribute("data-appearance-card-surface"), "standard")
        self.assertEqual(html.get_attribute("data-appearance-header-surface"), "standard")
        self.assertEqual(html.get_attribute("data-appearance-sidebar"), "right")
        self.assertEqual(html.get_attribute("data-appearance-cursor"), "dot")
        self.assertEqual(errors, [])

    def test_hex_palette_applies_across_pages_and_is_saved_in_templates(self):
        page, errors = self._page(viewport={"width": 1440, "height": 900})
        page.clock.set_fixed_time(datetime(2026, 5, 5, 12, tzinfo=timezone.utc))
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        settings = page.get_by_role("button", name="Persönliche Einstellungen")
        settings.click()
        dialog = page.get_by_role("dialog", name="Persönliche Einstellungen")
        colors = {
            "accent": "0f8", "background": "#111827", "surface": "#263244",
            "sidebar": "#132547", "header": "#273C5E", "banner": "#342057",
            "text": "#FAF2D3", "muted": "#B5C4E1", "border": "#516B80",
        }
        for component, value in colors.items():
            dialog.locator(f"[data-appearance-color={component}]").fill(value)
        root = page.locator("html")
        expect(root).to_have_css("background-color", "rgb(17, 24, 39)")
        expect(page.locator("#pulseSidebar")).to_have_css("background-color", "rgb(19, 37, 71)")
        expect(page.locator(".pulse-card").first).to_have_css("background-color", "rgb(38, 50, 68)")
        expect(page.locator(".pulse-hero").first).to_have_css("background-color", "rgb(52, 32, 87)")
        expect(page.locator("body")).to_have_css("color", "rgb(250, 242, 211)")
        self.assertEqual(root.evaluate("(el) => getComputedStyle(el).getPropertyValue('--muted')"), "#b5c4e1")
        expect(page.locator(".pulse-card").first).to_have_css("border-top-color", "rgb(81, 107, 128)")
        expect(page.locator(".pulse-brand-mark")).to_have_css("color", "rgb(0, 0, 0)")

        accent = dialog.get_by_label("Individueller Akzent (Hex)", exact=True)
        self.assertEqual(accent.input_value(), "#00ff88")
        accent.fill("blue")
        self.assertEqual(accent.get_attribute("aria-invalid"), "true")
        self.assertEqual(root.evaluate("(el) => getComputedStyle(el).getPropertyValue('--p')"), "#00ff88")
        dialog.get_by_label("Individueller Akzent auswählen", exact=True).fill("#112244")
        self.assertEqual(accent.input_value(), "#112244")

        demo = dialog.locator("[data-appearance-demo]")
        self.assertEqual(demo.evaluate("(el) => getComputedStyle(el).getPropertyValue('--demo-accent')"), "#112244")
        dialog.get_by_role("button", name="Vorher").click()
        self.assertEqual(demo.evaluate("(el) => getComputedStyle(el).getPropertyValue('--demo-accent')"), "#ff6879")
        self.assertEqual(root.evaluate("(el) => getComputedStyle(el).getPropertyValue('--p')"), "#112244")

        dialog.get_by_label("Name für die aktuelle Auswahl").fill("Meine Palette")
        dialog.get_by_role("button", name="Vorlage speichern").click()
        self.assertEqual(page.goto(self._url("/me/layouts")).status, 200)
        expect(page.locator(".pulse-topbar").first).to_have_css("background-color", "rgb(39, 60, 94)")
        settings.click()
        dialog.get_by_label("Kartenstil").select_option("flat")
        dialog.get_by_role("button", name="Eigene Farben zurücksetzen").click()
        self.assertEqual(root.get_attribute("data-appearance-colors"), "")
        self.assertEqual(root.get_attribute("data-appearance-cards"), "flat")
        dialog.get_by_label("Eigene Vorlagen").select_option(label="Meine Palette")
        self.assertEqual(accent.input_value(), "#112244")
        accent.fill("")
        self.assertEqual(root.evaluate("(el) => getComputedStyle(el).getPropertyValue('--p')"), "#FF6879")
        self.assertEqual(dialog.get_by_label("Individueller Akzent auswählen", exact=True).input_value(), "#ff6879")
        self.assertEqual(errors, [])

    def test_legacy_appearance_preferences_and_templates_keep_supported_options(self):
        page, errors = self._page()
        page.add_init_script("""(() => {
            const store = () => {
                const key = 'pulse:appearance:' + document.getElementById('pulseAppearance').dataset.account;
                localStorage.setItem(key, JSON.stringify({accent: 'forest', surfaces: 'solid', backdrop: 'grid'}));
                localStorage.setItem(key + ':templates', JSON.stringify([{
                    name: 'Alte Vorlage', design: {surfaces: 'glass', density: 'compact'}
                }]));
            };
            document.addEventListener('DOMContentLoaded', store, {once: true});
        })()""")
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        # Deferred appearance.js runs before DOMContentLoaded. Reload using the stored data.
        page.reload()
        html = page.locator("html")
        for field in ("card", "sidebar", "header", "banner"):
            self.assertEqual(html.get_attribute(f"data-appearance-{field}-surface"), "solid")
        self.assertEqual(html.get_attribute("data-appearance-particles"), "off")
        self.assertEqual(html.get_attribute("data-appearance-accent"), "forest")
        page.get_by_role("button", name="Persönliche Einstellungen").click()
        page.get_by_label("Eigene Vorlagen").select_option(label="Alte Vorlage")
        self.assertEqual(html.get_attribute("data-appearance-header-surface"), "glass")
        self.assertEqual(html.get_attribute("data-appearance-banner-surface"), "standard")
        self.assertEqual(html.get_attribute("data-appearance-density"), "compact")
        self.assertEqual(errors, [])

    def test_admin_pages_are_forbidden(self):
        page, _ = self._page()
        self.assertEqual(page.goto(self._url("/me")).status, 200)
        for path in ("/settings", "/admin/server"):
            with self.subTest(path=path):
                response = page.goto(self._url(path))
                self.assertEqual(response.status, 403, path)
                self.assertIn("Fehler 403", page.content())

    def test_direct_post_is_rejected_without_write(self):
        page, _ = self._page()
        page.goto(self._url("/me"))
        before = self._config()
        status = page.evaluate(
            "() => fetch('/settings/pro-goal', {method: 'POST', body: new URLSearchParams({weekly_goal: '42'}),"
            " redirect: 'manual'}).then(r => r.status)")
        self.assertEqual(status, 403)
        self.assertEqual(self._config(), before, "Abgelehnte Anfrage hat die Config verändert")

    def test_direct_backup_actions_are_rejected_without_write(self):
        """Phase 8: Backup erstellen/wiederherstellen per direktem POST – als Teammitglied 403, keine Datei angelegt."""
        page, _ = self._page()
        page.goto(self._url("/me"))
        for path, body in (("/backup/full/create", {}),
                           ("/backup/full/restore", {"filename": "pulse_full_20260101_000000.zip", "confirm": "WIEDERHERSTELLEN"})):
            with self.subTest(path=path):
                status = page.evaluate(
                    "([path, body]) => fetch(path, {method: 'POST', body: new URLSearchParams(body), redirect: 'manual'})"
                    ".then(r => r.status)", [path, body])
                self.assertEqual(status, 403)
        self.assertEqual(list(Path(self.tmp.name).glob("pulse-preview-*/backups/pulse_full_*")), [])


class CommandCenterInteractionE2ETests(_PreviewE2EBase):
    def test_custom_cursor_tracks_mouse_and_highlights_navigation(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        response = page.goto(self._url("/dashboard"))
        self.assertEqual(response.status, 200)
        cursor = page.locator("#pulseCustomCursor")
        self.assertEqual(cursor.count(), 1)

        page.mouse.move(360, 220)
        page.wait_for_function(
            "document.querySelector('#pulseCustomCursor')?.classList.contains('is-visible')"
        )
        nav_link = page.locator('#pulseSidebar a[href="/dashboard"]')
        self.assertEqual(nav_link.count(), 1)
        nav_link.hover()
        page.wait_for_function("document.body.classList.contains('pulse-cursor-hover')")
        coords = cursor.evaluate(
            "el => [el.style.getPropertyValue('--pulse-cursor-x'), el.style.getPropertyValue('--pulse-cursor-y')]"
        )
        self.assertTrue(all(coords), f"Cursorposition wurde nicht gesetzt: {coords}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_custom_cursor_respects_reduced_motion(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        page.emulate_media(reduced_motion="reduce")
        response = page.goto(self._url("/dashboard"))
        self.assertEqual(response.status, 200)
        self.assertEqual(page.locator("#pulseCustomCursor").count(), 0)
        self.assertNotIn("pulse-cursor-enabled", page.locator("body").get_attribute("class") or "")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


# --------------------------------------------------------------------------------------------- Audit #95
SECRETS = ("GEHEIME-ANTWORT-4711", "GEHEIME-BEWERTUNG-0815")
STAGE_CARDS = {  # Spalte -> Karten der synthetischen Preview-Daten (tools/preview_server.py --seed-applications)
    "eingang": {"e2e-eingang", "e2e-ueberfaellig"}, "pruefung": {"e2e-pruefung"}, "gespraech": {"e2e-gespraech"},
    "probezeit": {"e2e-probezeit"}, "team": {"e2e-team"}, "abgelehnt": {"e2e-abgelehnt"},
}
ALL_CARDS = set().union(*STAGE_CARDS.values())
BOARD = "/applications/board"
CARD_IDS_JS = "[...document.querySelectorAll('li.pulse-card[id^=\"card-\"]')].map(e => e.id.slice(5))"


class _BoardBase(_PreviewE2EBase):
    EXTRA_ARGS = ("--seed-applications",)

    def _board(self, page, query: str = ""):
        response = page.goto(self._url(BOARD + query))
        self.assertEqual(response.status, 200, query)
        return response

    def _card_ids(self, page) -> set:
        return set(page.evaluate(CARD_IDS_JS))

    def _overflow(self, page) -> int:
        return page.evaluate("document.documentElement.scrollWidth - window.innerWidth")

    def _card(self, page, app_id: str):
        return page.locator(f"#card-{app_id}")

    def _column_of(self, page, app_id: str) -> str:
        return self._card(page, app_id).locator("xpath=ancestor::section[@aria-labelledby]").get_attribute("aria-labelledby")

    def _applications(self) -> dict:
        files = list(Path(self.tmp.name).glob("pulse-preview-*/applications.json"))
        self.assertEqual(len(files), 1, files)
        return json.loads(files[0].read_text(encoding="utf-8"))

    def _decide(self, page, app_id: str, reason: str, button: str):
        """Oeffnet "Entscheiden" der Karte, fuellt den Grund, bestaetigt den Dialog und klickt den Entscheidungsbutton."""
        card = self._card(page, app_id)
        card.locator("summary", has_text="Entscheiden").click()
        card.locator('input[name="action_reason"]').fill(reason)
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_navigation():
            card.get_by_role("button", name=button).click()


class RecruitingBoardReadE2ETests(_BoardBase):
    """Audit #95: Board, Suche, Filter, Layout, Tastatur, Datenschutz und Fehlerzustände (nur lesend, Rolle admin)."""

    def test_columns_and_cards_desktop_without_page_overflow(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self._board(page)
        self.assertIn("Bewerbungs-Board", page.locator("h1").first.inner_text())
        for key, expected in STAGE_CARDS.items():
            with self.subTest(stage=key):
                column = page.locator(f'section[aria-labelledby="col-{key}"]')
                self.assertEqual(column.count(), 1)
                in_column = set(column.locator("li.pulse-card").evaluate_all("els => els.map(e => e.id.slice(5))"))
                self.assertEqual(in_column, expected)
                self.assertEqual(column.locator(".pulse-pill").first.inner_text().strip(), str(len(expected)))
        self.assertIn("Frist 3 Tage überschritten", self._card(page, "e2e-ueberfaellig").inner_text())
        review = self._card(page, "e2e-pruefung").inner_text()
        self.assertIn("Admin Anna", review)
        self.assertIn("Bewertungen 1/2", review)
        self.assertLessEqual(self._overflow(page), 1, "Horizontaler Seitenüberlauf auf Desktop")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_mobile_internal_horizontal_scroll_without_page_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        self._board(page)
        self.assertLessEqual(self._overflow(page), 1, "Horizontaler Seitenüberlauf auf Mobilgerät")
        info = page.evaluate("""() => { const el = document.querySelector('section[aria-labelledby="col-eingang"]').parentElement;
            const before = el.scrollLeft; el.scrollLeft = 400;
            return {scrolls: el.scrollWidth > el.clientWidth, overflowX: getComputedStyle(el).overflowX,
                    moved: el.scrollLeft - before, pageX: window.scrollX}; }""")
        self.assertTrue(info["scrolls"], "Spalten müssen im eigenen Bereich scrollen")
        self.assertEqual(info["overflowX"], "auto")
        self.assertGreater(info["moved"], 0, "Interner Scrollbereich lässt sich nicht scrollen")
        self.assertEqual(info["pageX"], 0, "Die Seite selbst scrollt horizontal")
        page.locator('section[aria-labelledby="col-abgelehnt"]').scroll_into_view_if_needed()
        self.assertLessEqual(self._overflow(page), 1)
        for query in ("?q=zzzz", "?filter=overdue"):
            with self.subTest(query=query):
                self._board(page, query)
                self.assertLessEqual(self._overflow(page), 1)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_tablet_width_without_page_overflow(self):
        page, _ = self._page(viewport={"width": 768, "height": 1024})
        self._board(page)
        self.assertLessEqual(self._overflow(page), 1)

    def test_search_by_name_career_id_reviewer_and_reset(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self._board(page)
        search = page.get_by_role("search").locator('input[name="q"]')
        for query, expected in (("Paula", {"e2e-pruefung"}), ("moderation", {"e2e-pruefung"}), ("lena", {"e2e-pruefung"}),
                                ("9004", {"e2e-gespraech"}), ("GERD", {"e2e-gespraech"})):
            with self.subTest(query=query):
                search.fill(query)
                with page.expect_navigation():
                    page.get_by_role("button", name="Anwenden").click()
                self.assertEqual(self._card_ids(page), expected)
                self.assertEqual(search.input_value(), query)  # Eingabe bleibt stehen
        search.fill("zzzz-gibt-es-nicht")
        with page.expect_navigation():
            search.press("Enter")
        self.assertEqual(self._card_ids(page), set())
        self.assertIn("Keine Bewerbung entspricht den Filtern.", page.content())
        self.assertEqual(page.get_by_text("Keine Bewerbungen in dieser Spalte.").count(), 6)
        with page.expect_navigation():
            page.get_by_role("link", name="Zurücksetzen").click()
        self.assertEqual(self._card_ids(page), ALL_CARDS)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_search_input_is_not_injected_as_html(self):
        page, errors = self._page()
        self._board(page, "?q=%22%3E%3Cscript%3Ewindow.__xss%3D1%3C%2Fscript%3E")
        self.assertIsNone(page.evaluate("window.__xss"))
        self.assertEqual(self._card_ids(page), set())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_quick_filters_overdue_mine_unassigned(self):
        page, _ = self._page(viewport={"width": 1366, "height": 900})
        self._board(page)
        select = page.get_by_role("search").locator('select[name="filter"]')
        for value, expected in (("overdue", {"e2e-ueberfaellig"}), ("mine", {"e2e-pruefung"}),
                                ("unassigned", {"e2e-eingang", "e2e-ueberfaellig", "e2e-gespraech"})):
            with self.subTest(filter=value):
                select.select_option(value)
                with page.expect_navigation():
                    page.get_by_role("button", name="Anwenden").click()
                self.assertEqual(self._card_ids(page), expected)
                self.assertEqual(select.input_value(), value)
                self.assertIn(f"filter={value}", page.url)
        self._board(page, "?filter=bogus")  # manipulierter Filterwert = kein Filter
        self.assertEqual(self._card_ids(page), ALL_CARDS)
        self._board(page, "?q=support&filter=unassigned")  # Suche + Filter kombiniert
        self.assertEqual(self._card_ids(page), {"e2e-eingang", "e2e-ueberfaellig", "e2e-gespraech"})

    def test_no_application_answers_or_foreign_review_ratings_are_exposed(self):
        page, _ = self._page(viewport={"width": 1366, "height": 900})
        for query in ("", "?q=Paula", "?filter=mine"):
            with self.subTest(query=query):
                self._board(page, query)
                html = page.content()
                for secret in SECRETS:
                    self.assertNotIn(secret, html)
                self.assertNotIn("fachwissen", html)  # Kriterien/Werte der Bewertung eines anderen Prüfers
                self.assertNotIn("Praktische Antworten", html)
        self._board(page)
        self.assertIn("Bewertungen 1/2", self._card(page, "e2e-pruefung").inner_text())  # nur Anzahlen
        self.assertNotIn(SECRETS[1], self._card(page, "e2e-abgelehnt").inner_html())

    def test_keyboard_operation_search_and_decision_form(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self._board(page)
        page.get_by_role("search").locator('input[name="q"]').focus()
        page.keyboard.type("Paula")
        with page.expect_navigation():
            page.keyboard.press("Enter")
        self.assertEqual(self._card_ids(page), {"e2e-pruefung"})
        page.get_by_role("search").locator('input[name="q"]').focus()
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.name"), "filter")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.textContent.trim()"), "Anwenden")
        card = self._card(page, "e2e-pruefung")
        summary = card.locator("summary", has_text="Entscheiden")
        details = card.locator("details").first
        summary.focus()
        self.assertTrue(summary.evaluate("el => el === document.activeElement"))
        self.assertIsNone(details.get_attribute("open"))
        page.keyboard.press("Enter")
        self.assertIsNotNone(details.get_attribute("open"))
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.name"), "action_reason")
        self.assertNotIn(page.evaluate("getComputedStyle(document.activeElement).outlineStyle"), ("none", ""))
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_heading_structure_for_screen_readers(self):
        page, _ = self._page()
        self._board(page)
        self.assertEqual(page.locator("main h1").count(), 1)
        self.assertIn("Bewerbungs-Board", page.locator("main h1").inner_text())
        columns = page.locator("main h2[id^='col-']")
        self.assertEqual(columns.count(), 6)  # jede Spalte ist eine benannte Region (aria-labelledby) mit Überschrift
        self.assertEqual(page.get_by_role("region", name="Abgelehnt").count(), 1)

    def test_controls_have_accessible_names(self):
        page, _ = self._page()
        self._board(page)
        unnamed = page.evaluate("""() => [...document.querySelectorAll('main input:not([type=hidden]), main select, main textarea, main button')]
            .filter(e => !(e.getAttribute('aria-label') || (e.labels && e.labels.length) || e.textContent.trim() || e.placeholder))
            .map(e => e.outerHTML.slice(0, 80))""")
        self.assertEqual(unnamed, [], f"Bedienelemente ohne Namen: {unnamed}")

    def test_unreadable_data_shows_error_state_and_recovers(self):
        page, errors = self._page()

        def unreadable(on: bool):
            result = page.evaluate(
                "on => fetch('/__preview/apps-unreadable', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                " body: JSON.stringify({on})}).then(r => r.json())", on)
            self.assertEqual(result.get("unreadable"), on)
        page.goto(self._url("/me"))
        unreadable(True)
        self.addCleanup(lambda: page.is_closed() or unreadable(False))
        self.assertEqual(page.goto(self._url(BOARD)).status, 200)
        self.assertIn("nicht lesbar", page.get_by_role("alert").inner_text())
        self.assertEqual(self._card_ids(page), set())
        self.assertNotIn("Traceback", page.content())
        unreadable(False)
        self._board(page)
        self.assertEqual(self._card_ids(page), ALL_CARDS)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_board_is_server_rendered_without_loading_state_or_client_data_fetch(self):
        """Das Board lädt seine Daten serverseitig; nur der gemeinsame Live-Cursor darf separat abgefragt werden."""
        page, _ = self._page()
        requests = []
        page.on("request", lambda r: requests.append(r.url) if r.resource_type in ("xhr", "fetch") else None)
        self._board(page)
        page.wait_for_load_state("networkidle")
        self.assertTrue(requests, "Der gemeinsame Live-Shell-Hook muss seinen Cursor initialisieren.")
        self.assertTrue(all(url.split("?", 1)[0].endswith("/api/events/poll") for url in requests),
                        f"Das Board darf keine eigenen Client-Daten laden: {requests}")
        self.assertEqual(self._card_ids(page), ALL_CARDS)
        self.assertEqual(page.locator('[aria-busy="true"], .pulse-skeleton').count(), 0)

    def test_switched_off_function_returns_404_and_back_on(self):
        page, _ = self._page()
        page.goto(self._url("/me"))

        def flag(on: bool):
            page.evaluate("on => fetch('/__preview/flag', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                          " body: JSON.stringify({key: 'application_board', on})}).then(r => r.json())", on)
        flag(False)
        self.addCleanup(lambda: page.is_closed() or flag(True))
        self.assertEqual(page.goto(self._url(BOARD)).status, 404)
        flag(True)
        self.assertEqual(page.goto(self._url(BOARD)).status, 200)

    def test_card_link_opens_the_full_record(self):
        page, _ = self._page()
        self._board(page)
        link = self._card(page, "e2e-pruefung").get_by_role("link", name="Öffnen & bewerten")
        self.assertEqual(link.get_attribute("href"), "/applications#app-e2e-pruefung")
        with page.expect_navigation() as nav:
            link.click()
        self.assertEqual(nav.value.status, 200)
        self.assertTrue(page.url.endswith("/applications#app-e2e-pruefung"), page.url)


class RecruitingBoardActionE2ETests(_BoardBase):
    """Audit #95: echte Formularaktionen im Browser, Rückkehr zum Board, Persistenz (Rolle admin = Leitung)."""

    def test_reject_from_board_returns_to_board_and_persists(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self._board(page)
        self._decide(page, "e2e-eingang", "Kein Fit (E2E)", "Ablehnen")
        self.assertEqual(urlparse(page.url).path, BOARD, page.url)  # Rückkehr zum Board, nicht zu /applications
        self.assertNotEqual(self._toast(page, "status"), "")
        self.assertEqual(self._column_of(page, "e2e-eingang"), "col-abgelehnt")
        stored = self._applications()["e2e-eingang"]
        self.assertEqual((stored["status"], stored["decision_reason"]), ("rejected", "Kein Fit (E2E)"))
        self.assertTrue(stored.get("decided_by"))
        self.assertEqual(self._card(page, "e2e-eingang").locator("summary", has_text="Entscheiden").count(), 0)
        page.reload()
        self.assertEqual(self._column_of(page, "e2e-eingang"), "col-abgelehnt")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_cancelled_confirmation_dialog_changes_nothing(self):
        page, _ = self._page()
        self._board(page)
        card = self._card(page, "e2e-ueberfaellig")
        card.locator("summary", has_text="Entscheiden").click()
        card.locator('input[name="action_reason"]').fill("Abbruch-Test")
        dialogs = []
        page.once("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        card.get_by_role("button", name="Ablehnen").click()
        page.wait_for_timeout(300)
        self.assertEqual(len(dialogs), 1)
        self.assertEqual(self._applications()["e2e-ueberfaellig"]["status"], "pending")

    def test_empty_reason_is_rejected_by_the_server_and_board_stays(self):
        page, _ = self._page()
        self._board(page)
        card = self._card(page, "e2e-ueberfaellig")
        reason = card.locator('input[name="action_reason"]')
        self.assertEqual(reason.get_attribute("required"), "")  # Browser-Pflichtfeld
        card.locator("summary", has_text="Entscheiden").click()
        reason.evaluate("el => el.removeAttribute('required')")  # Browser-Validierung umgehen: Server muss selbst ablehnen
        reason.fill("   ")
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_navigation():
            card.get_by_role("button", name="Ablehnen").click()
        self.assertEqual(urlparse(page.url).path, BOARD)
        self.assertIn("Grund", self._toast(page, "alert"))
        self.assertEqual(self._applications()["e2e-ueberfaellig"]["status"], "pending")

    def test_hire_without_role_is_refused_and_interview_cannot_be_skipped(self):
        page, _ = self._page()
        self._board(page)
        self.assertEqual(self._card(page, "e2e-gespraech").locator('select[name="hire_role_id"]').count(), 1)
        self._decide(page, "e2e-gespraech", "Gespräch gut", "Gespräch geführt")
        self.assertEqual(urlparse(page.url).path, BOARD)
        self.assertNotEqual(self._toast(page, "alert"), "")
        self.assertEqual(self._applications()["e2e-gespraech"]["status"], "interview")
        # Die Prüfungskarte bietet keine Einstellung an – ohne Gespräch gibt es keinen Weg ins Team
        self.assertEqual(self._card(page, "e2e-pruefung").locator('button[value="hire_after_interview"]').count(), 0)

    def test_stale_second_tab_cannot_overwrite_a_decision(self):
        first, _ = self._page()
        second, _ = self._page()
        self._board(first)
        self._board(second)
        self._decide(first, "e2e-pruefung", "Erste Entscheidung", "Ablehnen")
        self.assertEqual(self._applications()["e2e-pruefung"]["status"], "rejected")
        card = self._card(second, "e2e-pruefung")  # zweiter Tab zeigt noch den alten Stand
        card.locator("summary", has_text="Entscheiden").click()
        card.locator('input[name="action_reason"]').fill("Zweite Entscheidung")
        second.once("dialog", lambda dialog: dialog.accept())
        with second.expect_navigation():
            card.get_by_role("button", name="Ablehnen").click()
        self.assertEqual(urlparse(second.url).path, BOARD)
        self.assertNotEqual(self._toast(second, "alert"), "")
        self.assertEqual(self._applications()["e2e-pruefung"]["decision_reason"], "Erste Entscheidung")

    def test_assign_reviewer_returns_to_board_and_keeps_existing_reviews(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        self._board(page)
        card = self._card(page, "e2e-gespraech")
        card.locator("summary", has_text="Prüfer zuweisen").click()
        card.locator('select[name="reviewer_ids"]').select_option(label="Lena Leitung")
        with page.expect_navigation():
            card.get_by_role("button", name="Zuweisen").click()
        self.assertEqual(urlparse(page.url).path, BOARD, page.url)
        self.assertIn("Lena Leitung", self._card(page, "e2e-gespraech").inner_text())
        self.assertEqual([a["reviewer_id"] for a in self._applications()["e2e-gespraech"]["assignments"]], ["3"])
        self.assertIn("GEHEIME-BEWERTUNG-0815", json.dumps(self._applications()["e2e-pruefung"]))  # fremde Bewertung unberührt
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_deadlines_form_saves_and_returns_to_board(self):
        page, _ = self._page()
        self._board(page)
        form = page.locator('form[action="/applications/board/deadlines"]')
        self.assertEqual(page.get_by_text("Frist 3 Tage überschritten").count(), 1)
        form.locator('input[name="eingang"]').fill("20")
        with page.expect_navigation():
            form.get_by_role("button", name="Speichern").click()
        self.assertEqual(urlparse(page.url).path, BOARD)
        self.assertIn("Fristen gespeichert", self._toast(page, "status"))
        self.assertEqual(form.locator('input[name="eingang"]').input_value(), "20")
        self.assertEqual(page.get_by_text("Tage überschritten").count(), 0)  # mit Frist 20 ist nichts mehr überfällig

    def test_mobile_decision_form_opens_without_page_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        self._board(page)
        self._card(page, "e2e-abgelehnt").scroll_into_view_if_needed()
        self.assertLessEqual(self._overflow(page), 1)
        card = self._card(page, "e2e-ueberfaellig")
        card.locator("summary", has_text="Entscheiden").tap()
        self.assertTrue(card.locator('input[name="action_reason"]').is_visible())
        self.assertLessEqual(self._overflow(page), 1, "Geöffnetes Entscheidungsformular erzeugt Seitenüberlauf")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class RecruitingBoardRecruiterE2ETests(_BoardBase):
    """Bewerbungsverantwortliche ohne Leitungsrecht: dürfen entscheiden, aber keine Prüfer zuweisen."""
    ROLE = "recruiter"

    def test_recruiter_sees_decisions_but_not_assignment(self):
        page, _ = self._page()
        self._board(page)
        self.assertGreater(page.locator("summary", has_text="Entscheiden").count(), 0)
        self.assertEqual(page.locator("summary", has_text="Prüfer zuweisen").count(), 0)

    def test_direct_assign_post_is_rejected_without_write(self):
        page, _ = self._page()
        self._board(page)
        before = self._applications()
        status = page.evaluate(
            "() => fetch('/applications/assign', {method: 'POST', redirect: 'manual', body: new URLSearchParams("
            "{app_id: 'e2e-eingang', reviewer_ids: '3', return_to: '/applications/board'})}).then(r => r.status)")
        self.assertEqual(status, 403)
        self.assertEqual(self._applications(), before, "Abgelehnte Zuweisung hat Daten verändert")


class RecruitingBoardForbiddenE2ETests(_BoardBase):
    """Ein normales Teammitglied sieht das Board nicht und kann keine Aktion ausführen (auch nicht per direktem POST)."""
    ROLE = "team"

    def test_board_page_is_forbidden_and_shows_no_data(self):
        page, _ = self._page()
        self.assertEqual(page.goto(self._url(BOARD)).status, 403)
        html = page.content()
        self.assertIn("Fehler 403", html)
        for leaked in ("Erika Eingang", "Paula Prüfung", *SECRETS):
            self.assertNotIn(leaked, html)
        self.assertEqual(self._card_ids(page), set())

    def test_direct_posts_are_rejected_without_write(self):
        page, _ = self._page()
        page.goto(self._url("/me"))
        before = self._applications()
        requests = (
            ("/action", {"action": "decide_app", "app_id": "e2e-eingang", "decision": "reject", "action_reason": "Angriff",
                         "return_to": BOARD, "expected_status": "pending"}),
            ("/action", {"action": "decide_app", "app_id": "e2e-gespraech", "decision": "hire_after_interview",
                         "action_reason": "x", "hire_role_id": "100", "expected_status": "interview"}),
            ("/applications/assign", {"app_id": "e2e-eingang", "reviewer_ids": "3", "return_to": BOARD}),
            ("/applications/board/deadlines", {"eingang": "0", "pruefung": "0", "gespraech": "0"}),
        )
        for index, (path, body) in enumerate(requests):
            with self.subTest(index=index, path=path):
                status = page.evaluate("([path, body]) => fetch(path, {method: 'POST', redirect: 'manual',"
                                       " body: new URLSearchParams(body)}).then(r => r.status)", [path, body])
                self.assertEqual(status, 403)
        self.assertEqual(self._applications(), before, "Abgelehnte Anfrage hat Bewerbungsdaten verändert")
        self.assertIsNone(self._config().get("application_board_deadlines"))

    def test_navigation_does_not_offer_the_board(self):
        page, _ = self._page(viewport={"width": 1366, "height": 900})
        page.goto(self._url("/me"))
        self.assertEqual(page.locator('#pulseSidebar a[href="/applications/board"]').count(), 0)


# --------------------------------------------------------------------------------------------- Audit #99
SLOT_FORM = 'form[action="/applications/interview-slot"]'
CANCEL_FORM = 'form[action="/applications/interview-cancel"]'
INTERVIEW_NAMES = ("Anna Alpha", "Bernd Beta", "Cora Gamma", "Fritz Fest", "Anja Absage", "Mona Mobil")


def _local(days: int, hour: int, minute: int = 0) -> str:
    """datetime-local value `days` ahead (far away from the DST switches' 02:00–03:00 gap)."""
    from datetime import datetime, timedelta
    return (datetime.now() + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M")


class _InterviewBase(_PreviewE2EBase):
    EXTRA_ARGS = ("--seed-interviews",)

    def _applications(self) -> dict:
        files = list(Path(self.tmp.name).glob("pulse-preview-*/applications.json"))
        self.assertEqual(len(files), 1, files)
        return json.loads(files[0].read_text(encoding="utf-8"))

    def _overflow(self, page) -> int:
        return page.evaluate("document.documentElement.scrollWidth - window.innerWidth")

    def _calendar(self, page, value: str):
        response = page.goto(self._url(f"/calendar?month={value[:7]}"))
        self.assertEqual(response.status, 200)
        return response

    def _slot(self, page, app_id: str, value: str, duration: str = "", lead: str = ""):
        """Fills the interview form of one application card and submits it; returns the toast text."""
        page.goto(self._url("/applications"))
        # On a fresh mobile preview the first-run guide may still be opening
        # while the page is already usable. Dismiss it through its real Skip
        # control and close the mobile navigation before interacting with the
        # application form; neither overlay should intercept the form submit.
        mobile_button = page.locator("#pulseMobileBtn")
        if mobile_button.is_visible():
            tutorial = page.locator("#pulseTutorialCard")
            try:
                tutorial.wait_for(state="visible", timeout=650)
            except PlaywrightTimeoutError:
                pass
            if tutorial.is_visible():
                page.locator("#pulseTutorialSkip").click()
                tutorial.wait_for(state="hidden")
            if mobile_button.get_attribute("aria-expanded") == "true":
                mobile_button.click()
        form = page.locator(f"#app-{app_id} {SLOT_FORM}")
        form.locator('input[name="interview_at"]').fill(value)
        if duration:
            form.locator('select[name="duration"]').select_option(duration)
        if lead:
            form.locator('select[name="lead_id"]').select_option(lead)
        with page.expect_navigation():
            form.locator("button").first.click()
        return page.locator("#toast").inner_text()   # Vorschau-Bot hat keine DM-Zustellung: Erfolg mit Hinweis kommt als role=alert

    def _agenda(self, page) -> str:
        return page.locator('section[aria-labelledby="cal-interviews"]').inner_text()


class InterviewCalendarAdminE2ETests(_InterviewBase):
    """Audit #99 (Rolle admin): Termin anlegen, ändern, absagen, Konflikt, Teilnehmer, Navigation – Desktop und Mobil."""

    def test_create_shows_calendar_object_participants_and_links_back(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        when = _local(7, 10)
        self.assertIn("Gesprächstermin", self._slot(page, "iv-anna", when, duration="45", lead="3"))
        record = self._applications()["iv-anna"]
        self.assertEqual((record["interview_state"], record["interview_lead_id"], record["interview_at"][:16]), ("scheduled", "3", when))
        self.assertTrue(record["interview_event_id"].startswith("cal_"))
        self._calendar(page, when)
        chip = page.locator('a.cal-interview[href="/applications#app-iv-anna"]')
        self.assertEqual(chip.count(), 1)
        self.assertIn("10:00–10:45", chip.inner_text())
        agenda = self._agenda(page)
        for expected in ("Anna Alpha", "45 Min.", "Geplant", "Lena Leitung", "Prüfer", "Führungskraft", "Terminverantwortlich", "Bewerber"):
            self.assertIn(expected, agenda)
        self.assertLessEqual(self._overflow(page), 1)
        with page.expect_navigation():
            page.locator('section[aria-labelledby="cal-interviews"] a[href="/applications#app-iv-anna"]').click()
        self.assertTrue(page.url.endswith("/applications#app-iv-anna"), page.url)
        self.assertEqual(page.locator("#app-iv-anna").count(), 1)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_move_replaces_the_entry_and_cancel_removes_it(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        first, second = _local(8, 11), _local(8, 13)
        self._slot(page, "iv-cora", first)
        old_event = self._applications()["iv-cora"]["interview_event_id"]
        self._slot(page, "iv-cora", second, duration="60")
        record = self._applications()["iv-cora"]
        self.assertNotEqual(record["interview_event_id"], old_event)
        self.assertEqual((record["interview_at"][:16], record["interview_revision"]), (second, 2))
        self._calendar(page, second)
        chip = page.locator('a.cal-interview[href="/applications#app-iv-cora"]')
        self.assertEqual(chip.count(), 1)                                                  # replaced, not duplicated
        self.assertIn("13:00–14:00", chip.inner_text())
        self.assertEqual(page.locator('section[aria-labelledby="cal-interviews"] li', has_text="Cora Gamma").count(), 1)
        page.goto(self._url("/applications"))
        card = page.locator("#app-iv-cora")
        card.locator(CANCEL_FORM + ' input[name="reason"]').fill("Bewerber krank")
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_navigation():
            card.locator(CANCEL_FORM + " button").click()
        self.assertIn("abgesagt", page.locator("#toast").inner_text())
        record = self._applications()["iv-cora"]
        self.assertEqual((record["interview_state"], record["interview_event_id"], record["interview_cancel_reason"]), ("cancelled", "", "Bewerber krank"))
        self._calendar(page, second)
        self.assertEqual(page.locator('a.cal-interview[href="/applications#app-iv-cora"]').count(), 0)
        self.assertNotIn("Cora Gamma", self._agenda(page))
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_conflict_message_and_no_change(self):
        page, _ = self._page(viewport={"width": 1366, "height": 900})
        booked = self._applications()["iv-fest"]["interview_at"][:16]            # same reviewer (Lena Leitung)
        message = self._slot(page, "iv-bernd", booked[:11] + "14:15")
        self.assertIn("Terminkonflikt", message)
        self.assertIn("Prüfer", message)
        self.assertNotIn("interview_at", self._applications()["iv-bernd"])
        self.assertIn("Gesprächstermin", self._slot(page, "iv-bernd", booked[:11] + "14:30"))   # adjacent slot is fine

    def test_invalid_input_is_reported(self):
        page, _ = self._page(viewport={"width": 1366, "height": 900})
        page.goto(self._url("/applications"))
        form = page.locator(f"#app-iv-mobil {SLOT_FORM}")
        form.locator('input[name="interview_at"]').fill("2020-01-01T10:00")
        with page.expect_navigation():
            form.locator("button").first.click()
        self.assertIn("Zukunft", page.locator("#toast").inner_text())
        self.assertNotIn("interview_at", self._applications()["iv-mobil"])

    def test_dst_gap_is_refused_in_the_browser(self):
        page, _ = self._page()
        self.assertIn("Zeitumstellung", self._slot(page, "iv-mobil", "2027-03-28T02:30"))
        self.assertNotIn("interview_at", self._applications()["iv-mobil"])

    def test_zz_mobile_create_and_calendar_without_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        when = _local(9, 10, 30)
        self.assertIn("Gesprächstermin", self._slot(page, "iv-mobil", when))
        self.assertLessEqual(self._overflow(page), 1, "Seitenüberlauf auf /applications (Mobil)")
        self._calendar(page, when)
        self.assertLessEqual(self._overflow(page), 1, "Seitenüberlauf auf /calendar (Mobil)")
        self.assertIn("Mona Mobil", self._agenda(page))
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class InterviewCalendarRecruiterE2ETests(_InterviewBase):
    ROLE = "recruiter"

    def test_recruiter_sees_applicant_and_opens_the_application(self):
        page, _ = self._page(viewport={"width": 1366, "height": 900})
        when = self._applications()["iv-fest"]["interview_at"][:16]
        self._calendar(page, when)
        self.assertIn("Fritz Fest", self._agenda(page))
        with page.expect_navigation():
            page.locator('section[aria-labelledby="cal-interviews"] a[href="/applications#app-iv-fest"]').click()
        self.assertTrue(page.url.endswith("#app-iv-fest"), page.url)


class InterviewCalendarTeamE2ETests(_InterviewBase):
    ROLE = "team"

    def test_team_member_sees_no_applicant_data(self):
        page, errors = self._page(viewport={"width": 1366, "height": 900})
        when = self._applications()["iv-fest"]["interview_at"][:16]
        self._calendar(page, when)
        html = page.content()
        for leaked in (*INTERVIEW_NAMES, "iv-fest", "#app-", "9104", "Lena Leitung"):
            self.assertNotIn(leaked, html)
        agenda = self._agenda(page)
        for expected in ("Bewerbungsgespräch", "Geplant", "Teilnehmer"):
            self.assertIn(expected, agenda)
        self.assertEqual(page.locator("a.cal-interview").count(), 0)          # no link without recruiting permission
        self.assertGreaterEqual(page.locator(".cal-interview").count(), 1)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_direct_posts_are_rejected_without_write(self):
        page, _ = self._page()
        page.goto(self._url("/me"))
        before = self._applications()
        for path, body in (("/applications/interview-slot", {"app_id": "iv-anna", "interview_at": _local(20, 10), "duration": "30"}),
                           ("/applications/interview-slot", {"app_id": "iv-fest", "interview_at": _local(21, 10)}),
                           ("/applications/interview-cancel", {"app_id": "iv-fest"}),
                           ("/applications/interview-cancel", {"app_id": "iv-absage", "expected_revision": "1"})):
            with self.subTest(path=path, body=body):
                status = page.evaluate("([path, body]) => fetch(path, {method: 'POST', redirect: 'manual', body: new URLSearchParams(body)})"
                                       ".then(r => r.status)", [path, body])
                self.assertEqual(status, 403)
        self.assertEqual(self._applications(), before)


if __name__ == "__main__":
    unittest.main()


class LiveAndKeyboardE2ETests(_PreviewE2EBase):
    """Audit #58/#67/#68/#70 im echten Browser: persönliche Schichtsteuerung, Tastatur und Mobil."""

    def test_me_page_shows_shift_controls_and_melonly_without_other_dashboard_widgets(self):
        page, errors = self._page()
        page.goto(self._url("/me"))
        self.assertTrue(page.get_by_role("region", name="Schichtsteuerung").count())
        self.assertTrue(page.get_by_role("complementary", name="Melonly").count())
        self.assertFalse(page.get_by_text("Meine Woche", exact=True).count())
        self.assertFalse(page.get_by_text("Meine Tickets", exact=True).count())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_me_page_keeps_shift_actions_available_without_live_dashboard_widget(self):
        page, errors = self._page()
        page.goto(self._url("/me"))
        self.assertTrue(page.get_by_role("button", name="⏸ Pause").count() or page.get_by_role("button", name="▶ Schicht starten").count())
        self.assertFalse(page.locator("#liveStatus").count())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_ingame_controls_are_collapsed_and_fit_desktop_and_mobile(self):
        from pulse_ids import GUILD_ID

        database, = Path(self.tmp.name).glob("pulse-preview-*/pulse.db")
        key = f"ingame_operations:{os.environ.get('DISCORD_GUILD_ID') or GUILD_ID}"
        payload = {"config": {"role_id": 101, "channel_id": 11},
                   "requests": {"112233aabbcc": {"author": 1, "summary": "Support für Streife Nord", "status": "open"}}}
        with sqlite3.connect(database) as db:
            db.execute("INSERT INTO settings (key, value_json) VALUES (?, ?)", (key, json.dumps(payload)))
        try:
            for width in (1440, 375):
                with self.subTest(width=width):
                    page, errors = self._page(viewport={"width": width, "height": 812}, is_mobile=width == 375)
                    self.assertEqual(page.goto(self._url("/me")).status, 200)
                    panel = page.locator("#me-ingame")
                    disclosure = panel.locator("summary").filter(has_text="Anfragen")
                    expect(panel.get_by_role("heading", name="Ingame-Dienst")).to_be_visible()
                    expect(panel.get_by_text("Support für Streife Nord", exact=True)).not_to_be_visible()
                    disclosure.click()
                    expect(panel.get_by_text("Support für Streife Nord", exact=True)).to_be_visible()
                    expect(panel.get_by_role("button", name="Anfrage senden")).to_be_visible()
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 1)
                    self.assertEqual(errors, [])
        finally:
            with sqlite3.connect(database) as db:
                db.execute("DELETE FROM settings WHERE key=?", (key,))

    def test_ticket_page_opens_the_event_stream_and_keeps_its_banner_hidden(self):  # #70
        page, errors = self._page()
        streams = []
        page.on("request", lambda request: streams.append(request.url) if "/api/events/stream" in request.url else None)
        page.goto(self._url("/tickets"))
        page.wait_for_timeout(1500)
        self.assertTrue(streams, "Der Event-Stream wurde auf der Ticket-Seite nicht geöffnet")
        self.assertFalse(page.locator("#pulseLiveBanner").is_visible())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_keyboard_help_opens_closes_and_navigates(self):
        page, errors = self._page()
        page.goto(self._url("/me"))
        dialog = page.locator("#pulseKeysDialog")
        self.assertFalse(dialog.is_visible(), "Tastaturhilfe darf nicht ungefragt sichtbar sein")
        page.keyboard.press("?")
        self.assertTrue(dialog.is_visible())
        self.assertIn("Befehlspalette", dialog.inner_text())
        page.keyboard.press("Escape")
        self.assertFalse(dialog.is_visible())
        page.keyboard.press("g")
        page.keyboard.press("t")
        page.wait_for_url("**/team")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_shortcuts_are_ignored_while_typing(self):
        page, _ = self._page()
        page.goto(self._url("/team"))
        field = page.locator("input[type=text], input:not([type]), input[type=search]").first
        if field.count() == 0:
            self.skipTest("Seite hat kein Textfeld")
        field.focus()
        page.keyboard.type("?g")
        self.assertFalse(page.locator("#pulseKeysDialog").is_visible())

    def test_help_tip_toggles_and_pages_fit_mobile(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        page.goto(self._url("/bestaetigungen"))
        tip = page.locator("details.pulse-help").first
        self.assertEqual(tip.count(), 1)
        tip.locator("summary").click()
        self.assertTrue(tip.locator("[role=note]").is_visible())
        for path in ("/me", "/tasks"):
            page.goto(self._url(path))
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 1, f"Überlauf auf {path}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")
class OperationsConsoleE2ETests(_PreviewE2EBase):
    """Audit #153-#172 im Browser: Betriebskonsole (Admin) auf Desktop und Mobil, alle Ansichten ohne JavaScript-Fehler."""

    VIEWS = ("uebersicht", "fehler", "latenz", "ressourcen", "aktionen", "aufbewahrung", "rechte")

    def test_all_views_render_without_errors(self):
        page, errors = self._page()
        for view in self.VIEWS:
            with self.subTest(view=view):
                self.assertEqual(page.goto(self._url(f"/admin/betrieb?ansicht={view}")).status, 200)
                self.assertIn("Betriebskonsole", page.locator("main").inner_text())
        page.goto(self._url("/admin/betrieb"))
        self.assertIn("release", page.locator("main").inner_text().lower())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_mobile_without_horizontal_page_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        for view in self.VIEWS:
            with self.subTest(view=view):
                page.goto(self._url(f"/admin/betrieb?ansicht={view}"))
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 1, f"Überlauf in {view}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class OperationsConsoleMemberE2ETests(_PreviewE2EBase):
    ROLE = "team"

    def test_console_is_forbidden_for_normal_team_members(self):
        page, _ = self._page()
        self.assertEqual(page.goto(self._url("/admin/betrieb")).status, 403)


class ControlRoomAndAcademyE2ETests(_PreviewE2EBase):
    """Audit #173/#175/#176/#111/#113 im Browser: Leitstelle, Academy, Wiki-Suche und Pflichtlektüre; Desktop und Mobil."""

    def test_pages_render_without_javascript_errors(self):
        page, errors = self._page()
        for path, text in (("/leitstelle", "Leitstelle"), ("/academy", "Academy"), ("/wissen", "Wiki-Suche")):
            with self.subTest(path=path):
                self.assertEqual(page.goto(self._url(path)).status, 200)
                self.assertIn(text, page.locator("main").inner_text())
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_must_read_flow_search_and_confirm(self):
        page, errors = self._page()
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        saved = page.request.post(self._url("/wiki/save"), form={"title": "Funkregeln E2E", "category": "Regeln", "content": "Nur kurze Meldungen mit Rufzeichen."},
                                  headers=origin, max_redirects=0)
        self.assertIn(saved.status, (200, 303), saved.status)
        page.goto(self._url("/wissen?q=rufzeichen"))
        self.assertIn("Funkregeln E2E", page.locator("main").inner_text())
        page.locator("main a", has_text="Funkregeln E2E").first.click()
        page.get_by_role("button", name="Als Pflichtlektüre festlegen").click()
        page.get_by_role("button", name="Pflichtlektüre aufheben").wait_for()
        page.get_by_role("button", name="Gelesen und verstanden").click()
        page.locator("main").get_by_text("hast du bestätigt").wait_for()
        page.goto(self._url("/wiki"))
        self.assertEqual(page.locator("form[action='/wissen']").count(), 1)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_mobile_without_horizontal_overflow(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        for path in ("/leitstelle", "/academy", "/wissen?q=test", "/wiki"):
            with self.subTest(path=path):
                page.goto(self._url(path))
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 1, f"Überlauf auf {path}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class AccessibilityE2ETests(_PreviewE2EBase):
    """Audit #64/#65/#66: keine JavaScript-Fehler, kein Seitenüberlauf auf Mobil und lesbarer Kontrast (WCAG AA) im hellen Modus."""

    PAGES = ("/me", "/team", "/tickets", "/tasks", "/wiki", "/training", "/academy", "/leitstelle", "/admin", "/admin/console", "/admin/betrieb",
             "/admin/security", "/admin/discord", "/applications", "/calendar", "/stats", "/warns", "/settings")
    CONTRAST_JS = r"""() => {
      const lum = c => { const m = c.match(/[\d.]+/g).map(Number); const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); };
        return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); };
      const bg = el => { while (el) { const s = getComputedStyle(el); if (s.backgroundImage !== 'none') return null; const m = s.backgroundColor.match(/[\d.]+/g);
        if (m && (m.length === 3 || Number(m[3]) > .9)) return s.backgroundColor; el = el.parentElement; } return 'rgb(255,255,255)'; };
      const bad = [];
      for (const el of document.querySelectorAll('main .text-slate-400, main .pulse-crumb')) {
        if (!el.textContent.trim() || el.getBoundingClientRect().width === 0 || el.closest('.pulse-hero')) continue;
        const b = bg(el); if (!b) continue;
        const a = lum(getComputedStyle(el).color), c = lum(b);
        const ratio = (Math.max(a, c) + .05) / (Math.min(a, c) + .05);
        if (ratio < 4.5) bad.push(el.textContent.trim().slice(0, 30) + ' ' + ratio.toFixed(2));
      }
      return bad.slice(0, 5);
    }"""

    def test_no_script_errors_in_both_themes(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                context = self.browser.new_context()
                self.addCleanup(context.close)
                context.route("**/*", _block_external)
                context.add_init_script(f"localStorage.theme='{theme}'")
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                for path in self.PAGES:
                    self.assertEqual(page.goto(self._url(path)).status, 200, path)
                self.assertEqual(errors, [], f"JavaScript-Fehler ({theme}): {errors}")

    def test_mobile_pages_do_not_overflow_horizontally(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        for path in self.PAGES:
            page.goto(self._url(path))
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 1, f"Überlauf auf {path}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_secondary_text_has_aa_contrast_in_light_mode(self):
        context = self.browser.new_context()
        self.addCleanup(context.close)
        context.route("**/*", _block_external)
        context.add_init_script("localStorage.theme='light'")
        page = context.new_page()
        for path in self.PAGES:
            page.goto(self._url(path))
            self.assertEqual(page.evaluate(self.CONTRAST_JS), [], f"Kontrast zu niedrig auf {path}")


class KeyboardAndMobileE2ETests(_PreviewE2EBase):
    """Audit #64/#67: Tastaturbedienung (nichts nur per Maus klickbar, Bedienelemente haben Namen) und mobile Bedienbarkeit."""

    PAGES = AccessibilityE2ETests.PAGES
    KEYBOARD_JS = r"""() => {
      const issues = [];
      const native = new Set(['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA', 'SUMMARY', 'LABEL', 'OPTION']);
      const visible = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
      const name = el => (el.getAttribute('aria-label') || el.getAttribute('title') || el.textContent || (el.labels && el.labels[0] && el.labels[0].textContent) || el.getAttribute('placeholder') || el.getAttribute('alt') || '').trim();
      for (const el of document.querySelectorAll('[onclick]')) {
        if (!native.has(el.tagName) && visible(el) && !el.hasAttribute('tabindex') && !['button', 'link', 'menuitem', 'tab'].includes(el.getAttribute('role') || ''))
          issues.push('nur per Maus: ' + el.tagName + ' ' + (el.className || '').toString().slice(0, 30) + ' ' + name(el).slice(0, 20));
      }
      for (const el of document.querySelectorAll('button, a[href], [role=button]')) {
        if (visible(el) && !name(el) && !el.querySelector('img[alt], svg title')) issues.push('ohne Namen: ' + el.tagName + ' ' + (el.className || '').toString().slice(0, 30));
      }
      for (const el of document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]), select, textarea')) {
        if (visible(el) && !name(el) && !el.closest('label')) issues.push('Feld ohne Beschriftung: ' + el.tagName + ' ' + (el.name || ''));
      }
      return issues.slice(0, 8);
    }"""

    def test_nothing_is_mouse_only_and_controls_have_names(self):
        page, errors = self._page()
        problems = {}
        for path in self.PAGES:
            page.goto(self._url(path))
            found = page.evaluate(self.KEYBOARD_JS)
            if found:
                problems[path] = found
        self.assertEqual(problems, {}, f"Tastaturbedienung: {problems}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_tab_order_reaches_the_main_content_and_escape_closes_the_palette(self):
        page, errors = self._page()
        for path in ("/me", "/tickets", "/tasks"):
            page.goto(self._url(path))
            page.keyboard.press("Tab")
            first = page.evaluate("document.activeElement && (document.activeElement.className + ' ' + document.activeElement.textContent).toLowerCase()")
            self.assertIn("inhalt", first, f"Der erste Tabstopp auf {path} ist nicht der Skip-Link: {first}")
            page.keyboard.press("Enter")
            self.assertTrue(page.evaluate("document.activeElement && document.activeElement.closest('main') !== null || location.hash.length > 1"), path)
        page.keyboard.press("Control+k")
        self.assertTrue(page.locator("[role=dialog]:visible").count() >= 1)
        page.keyboard.press("Escape")
        self.assertEqual(page.locator("[role=dialog]:visible").count(), 0)
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_mobile_forms_and_dialogs_fit_the_screen(self):
        page, errors = self._page(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
        for path in ("/me", "/tasks", "/tickets", "/besprechungen", "/bestaetigungen", "/regelwerk-suche"):
            page.goto(self._url(path))
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 1, f"Überlauf auf {path}")
            small = page.evaluate("""() => Array.from(document.querySelectorAll('main button, main a.pulse-btn, main input, main select')).filter(e => { const r = e.getBoundingClientRect();
                return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24); }).map(e => e.tagName + ' ' + (e.name || e.textContent || '').trim().slice(0, 20)).slice(0, 5)""")
            self.assertEqual(small, [], f"Zu kleine Touch-Ziele auf {path}: {small}")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")


class AutomationEditorOrderE2ETests(_PreviewE2EBase):
    """Audit #141: Aktionen im Automations-Editor lassen sich per Pfeil und per Ziehen umsortieren."""

    def _filled_editor(self):
        page, errors = self._page()
        page.set_viewport_size({"width": 1280, "height": 2400})      # alle Aktionszeilen sichtbar: Ziehen braucht ein sichtbares Ziel
        page.goto(self._url("/ultimate/automations"))
        page.locator("input[name=step1_title]").fill("Erste")
        page.locator("input[name=step2_title]").fill("Zweite")
        page.locator("input[name=step3_title]").fill("Dritte")
        return page, errors

    def test_arrow_buttons_swap_neighbouring_actions(self):
        page, errors = self._filled_editor()
        page.locator("[data-step-row]").nth(0).locator("[data-step-move=down]").click()
        self.assertEqual([page.locator(f"input[name=step{i}_title]").input_value() for i in (1, 2, 3)], ["Zweite", "Erste", "Dritte"])
        page.locator("[data-step-row]").nth(1).locator("[data-step-move=up]").click()
        self.assertEqual([page.locator(f"input[name=step{i}_title]").input_value() for i in (1, 2, 3)], ["Erste", "Zweite", "Dritte"])
        page.locator("[data-step-row]").nth(0).locator("[data-step-move=up]").click()      # am Anfang: keine Änderung
        self.assertEqual(page.locator("input[name=step1_title]").input_value(), "Erste")
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")

    def test_dragging_the_handle_moves_an_action_to_the_drop_position(self):
        page, errors = self._filled_editor()
        page.locator("[data-step-row]").nth(0).locator("[data-step-handle]").drag_to(page.locator("[data-step-row]").nth(2))
        self.assertEqual([page.locator(f"input[name=step{i}_title]").input_value() for i in (1, 2, 3)], ["Zweite", "Dritte", "Erste"])
        self.assertEqual(errors, [], f"JavaScript-Fehler: {errors}")
