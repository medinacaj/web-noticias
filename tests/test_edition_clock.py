"""Prueba real del temporizador de la edición sin red ni dependencias nuevas."""
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.check_news_site import MAX_AGE_HOURS


@unittest.skipUnless(shutil.which("node"), "Node no disponible")
class EditionClockTests(unittest.TestCase):
    def test_freshness_threshold_matches_monitor(self):
        self.assertIn(f'data-stale-hours="{MAX_AGE_HOURS}"', Path("template.html").read_text(encoding="utf-8"))

    def test_minute_boundary_and_background_pause(self):
        script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
let clock = Date.parse("2026-11-01T12:34:15.000Z");
let nextId = 0;
const timers = new Map();
const listeners = new Map();
class FakeDate extends Date {
  constructor(...args) { super(...(args.length ? args : [clock])); }
  static now() { return clock; }
}
function element() {
  return {
    dataset: {}, style: {}, hidden: true, disabled: false, dateTime: "",
    textContent: "", attributes: {},
    addEventListener() {},
    setAttribute(name, value) { this.attributes[name] = value; },
    matches() { return false; },
    contains() { return false; },
    focus() {},
  };
}
const ids = ["updated-at", "site-clock", "refresh-progress", "refresh-fill",
             "refresh-now", "refresh-status", "refresh-help", "edition-freshness"];
const elements = Object.fromEntries(ids.map(id => [id, element()]));
elements["updated-at"].dateTime = "2026-11-01T12:30:00Z";
elements["refresh-progress"].dataset.refreshMinute = "7";
elements["edition-freshness"].dataset.staleHours = "13";
const document = {
  hidden: false, activeElement: null,
  getElementById(id) { return elements[id] || null; },
  addEventListener(name, fn) { listeners.set(name, fn); }
};
const window = {
  setTimeout(fn, delay) {
    const id = ++nextId;
    timers.set(id, {fn, delay});
    return id;
  },
  clearTimeout(id) { timers.delete(id); },
  setInterval() { throw new Error("No debe existir el sondeo cada segundo"); },
};
vm.runInNewContext(
  fs.readFileSync("static/edition-status.js", "utf8"),
  {window, document, Date: FakeDate, Intl, URL, AbortController}
);
assert.equal(timers.size, 1, "una sola actualización pendiente");
let [id, task] = [...timers.entries()][0];
assert.equal(task.delay, 45050, "próximo minuto + margen de 50ms");
assert.ok(elements["refresh-progress"].attributes["aria-valuetext"]);
clock += task.delay;
timers.delete(id);
task.fn();
assert.equal(timers.size, 1, "se reprograma una sola vez");
assert.equal(elements["site-clock"].dateTime, new Date(clock).toISOString());
document.hidden = true;
listeners.get("visibilitychange")();
assert.equal(timers.size, 0, "se pausa en segundo plano");
clock += 90000;
document.hidden = false;
listeners.get("visibilitychange")();
assert.equal(timers.size, 1, "se recupera inmediatamente al volver");
assert.equal(elements["site-clock"].dateTime, new Date(clock).toISOString());
const threshold = Date.parse(elements["updated-at"].dateTime) + 13 * 3600000;
for (const [when, hidden, status] of [
    [threshold - 1, true, ""],
    [threshold, true, ""],
    [threshold + 1, false, "Edición disponible desde hace más de 13 horas."],
    [Date.parse(elements["updated-at"].dateTime) - 3600001, false, "No se pudo confirmar la fecha de esta edición."],
    [threshold - 1, true, ""],
]) {
  clock = when;
  listeners.get("visibilitychange")();
  assert.equal(elements["edition-freshness"].hidden, hidden);
  assert.equal(elements["edition-freshness"].textContent, status);
  assert.equal(timers.size, 1);
}
console.log("Reloj editorial: minuto, visibilidad, cadencia y estado OK");
"""
        result = subprocess.run(
            ["node", "-e", script], text=True, capture_output=True,
            check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
