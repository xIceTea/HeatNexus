/**
 * Zeitprogramme: lesen und zeichnen; bearbeitet wird in zeileneditor.js.
 *
 * Die Anlage speichert ein Zeitprogramm als **Blöcke**: je Block eine Menge
 * von Wochentagen und bis zu sechs Schaltzeiten. Genau so wird es hier auch
 * bearbeitet – ein Editor, der einzelne Tage aus einem Block herauslöst,
 * müsste Blöcke aufteilen und wieder zusammenführen, und das Ergebnis stünde
 * hinterher anders im Gerät, als der Nutzer es gesehen hat.
 *
 * Die Rechnung steht getrennt vom Zeichnen: `abschnitte`, `pruefen` und
 * `nachDienst` sind reine Funktionen und werden in `tests/test_zeitprogramm.py`
 * in Node geprüft. Der Rest baut daraus Knoten.
 *
 * **Keine Backticks in Kommentaren** – siehe `stil.js`.
 */

import { SCHALTPUNKTE_MAX, WOCHENTAGE } from "./ordnung.js";

/** Minuten eines vollen Tages. */
export const TAG_MINUTEN = 24 * 60;

/** Die Wochentage in der Reihenfolge der Woche, wie die Anlage sie schreibt. */
export const TAGE = WOCHENTAGE.map(([code]) => code);

/** Höchstlänge der eigenen Bezeichnung; muss zu `bezeichnung.py` passen. */
export const BEZEICHNUNG_MAX = 40;

/** „Heizprogramm 3 – Übergangszeit“; ohne Bezeichnung bleibt der Name allein. */
export function mitBezeichnung(name, bezeichnung) {
  const zusatz = String(bezeichnung || "").trim();
  return zusatz ? `${name} – ${zusatz}` : name;
}

const TAG_TEXT = new Map(WOCHENTAGE);

// Deutsch wie englisch annehmen: Die Anlage liefert "Tu", der Dienst und die
// Beispiele in der Dokumentation kennen auch "Di".
const TAG_CODE = new Map();
WOCHENTAGE.forEach(([code, text]) => {
  TAG_CODE.set(code.toLowerCase(), code);
  TAG_CODE.set(text.toLowerCase(), code);
});

// Die Farbskalen der Spur; die Töne stehen in stil/zeitprogramme.js. Eine Stufe ist [Anteil der Spanne, Variable oder Farbe].
// Gemischt wird in oklab, damit zwischen zwei Stufen kein fremder Ton entsteht.
const WAERME = [
  [0, "--hn-waerme0"],
  [1 / 3, "--hn-waerme1"],
  [5 / 9, "--hn-waerme2"],
  [7 / 9, "--hn-waerme3"],
  [1, "--hn-waerme4"],
];
const KUPFER = [
  [0, "--hn-kupfer0"],
  [0.4, "--hn-kupfer1"],
  [0.6, "--hn-kupfer2"],
  [1, "--hn-kupfer3"],
];
// Blau, Orange und Rot je für ein Drittel der Spanne; gemischt wird nur innerhalb einer Familie.
const BLAUROT = ["blau", "orange", "rot"].map((familie) => [0, 0.5, 1].map((stelle, n) => [stelle, `--hn-${familie}${n}`]));
const FARBE_AUS = "var(--zp-aus)";
const FARBE_EIN = "var(--hn-akzent)";

/** Ohne Wörterbuch bleibt der deutsche Text stehen. */
const OHNE = (text) => text;

/** Beschriftung eines Wochentags, auf Wunsch übersetzt. */
export function tagText(code, t = OHNE) {
  return t(TAG_TEXT.get(code) || code);
}

/** Wochentag auf den Code der Anlage bringen; unbekannt ergibt `null`. */
export function tagCode(tag) {
  return TAG_CODE.get(String(tag).trim().toLowerCase()) || null;
}

/** "06:30" in Minuten seit Mitternacht; ungültig ergibt `null`. */
export function minuten(zeit) {
  const treffer = /^(\d{1,2}):(\d{2})$/.exec(String(zeit).trim());
  if (!treffer) return null;
  const stunde = Number(treffer[1]);
  const minute = Number(treffer[2]);
  if (stunde > 23 || minute > 59) return null;
  return stunde * 60 + minute;
}

/** Raster der Anlage: Schaltzeiten in Viertelstunden, Werte in halben Schritten. */
export const ZEITRASTER = 15;
export const WERTRASTER = 0.5;

/** Ohne bekannte Grenzen gilt der Bereich des Speicherformats der Anlage. */
export const FORMATBEREICH = { min: 0, max: 127.5 };

/** Minuten auf die nächste Viertelstunde; die letzte des Tages ist 23:45. */
export function aufZeitraster(minute) {
  const gerundet = Math.round(Number(minute) / ZEITRASTER) * ZEITRASTER;
  return Math.min(TAG_MINUTEN - ZEITRASTER, Math.max(0, gerundet));
}

/** Ein Wert auf 0,5 gerundet und in den Bereich gesetzt. */
export function aufWertraster(wert, bereich = FORMATBEREICH) {
  const gerundet = Math.round(Number(wert) / WERTRASTER) * WERTRASTER;
  return Math.min(bereich.max, Math.max(bereich.min, gerundet));
}

/** Der Wertebereich eines Programms aus den Daten des Panels; ohne Angabe der des Formats. */
export function wertebereich(programm) {
  const bereich = programm && programm.bereich;
  return Array.isArray(bereich) && bereich.length === 2 ? { min: bereich[0], max: bereich[1] } : { ...FORMATBEREICH };
}

/** Minuten seit Mitternacht als "06:30". */
export function uhrzeit(wert) {
  const rund = Math.max(0, Math.min(TAG_MINUTEN - 1, Math.round(Number(wert) || 0)));
  const stunde = String(Math.floor(rund / 60)).padStart(2, "0");
  const minute = String(rund % 60).padStart(2, "0");
  return `${stunde}:${minute}`;
}

/**
 * Die Blöcke der Anlage in die Form bringen, mit der hier gearbeitet wird.
 *
 * Aus `{weekdays, switchPoints:[{time, value}]}` wird `{tage, punkte:[{zeit,
 * wert}]}` – Zeiten als Minuten, damit gerechnet werden kann. Was sich nicht
 * lesen lässt, fällt weg: Ein unlesbarer Schaltpunkt darf nicht dazu führen,
 * dass das ganze Programm leer aussieht.
 */
export function bloeckeLesen(roh) {
  if (!Array.isArray(roh)) return [];
  return roh
    .filter((block) => block && typeof block === "object")
    .map((block) => {
      const tage = [];
      (block.weekdays || []).forEach((tag) => {
        const code = tagCode(tag);
        if (code && !tage.includes(code)) tage.push(code);
      });
      const auswahl = TAGE.filter((code) => tage.includes(code));
      if (Array.isArray(block.values)) return { tage: auswahl, punkte: fensterPunkte(block.values), fenster: true };
      const punkte = (block.switchPoints || [])
        .map((punkt) => ({
          zeit: minuten(punkt && punkt.time),
          wert: Number(punkt && punkt.value),
        }))
        .filter((punkt) => punkt.zeit !== null && Number.isFinite(punkt.wert))
        .sort((a, b) => a.zeit - b.zeit);
      return { tage: auswahl, punkte };
    });
}

/**
 * Die Fenster eines Programms mit Untertyp 7 als Schaltpunkte: Ein im Fenster, sonst Aus.
 * 00:00–00:00 ist ein unbenutztes Fenster, ein Ende um 00:00 heißt Mitternacht. Der Tag beginnt mit eigenem Wert.
 */
export function fensterPunkte(werte) {
  const spannen = (werte || [])
    .map((fenster) => ({ von: minuten(fenster && fenster.start), bis: minuten(fenster && fenster.stop) }))
    .filter(({ von, bis }) => von !== null && bis !== null && von !== bis)
    .map(({ von, bis }) => ({ von, bis: bis === 0 ? TAG_MINUTEN : bis }))
    .filter(({ von, bis }) => bis > von)
    .sort((a, b) => a.von - b.von);
  const vereint = [];
  spannen.forEach((spanne) => {
    const letzte = vereint[vereint.length - 1];
    if (letzte && spanne.von <= letzte.bis) letzte.bis = Math.max(letzte.bis, spanne.bis);
    else vereint.push({ ...spanne });
  });
  const punkte = [];
  if (!vereint.length || vereint[0].von > 0) punkte.push({ zeit: 0, wert: 0 });
  vereint.forEach(({ von, bis }) => {
    punkte.push({ zeit: von, wert: 1 });
    if (bis < TAG_MINUTEN) punkte.push({ zeit: bis, wert: 0 });
  });
  return punkte;
}

/** Ein Programm aus Zeitfenstern; es lässt sich nur ansehen. */
export function istFensterprogramm(bloecke) {
  return (bloecke || []).some((block) => !!block.fenster);
}

/**
 * Die Zeit einer neuen Schaltzeit: eine Stunde nach der spätesten, höchstens 23:45.
 * Ist sie vergeben, die nächste freie Viertelstunde davor; ohne Schaltzeit 06:00.
 */
export function neueSchaltzeit(punkte, start = 6 * 60) {
  const zeiten = new Set((punkte || []).map((punkt) => punkt.zeit));
  if (!zeiten.size) return start;
  const letzte = TAG_MINUTEN - ZEITRASTER;
  let zeit = Math.min(letzte, Math.max(...zeiten) + 60);
  for (let schritt = 0; schritt < TAG_MINUTEN / ZEITRASTER; schritt += 1) {
    if (!zeiten.has(zeit)) return zeit;
    zeit = zeit >= ZEITRASTER ? zeit - ZEITRASTER : letzte;
  }
  return null;
}

/** Der Wert der spätesten Schaltzeit; 'null' ohne Schaltzeit. */
export function spaetesterWert(punkte) {
  const sortiert = [...(punkte || [])].sort((a, b) => a.zeit - b.zeit);
  return sortiert.length ? sortiert[sortiert.length - 1].wert : null;
}

/**
 * Aus Schaltpunkten die Abschnitte eines Tages.
 *
 * Ein Schaltpunkt gilt, bis der nächste kommt. **Vor dem ersten gilt der
 * letzte Wert des Vortags** – die Anlage schaltet um Mitternacht nicht um.
 * Ohne Vortagswert gilt der letzte Wert desselben Tags. Mit `{verschieden}`
 * aus `zeilenvortag` trägt das erste Stück die Werte je Tag in `jeNachVortag`.
 */
export function abschnitte(punkte, vortag = null) {
  if (!punkte || !punkte.length) return [];
  const sortiert = [...punkte].sort((a, b) => a.zeit - b.zeit);
  const stuecke = [];
  const letzter = sortiert[sortiert.length - 1];
  if (sortiert[0].zeit > 0) {
    const erstes = { von: 0, bis: sortiert[0].zeit, wert: Number.isFinite(vortag) ? vortag : letzter.wert };
    if (vortag && vortag.verschieden) erstes.jeNachVortag = vortag.verschieden;
    stuecke.push(erstes);
  }
  sortiert.forEach((punkt, stelle) => {
    const bis = stelle + 1 < sortiert.length ? sortiert[stelle + 1].zeit : TAG_MINUTEN;
    if (bis > punkt.zeit) stuecke.push({ von: punkt.zeit, bis, wert: punkt.wert });
  });
  return stuecke;
}

/** Der Block, der einen Wochentag führt; 'undefined' ohne Block. */
function blockDes(bloecke, tag) {
  return (bloecke || []).find((eintrag) => eintrag.tage.includes(tag));
}

/** Der Wert der letzten Schaltzeit eines Tags; 'null' ohne Block oder Schaltzeit. */
function letzterWert(bloecke, tag) {
  const block = blockDes(bloecke, tag);
  if (!block || !block.punkte.length) return null;
  return [...block.punkte].sort((a, b) => a.zeit - b.zeit)[block.punkte.length - 1].wert;
}

/**
 * Der Wert beim Wechsel auf diesen Tag: die letzte Schaltzeit davor. Tage ohne Block ändern nichts,
 * nach sieben Tagen zählt der eigene Block; 'null', wenn kein Block eine Schaltzeit hat.
 */
export function vortagswert(bloecke, tag) {
  const stelle = TAGE.indexOf(tag);
  if (stelle < 0) return null;
  for (let zurueck = 1; zurueck <= TAGE.length; zurueck += 1) {
    const wert = letzterWert(bloecke, TAGE[(stelle + TAGE.length - zurueck) % TAGE.length]);
    if (wert !== null) return wert;
  }
  return null;
}

/**
 * Der Vortagswert einer Zeile mit mehreren Tagen. Ist er nicht an allen Tagen gleich,
 * kommt `{verschieden: [{tage, wert}]}` zurück: die Tage je Wert in der Reihenfolge der Woche.
 */
export function zeilenvortag(bloecke, tage) {
  const gruppen = [];
  TAGE.filter((tag) => (tage || []).includes(tag)).forEach((tag) => {
    const wert = vortagswert(bloecke, tag);
    const gruppe = gruppen.find((eintrag) => eintrag.wert === wert);
    if (gruppe) gruppe.tage.push(tag);
    else gruppen.push({ tage: [tag], wert });
  });
  if (gruppen.length > 1) return { verschieden: gruppen };
  return gruppen.length ? gruppen[0].wert : null;
}

/** „je nach Vortag: Mo 43, Di–Fr 20“ mit schmalem Leerzeichen vor °C; `text` schreibt einen Wert. */
export function vortagText(gruppen, text, t = OHNE) {
  const werte = (gruppen || []).map((gruppe) => `${tagesbereich(gruppe.tage, t)} ${text(gruppe.wert)}`);
  return `${t("je nach Vortag")}: ${werte.join(", ")}`;
}

/** Die Abschnitte eines Wochentags; ein Tag ohne Schaltzeit behält den ganzen Tag den Wert davor. */
function tagAbschnitte(bloecke, tag) {
  const block = blockDes(bloecke, tag);
  if (block && block.punkte.length) return abschnitte(block.punkte, vortagswert(bloecke, tag));
  const vorher = vortagswert(bloecke, tag);
  return vorher === null ? [] : [{ von: 0, bis: TAG_MINUTEN, wert: vorher }];
}

/** Zu jedem Wochentag seine Abschnitte – auch zu Tagen ohne Block. */
export function wochenraster(bloecke) {
  return TAGE.map((tag) => ({ tag, text: tagText(tag), abschnitte: tagAbschnitte(bloecke, tag) }));
}

// Ein Formatter je Zone: Sein Aufbau kostet, und die Oberfläche fragt bei jeder Aktualisierung.
const FORMATTER = new Map();

function formatter(zone) {
  if (!FORMATTER.has(zone)) {
    FORMATTER.set(
      zone,
      new Intl.DateTimeFormat("en-GB", {
        timeZone: zone,
        weekday: "short",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      })
    );
  }
  return FORMATTER.get(zone);
}

/** Wochentag und Minute in der Zeitzone von Home Assistant; ohne gültige Zone die des Browsers. */
export function ortszeit(datum, zeitzone) {
  let teile;
  try {
    teile = formatter(zeitzone || undefined).formatToParts(datum);
  } catch {
    teile = formatter(undefined).formatToParts(datum);
  }
  const teil = (art) => (teile.find((eintrag) => eintrag.type === art) || {}).value || "";
  return {
    tag: tagCode(teil("weekday").slice(0, 2)),
    minute: Number(teil("hour")) * 60 + Number(teil("minute")),
  };
}

/** Block und Abschnitt, die zu dieser Zeit gelten; 'null', wenn der Tag keinen Block hat. */
export function jetztStelle(bloecke, zeit) {
  if (!zeit || !zeit.tag) return null;
  const block = (bloecke || []).findIndex((eintrag) => eintrag.tage.includes(zeit.tag));
  if (block < 0) return null;
  const stueck = tagAbschnitte(bloecke, zeit.tag).find(
    (eintrag) => eintrag.von <= zeit.minute && zeit.minute < eintrag.bis
  );
  return stueck ? { block, von: stueck.von } : null;
}

/** Die Abschnitte des Tages, der zu dieser Zeit gilt; leer, wenn der Tag keinen Block hat. */
export function tagesabschnitte(bloecke, tag) {
  return tagAbschnitte(bloecke, tag);
}

/** Der Wert, der zu dieser Zeit gilt; 'null' ohne Block für den Tag. */
export function wertJetzt(bloecke, zeit) {
  if (!zeit || !zeit.tag) return null;
  const stueck = tagesabschnitte(bloecke, zeit.tag).find(
    (eintrag) => eintrag.von <= zeit.minute && zeit.minute < eintrag.bis
  );
  return stueck ? stueck.wert : null;
}

/**
 * Der nächste Abschnitt mit anderem Wert, höchstens eine Woche voraus.
 *
 * Gleicher Wert nach Mitternacht ist kein Wechsel; ohne Wechsel ergibt sich 'null'.
 */
export function naechsterWechsel(bloecke, zeit) {
  const jetzt = wertJetzt(bloecke, zeit);
  if (jetzt === null) return null;
  const start = TAGE.indexOf(zeit.tag);
  for (let tage = 0; tage <= 7; tage += 1) {
    const tag = TAGE[(start + tage) % TAGE.length];
    const treffer = tagesabschnitte(bloecke, tag).find(
      (stueck) => stueck.wert !== jetzt && (tage > 0 || stueck.von > zeit.minute)
    );
    if (treffer) return { tag, tage, minute: treffer.von, wert: treffer.wert };
  }
  return null;
}

/**
 * Wochentage kurz benennen: „täglich", „Mo–Fr", „Mo–Mi, Sa".
 *
 * Sieben gleiche Zeilen untereinander sagen nichts, was eine Zeile „täglich"
 * nicht auch sagt. Zusammenhängende Tage werden zu einer Spanne, ab drei
 * Tagen mit Gedankenstrich – bei zweien wäre „Sa–So" länger als „Sa, So".
 */
export function tagesbereich(tage, t = OHNE) {
  const gewaehlt = TAGE.filter((tag) => (tage || []).includes(tag));
  if (!gewaehlt.length) return t("kein Tag");
  if (gewaehlt.length === 7) return t("täglich");
  const spannen = [];
  gewaehlt.forEach((tag) => {
    const stelle = TAGE.indexOf(tag);
    const letzte = spannen[spannen.length - 1];
    if (letzte && stelle === letzte.bis + 1) letzte.bis = stelle;
    else spannen.push({ von: stelle, bis: stelle });
  });
  return spannen
    .map(({ von, bis }) => {
      if (von === bis) return tagText(TAGE[von], t);
      if (bis - von === 1) return `${tagText(TAGE[von], t)}, ${tagText(TAGE[bis], t)}`;
      return `${tagText(TAGE[von], t)}–${tagText(TAGE[bis], t)}`;
    })
    .join(", ");
}

/**
 * Das Raster nach **Blöcken** statt nach Tagen.
 *
 * So führt die Anlage es, und so ist es zu lesen: Ein Programm mit einem
 * einzigen Block für die ganze Woche steht in einer Zeile „täglich" statt in
 * sieben gleichen. Tage ohne Block bekommen eine eigene, leere Zeile – sonst
 * fiele nicht auf, dass Samstag nirgends vorkommt.
 */
export function blockraster(bloecke, t = OHNE) {
  // Beginnen die Tage eines Blocks mit verschiedenen Werten vom Vortag, steht je Wert eine Zeile.
  const zeilen = (bloecke || []).flatMap((block, stelle) => {
    if (!block.tage.length) return [];
    const vortag = zeilenvortag(bloecke, block.tage);
    const zaehlt = block.punkte.every((punkt) => punkt.zeit > 0) && vortag && vortag.verschieden;
    const gruppen = zaehlt ? vortag.verschieden : [{ tage: block.tage, wert: vortag }];
    return gruppen.map((gruppe) => ({
      stelle,
      text: tagesbereich(gruppe.tage, t),
      tage: [...gruppe.tage],
      abschnitte: abschnitte(block.punkte, gruppe.wert),
      punkte: [...block.punkte].sort((a, b) => a.zeit - b.zeit),
      // Eine geteilte Zeile nennt den Wert vom Vortag, der sie vom Rest ihres Blocks trennt.
      ...(zaehlt ? { vortag: gruppe.wert } : {}),
    }));
  });
  const belegt = new Set(zeilen.flatMap((zeile) => zeile.tage));
  const offen = TAGE.filter((tag) => !belegt.has(tag));
  if (offen.length) {
    zeilen.push({ stelle: -1, text: tagesbereich(offen, t), tage: offen, abschnitte: [], punkte: [] });
  }
  return zeilen;
}

/**
 * Ein Schaltprogramm kennt nur Ein und Aus.
 *
 * Zirkulation und Freigabezeiten schreiben 0/1, Heizprogramme Temperaturen.
 * Die Anlage sagt es nicht dazu; sie steht in beiden Fällen unter derselben
 * Typkennung. Am Wertebereich ist es aber eindeutig – eine Solltemperatur von
 * 1 Grad gibt es nicht.
 */
export function istSchaltprogramm(bloecke) {
  const werte = (bloecke || []).flatMap((block) => block.punkte.map((punkt) => punkt.wert));
  return werte.length > 0 && werte.every((wert) => wert === 0 || wert === 1);
}

/** Ein Schaltprogramm, dessen Schaltzeiten alle auf Aus stehen. */
export function schaltetNie(bloecke) {
  const werte = (bloecke || []).flatMap((block) => block.punkte.map((punkt) => punkt.wert));
  return istSchaltprogramm(bloecke) && werte.every((wert) => wert === 0);
}

/**
 * Feste Farbspanne je Art, wie am Bediengerät: gleiche Temperatur, gleiche Farbe in jedem
 * Programm, und 65 Grad Wasser sieht nicht aus wie 25 Grad Raum. Darunter und darüber gilt die Endfarbe.
 */
export const SKALEN = {
  raum: { min: 16, max: 25 },
  wasser: { min: 40, max: 65 },
};

// Ohne Angabe des Servers entscheidet der Wert: eine Raumtemperatur über 30 Grad gibt es nicht.
const RAUM_HOECHSTENS = 30;

/**
 * Die Skala eines Programms; Vorlauf ist Wassertemperatur und liegt auf der Wasserskala.
 * Eine bekannte Art geht vor; nur ohne sie entscheiden die Werte, ob es Ein/Aus schaltet.
 */
export function skala(bloecke, art) {
  if (art === "tarif") return { ...TARIFSKALA };
  const bekannt = art === "schalt" || art === "vorlauf" || !!SKALEN[art];
  const schaltet = art === "schalt" || istFensterprogramm(bloecke) || (!bekannt && istSchaltprogramm(bloecke));
  if (schaltet) return { min: 0, max: 1, schalt: true, art: "schalt" };
  let name = art === "vorlauf" ? "wasser" : art;
  if (!SKALEN[name]) {
    const werte = (bloecke || []).flatMap((block) => block.punkte.map((punkt) => punkt.wert));
    name = werte.length && Math.max(...werte) > RAUM_HOECHSTENS ? "wasser" : "raum";
  }
  return { ...SKALEN[name], schalt: false, art: name };
}

// Das Stromtarifprogramm führt 0–4 für Tarif 1–5; aus 0 und 1 allein ist es kein Schaltprogramm.
const TARIFSKALA = { min: 0, max: 4, schalt: false, tarif: true, art: "tarif" };

// Fünf Tarife, jeder mit eigenem Ton aus stil/zeitprogramme.js.
const TARIFE = 5;

/** „Tarif 1“ bis „Tarif 5“ für die Werte 0–4 des Stromtarifprogramms. */
export function tarifText(wert, t = OHNE) {
  return `${t("Tarif")} ${Math.round(wert) + 1}`;
}

const cssFarbe = (ton) => (ton.startsWith("--") ? `var(${ton})` : ton);

/** Zwischen den Stufen einer Liste mischen; `anteil` läuft von 0 bis 1. Über den Farbkreis (`oklch`) bleiben Übergänge kräftig. */
function stufenfarbe(stufen, anteil, raum = "oklab") {
  if (anteil <= stufen[0][0]) return cssFarbe(stufen[0][1]);
  for (let n = 1; n < stufen.length; n += 1) {
    const [oben, obenFarbe] = stufen[n];
    const [unten, untenFarbe] = stufen[n - 1];
    if (anteil < oben) {
      if (obenFarbe === untenFarbe) return cssFarbe(obenFarbe);
      const prozent = Math.round(((anteil - unten) / (oben - unten)) * 100);
      return prozent ? `color-mix(in ${raum}, ${cssFarbe(obenFarbe)} ${prozent}%, ${cssFarbe(untenFarbe)})` : cssFarbe(untenFarbe);
    }
  }
  return cssFarbe(stufen[stufen.length - 1][1]);
}

/** Von Grau zum vollen Ton; der Exponent hebt die mittleren Temperaturen deutlich vom Grau ab. */
function einTon(ton, anteil) {
  return `color-mix(in oklab, var(${ton}) ${Math.round(anteil ** 0.65 * 100)}%, var(--hn-skala-ruhe))`;
}

/** Farbe eines Abschnitts als CSS-Wert: die Stufe seiner Temperatur, der Ton seines Tarifs, bzw. Ein und Aus. */
export function farbe(wert, grenzen) {
  if (grenzen.schalt) return wert >= 0.5 ? FARBE_EIN : FARBE_AUS;
  if (grenzen.tarif) return `var(--hn-tarif${Math.min(Math.max(Math.round(wert), 0), TARIFE - 1) + 1})`;
  const { min, max } = SKALEN[grenzen.art === "wasser" ? "wasser" : "raum"];
  const anteil = Math.min(Math.max((wert - min) / (max - min), 0), 1);
  if (grenzen.farbskala === "akzent") {
    return einTon("--hn-akzent", anteil);
  }
  if (grenzen.farbskala === "kupfer") return stufenfarbe(KUPFER, anteil);
  if (grenzen.farbskala === "waerme") return stufenfarbe(WAERME, anteil);
  if (grenzen.farbskala === "blaurot") {
    const familie = Math.min(Math.floor(anteil * 3), 2);
    return stufenfarbe(BLAUROT[familie], anteil * 3 - familie);
  }
  if (grenzen.farbskala === "eigene" && grenzen.eigene) {
    const [kuehl, normal, warm] = grenzen.eigene;
    return stufenfarbe([[2 / 9, kuehl], [4 / 9, normal], [5 / 9, normal], [7 / 9, warm]], anteil, "oklch");
  }
  return einTon("--hn-glut", anteil);
}

/** Ein Wert, wie er am Balken und in der Tabelle steht; `t` übersetzt Ein und Aus. */
export function wertText(wert, grenzen, t = OHNE) {
  if (grenzen.schalt) return wert >= 0.5 ? t("Ein") : t("Aus");
  if (grenzen.tarif) return tarifText(wert, t);
  const gerundet = Math.round(wert * 10) / 10;
  return `${gerundet}\u202f°C`;
}

/** Platzhalter wie `{nummer}` durch Werte ersetzen. */
export function einsetzen(text, werte) {
  return Object.entries(werte).reduce((s, [k, v]) => s.split(`{${k}}`).join(String(v)), text);
}

/**
 * Was die Anlage nicht annehmen würde.
 *
 * Lieber hier ablehnen als das Gerät kommentarlos kürzen lassen: Über sechs
 * Schaltzeiten je Block schneidet es ab, und ein Wochentag in zwei Blöcken
 * ergibt zwei widersprüchliche Programme für denselben Tag.
 */
export function pruefen(bloecke, t = OHNE) {
  const fehler = [];
  const satz = (text, werte) => einsetzen(t(text), werte);
  if (!bloecke || !bloecke.length) {
    return [t("Mindestens ein Block wird gebraucht.")];
  }
  const vergeben = new Map();
  bloecke.forEach((block, stelle) => {
    const nummer = stelle + 1;
    if (!block.tage.length) fehler.push(satz("Block {nummer}: kein Wochentag gewählt.", { nummer }));
    if (!block.punkte.length) fehler.push(satz("Block {nummer}: keine Schaltzeit angegeben.", { nummer }));
    if (block.punkte.length > SCHALTPUNKTE_MAX) {
      fehler.push(satz("Block {nummer}: höchstens {max} Schaltzeiten.", { nummer, max: SCHALTPUNKTE_MAX }));
    }
    const zeiten = new Set();
    block.punkte.forEach((punkt) => {
      if (punkt.zeit === null || !Number.isFinite(punkt.wert)) {
        fehler.push(satz("Block {nummer}: unvollständige Schaltzeit.", { nummer }));
        return;
      }
      if (zeiten.has(punkt.zeit)) {
        fehler.push(satz("Block {nummer}: {zeit} steht doppelt.", { nummer, zeit: uhrzeit(punkt.zeit) }));
      }
      zeiten.add(punkt.zeit);
    });
    block.tage.forEach((tag) => {
      if (vergeben.has(tag)) {
        fehler.push(
          satz("{tag} steht in Block {erster} und {nummer}.", {
            tag: tagText(tag, t),
            erster: vergeben.get(tag),
            nummer,
          })
        );
      } else {
        vergeben.set(tag, nummer);
      }
    });
  });
  return [...new Set(fehler)];
}

/** Die Blöcke in der Form, die `heatnexus.set_time_program` erwartet. */
export function nachDienst(bloecke) {
  return (bloecke || []).map((block) => ({
    weekdays: [...block.tage],
    switch_points: [...block.punkte]
      .sort((a, b) => a.zeit - b.zeit)
      .map((punkt) => ({ time: uhrzeit(punkt.zeit), value: punkt.wert })),
  }));
}

/**
 * Zwei Programme vergleichen, ohne auf die Schreibweise zu achten.
 *
 * Damit erkennt die Rückmeldung, ob die Anlage das Geschriebene wirklich
 * übernommen hat: Sie meldet dieselben Blöcke zurück, nur in ihrer eigenen
 * Reihenfolge und mit "21" statt "21.0".
 */
export function gleich(einer, anderer) {
  const kennung = (bloecke) =>
    JSON.stringify(
      (bloecke || [])
        .map((block) => ({
          tage: [...block.tage].sort(),
          punkte: [...block.punkte]
            .sort((a, b) => a.zeit - b.zeit)
            .map((punkt) => [punkt.zeit, Math.round(punkt.wert * 10) / 10]),
        }))
        .sort((a, b) => (a.tage[0] || "").localeCompare(b.tage[0] || ""))
    );
  return kennung(einer) === kennung(anderer);
}

// ---------------------------------------------------------------------------
// Zeichnen
// ---------------------------------------------------------------------------

/**
 * Die Leseansicht: je Block die Wochentage und die Abschnitte als „von – bis".
 *
 * **So steht es auch im Bediengerät.** Der Editor arbeitet mit Schaltpunkten –
 * ein Punkt gilt, bis der nächste kommt –, und das ist zum Einstellen richtig.
 * Zum Ablesen ist es die falsche Frage: Wer wissen will, wann geheizt wird,
 * will „06:00 – 19:00" lesen und nicht zwei Zeilen im Kopf zusammenrechnen.
 * Der Umlauf über Mitternacht steckt schon in `abschnitte`.
 * Mit jetzt (aus ortszeit) hebt sich die Zeile ab, die gerade gilt.
 */
export function uebersichtKnoten(bloecke, optionen = {}) {
  const t = optionen.t || OHNE;
  const grenzen = optionen.grenzen || skala(bloecke);
  const stelle = optionen.jetzt ? jetztStelle(bloecke, optionen.jetzt) : null;
  const knoten = document.createElement("div");
  knoten.className = "zp-uebersicht";

  (bloecke || []).forEach((block, nummer) => {
    const kasten = document.createElement("div");
    kasten.className = "zp-block";

    const kopf = document.createElement("div");
    kopf.className = "zp-blockkopf";
    kopf.textContent = tagesbereich(block.tage, t);
    kasten.appendChild(kopf);

    const liste = document.createElement("div");
    liste.className = "zp-spannen";
    abschnitte(block.punkte, zeilenvortag(bloecke, block.tage)).forEach((stueck) => {
      const zeile = document.createElement("div");
      zeile.className = "zp-spanne";
      const punktfarbe = document.createElement("i");
      const offen = stueck.jeNachVortag;
      punktfarbe.style.background = offen ? FARBE_AUS : farbe(stueck.wert, grenzen);
      const zeit = document.createElement("span");
      zeit.className = "zp-spannezeit";
      // `bis` steht auf 1440, wenn der Abschnitt bis Mitternacht läuft; als
      // Uhrzeit ist das 00:00.
      zeit.textContent = `${uhrzeit(stueck.von)} – ${uhrzeit(stueck.bis % TAG_MINUTEN)}`;
      const wert = document.createElement("span");
      wert.className = "zp-spannewert";
      wert.textContent = offen
        ? vortagText(offen, (zahl) => wertText(zahl, grenzen, t), t)
        : wertText(stueck.wert, grenzen, t);
      zeile.append(punktfarbe, zeit);
      // Die Marke steht vor dem Wert, damit die Werte untereinander bleiben.
      if (stelle && stelle.block === nummer && stelle.von === stueck.von) {
        zeile.classList.add("jetzt");
        zeile.setAttribute("aria-current", "time");
        const marke = document.createElement("span");
        marke.className = "zp-jetzt";
        marke.textContent = t("jetzt");
        zeile.appendChild(marke);
      }
      zeile.appendChild(wert);
      liste.appendChild(zeile);
    });
    kasten.appendChild(liste);
    knoten.appendChild(kasten);
  });

  return knoten;
}
