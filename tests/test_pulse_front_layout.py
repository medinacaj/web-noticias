"""Pulso's featured desk must keep original articles and the visit control."""
import re
import unittest
from datetime import datetime, timezone

from fetch_noticias import render_top


class PulseFrontLayoutTests(unittest.TestCase):
    def story(self, i):
        return {"title": f"Noticia de prueba {i}", "category": "nacional",
                "link": f"https://medio.example/nota-{i}", "sources": ["Medio de prueba"],
                "published": "2026-12-04T14:00:00Z"}

    def test_front_and_desk_render_all_links_once(self):
        rendered = render_top({"lead":self.story(0), "secondary":[self.story(1), self.story(2), self.story(3)]},
                              datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
        self.assertIn('class="top-grid pulse-front"', rendered)
        self.assertIn('aria-labelledby="front-destacadas"', rendered)
        self.assertIn('class="rail-list pulse-desk-grid"', rendered)
        panel, followup = rendered.split('<ol class="rail-list pulse-followup"')
        self.assertIn('>Al momento<', panel)
        self.assertIn('href="https://medio.example/nota-2"', panel)
        self.assertIn('href="https://medio.example/nota-3"', panel)
        self.assertIn('href="https://medio.example/nota-1"', followup)
        self.assertEqual(rendered.count('class="rail-item"'), 3)
        self.assertEqual(rendered.count('id="visit-updates"'), 1)
        primary = re.search(r'<h2 class="lead-title".*?</h2>', rendered).group()
        self.assertIn('href="https://medio.example/nota-0"', primary)
        for i in (1, 2, 3):
            self.assertEqual(rendered.count(f'href="https://medio.example/nota-{i}"'), 1)

    def test_single_secondary_goes_in_the_panel(self):
        rendered = render_top({"lead":self.story(0), "secondary":[self.story(1)]},
                              datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
        self.assertIn('class="pulse-panel"', rendered)
        self.assertNotIn('pulse-followup', rendered)
        self.assertEqual(rendered.count('href="https://medio.example/nota-1"'), 1)

    def test_single_story_needs_no_empty_desk(self):
        rendered = render_top({"lead":self.story(0), "secondary":[]},
                              datetime(2026, 12, 4, 15, tzinfo=timezone.utc))
        self.assertIn('top-grid--single pulse-front', rendered)
        self.assertNotIn('pulse-desk', rendered)
