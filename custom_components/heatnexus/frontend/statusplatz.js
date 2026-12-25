/**
 * Wo ein Wert der Übersicht steht: im Systemstatus oder ab Werk an seinem anderen Platz.
 *
 * Reine Funktionen ohne DOM. Die Oberfläche beschreibt in `lage`, was dieser Nutzer sieht;
 * eine Zeile verlässt den Systemstatus nur, wenn ihr anderer Platz denselben Wert zeigt.
 */

// Wie viele Abweichungen je Anlage und für wie viele Anlagen `status_wahl` trägt. Muss zu `anordnung.py` passen.
export const STATUS_WAHL_MAX = 256;
export const STATUS_WAHL_ANLAGEN = 32;

// Vor der Kennung einer Zeile, die der Nutzer herausgenommen hat.
const WEG = "weg:";

// Restlaufzeit der Steuerung und die Pflege, deren Kachel sie zeigt: `39/91` Laufzeit bis Ascheentleerung,
// `39/92` und `20/62` bis Hauptreinigung, `39/93` und `20/63` bis Wartung, `20/61` bis Reinigung.
const PFLEGE_ZUR_ADRESSE = {
  "39/91": "pflege_asche",
  "39/92": "pflege_hauptreinigung",
  "39/93": "pflege_wartung",
  "20/61": "pflege_reinigung",
  "20/62": "pflege_hauptreinigung",
  "20/63": "pflege_wartung",
};

/**
 * Der Kennwert, dessen Kachel eine Zeile zeigen könnte; `kennwerte` ist eine Liste aus
 * `{ kennung, geraet, art, leer, verborgen, entitaeten }`, `quelle` die Zeile im Reiter Wartung mit Gerät und Adresse.
 */
export function kachelZurZeile(zeile, quelle, kennwerte) {
  const passt = {
    pflege: (k) => Boolean(quelle && quelle.geraet) && k.geraet === quelle.geraet && k.art === PFLEGE_ZUR_ADRESSE[quelle.adresse],
    vorrat: (k) => Boolean(quelle && quelle.geraet) && k.geraet === quelle.geraet && k.art === "brennstoff",
    grenze: (k) => (k.entitaeten || []).includes(zeile.entity),
  }[zeile.rolle];
  return (passt && kennwerte.find((k) => !k.leer && passt(k))) || null;
}

/**
 * Der andere Platz einer Zeile, `null`, solange sie im Systemstatus bleibt. `lage`: `aussen` ist die Entität der
 * Kopfzeile, `zaehler` die sichtbaren Zählerstände, `quellen` die Zeilen der Wartung, `blick` die Kennungen in „Im Blick“.
 */
export function andererPlatz(zeile, lage) {
  const { entity, rolle } = zeile;
  if (rolle === "aussen") return entity === lage.aussen ? { ort: "kopf" } : null;
  if (rolle === "zaehler") return lage.zaehler.has(entity) ? { ort: "wartung" } : null;
  const kachel = kachelZurZeile(zeile, lage.quellen.get(entity), lage.kennwerte);
  if (!kachel || !lage.blick.has(kachel.kennung)) return null;
  return { ort: rolle === "grenze" ? "blick" : "fenster", kachel: kachel.kennung };
}

/** Die Pflege, die „Im Blick“ ab Werk zusätzlich zeigt: je Zeile mit Restlaufzeit ihre Kachel, wenn sie sichtbar wäre. */
export function pflegeDerZeilen(zeilen, quellen, kennwerte) {
  const gefunden = zeilen
    .filter((zeile) => zeile.rolle === "pflege")
    .map((zeile) => kachelZurZeile(zeile, quellen.get(zeile.entity), kennwerte))
    .filter((kachel) => kachel && !kachel.verborgen);
  return [...new Set(gefunden.map((kachel) => kachel.kennung))];
}

/** Die gespeicherte Wahl als `{ dazu, weg }`. */
export function wahlLesen(liste) {
  const eintraege = Array.isArray(liste) ? liste : [];
  return {
    dazu: new Set(eintraege.filter((k) => !k.startsWith(WEG))),
    weg: new Set(eintraege.filter((k) => k.startsWith(WEG)).map((k) => k.slice(WEG.length))),
  };
}

/**
 * Was der Systemstatus zeigt. `zeilen` trägt je Wert `{ kennung, rolle, standard, verlegt }`: ab Werk hier, oder ab Werk
 * an einem anderen Platz. `bestand` zeigt ohne eigene Wahl auch die verlegten Zeilen, als hinzugefügt markiert.
 */
export function statusAuswahl(zeilen, liste, bestand = false) {
  const { dazu, weg } = wahlLesen(liste);
  if (bestand && !Array.isArray(liste)) zeilen.filter((z) => z.verlegt).forEach((z) => dazu.add(z.kennung));
  const ausWahl = (z) => dazu.has(z.kennung) && !z.standard;
  return {
    gezeigt: new Set(zeilen.filter((z) => ausWahl(z) || (z.standard && !weg.has(z.kennung))).map((z) => z.kennung)),
    hinzugefuegt: new Set(zeilen.filter(ausWahl).map((z) => z.kennung)),
    entfernt: zeilen.filter((z) => z.standard && weg.has(z.kennung)).map((z) => z.kennung),
  };
}

/**
 * Der Umfang des Bestands als eigene Wahl: die verlegten Zeilen und jene, die nur mangels Kachel noch hier stehen.
 * Mit eigener Wahl gelten die Plätze ab Werk wieder, deshalb stehen beide darin.
 */
export function bestandWahl(zeilen) {
  return zeilen.filter((z) => z.verlegt || (z.standard && z.rolle && z.rolle !== "zustand")).map((z) => z.kennung);
}

/**
 * Eine Zeile hinzufügen oder entfernen; zurück kommt die neue Liste für `status_wahl`. Sie hält nur Abweichungen
 * fest, damit ein neues Anlagenteil von selbst erscheint. Der erste Griff übernimmt die Zeilen des Bestands.
 */
export function wahlUmschalten(zeilen, liste, bestand, kennung) {
  const { gezeigt } = statusAuswahl(zeilen, liste, bestand);
  const { dazu, weg } = wahlLesen(liste);
  if (bestand && !Array.isArray(liste)) bestandWahl(zeilen).forEach((k) => dazu.add(k));
  const zeile = zeilen.find((z) => z.kennung === kennung) || { standard: false };
  if (gezeigt.has(kennung)) {
    dazu.delete(kennung);
    if (zeile.standard) weg.add(kennung);
  } else {
    weg.delete(kennung);
    if (!zeile.standard) dazu.add(kennung);
  }
  return [...dazu, ...[...weg].map((k) => WEG + k)];
}

/** Kennung einer Zeile; der Server liefert sie mit, sonst entsteht sie aus der Entität. */
export function zeilenKennung(eintrag) {
  return eintrag.kennung || `status:${eintrag.entity}`;
}

/** Kennung eines Werts, den der Nutzer aus einer anderen Karte geholt hat. */
export function wertKennung(entity) {
  return `wert:${entity}`;
}
