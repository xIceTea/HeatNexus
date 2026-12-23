// Datum und Uhrzeit folgen der Sprache des Panels, solange das HA-Profil „Sprache“ wählt.
// Aufruf: node zeitformat-test.mjs <Pfad zu teile/zeit.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const zeit = await import(pathToFileURL(process.argv[2]).href);
const sieben = "2026-09-28T07:00:00+02:00";
// Home Assistant auf Deutsch, Formate auf „Sprache“.
const hass = (locale = {}) => ({
  config: { time_zone: "UTC" },
  locale: { language: "de", time_format: "language", date_format: "language", ...locale },
});

// Panel englisch oder niederländisch: Datum und Uhrzeit in dieser Sprache.
assert.equal(zeit.uhrzeitText(sieben, hass(), "en"), "05:00 AM");
assert.equal(zeit.uhrzeitText(sieben, hass(), "nl"), "05:00");
assert.equal(zeit.kalenderdatumText("2026-09-28", hass(), "en"), "09/28/2026");
assert.equal(zeit.kalenderdatumText("2026-09-28", hass(), "nl"), "28-09-2026");
assert.equal(zeit.zeitpunktText(sieben, hass(), new Date("2026-10-25T08:00:00Z"), "en"), "9/28/2026 05:00 AM");
// Ohne Jahr gilt dieselbe Reihenfolge: „01.08.“ läse man auf Englisch als 8. Januar.
assert.equal(zeit.kurzdatumText("2026-08-01", hass(), "de"), "01.08.");
assert.equal(zeit.kurzdatumText("2026-08-01", hass(), "en"), "08/01");
assert.equal(zeit.kurzdatumText("2026-08-01", hass({ date_format: "YMD" }), "nl"), "08-01");
// Ohne Panelsprache wie bisher die von Home Assistant.
assert.equal(zeit.kalenderdatumText("2026-09-28", hass()), "28.09.2026");

// Ein im Profil gewähltes Format gilt: 24 Stunden, Tag-Monat-Jahr.
assert.equal(zeit.uhrzeitText(sieben, hass({ time_format: "24" }), "en"), "05:00");
assert.equal(zeit.kalenderdatumText("2026-09-28", hass({ date_format: "DMY" }), "en"), "28/09/2026");
assert.equal(zeit.kalenderdatumText("2026-09-28", hass({ date_format: "YMD" }), "nl"), "2026-09-28");

// Meldungen: Tag und Monat, im Vorjahr mit Jahr, ausführlich mit Wochentag.
const jetzt = new Date("2026-11-01T12:00:00Z");
assert.equal(zeit.meldezeitText(sieben, hass(), { sprache: "en", jetzt }), "09/28, 05:00 AM");
assert.equal(zeit.meldezeitText(sieben, hass(), { sprache: "nl", jetzt: new Date("2027-02-01T12:00:00Z") }), "28-09-2026, 05:00");
assert.equal(zeit.meldezeitText(sieben, hass(), { sprache: "en", mitJahr: true, jetzt }), "Mon, 09/28/2026, 05:00 AM");
// Neben einem Datum kürzt Home Assistant den deutschen Wochentag mit Punkt.
assert.equal(zeit.meldezeitText(sieben, hass(), { sprache: "de", mitJahr: true, jetzt }), "Mo., 28.09.2026, 05:00");

// Der Tag davor stimmt auch an Tagen mit 25 und 23 Stunden und über den Jahreswechsel.
const WIEN = "Europe/Vienna";
assert.equal(zeit.vortagIn("2026-10-25T23:30:00+01:00", WIEN), zeit.kalendertagIn("2026-10-24T12:00:00Z", WIEN));
assert.equal(zeit.vortagIn("2027-03-29T00:30:00+02:00", WIEN), zeit.kalendertagIn("2027-03-28T12:00:00Z", WIEN));
assert.equal(zeit.vortagIn("2027-01-01T08:00:00+01:00", WIEN), zeit.kalendertagIn("2026-12-31T12:00:00Z", WIEN));
console.log("ok");
