// Messwerte folgen dem Zahlenformat des Panels, solange das HA-Profil „Sprache“ wählt.
// Aufruf: node zahlenformat-test.mjs <Pfad zu teile/werte.js>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const { WerteMixin } = await import(pathToFileURL(process.argv[2]).href);
const flaeche = new (WerteMixin(class {}))();
const zustaende = {
  "sensor.aussen": { state: "11.7", attributes: { unit_of_measurement: "°C", state_class: "measurement" } },
  "sensor.starts": { state: "28333", attributes: { state_class: "total_increasing" } },
  "sensor.leistung": { state: "100", attributes: { unit_of_measurement: "%" } },
  "sensor.stunden": { state: "49065", attributes: { unit_of_measurement: "h", device_class: "duration" } },
  "sensor.heute": { state: "2.3", attributes: { unit_of_measurement: "h", device_class: "duration" } },
  "sensor.genau": { state: "21.456", attributes: { unit_of_measurement: "°C" } },
  "sensor.phase": { state: "bereit", attributes: {} },
};
// Home Assistant auf Deutsch; so formatiert es selbst.
const haDeutsch = (zustand) => `HA:${zustand.state}`;
const hass = (number_format) => ({
  states: zustaende,
  entities: { "sensor.genau": { platform: "heatnexus", display_precision: 1 } },
  locale: { language: "de", number_format },
  formatEntityState: haDeutsch,
});

// Profil „Sprache“, Panel englisch: das Panel formatiert selbst.
flaeche._hass = hass("language");
flaeche._daten = { sprache: "en" };
assert.equal(flaeche._text("sensor.aussen"), "11.7\u202f°C");
assert.equal(flaeche._text("sensor.starts"), "28,333");
assert.equal(flaeche._text("sensor.leistung"), "100%");
assert.equal(flaeche._text("sensor.stunden"), "49,065\u202fh");
assert.equal(flaeche._textOhneEinheit("sensor.stunden"), "49,065");
assert.equal(flaeche._text("sensor.genau"), "21.5\u202f°C");
assert.equal(flaeche._text("sensor.phase"), "HA:bereit");
assert.equal(flaeche._textOhneEinheit("sensor.aussen"), "11.7");
assert.equal(flaeche._zahlText(1.5), "1.5");
assert.equal(flaeche._dezimal("1,5 K"), "1.5 K");

// Eine Anlage mit eigener Sprache geht der gemeinsamen vor.
flaeche._sprache = "nl";
assert.equal(flaeche._text("sensor.aussen"), "11,7\u202f°C");
assert.equal(flaeche._text("sensor.leistung"), "100%");
assert.equal(flaeche._text("sensor.stunden"), "49.065\u202fu");
// Dieselbe Einheit für Bruchteile, nicht „2,3 h“ neben „49.065 u“.
assert.equal(flaeche._text("sensor.heute"), "2,3\u202fu");
flaeche._sprache = undefined;

// Gleiche Sprache: Home Assistant formatiert wie bisher.
flaeche._daten = { sprache: "de" };
assert.equal(flaeche._text("sensor.aussen"), "HA:11.7");
// Dauern schreibt Home Assistant ohne Abstand („49.065h“); vor der Einheit steht wie sonst ein schmaler Abstand.
flaeche._hass = { ...hass("language"), formatEntityState: () => "49.065h" };
assert.equal(flaeche._text("sensor.stunden"), "49.065\u202fh");
flaeche._hass = { ...hass("language"), formatEntityState: () => "2d 5h" };
assert.equal(flaeche._text("sensor.stunden"), "2\u202fd 5\u202fh");
flaeche._hass = hass("language");
assert.equal(flaeche._zahlText(1.5), "1,5");
// Ein deutscher Text schreibt schon Komma; ein Punkt darin ist keine Dezimalstelle.
assert.equal(flaeche._dezimal("am 05.03. um 1.5"), "am 05.03. um 1.5");

// Ein bewusst gewähltes Zahlenformat gilt, auch im englischen Panel.
flaeche._daten = { sprache: "en" };
flaeche._hass = hass("decimal_comma");
assert.equal(flaeche._text("sensor.aussen"), "HA:11.7");
assert.equal(flaeche._zahlText(1.5), "1,5");
assert.equal(flaeche._dezimal("1,5 K"), "1,5 K");
// Englische Texte vom Server bekommen das Komma des Profils; Ketten wie Fassung oder Adresse bleiben.
assert.equal(flaeche._dezimal("1.5 K"), "1,5 K");
assert.equal(flaeche._dezimal("Ø -0.5 °C bis 21.5."), "Ø -0,5 °C bis 21,5.");
assert.equal(flaeche._dezimal("Fassung 1.17.0, Anlage 192.0.2.10"), "Fassung 1.17.0, Anlage 192.0.2.10");
assert.equal(flaeche._zahlSprache("nl"), "de");
flaeche._hass = hass("comma_decimal");
flaeche._daten = { sprache: "de" };
assert.equal(flaeche._zahlText(1.5), "1.5");
assert.equal(flaeche._zahlSprache(), "en-US");

// Ohne Angabe im Profil gilt wie bei Home Assistant „Sprache“.
flaeche._hass = hass(undefined);
flaeche._daten = { sprache: "en" };
assert.equal(flaeche._text("sensor.aussen"), "11.7\u202f°C");
assert.equal(flaeche._zahlSprache("nl"), "nl");

// Einstellwerte (`number`) formatiert HA immer als Zahl, auch ohne Einheit; ganze Schritte ohne Nachkommastelle.
Object.assign(zustaende, {
  "number.schritt": { state: "2.5", attributes: { step: 0.5 } },
  "number.ganz": { state: "65.0", attributes: { unit_of_measurement: "°C", step: 1 } },
  "date.reinigung": { state: "2026-09-28", attributes: {} },
});
flaeche._hass = hass("language");
flaeche._daten = { sprache: "en" };
assert.equal(flaeche._text("number.schritt"), "2.5");
assert.equal(flaeche._text("number.ganz"), "65\u202f°C");
flaeche._daten = { sprache: "de" };
assert.equal(flaeche._text("number.schritt"), "HA:2.5");

// Ein Datum (`date`) mit Monatsnamen wie bei HA, aber in der Sprache des Panels.
flaeche._daten = { sprache: "en" };
assert.equal(flaeche._text("date.reinigung"), "September 28, 2026");
flaeche._sprache = "nl";
assert.equal(flaeche._text("date.reinigung"), "28 september 2026");
flaeche._sprache = undefined;
// Ein im Profil gewähltes Datumsformat ordnet die Ziffern; Monatsnamen in fremder Sprache entfallen.
flaeche._hass = { ...hass("language"), locale: { language: "de", number_format: "language", date_format: "DMY" } };
assert.equal(flaeche._text("date.reinigung"), "28/09/2026");
// Gleiche Sprache: Home Assistant formatiert wie bisher.
flaeche._daten = { sprache: "de" };
assert.equal(flaeche._text("date.reinigung"), "HA:2026-09-28");

// Eine Uhrzeit (`time`) wie bei HA, aber in der Sprache des Panels; ein gewähltes Zeitformat gilt.
zustaende["time.start"] = { state: "06:30:00", attributes: {} };
const mitZeit = (time_format) => ({ ...hass("language"), locale: { language: "de", number_format: "language", time_format } });
flaeche._hass = mitZeit("language");
flaeche._daten = { sprache: "en" };
assert.equal(flaeche._text("time.start"), "6:30 AM");
flaeche._sprache = "nl";
assert.equal(flaeche._text("time.start"), "06:30");
flaeche._sprache = undefined;
flaeche._hass = mitZeit("24");
assert.equal(flaeche._text("time.start"), "06:30");
flaeche._daten = { sprache: "de" };
assert.equal(flaeche._text("time.start"), "HA:06:30:00");
console.log("ok");
