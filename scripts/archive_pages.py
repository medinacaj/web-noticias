"""Archivo «Últimos 7 días»: una página por día con los titulares ya registrados.

Decisión del usuario (2026-10-25): la portada sigue mostrando 24 horas; los siete
días anteriores se consultan aquí, una página por día y con `noindex, follow`
(se borran a los siete días y solo contienen titulares enlazados a otros medios).
Los datos salen del registro interno de ocho días (`editorial_signals`): titular,
enlace, sección, fecha y medios. Sin fotografías, resúmenes ni texto de terceros.
"""
from datetime import datetime, timedelta
import html
import json
from zoneinfo import ZoneInfo

TZ_CHILE = ZoneInfo("America/Santiago")
ARCHIVE_DAYS = 7
DIR = "archivo"
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")

THEME_BOOT = """<script>
(function () {
  var root = document.documentElement, preference = "light";
  root.classList.add("js");
  try { preference = localStorage.getItem("noticias:theme:v1") || "light"; } catch (error) {}
  if (["system", "light", "dark"].indexOf(preference) < 0) preference = "light";
  root.dataset.themePreference = preference;
  root.dataset.theme = preference === "system"
    ? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : preference;
})();
</script>"""


esc = lambda value: html.escape(str(value), quote=True)


def _moment(value):
    try:
        moment = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else None


def archive_days(now):
    """Los siete días anteriores a hoy (hora de Chile), del más reciente al más antiguo."""
    today = now.astimezone(TZ_CHILE).date()
    return [today - timedelta(days=offset) for offset in range(1, ARCHIVE_DAYS + 1)]


def day_label(day, short=False):
    if short:
        return f"{WEEKDAYS[day.weekday()][:3]} {day.day}"
    return f"{WEEKDAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]} de {day.year}"


def _by_day(archive, days):
    wanted = set(days)
    grouped = {day: [] for day in days}
    for item in archive or []:
        if not isinstance(item, dict) or not item.get("title") or not item.get("link"):
            continue
        moment = _moment(item.get("published"))
        if moment is None:
            continue
        local = moment.astimezone(TZ_CHILE)
        if local.date() in wanted:
            grouped[local.date()].append((local, item))
    for items in grouped.values():
        items.sort(key=lambda pair: pair[0], reverse=True)
    return grouped


def _head(title, description, url, base):
    structured = json.dumps({"@context":"https://schema.org", "@type":"CollectionPage",
                            "name":title, "description":description, "url":url,
                            "isPartOf":{"@type":"WebSite", "name":"Noticias del Momento", "url":base + "/"}},
                           ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="es-CL">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{THEME_BOOT}
<script src="../reader-ui.js" defer></script>
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(base)}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(base)}/og-image.png">
<script type="application/ld+json">{structured}</script>
<meta name="theme-color" content="#100F12">
<link rel="icon" href="{esc(base)}/favicon.svg?v=editorial" type="image/svg+xml">
<link rel="apple-touch-icon" href="{esc(base)}/apple-touch-icon.png?v=editorial">
<style>
:root{{color-scheme:light;--paper:#F3F1F8;--card:#FFFFFF;--surface:#FBFAFF;--ink:#100F12;--muted:#65646E;--rule:#DDD7E9;--brand:#4A3E8A;--accent:#4A3E8A}}
:root[data-theme="dark"]{{color-scheme:dark;--brand:#D9CFFA;--paper:#121116;--card:#383441;--surface:#1B1921;--ink:#FBFAFF;--muted:#D0CCD9;--rule:#6A607C;--accent:#D9CFFA}}
*,*::before,*::after{{box-sizing:border-box}}
body{{margin:0;background:var(--paper);color:var(--ink);font:15px/1.55 Inter,system-ui,-apple-system,"Segoe UI",Arial,sans-serif}}
a{{color:inherit;text-underline-offset:3px}}
a:focus-visible,button:focus-visible{{outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}}
.wrap{{max-width:960px;margin:0 auto;padding:0 24px}}
header{{background:var(--surface);border-bottom:1px solid var(--rule)}}
header .wrap{{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:64px}}
.brand{{display:inline-flex;align-items:center;gap:10px;font:700 18px/1.2 Inter,system-ui,sans-serif;text-decoration:none}}
.brand img{{width:32px;height:32px;flex:none}}
.back{{font-size:13px;font-weight:600}}
.header-actions{{display:flex;align-items:center;gap:12px;flex:none}}
.theme-toggle{{display:none;align-items:center;justify-content:center;min-width:40px;min-height:40px;padding:6px;border:1px solid var(--rule);border-radius:999px;background:var(--surface);color:var(--ink);font:22px/1 system-ui;cursor:pointer}}
.js .theme-toggle{{display:inline-flex}}
main{{padding:32px 0 56px}}
.eyebrow{{font:700 11px/1.4 Inter,sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0}}
h1{{font:700 clamp(28px,4.5vw,40px)/1.2 Inter,system-ui,sans-serif;margin:6px 0 8px}}
.intro{{color:var(--muted);margin:0 0 20px;max-width:720px}}
.days,.filters{{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 16px;padding:0;list-style:none}}
.days a,.filters button{{display:inline-flex;align-items:center;min-height:40px;padding:8px 12px;border:1px solid var(--rule);border-radius:8px;background:var(--card);color:var(--ink);font:600 13px Inter,sans-serif;text-decoration:none;cursor:pointer}}
.days a[aria-current="page"],.filters button[aria-pressed="true"]{{border-color:var(--brand);box-shadow:inset 0 0 0 1px var(--brand)}}
.filters[hidden],.filter-results[hidden]{{display:none}}
.filter-results{{margin:0 0 16px;color:var(--muted);font-size:13px}}
section{{margin-top:28px}}
h2{{font:700 22px/1.3 Inter,system-ui,sans-serif;margin:0 0 10px;padding-bottom:8px;border-bottom:1px solid var(--rule)}}
ol{{list-style:none;margin:0;padding:0;display:grid;gap:8px}}
ol li{{background:var(--card);border:1px solid var(--rule);border-radius:8px;padding:12px 14px}}
ol li a{{font:600 16px/1.4 Inter,system-ui,sans-serif;text-decoration-thickness:1px}}
.meta{{display:block;margin-top:4px;color:var(--muted);font-size:12px}}
.empty{{color:var(--muted)}}
footer{{border-top:1px solid var(--rule);padding:20px 0;color:var(--muted);font-size:12px}}
@media (max-width:600px){{.wrap{{padding:0 16px}}main{{padding-top:22px}}.brand{{font-size:14px}}.brand-tail{{display:block}}}}
</style>
</head>
<body>
<header><div class="wrap"><a class="brand" href="{esc(base)}/"><img src="../logo-simbolo.svg?v=editorial" width="32" height="32" alt=""><span>Noticias <span class="brand-tail">del Momento</span></span></a><div class="header-actions"><button type="button" class="theme-toggle" id="theme-toggle" aria-label="Cambiar tema" title="Cambiar tema"><span aria-hidden="true">◐</span></button><a class="back" href="{esc(base)}/" aria-label="Volver a la portada">Portada</a></div></div></header>
"""


FOOT = """<footer><div class="wrap">Titulares, medios y enlaces proceden de sus fuentes; cada titular abre la publicación original. Este archivo se conserva siete días.</div></footer>
<script>
(function () {
  var box = document.querySelector("[data-archive-filters]");
  if (!box) return;
  var sections = Array.from(document.querySelectorAll("section[data-section]"));
  var buttons = Array.from(box.querySelectorAll("button[data-section-filter]"));
  var results = document.querySelector("[data-archive-results]");
  var active = null;
  function keyOf(button) { return button.getAttribute("data-section-filter"); }
  function apply(key) {
    var selected = buttons.find(function (button) { return keyOf(button) === key; }) || buttons[0];
    active = keyOf(selected);
    buttons.forEach(function (button) { button.setAttribute("aria-pressed", String(button === selected)); });
    var count = 0;
    sections.forEach(function (section) {
      var hide = !!active && section.getAttribute("data-section") !== active;
      if (hide && section.contains(document.activeElement)) selected.focus({preventScroll: true});
      section.hidden = hide;
      if (!hide) count += section.querySelector("ol").children.length;
    });
    var message = count + (count === 1 ? " titular" : " titulares") +
      (active ? " en " + selected.textContent : " en todas las secciones");
    if (results.textContent !== message) results.textContent = message;
  }
  function restoreSection() { apply(new URL(window.location.href).searchParams.get("seccion") || ""); }
  box.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-section-filter]");
    if (!button) return;
    var key = keyOf(button);
    var url = new URL(window.location.href);
    if (key) url.searchParams.set("seccion", key);
    else url.searchParams.delete("seccion");
    if (url.href !== window.location.href) {
      // Preserve other navigation state; filtering itself does not need History API access.
      try { window.history.pushState(window.history.state, "", url); } catch (error) {}
    }
    if (key !== active) apply(key);
  });
  window.addEventListener("popstate", restoreSection);
  window.addEventListener("pageshow", function (event) { if (event.persisted) restoreSection(); });
  results.hidden = false;
  restoreSection();
  box.hidden = false;
})();
</script>
</body>
</html>
"""


def _day_nav(days, current):
    links = ['<li><a href="./">Ver todos los días</a></li>']
    for day in days:
        attr = ' aria-current="page"' if day == current else ""
        links.append(f'<li><a href="{day.isoformat()}.html"{attr}>{esc(day_label(day, short=True))}</a></li>')
    return f'<nav aria-label="Días del archivo"><ul class="days">{"".join(links)}</ul></nav>'


def render_day(day, items, days, base, categories, section_of):
    """Página de un día: titulares agrupados por sección, del más reciente al más antiguo."""
    labels = {c["key"]: c["label"] for c in categories}
    order = [c["key"] for c in categories]
    sections = {}
    for local, item in items:
        category = item.get("category") or ""
        if category not in labels:
            continue
        sections.setdefault(section_of(category), []).append((local, item))
    blocks, buttons = [], ['<button type="button" data-section-filter="" aria-pressed="true">Todas</button>']
    for key in order:
        if key not in sections:
            continue
        rows = []
        for local, item in sections[key]:
            sources = ", ".join(item.get("sources") or [])
            topic = labels[item["category"]]
            extra = f"{topic} · " if topic != labels[key] else ""
            rows.append(f'<li><a href="{esc(item["link"])}" rel="noopener">{esc(item["title"])}</a>'
                        f'<span class="meta">{esc(extra)}{esc(sources)} · <time datetime="{esc(local.isoformat())}">'
                        f'{local:%H:%M}</time></span></li>')
        blocks.append(f'<section data-section="{esc(key)}" aria-labelledby="s-{esc(key)}">'
                      f'<h2 id="s-{esc(key)}">{esc(labels[key])}</h2><ol>{"".join(rows)}</ol></section>')
        buttons.append(f'<button type="button" data-section-filter="{esc(key)}" aria-pressed="false">{esc(labels[key])}</button>')
    count = sum(len(v) for v in sections.values())
    title = f"Titulares del {day_label(day)} | Noticias del Momento"
    url = f"{base}/{DIR}/{day.isoformat()}.html"
    body = (f'<main id="contenido"><div class="wrap"><p class="eyebrow">Últimos 7 días</p>'
            f'<h1>{esc(day_label(day).capitalize())}</h1>'
            f'<p class="intro">{count} {"titular registrado" if count == 1 else "titulares registrados"} ese día, '
            f'en hora de Chile. Para lo más reciente, vuelve a la portada.</p>'
            f'{_day_nav(days, day)}'
            + (f'<div class="filters" data-archive-filters hidden role="group" aria-label="Filtrar por sección">{"".join(buttons)}</div>'
                '<p class="filter-results" data-archive-results hidden role="status"></p>'
               if len(buttons) > 2 else "")
            + ("".join(blocks) if blocks else '<p class="empty">No hay titulares registrados para este día.</p>')
            + '</div></main>')
    description = f"Titulares de Chile y el mundo publicados el {day_label(day)}, con enlace a cada medio."
    return _head(title, description, url, base) + body + FOOT


def render_index(days, grouped, base):
    rows = "".join(
        f'<li><a href="{day.isoformat()}.html">{esc(day_label(day).capitalize())}</a>'
        f'<span class="meta">{len(grouped[day])} titulares</span></li>' for day in days)
    body = ('<main id="contenido"><div class="wrap"><p class="eyebrow">Archivo</p><h1>Últimos 7 días</h1>'
            '<p class="intro">La portada muestra las últimas 24 horas. Aquí puedes consultar los titulares '
            'de los siete días anteriores, ordenados por sección.</p>'
            + (f'<ol>{rows}</ol>' if rows else '<p class="empty">Todavía no hay días anteriores registrados.</p>')
            + '</div></main>')
    return _head("Últimos 7 días | Noticias del Momento",
                 "Titulares de los siete días anteriores, por día y sección, con enlace a cada medio.",
                 f"{base}/{DIR}/", base) + body + FOOT


def render_archive(archive, now, site_url, categories, section_of=lambda key: key):
    """{ruta relativa: html} para el índice y cada uno de los siete días."""
    base = site_url.rstrip("/")
    grouped = _by_day(archive, archive_days(now))
    # Solo días con titulares: al empezar el registro no se publican páginas vacías.
    days = [day for day in archive_days(now) if grouped[day]]
    files = {f"{DIR}/index.html": render_index(days, grouped, base)}
    for day in days:
        files[f"{DIR}/{day.isoformat()}.html"] = render_day(day, grouped[day], days, base, categories, section_of)
    return files
