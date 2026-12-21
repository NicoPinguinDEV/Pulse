import unittest
from unittest.mock import patch

import pulse_embed_design as d
from tests.runtime_isolation import setUpModule, tearDownModule  # noqa: F401  (Phase 9: no ./pulse.db)


class BrandingTests(unittest.TestCase):
    def setUp(self):
        d.invalidate_cache()

    def tearDown(self):
        d.invalidate_cache()

    def test_defaults_and_invalid_values_fall_back(self):
        brand = d.normalize_branding({"brand_name": "  ", "colors": {"success": "nope", "danger": "#abcdef"}})
        self.assertEqual(brand["brand_name"], "Pulse TeamOS")
        self.assertEqual(brand["colors"]["success"], d.DEFAULT_COLORS["success"])
        self.assertEqual(brand["colors"]["danger"], "#ABCDEF")
        self.assertEqual(d.normalize_branding(None)["colors"], d.DEFAULT_COLORS)

    def test_semantic_colors(self):
        brand = d.normalize_branding({})
        self.assertEqual(d.color_int("success", brand), 0x12B76A)
        self.assertEqual(d.color_int("error", brand), 0xF04438)
        self.assertEqual(d.color_int("warn", brand), 0xF79009)
        self.assertEqual(d.color_int("audit", brand), 0x667085)
        self.assertEqual(d.color_int("info", brand), 0x5B5CF0)
        self.assertEqual(d.color_int("unbekannt", brand), 0x5B5CF0)

    def test_branding_survives_missing_database(self):
        with patch("pulse_db.get_setting", side_effect=RuntimeError("db down")):
            self.assertEqual(d.branding()["footer_text"], d.DEFAULT_BRANDING["footer_text"])


class LimitAndSafetyTests(unittest.TestCase):
    def test_spec_respects_discord_limits(self):
        brand = d.normalize_branding({})
        spec = d.build_embed_spec("info", title="T" * 400, description="D" * 5000,
                                  fields=[("N" * 300, "V" * 2000)] * 30, footer="F" * 3000, brand=brand)
        self.assertEqual(len(spec["title"]), 256)
        self.assertLessEqual(len(spec["description"]), 4096)
        self.assertLessEqual(len(spec["fields"]), 25)
        self.assertTrue(all(len(n) <= 256 and len(v) <= 1024 for n, v, _ in spec["fields"]))
        total = len(spec["title"]) + len(spec["description"]) + len(spec["footer"]) + sum(len(n) + len(v) for n, v, _ in spec["fields"])
        self.assertLessEqual(total, 6000)

    def test_empty_field_values_get_fallback(self):
        spec = d.build_embed_spec("info", fields=[("", "")], brand=d.normalize_branding({}))
        self.assertEqual(spec["fields"][0][1], "–")

    def test_image_urls_are_validated(self):
        self.assertEqual(d.safe_image_url("http://example.com/a.png"), "")
        self.assertEqual(d.safe_image_url("javascript:alert(1)"), "")
        self.assertEqual(d.safe_image_url("https://cdn.example.com/a.png"), "https://cdn.example.com/a.png")
        self.assertEqual(d.safe_image_url("attachment://welcome_banner_1a2b3c4d.png"), "attachment://welcome_banner_1a2b3c4d.png")
        self.assertEqual(d.safe_image_url("attachment://../x"), "")
        spec = d.build_embed_spec("info", thumbnail_url="", image_url="ftp://x", brand=d.normalize_branding({}))
        self.assertEqual((spec["thumbnail_url"], spec["image_url"]), ("", ""))

    def test_mass_mentions_are_neutralized(self):
        text = d.neutralize_mentions("Hallo @everyone und @here <@&123> <@456>")
        self.assertNotIn("@everyone", text)
        self.assertNotIn("@here", text)
        self.assertNotIn("<@&123>", text)
        self.assertIn("<@456>", text)

    def test_templates(self):
        self.assertEqual(d.validate_template("Hi {display_name}", {"display_name"}), [])
        self.assertEqual(d.validate_template("Hi {foo}", {"display_name"}), ["Unbekannter Platzhalter {foo}."])
        self.assertTrue(d.validate_template("Hi {display_name", {"display_name"}))
        self.assertTrue(d.validate_template("{display_name!r}", {"display_name"}))
        self.assertEqual(d.render_template("{a} / {b}", {"a": "X", "b": None}), "X / –")
        self.assertEqual(d.render_template("{a} {unknown}", {"a": "X"}), "X –")

    def test_discord_embed_conversion(self):
        embed = d.make_embed("success", title="Fertig", description="Alles gut", fields=[("Wer", "Max", True)],
                             thumbnail_url="https://a.example/x.png", image_url="https://a.example/b.png")
        self.assertEqual(embed.colour.value, d.color_int("success"))
        self.assertEqual(embed.thumbnail.url, "https://a.example/x.png")
        self.assertEqual(embed.image.url, "https://a.example/b.png")
        self.assertEqual(embed.fields[0].name, "Wer")
        self.assertTrue(embed.footer.text)


class StandardCardTemplateTests(unittest.TestCase):
    def setUp(self):
        self.brand = d.normalize_branding({})
        self.branding_patch = patch.object(d, "branding", return_value=self.brand)
        self.branding_patch.start()

    def tearDown(self):
        self.branding_patch.stop()

    def test_status_card_uses_semantic_colour_and_primary_metric_order(self):
        embed = d.make_status_card(
            "success",
            title="Dienststatus",
            status="ONLINE",
            description="Der Dienst ist verfügbar.",
            metrics=[("AKTIVE TEAMLER", "12", True)],
            details=[("LETZTE PRÜFUNG", "vor 1 Minute")],
            footer_extra="DIENST-MONITORING",
        )
        self.assertEqual(embed.colour.value, d.color_int("success", self.brand))
        self.assertIn("ONLINE", embed.description)
        self.assertEqual(embed.fields[0].name, "AKTIVE TEAMLER")
        self.assertTrue(embed.fields[0].inline)
        self.assertFalse(embed.fields[1].inline)
        self.assertIn("DIENST-MONITORING", embed.footer.text)

    def test_event_card_groups_actor_target_and_reason_without_pinging(self):
        embed = d.make_event_card(
            "highlight",
            title="Rollenänderung @everyone",
            event="Eine Teamrolle wurde geändert.",
            actor="@everyone",
            target="<@&123456789012345678>",
            reason="Beförderung bestätigt.",
            details=[("ROLLE", "Projektleitung")],
        )
        self.assertEqual([field.name for field in embed.fields], [
            "AUSGEFÜHRT VON", "BETROFFEN", "BEGRÜNDUNG", "ROLLE"
        ])
        self.assertIn("@" + chr(0x200B) + "everyone", embed.fields[0].value)
        self.assertIn("@" + chr(0x200B) + "everyone", embed.title)
        self.assertNotIn("<@&123456789012345678>", embed.fields[1].value)
        self.assertEqual(embed.colour.value, d.color_int("highlight", self.brand))

    def test_audit_card_has_actor_target_reason_and_reference(self):
        embed = d.make_audit_card(
            title="Moderationsereignis",
            action="Verwarnung wurde dokumentiert.",
            actor="@here",
            target="<@&123456789012345678>",
            reason="@everyone",
            reference="BM:1234",
        )
        self.assertEqual([field.name for field in embed.fields], [
            "AKTEUR", "ZIEL", "GRUND", "REFERENZ"
        ])
        self.assertIn("@" + chr(0x200B) + "here", embed.fields[0].value)
        self.assertNotIn("<@&123456789012345678>", embed.fields[1].value)
        self.assertIn("@" + chr(0x200B) + "everyone", embed.fields[2].value)
        self.assertIn("AUDIT-PROTOKOLL", embed.footer.text)

    def test_metrics_card_puts_period_before_detail_fields(self):
        embed = d.make_metrics_card(
            title="Wochenübersicht",
            summary="Aktivität im aktuellen Zeitraum.",
            metrics=[("SCHICHTSTUNDEN", "24 h")],
            details=[("TEAMMITGLIEDER", "12")],
            period="Diese Woche",
        )
        self.assertEqual([field.name for field in embed.fields], [
            "SCHICHTSTUNDEN", "ZEITRAUM", "TEAMMITGLIEDER"
        ])
        self.assertTrue(embed.fields[0].inline)
        self.assertFalse(embed.fields[1].inline)

    def test_progress_bar_uses_occupancy_thresholds_and_rejects_unknown_totals(self):
        low = d.progress_bar(10, 50)
        medium = d.progress_bar(40, 50)
        high = d.progress_bar(46, 50)
        self.assertIn("20%", low)
        self.assertEqual(low.count("🟩"), 4)
        self.assertIn("80%", medium)
        self.assertEqual(medium.count("🟨"), 16)
        self.assertIn("92%", high)
        self.assertEqual(high.count("🟥"), 18)
        self.assertEqual(high.count("▫️"), 2)
        self.assertEqual(d.progress_bar(1, None), "")
        self.assertEqual(d.progress_bar(-1, 50), "")
        self.assertEqual(d.progress_bar(1, 0), "")
        self.assertEqual(d.progress_bar(60, 50).count("🟥"), 20)

class ModernLayoutTests(unittest.TestCase):
    def test_style_defaults_and_validation(self):
        self.assertEqual(d.normalize_branding({})["style"], "modern")
        self.assertFalse(d.normalize_branding({})["accent_bar"])
        self.assertEqual(d.normalize_branding({"style": "neon"})["style"], "modern")
        self.assertEqual(d.normalize_branding({"style": "classic"})["style"], "classic")

    def test_layout_structure_like_galaxybot(self):
        import json
        brand = d.normalize_branding({})
        spec = d.build_embed_spec("success", title="Willkommen", description="Hallo <@1>", fields=[("Regeln", "<#2>")],
                                  thumbnail_url="https://a.example/avatar.png", image_url="https://a.example/banner.png",
                                  brand=brand)
        container = json.loads(json.dumps(d.layout_from_spec(spec, brand=brand).to_components()))[0]
        self.assertEqual(container["type"], 17)
        self.assertIsNone(container["accent_color"])
        types = [c["type"] for c in container["components"]]
        self.assertEqual(types, [9, 10, 12, 14, 10])  # section+avatar, field, banner, separator, footer
        self.assertTrue(container["components"][0]["components"][0]["content"].startswith("### Willkommen"))
        self.assertEqual(container["components"][0]["accessory"]["media"]["url"], "https://a.example/avatar.png")
        self.assertTrue(container["components"][-1]["content"].startswith("-# "))
        with_bar = d.normalize_branding({"accent_bar": True})
        bar = json.loads(json.dumps(d.layout_from_spec(spec, brand=with_bar).to_components()))[0]
        self.assertEqual(bar["accent_color"], spec["color"])

    def test_layout_without_avatar_or_banner(self):
        import json
        brand = d.normalize_branding({})
        spec = d.build_embed_spec("info", title="T", description="x", brand=brand)
        types = [c["type"] for c in json.loads(json.dumps(d.layout_from_spec(spec, brand=brand).to_components()))[0]["components"]]
        self.assertEqual(types, [10, 14, 10])

    def test_total_text_stays_within_4000(self):
        brand = d.normalize_branding({})
        spec = d.build_embed_spec("info", title="T" * 250, description="D" * 4096,
                                  fields=[("N" * 200, "V" * 1000)] * 3, brand=brand)
        blocks = d.layout_text_blocks(spec, mention_line="<@1>")
        total = len(blocks["main"]) + sum(len(f) for f in blocks["fields"]) + len(blocks["footer"])
        self.assertLessEqual(total, d.LAYOUT_TEXT_LIMIT)


if __name__ == "__main__":
    unittest.main()
