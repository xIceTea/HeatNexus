/**
 * Uhrzeiten und Tage, wie Home Assistant sie dem Nutzer zeigt.
 *
 * Maßgeblich sind die Zeitzone des Servers (oder die lokale, wenn das Profil
 * sie wählt) und Zeit- und Datumsformat aus dem Profil. Steht ein Format auf
 * „Sprache“, gilt die übergebene Sprache des Panels, ohne sie die von HA.
 */

// Reihenfolge der Teile, wenn das Profil ein Datumsformat ausdrücklich wählt.
const REIHE = { DMY: ["day", "month", "year"], MDY: ["month", "day", "year"], YMD: ["year", "month", "day"] };

/** Die Sprache einer Anzeige: „system“ nimmt den Browser, sonst die des Panels oder von HA. */
function anzeigeSprache(hass, sprache, format) {
  if (format === "system") return undefined;
  const locale = (hass && hass.locale) || {};
  return sprache || locale.language || (hass && hass.language) || "de";
}

/** Ein Datum aus Ziffern; ein im Profil gewähltes Datumsformat ordnet Tag, Monat und Jahr. */
function datumZiffern(datum, hass, sprache, optionen, zone) {
  const format = hass && hass.locale && hass.locale.date_format;
  const formatiert = formatierer(anzeigeSprache(hass, sprache, format), optionen, zone);
  const reihe = REIHE[format];
  if (!reihe) return formatiert.format(datum);
  const teile = formatiert.formatToParts(datum);
  const trenner = (teile.find((teil) => teil.type === "literal") || {}).value || "/";
  return reihe
    .map((art) => (teile.find((teil) => teil.type === art) || {}).value)
    .filter(Boolean)
    .join(trenner);
}

/** Die Zone des Servers; in ihr rechnet die Anlage ihre Stunden und Tage. */
export function serverzone(hass) {
  return (hass && hass.config && hass.config.time_zone) || undefined;
}

/** Die Zone für Anzeigen: die des Servers, außer das Profil wählt die lokale. */
export function zeitzone(hass) {
  const locale = (hass && hass.locale) || {};
  return locale.time_zone === "local" ? undefined : serverzone(hass);
}

/** Ein Formatierer; eine unbekannte Zone oder Sprache fällt auf den Browser zurück. */
function formatierer(sprache, optionen, zone) {
  const versuche = [
    [sprache, { ...optionen, timeZone: zone }],
    [sprache, optionen],
    [undefined, optionen],
  ];
  for (const [mitSprache, mitOptionen] of versuche) {
    try {
      return new Intl.DateTimeFormat(mitSprache, mitOptionen);
    } catch {
      /* Nächster Versuch mit weniger Vorgaben. */
    }
  }
  return new Intl.DateTimeFormat();
}

/** Kalendertag, Stunde und Minute eines Zeitpunkts in einer Zone. */
export function zeitTeile(datum, zone) {
  const teile = formatierer(
    "en-GB",
    { year: "numeric", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" },
    zone
  ).formatToParts(new Date(datum));
  const wert = (art) => Number((teile.find((eintrag) => eintrag.type === art) || {}).value);
  const jahr = wert("year");
  const monat = wert("month");
  const tag = wert("day");
  return { jahr, monat, tag, stunde: wert("hour") % 24, minute: wert("minute"), kalendertag: `${jahr}-${monat}-${tag}` };
}

/** Ein Kalendertag „JJJJ-MM-TT“ als Datum in der Sprache des Panels. */
export function kalenderdatumText(tag, hass, sprache) {
  const [jahr, monat, wert] = String(tag).split("-").map(Number);
  const optionen = { day: "2-digit", month: "2-digit", year: "numeric" };
  return datumZiffern(new Date(Date.UTC(jahr, monat - 1, wert)), hass, sprache, optionen, "UTC");
}

/** Ein Kalendertag „JJJJ-MM-TT“ ohne Jahr: „01.10.“, auf Englisch „10/01“. */
export function kurzdatumText(tag, hass, sprache) {
  const [jahr, monat, wert] = String(tag).slice(0, 10).split("-").map(Number);
  return datumZiffern(new Date(Date.UTC(jahr, monat - 1, wert)), hass, sprache, { day: "2-digit", month: "2-digit" }, "UTC");
}

/**
 * Ein Kalendertag „JJJJ-MM-TT“ mit Monatsnamen, wie Home Assistant den Zustand eines Datums zeigt.
 * Wählt das Profil ein Datumsformat, stehen Ziffern in dessen Reihenfolge.
 */
export function kalendertagText(tag, hass, sprache) {
  const format = hass && hass.locale && hass.locale.date_format;
  if (format && format !== "language") return kalenderdatumText(tag, hass, sprache);
  const [jahr, monat, wert] = String(tag).split("-").map(Number);
  const optionen = { year: "numeric", month: "long", day: "numeric" };
  return formatierer(anzeigeSprache(hass, sprache), optionen, "UTC").format(new Date(Date.UTC(jahr, monat - 1, wert)));
}

/** Der Monat eines Kalendertags „JJJJ-MM-TT“, ausgeschrieben; mit `jahr` auch die Jahreszahl. */
export function monatText(tag, hass, sprache, jahr = false) {
  const [j, monat] = String(tag).split("-").map(Number);
  const optionen = { month: "long", ...(jahr ? { year: "numeric" } : {}) };
  return formatierer(anzeigeSprache(hass, sprache), optionen, "UTC").format(new Date(Date.UTC(j, monat - 1, 1)));
}

/** Der Wochentag eines Kalendertags „JJJJ-MM-TT“, ausgeschrieben. */
export function wochentagText(tag, hass, sprache) {
  const [jahr, monat, wert] = String(tag).split("-").map(Number);
  return formatierer(anzeigeSprache(hass, sprache), { weekday: "long" }, "UTC").format(new Date(Date.UTC(jahr, monat - 1, wert)));
}

/** Stunde und Minute wie bei Home Assistant: in 12 Stunden ohne führende Null, „6:30 AM“, sonst „06:30“. */
function uhroptionen(anzeige, format) {
  const probe = formatierer(anzeige, { hour: "numeric" }, "UTC").format(new Date(Date.UTC(2023, 0, 1, 22)));
  const zwoelf = format === "12" || (format !== "24" && probe.includes("10"));
  return { hour: zwoelf ? "numeric" : "2-digit", minute: "2-digit", hourCycle: zwoelf ? "h12" : "h23" };
}

/**
 * Eine Uhrzeit „HH:MM[:SS]“ ohne Zone, wie Home Assistant den Zustand einer Zeit zeigt. Bei „Sprache“
 * entscheidet die Anzeigesprache über 12 oder 24 Stunden, ein gewähltes Zeitformat geht vor.
 */
export function tageszeitText(zeit, hass, sprache) {
  const format = hass && hass.locale && hass.locale.time_format;
  const anzeige = anzeigeSprache(hass, sprache, format);
  const [stunde, minute] = String(zeit).split(":").map(Number);
  return formatierer(anzeige, uhroptionen(anzeige, format), "UTC").format(new Date(Date.UTC(1970, 0, 1, stunde, minute)));
}

/** Heute als „JJJJ-MM-TT“ in der Zeitzone, mit der Home Assistant rechnet. */
export function heuteServer(hass) {
  const { jahr, monat, tag } = zeitTeile(new Date(), serverzone(hass));
  return `${jahr}-${String(monat).padStart(2, "0")}-${String(tag).padStart(2, "0")}`;
}

/** Ein Schlüssel für den Kalendertag in einer Zone, zum Vergleichen. */
export function kalendertagIn(datum, zone) {
  return zeitTeile(datum, zone).kalendertag;
}

/** Der Kalendertag davor; 24 Stunden zurück ist bei der Zeitumstellung nicht immer gestern. */
export function vortagIn(datum, zone) {
  const { jahr, monat, tag } = zeitTeile(datum, zone);
  return kalendertagIn(Date.UTC(jahr, monat - 1, tag - 1, 12), "UTC");
}

/** „HH:MM" im 24-Stunden-Takt; so stehen Uhrzeiten im Stundenraster der Automatik. */
export function uhr24(datum, zone) {
  const { stunde, minute } = zeitTeile(datum, zone);
  return `${String(stunde).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

/** Tag und Monat eines Zeitpunkts in einer Zone, in der Reihenfolge der Sprache: „29.9.“, auf Englisch „9/29“. */
export function tagMonatIn(datum, zone, hass, sprache) {
  return datumZiffern(new Date(datum), hass, sprache, { day: "numeric", month: "numeric" }, zone);
}

/** Eine Uhrzeit in der Sprache des Panels, mit Zeitformat (12/24 h) und Zeitzone aus dem Profil. */
export function uhrzeitText(datum, hass, sprache, sekunden = false) {
  const format = hass && hass.locale && hass.locale.time_format;
  const anzeige = anzeigeSprache(hass, sprache, format);
  const optionen = { ...uhroptionen(anzeige, format), ...(sekunden ? { second: "2-digit" } : {}) };
  return formatierer(anzeige, optionen, zeitzone(hass)).format(new Date(datum));
}

/** Ein vergangener Zeitpunkt: heute nur die Uhrzeit, sonst Datum mit Jahr und Uhrzeit. */
export function zeitpunktText(datum, hass, jetzt = new Date(), sprache = undefined) {
  const zone = zeitzone(hass);
  const uhr = uhrzeitText(datum, hass, sprache);
  if (zeitTeile(datum, zone).kalendertag === zeitTeile(jetzt, zone).kalendertag) return uhr;
  const optionen = { day: "numeric", month: "numeric", year: "numeric" };
  return `${datumZiffern(new Date(datum), hass, sprache, optionen, zone)} ${uhr}`;
}

/** Zeitpunkt einer Meldung: Tag und Monat, im Vorjahr oder auf Wunsch mit Jahr, davor dann der Wochentag. */
export function meldezeitText(datum, hass, { sprache, mitJahr = false, jetzt = new Date() } = {}) {
  const zeit = new Date(datum);
  const zone = zeitzone(hass);
  const jahr = mitJahr || zeitTeile(zeit, zone).jahr !== zeitTeile(jetzt, zone).jahr;
  const optionen = { day: "2-digit", month: "2-digit", ...(jahr ? { year: "numeric" } : {}) };
  const teile = [datumZiffern(zeit, hass, sprache, optionen, zone), uhrzeitText(zeit, hass, sprache)];
  if (mitJahr) {
    const format = hass && hass.locale && hass.locale.date_format;
    // Allein hieße der Wochentag auf Deutsch „Do“; neben einem Tag „Do.“, wie bei Home Assistant.
    const tagesteile = formatierer(anzeigeSprache(hass, sprache, format), { weekday: "short", day: "2-digit" }, zone);
    teile.unshift(tagesteile.formatToParts(zeit).find((teil) => teil.type === "weekday").value);
  }
  return teile.join(", ");
}
