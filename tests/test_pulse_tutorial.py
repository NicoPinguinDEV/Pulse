"""Regression tests for the skippable shared-shell team dashboard introduction."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import pulse_pro
import pulse_tutorial
import webserver as ws


class TutorialAssetTests(unittest.TestCase):
    def setUp(self):
        self.assets = pulse_tutorial.assets()

    def test_launcher_and_dialog_are_keyboard_accessible(self):
        for marker in (
            'id="pulseTutorialLauncher"',
            'id="pulseTutorialLauncher" type="button" hidden',
            'aria-haspopup="dialog"',
            'id="pulseTutorialCard"',
            'role="dialog"',
            'aria-labelledby="pulseTutorialTitle"',
            'aria-describedby="pulseTutorialCopy"',
            'id="pulseTutorialPrevious"',
            'id="pulseTutorialNext"',
            'id="pulseTutorialSkip"',
            'id="pulseTutorialClose"',
            'role="progressbar"',
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.assets)

    def test_first_run_auto_opens_but_skip_and_completion_are_persisted(self):
        for marker in (
            "const TUTORIAL_ID='team-intro'",
            "const TUTORIAL_VERSION=1",
            "storageKey='pulse.'+TUTORIAL_ID+'.v'+TUTORIAL_VERSION+':'+userId",
            "snoozeKey='pulse.'+TUTORIAL_ID+'.snoozed.v'+TUTORIAL_VERSION+':'+userId",
            "localStorage.setItem(key,'1')",
            "sessionStorage.setItem(key,'1')",
            "persistCompletion()",
            "account.dataset.pulseTutorialCompleted==='1'",
            "launcher.hidden=true",
            "if(!readSessionFlag(snoozeKey))",
            "writeFlag(storageKey,true)",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.assets)
        self.assertIn("window.PulseTeamTutorial", self.assets)

    def test_tour_targets_main_dashboard_functions_and_only_uses_local_links(self):
        for path in (
            "/me", "/dashboard", "/pulse-inbox", "/team", "/tickets",
            "/applications", "/calendar", "/wiki", "/activity-check",
            "/melonly", "/stats", "/ultimate",
        ):
            with self.subTest(path=path):
                self.assertIn(path, self.assets)
        self.assertIn("steps.filter(step=>!step.selector||document.querySelector(step.selector))", self.assets)
        self.assertIn("href.startsWith('/')&&!href.startsWith('//')", self.assets)
        self.assertIn('target="_blank" rel="noopener noreferrer"', self.assets)

    def test_tour_respects_reduced_motion_mobile_and_keyboard_controls(self):
        for marker in (
            "prefers-reduced-motion:reduce",
            "window.innerWidth<768",
            "window.pulseOpenNav",
            "event.key==='Escape'",
            "event.key==='ArrowRight'",
            "event.key==='ArrowLeft'",
            "event.key==='Tab'",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.assets)

    def test_dashboard_user_id_is_escaped_and_scopes_the_completion_flag(self):
        ctx = SimpleNamespace(user={"id": '42" onmouseover="alert(1)'}, perms={})
        with (
            patch("pulse_testmode.banner_html", return_value=""),
            patch("pulse_flags.banner_html", return_value=""),
            patch("pulse_keys.button_html", return_value=""),
            patch("pulse_keys.dialog_html", return_value=""),
            patch.object(pulse_pro, "build_command_modal", return_value=""),
            patch.object(pulse_tutorial, "is_completed", return_value=False),
            patch.object(ws, "render_page", side_effect=lambda _title, _ctx, _page, body, _extra: body),
        ):
            rendered = pulse_pro.render_pro_page(ws, "Test", ctx, "me", "<p>Body</p>")
        self.assertIn('<span id="pulseTutorialAccount" data-pulse-user="42&quot; onmouseover=&quot;alert(1)" data-pulse-tutorial-completed="0" hidden></span>', rendered)
        self.assertIn("data-pulse-user", rendered)
        self.assertIn("const TUTORIAL_ID='team-intro'", self.assets)
        self.assertIn("const TUTORIAL_VERSION=1", self.assets)

    def test_completion_is_persisted_by_account_and_tutorial_version(self):
        expected_key = "pulse.tutorial.completed:team-intro:v1:4242"
        self.assertEqual(pulse_tutorial.completion_setting_key("4242", "team-intro", 1), expected_key)
        with patch("pulse_db.get_setting", return_value=True) as read:
            self.assertTrue(pulse_tutorial.is_completed("4242"))
        read.assert_called_once_with(expected_key, False)

        with patch("pulse_db.set_setting") as write:
            self.assertTrue(pulse_tutorial.mark_completed("4242"))
        write.assert_called_once_with(expected_key, True)

        with patch("pulse_db.get_setting", return_value=False):
            self.assertFalse(pulse_tutorial.is_completed("9999"))
        self.assertFalse(pulse_tutorial.is_completed("4242", "unknown-feature"))

    def test_completion_endpoint_uses_authenticated_user_and_rejects_unknown_tours(self):
        app = FastAPI()
        context = SimpleNamespace(user={"id": "4242"})
        fake_webserver = SimpleNamespace(auth=lambda _request, _session: context)
        pulse_tutorial.register(app, fake_webserver)
        client = TestClient(app)

        with patch("pulse_tutorial.mark_completed", return_value=True) as mark:
            response = client.post(
                "/api/tutorials/team-intro/complete",
                cookies={"user_session": "signed-session"},
                headers={"Origin": "http://testserver"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"ok": True, "tutorial_id": "team-intro", "version": 1})
        mark.assert_called_once_with("4242", "team-intro")

        unknown = client.post(
            "/api/tutorials/unknown-feature/complete",
            cookies={"user_session": "signed-session"},
            headers={"Origin": "http://testserver"},
        )
        self.assertEqual(unknown.status_code, 404)

    def test_completed_tutorial_is_rendered_as_hidden_for_that_account(self):
        ctx = SimpleNamespace(user={"id": "4242"}, perms={})
        with (
            patch("pulse_testmode.banner_html", return_value=""),
            patch("pulse_flags.banner_html", return_value=""),
            patch("pulse_keys.button_html", return_value=""),
            patch("pulse_keys.dialog_html", return_value=""),
            patch.object(pulse_pro, "build_command_modal", return_value=""),
            patch.object(pulse_tutorial, "is_completed", return_value=True),
            patch.object(ws, "render_page", side_effect=lambda _title, _ctx, _page, body, _extra: body),
        ):
            rendered = pulse_pro.render_pro_page(ws, "Test", ctx, "me", "<p>Body</p>")
        self.assertIn('data-pulse-tutorial-completed="1"', rendered)

    def test_shared_shell_hook_injects_the_tutorial(self):
        shared = pulse_pro.pro_body_extra()
        self.assertIn('id="pulseTutorialLauncher"', shared)
        self.assertIn('id="pulseTutorialCard"', shared)
        self.assertIn("PulseTeamTutorial", shared)


if __name__ == "__main__":
    unittest.main()
