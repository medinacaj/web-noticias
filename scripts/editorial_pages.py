"""Cabecera y recursos compartidos por las páginas secundarias del portal."""

from base64 import b64encode
from html import escape
from hashlib import sha256
from pathlib import Path

_STATIC = Path(__file__).resolve().parents[1] / "static"

_THEME_BOOT = """<meta name="theme-color" content="#E9E8E2">
<script>
(function () {
  var root = document.documentElement, theme = "light", size = "normal";
  try {
    theme = localStorage.getItem("noticias:theme:v1") || theme;
    size = localStorage.getItem("noticias:text-size:v1") || size;
  } catch (error) {}
  root.dataset.theme = theme === "dark" || (theme === "system" &&
    matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : "light";
  root.dataset.textSize = size === "small" || size === "large" ? size : "normal";
  document.querySelector('meta[name="theme-color"]').content =
    root.dataset.theme === "dark" ? "#111315" : "#E9E8E2";
  root.classList.add("js");
})();
</script>"""


def _asset_version(name):
    try:
        return sha256((_STATIC / name).read_bytes()).hexdigest()[:12]
    except OSError:
        return "editorial"


def page_assets(prefix=""):
    """Resuelve los recursos desde la raíz de publicación o desde una vista anidada."""
    assets = escape(prefix, quote=True)
    return (
        _THEME_BOOT
        + f'<link rel="icon" href="{assets}favicon.svg?v=editorial" type="image/svg+xml">'
        + f'<link rel="stylesheet" href="{assets}editorial.css?v={_asset_version("editorial.css")}">'
        + f'<link rel="stylesheet" href="{assets}reading-pages.css?v={_asset_version("reading-pages.css")}">'
        + f'<script src="{assets}reading-pages.js" defer></script>'
    )


def reading_header(home, prefix="", theme_id="reading-theme", *, logo=None):
    logo = escape(logo or prefix + "logo-simbolo.svg?v=editorial", quote=True)
    return (
        '<a class="skip-link" href="#contenido">Saltar al contenido</a>'
        '<header class="reading-header"><div class="reading-wrap reading-header-inner">'
        f'<a class="reading-brand" href="{escape(home, quote=True)}">'
        f'<img src="{logo}" width="32" height="32" alt="">'
        '<span class="reading-brand-wordmark">Noticias del Momento</span></a>'
        '<div class="reading-controls"><label for="reading-size">Texto'
        '<select id="reading-size"><option value="small">Pequeño</option>'
        '<option value="normal" selected>Normal</option>'
        '<option value="large">Grande</option></select></label>'
        f'<button id="{theme_id}" type="button" aria-label="Cambiar al modo oscuro">'
        '<svg class="reading-moon" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M20.7 13.1A8.5 8.5 0 0 1 10.9 3.3 8.5 8.5 0 1 0 20.7 13.1Z"/></svg>'
        '<svg class="reading-sun" viewBox="0 0 24 24" aria-hidden="true">'
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M6.3 17.7l-1.4 1.4m14.2-14.2-1.4 1.4"/></svg>'
        '</button></div></div></header>'
    )


def render_not_found(site_url):
    # Pages puede servir el 404 a cualquier profundidad. También debe
    # funcionar desde el fixture local cuando el origen canónico no responde.
    home = site_url.rstrip("/") + "/"
    styles = "\n".join((_STATIC / name).read_text(encoding="utf-8")
                        for name in ("editorial.css", "reading-pages.css"))
    controls = (_STATIC / "reading-pages.js").read_text(encoding="utf-8")
    logo = "data:image/svg+xml;base64," + b64encode((_STATIC / "logo-simbolo.svg").read_bytes()).decode("ascii")
    return f"""<!doctype html>
<html lang="es-CL">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Página no encontrada · Noticias del Momento</title>
<meta name="robots" content="noindex">
{_THEME_BOOT}
<link rel="icon" href="{escape(home, quote=True)}favicon.svg?v=editorial" type="image/svg+xml">
<style>{styles}</style>
</head>
<body>
{reading_header(home, logo=logo)}
<main id="contenido" class="reading-wrap reading-document">
  <h1>Página no encontrada</h1>
  <p class="reading-intro">La dirección que buscas no existe o fue movida.</p>
  <p><a class="reading-button" href="{escape(home, quote=True)}">Volver a la portada</a></p>
</main>
<script>{controls}</script>
</body>
</html>"""
