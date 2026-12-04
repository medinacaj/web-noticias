"""Lee el CSS de la portada en el mismo orden que el navegador."""

from pathlib import Path

from fetch_noticias import TEMPLATE_PATH


def home_template_with_styles():
    template = Path(TEMPLATE_PATH)
    page = template.read_text(encoding="utf-8")
    link = '<link rel="stylesheet" href="editorial.css">'
    if link not in page:
        raise AssertionError("La portada no carga la hoja de estilo editorial compartida")
    shared = (template.parent / "static" / "editorial.css").read_text(encoding="utf-8")
    return page.replace(link, "", 1).replace("<style>", f"<style>\n{shared}", 1)
