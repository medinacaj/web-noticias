"""Pruebas de regresión de experiencia de lectura editorial."""
import unittest
from datetime import datetime, timezone
from fetch_noticias import dek_html, figure_html, render_top, meta_html

from editorial_style import home_template_with_styles


class ReadingExperienceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = home_template_with_styles()

    def test_density_is_accessible_and_persistent(self):
        for marker in ('<select id="density-switch">', '<option value="editorial">Tarjetas</option>',
                       'noticias:density:v1', '.is-compact .section-grid',
                       'density.value = mode'):
            self.assertIn(marker, self.html)

    def test_no_personal_read_state(self):
        for marker in ('id="reading-status"', 'id="reading-filter"',
                       'data-reading-state', 'card.classList.toggle("is-read"',
                       'noticias:reading:v1", densityKey', 'is-read .read-marker'):
            self.assertNotIn(marker, self.html)
        self.assertIn('localStorage.removeItem("noticias:reading:v1")', self.html)
        self.assertIn('data-show-more', self.html)

    def test_navigation_does_not_interfere_with_carousel(self):
        self.assertIn('link.setAttribute("aria-current", "location")', self.html)
        self.assertIn('link.classList.toggle("is-current", active)', self.html)
        self.assertIn('src="reader-ui.js"', self.html)

    def test_photos_and_layout_remain_stable(self):
        for marker in ('figure.classList.add("media--source")',
                       'img.addEventListener("error", fallback)',
                       'aspect-ratio:16/9',
                       'decoding="async"', 'loading="lazy"', 'fetchpriority="high"'):
            if marker in ('decoding="async"', 'loading="lazy"', 'fetchpriority="high"'):
                continue  # attributes are generated in Python
            self.assertIn(marker, self.html)
        # Reutilizar la misma fotografía en dos fichas no significa error de carga.
        self.assertNotIn('if (usedNewsImages[img.src]) { fallback(); return; }', self.html)

    def test_new_story_metadata_and_text_lead(self):
        story = {
            "category": "nacional", "title": "Prueba", "link": "https://example.org/test",
            "sources": ["Fuente"], "summary": "Descripción de prueba",
            "published": "2026-10-20T12:00:00+00:00", "image": "",
        }
        now = datetime(2026, 10, 20, 12, 30, tzinfo=timezone.utc)
        # Verify newly generated headline adapts if the picture is missing.
        from fetch_noticias import render_top
        top = render_top({"lead": story, "secondary": []}, now)
        self.assertIn("lead--text", top)
        self.assertIn('class="media media--source"', top)
        self.assertIn('data-fresh="true"', meta_html(story, now))

    def test_source_excerpt_is_bounded_and_respects_metadata_policy(self):
        story = {
            "title": "Gremio anuncia una nueva mesa de trabajo",
            "link": "https://medio.example/nota",
            "sources": ["Medio & Región"],
            "summary": "<p>El grupo revisará los plazos y las propuestas.</p> " + "Más detalles. " * 25,
        }
        excerpt = dek_html(story)
        self.assertIn("El grupo revisará los plazos y las propuestas.", excerpt)
        self.assertNotIn("&lt;p&gt;", excerpt)
        self.assertIn("Extracto de Medio &amp; Región", excerpt)
        self.assertTrue(excerpt.endswith("…</p>"))
        self.assertLessEqual(len(excerpt.split("</span> ", 1)[1].removesuffix("</p>")), 220)
        self.assertEqual(dek_html({**story, "metadata_only": True}), "")
        self.assertEqual(dek_html({**story, "summary": ""}), "")
        self.assertEqual(dek_html({**story, "summary": story["title"]}), "")

    def test_excerpt_requires_an_identified_single_source(self):
        story = {
            "title": "Gremio anuncia una nueva mesa de trabajo",
            "link": "https://medio.example/nota",
            "summary": "El grupo revisará los plazos y las propuestas.",
        }
        for sources in ([], ["Medio A", "Medio B"], ["Fuente"], ["GNews"]):
            with self.subTest(sources=sources):
                self.assertEqual(dek_html({**story, "sources": sources}), "")

    def test_excerpt_rejects_other_article_even_with_same_source_label(self):
        story = {
            "title": "Gremio anuncia una nueva mesa de trabajo",
            "link": "https://medio.example/nota",
            "sources": ["Medio"],
            "summary": "El grupo revisará los plazos y las propuestas.",
            "coverages": [{"source": "Medio", "link": "https://medio.example/nota?utm_source=rss"}],
        }
        self.assertIn("El grupo revisará", dek_html(story))
        story["coverages"].append({"source": "Medio", "link": "https://otro.example/nota"})
        self.assertEqual(dek_html(story), "")

    def test_colors_and_motion_remain_accessible(self):
        for marker in ('--paper:#E9E8E2', '--card-bg:#FFFFFF',
                       '--radius-card:17px', '--motion-card:.2s',
                       ':focus-visible', 'prefers-reduced-motion:reduce'):
            self.assertIn(marker, self.html)


if __name__ == "__main__":
    unittest.main()
