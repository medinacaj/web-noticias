"""Keep the homepage type scope independent of article excerpts and controls."""
import re
import unittest
from pathlib import Path


class HomeTypeScaleTests(unittest.TestCase):
    def test_editorial_type_scale_applies_to_headings_only(self):
        root = Path(__file__).resolve().parents[1]
        css = (root / "static/editorial.css").read_text(encoding="utf-8")
        rules = dict(re.findall(r"(#contenido[^{}]+)\{\s*(font-size:[^{}]+;)\s*\}", css))
        normal = '#contenido:not([data-text-size="small"]):not([data-text-size="large"])'
        self.assertEqual(rules, {
            normal + " .lead-title": "font-size:clamp(22px,2vw,26px);",
            normal + " .section-head h2": "font-size:clamp(20px,1.8vw,23px);",
            normal + " :is(.feature-title,.compact h3)": "font-size:clamp(16px,1.25vw,17px);",
            '#contenido[data-text-size="small"] .section-head h2': "font-size:clamp(19px,1.6vw,21px);",
            '#contenido[data-text-size="small"] .lead .lead-title': "font-size:clamp(20px,1.8vw,24px);",
        })
        self.assertIn('<link rel="stylesheet" href="editorial.css">',
                      (root / "template.html").read_text(encoding="utf-8"))

    def test_generated_home_uses_content_versioned_stylesheet(self):
        from datetime import datetime, timezone
        from hashlib import sha256
        import shutil
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        import fetch_noticias as news

        with TemporaryDirectory() as folder:
            root = Path(folder)
            static = root / "static"
            shutil.copytree(news.STATIC_DIR, static)
            now = datetime(2026, 12, 4, tzinfo=timezone.utc)
            with patch.object(news, "STATIC_DIR", str(static)):
                css = static / "editorial.css"
                before = css.read_bytes()
                for i, contents in enumerate((before, before, before + b"\n/* updated */\n")):
                    css.write_bytes(contents)
                    out = root / f"public-{i}"
                    news.build_site([], now, out)
                    index = (out / "index.html").read_text(encoding="utf-8")
                    version = sha256(contents).hexdigest()[:12]
                    self.assertIn(f'href="editorial.css?v={version}"', index)
                    self.assertNotIn('href="editorial.css"', index)
                    self.assertEqual((out / "editorial.css").read_bytes(), contents)
