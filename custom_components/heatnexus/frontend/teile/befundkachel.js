/**
 * Kacheln der Auswertung: je Kennwert Name, Zahl, Zustandspunkt und eine Spur als Bild.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Spur nimmt die Bausteine
 * der Zeitprogramme (`.zp-rahmen`, `.zp-spur`, `.zp-stueck`); hier steht nur, was sie zeigt.
 * Den Wert unter Maus oder Finger zeigt der Strich (`befundstrich.js`).
 */

import { strichAnbringen } from "./befundstrich.js";
import { GRUND_KURZ, fortschrittKnoten } from "./fortschritt.js";
import { heuteServer } from "./zeit.js";

// So viele Stücke trägt eine Spur höchstens; längere Reihen fasst sie zusammen.
const STUECKE_MAX = 12;
// Ohne Fälligkeit endet die Frist frühestens in einem Jahr.
const JAHR_TAGE = 365;
// Die Skala der Heizgrenze reicht mindestens über diesen Bereich in °C.
const SKALA = [10, 26];
const TAG_MS = 24 * 60 * 60 * 1000;

// Zwei Arten von Spur: eine Menge in einem Ton, kräftiger heißt mehr; eine Bewertung in den Farben
// des Zustandspunkts, Blau zu kalt, Orange zu warm. Rot bleibt Störungen vorbehalten.
const GUT = "var(--bk-gut)";
const HINWEIS = "var(--bk-hinweis)";
const KALT = "var(--bk-kalt)";
const WARM = "var(--bk-warm)";
const AUS = "var(--zp-aus)";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function tageZwischen(von, bis) {
  return Math.round((Date.parse(bis) - Date.parse(von)) / TAG_MS);
}

export function tagNach(tag, tage) {
  return new Date(Date.parse(tag) + tage * TAG_MS).toISOString().slice(0, 10);
}

// Blasseste Stufe einer Menge: darunter fällt sie in einem der Farbsätze unter 3:1 zur Karte.
const MENGE_BLASS = 84;

/** Farbe für „wenig bis viel“: null ist aus, darüber die Mengenfarbe von blass bis voll. */
export function menge(anteil) {
  if (!(anteil > 0)) return AUS;
  const anteilFarbe = Math.round(MENGE_BLASS + Math.min(1, anteil) * (100 - MENGE_BLASS));
  return `color-mix(in oklab, var(--hn-menge) ${anteilFarbe}%, var(--hn-karte))`;
}

/**
 * Eine Reihe `[Datum, Wert]` in höchstens zwölf Abschnitte teilen. Jeder Abschnitt trägt
 * erstes und letztes Datum und seine Werte ohne Lücken.
 */
export function abschnitte(reihe, max = STUECKE_MAX) {
  const breite = Math.max(1, Math.ceil(reihe.length / max));
  const teile = [];
  for (let i = 0; i < reihe.length; i += breite) {
    const stueck = reihe.slice(i, i + breite);
    teile.push({
      von: stueck[0][0],
      bis: stueck[stueck.length - 1][0],
      werte: stueck.map(([, wert]) => wert).filter((wert) => wert !== null && wert !== undefined),
    });
  }
  return teile;
}

const vorzeichen = (plus) => (plus ? "+" : "");
const summe = (werte) => werte.reduce((s, w) => s + w, 0);
const mittel = (werte) => (werte.length ? summe(werte) / werte.length : null);

/** Wochenpunkte `[Außentemperatur, kWh]` in Klassen von 2 K, aufsteigend; je Klasse das Mittel. */
export function klassen(punkte, schritt = 2) {
  const je = new Map();
  punkte.forEach(([at, kwh]) => {
    const unten = Math.floor(at / schritt) * schritt;
    if (!je.has(unten)) je.set(unten, []);
    je.get(unten).push(kwh);
  });
  return [...je.entries()].sort(([a], [b]) => a - b).map(([unten, werte]) => ({ unten, oben: unten + schritt, wert: mittel(werte) }));
}

/** Die Anteile im Mittel der Räume, wie der Kennwert sie rechnet; `stunden` nennt den Raum mit den meisten Heizstunden. */
export function raumanteile(jeRaum) {
  const raeume = Object.values(jeRaum || {});
  const stunden = Math.max(0, ...raeume.map((w) => w.stunden || 0));
  const anteil = (klasse) => (raeume.length ? Math.round(mittel(raeume.map((w) => w[klasse] || 0))) : 0);
  return { unter: anteil("unter"), am: anteil("am"), leicht: anteil("leicht"), ueber: anteil("ueber"), stunden };
}

export const RAUMKLASSEN = [
  ["unter", "unter Ziel", KALT],
  ["am", "am Ziel ±1\u202fK", GUT],
  ["leicht", "1–2\u202fK darüber", HINWEIS],
  ["ueber", "über 2\u202fK darüber", WARM],
];

// Ab diesem Abstand zum Absenkziel gilt eine Nacht als Hinweis, wie im Server (`NACHT_HINWEIS_K`).
export const NACHT_HINWEIS_K = 1;

/** Wo eine Nacht liegt: im Band („an“), darüber („warm“) oder darunter („kalt“). */
export function nachtlage(wert) {
  if (wert > NACHT_HINWEIS_K) return "warm";
  return wert < -NACHT_HINWEIS_K ? "kalt" : "an";
}

const NACHTTON = { an: GUT, warm: WARM, kalt: KALT };

export const BefundKachelMixin = (Basis) =>
  class extends Basis {
    /** Ob ein Kennwert nichts zu zeigen hat und als gestrichelte Kachel steht. */
    _befundLeer(b) {
      const a = b.angaben || {};
      if (a.ereignis) return !(a.erledigt || []).length;
      if (a.gereinigt_am) return false;
      if (b.art === "brennstoff") return a.bestand === null || a.bestand === undefined;
      if (b.art.startsWith("pflege_")) return (b.wert === null || b.wert === undefined) && !a.ueber_jahr && !a.ruht && !a.gesperrt;
      return b.wert === null || b.wert === undefined;
    }

    /** Die Zahl der Kachel, mit Einheit und so kurz wie möglich. */
    _befundKachelwert(b) {
      const a = b.angaben || {};
      if (a.ereignis) {
        const letzte = [...(a.erledigt || [])].sort((x, y) => (x.tag < y.tag ? 1 : -1))[0];
        return letzte ? this._kalenderdatum(letzte.tag) : "";
      }
      if (a.gereinigt_am) return this._kalenderdatum(a.gereinigt_am);
      if (b.art === "brennstoff") return this._vorratText(Number(a.bestand), a.einheit);
      if (b.art.startsWith("pflege_")) return this._befundFrist(b);
      if (b.art === "heizkosten") return this._hkEuro(b.wert);
      const zahl = this._befundZahl(b.wert);
      const plus = ["naechte", "abgas", "abgasverlust", "starts", "arbeitszahl"].includes(b.art) && b.wert > 0 ? "+" : "";
      return `${plus}${zahl}\u202f${this._mitWaehrung(b.einheit || "")}`.trim();
    }

    /** Die Frist einer Pflege in Tagen; ohne Datum der Rest laut Steuerung. */
    _befundFrist(b) {
      const a = b.angaben || {};
      if (b.wert === null || b.wert === undefined) {
        if (a.gesperrt) return this._t("gesperrt");
        if (a.ueber_jahr) return this._t("über 1 Jahr");
        if (a.rest_kg !== undefined) return this._tMit("Rest {n}\u202fkg", { n: this._befundZahl(a.rest_kg) });
        return this._tMit("Rest {h}\u202fh", { h: this._befundZahl(a.rest_h) });
      }
      const tage = Math.round(b.wert);
      if (tage < 0) return this._tMit(tage === -1 ? "{n} Tag überfällig" : "{n} Tage überfällig", { n: -tage });
      if (tage === 0) return this._t(a.rest_kg === undefined ? "heute fällig" : "heute");
      return this._tMit(tage === 1 ? "{n} Tag" : "{n} Tage", { n: tage });
    }

    /** Der Grund eines Kennwerts ohne Ergebnis in zwei, drei Wörtern für die Kachel. */
    _befundGrundKurz(b) {
      const a = b.angaben || {};
      if (a.ereignis) return this._t("Noch kein Einsatz");
      if (b.grund === "pflege" && this._befundNachLaufzeit(b)) return this._t("Rest fehlt");
      return this._t(
        {
          raeume: "Braucht Räume",
          automatik: "Braucht die Automatik",
          kessel: "Zähler fehlen",
          energie: "Kesselleistung fehlt",
          vorrat: "Kein Vorrat eingetragen",
          o2: "Braucht ein O2-Signal",
          pflege: "Kein Restwert gemeldet",
          zuletzt: "Datum fehlt",
          aussen: "Außenfühler misst zu warm",
          messung: "Messung ist aus",
          wochen: "Sammelt noch Wochen",
          tpe: "Temperatur oben fehlt",
          preis: "Kein Preis gemeldet",
          ...GRUND_KURZ,
        }[b.grund] || "Sammelt noch Tage"
      );
    }

    /**
     * Eine Kachel im Rahmen, darunter die Taste, wenn sich etwas eintragen lässt. In der Anordnung
     * (`spurTasten` aus) steht sie allein, weil dort ein eigener Rahmen die Griffe trägt.
     */
    _befundKachel(stelle, name = null, { spurTasten = true, breit = false } = {}) {
      const kachel = this._befundKachelknopf(stelle, name, { spurTasten, breit });
      if (!spurTasten) return kachel;
      const rahmen = this._kachelRahmen(kachel, breit);
      const aktion = this._befundAktion(stelle.b);
      if (aktion) {
        const fuss = knoten("button", "kachel-fuss", aktion.text);
        fuss.type = "button";
        fuss.addEventListener("click", aktion.tun);
        rahmen.appendChild(this._vorgangAn(fuss, stelle.b, name || this._befundTitel(stelle.b)));
      }
      return rahmen;
    }

    _kachelRahmen(kachel, breit = false) {
      const rahmen = knoten("div", `kachel-rahmen${breit ? " breit" : ""}`);
      rahmen.appendChild(kachel);
      return rahmen;
    }

    /** Die große Zahl mit kleiner Einheit; ein Datum oder ein Wort steht eine Stufe kleiner. */
    _befundGrosseZahl(b, klasse = "befund-kachelzahl") {
      const text = this._befundKachelwert(b);
      const a = b.angaben || {};
      const teile = a.ereignis || a.gereinigt_am ? null : text.match(/^([+\-\u2212]?\d[\d.,]*)([\s\u202f]*)(.{0,8})$/);
      const zahl = knoten("span", `${klasse}${teile ? "" : " wort"}`, teile ? "" : text);
      if (teile) zahl.append(teile[1]);
      if (teile && teile[3]) zahl.appendChild(knoten("small", null, teile[2] + teile[3]));
      return zahl;
    }

    /** Der Name auf der Kachel; neben „Erledigt“ genügt „Asche“. */
    _befundKachelname(b) {
      return b.art === "pflege_asche" ? this._t("Asche") : this._befundTitel(b);
    }

    /** Die Kachel selbst; ein Tipp öffnet das Fenster mit den Einzelheiten. */
    _befundKachelknopf(stelle, name, { spurTasten, breit }) {
      const b = stelle.b;
      const leer = this._befundLeer(b);
      const kachel = knoten("button", `befund-kachel${leer ? " leer" : ""}${breit ? " breit" : ""}`);
      kachel.type = "button";
      kachel.dataset.kennwert = this._befundKennung(stelle);
      kachel.dataset.anlage = stelle.anlageId || "";
      const kopf = knoten("span", `befund-kachelkopf${name ? " mit-ort" : ""}`);
      const punkt = knoten("i", `befund-punkt st-${leer ? "offen" : b.status}`);
      punkt.setAttribute("role", "img");
      punkt.setAttribute("aria-label", this._befundStandText(leer ? "offen" : b.status));
      kopf.append(knoten("span", "befund-kachelname", name || this._befundKachelname(b)));
      // Preis und Kosten sind weder auffällig noch unauffällig.
      if (!["strompreis", "heizkosten"].includes(b.art)) kopf.appendChild(punkt);
      kachel.appendChild(kopf);
      if (leer) {
        const fortschritt = b.fortschritt && fortschrittKnoten(b.fortschritt, (text) => this._t(text));
        kachel.appendChild(fortschritt || knoten("span", "befund-kachelgrund", this._befundGrundKurz(b)));
      } else {
        const zeile = knoten("span", "befund-kachelzeile");
        zeile.appendChild(this._befundGrosseZahl(b));
        if (b.art === "laufzeit") zeile.appendChild(knoten("span", "befund-kachelstufe", this._laufbeisatz(b, breit)));
        if (b.art === "heizkosten") zeile.appendChild(knoten("span", "befund-kachelstufe", this._t("heute")));
        if (b.art === "brennstoff" && ((b.angaben || {}).gemessen || {}).veraltet) zeile.appendChild(knoten("span", "befund-kachelstufe", this._t("Messwert veraltet")));
        // Die Zahl zählt auch zu warme Stunden als „am Ziel“; sonst widerspräche ihr der gelbe Punkt.
        const zuWarm = b.art === "raeume" && b.status === "hinweis" && ((b.angaben || {}).anlass || {}).art === "warm";
        if (zuWarm) zeile.appendChild(knoten("span", "befund-kachelstufe", this._t("zu warm")));
        const preisstufe = b.art === "strompreis" && this._spJetzt(b.angaben);
        if (preisstufe) zeile.appendChild(knoten("span", "befund-kachelstufe", this._t(preisstufe[1])));
        kachel.appendChild(zeile);
      }
      // Die Läufe stehen schon da, bevor genug Heiztage für ein Ergebnis zusammen sind.
      const spur = leer ? this._spurLaeufe(b) : this._befundSpur(b);
      if (spur) {
        kachel.appendChild(this._befundSpurKnoten(spur, { taste: kachel, tasten: spurTasten }));
        // Eine breite Kachel hat Platz für den Zeitraum; die Mitte der Achse bleibt dem Fenster.
        if (breit) kachel.appendChild(this._befundAchse({ achse: (spur.achse || []).filter(([lage, , seite]) => seite || lage <= 0 || lage >= 100) }, "span"));
      }
      kachel.addEventListener("click", () => this._befundFensterOeffnen(stelle));
      return kachel;
    }

    /** „Rest 125 h“ neben einem Termin; ohne Termin ist der Rest schon die große Zahl. */
    _pflegerest(b) {
      const { rest_h: rest, notbetrieb, notbetrieb_in_h: bis } = b.angaben || {};
      if (notbetrieb && bis === undefined) return this._t("Notbetrieb möglich");
      if (notbetrieb) return this._tMit("Notbetrieb in etwa {h}\u202fh", { h: this._befundZahl(bis) });
      const mitTermin = b.art.startsWith("pflege_") && b.wert !== null && b.wert !== undefined;
      return mitTermin && rest !== null && rest !== undefined ? this._tMit("Rest {h}\u202fh", { h: this._befundZahl(rest) }) : "";
    }

    _befundStandText(status) {
      return this._t({ unauffaellig: "unauffällig", hinweis: "Hinweis", sammelt: "sammelt" }[status] || "noch ohne Ergebnis");
    }

    /** Kennung eines Kennwerts innerhalb seiner Anlage: Anlagenteil und Art. */
    _befundKennung(stelle) {
      return `${stelle.abschnitt.kennung}|${stelle.b.art}`;
    }

    /**
     * Die Spur, flach und ohne Schrift. Mit `taste` steht sie in der Kachel, und die nimmt die
     * Pfeiltasten an. Im Fenster ist die Spur selbst fokussierbar und heißt `beschriftung`.
     */
    _befundSpurKnoten(spur, { taste = null, tasten = true, beschriftung = "" } = {}) {
      const klein = !!taste;
      const rahmen = knoten(klein ? "span" : "div", `zp-rahmen schmal${klein ? " befund-klein" : ""}`);
      const bahn = knoten(klein ? "span" : "div", "zp-spur");
      const ziele = spur.stuecke.map((teil) => {
        const stueck = knoten("i", `zp-stueck${teil.fehlt ? " fehlt" : ""}`);
        if (teil.ton) stueck.style.setProperty("--zp-ton", teil.ton);
        stueck.style.flex = `${Math.max(teil.gewicht, 0.5)} 1 0px`;
        stueck.dataset.tipp = teil.tipp;
        if (teil.schrift && !klein) {
          rahmen.classList.add("beschriftet");
          stueck.classList.add("befund-stueck");
          stueck.appendChild(knoten("span", "befund-anteil", teil.schrift));
        }
        bahn.appendChild(stueck);
        return [stueck, teil.tipp];
      });
      if (spur.marke !== null && spur.marke !== undefined) {
        const linie = knoten("i", "jetzt-linie");
        linie.style.left = `${Math.max(0, Math.min(100, spur.marke))}%`;
        bahn.appendChild(linie);
      }
      strichAnbringen(bahn, ziele, { taste, tasten, beschriftung });
      rahmen.appendChild(bahn);
      if (klein) rahmen.setAttribute("aria-hidden", "true");
      return rahmen;
    }

    /** Die Beschriftung unter einer Spur; am Rand bündig, dazwischen mittig oder wie angegeben. */
    _befundAchse(spur, tag = "div") {
      const achse = knoten(tag, "befund-achse");
      (spur.achse || []).forEach(([lage, text, seite]) => {
        const marke = knoten("span", seite || (lage <= 0 ? "li" : lage >= 100 ? "re" : ""), text);
        marke.style.left = `${Math.max(0, Math.min(100, lage))}%`;
        achse.appendChild(marke);
      });
      return achse;
    }

    /** Was die Spur eines Kennwerts zeigt: Stücke, Marke und Achse; ohne Bild `null`. */
    _befundSpur(b) {
      const a = b.angaben || {};
      const laeufe = this._spurLaeufe(b);
      if (laeufe) return laeufe;
      if (b.art === "raeume" && a.je_raum) return this._spurRaeume(a.je_raum);
      if (b.art === "naechte" && (a.naechte || []).length) return this._spurNaechte(a.naechte);
      if (b.art === "heizgrenze" && b.wert !== null && b.wert !== undefined) return this._spurHeizgrenze(b);
      if (b.art === "energie" && (a.punkte || []).length) return this._spurEnergie(a.punkte);
      if (b.art === "starts" && b.wert !== null && b.wert !== undefined && a.starts) return this._spurStarts(a.starts);
      if (b.art === "strompreis") return this._spSpur(a);
      if (b.art === "brennstoff") return this._spurVorrat(b);
      if (b.art.startsWith("pflege_")) return this._spurFrist(b);
      if ((a.je_tag || []).length) return this._spurFolge(b);
      return null;
    }

    _spurRaeume(jeRaum) {
      const anteile = raumanteile(jeRaum);
      const stuecke = RAUMKLASSEN.filter(([klasse]) => anteile[klasse] > 0).map(([klasse, text, ton]) => ({
        gewicht: anteile[klasse],
        ton,
        tipp: `${anteile[klasse]}\u202f% ${this._t(text)}`,
        schrift: `${anteile[klasse]}\u202f%`,
      }));
      if (!stuecke.length) return null;
      return { stuecke, achse: [[0, this._t("kälter")], [100, this._t("wärmer")]] };
    }

    _spurNaechte(naechte) {
      const vz = (wert) => (wert > 0 ? "+" : "") + this._befundZahl(wert);
      const teile = abschnitte(naechte);
      const stuecke = teile.map((teil) => {
        const wert = mittel(teil.werte);
        const tag = teil.von === teil.bis ? this._kurzdatum(teil.von) : `${this._kurzdatum(teil.von)}–${this._kurzdatum(teil.bis)}`;
        return {
          gewicht: 1,
          ton: NACHTTON[nachtlage(wert)],
          tipp: this._tMit("{datum}: {wert}\u202fK", { datum: tag, wert: vz(Math.round(wert * 10) / 10) }),
        };
      });
      return { stuecke, achse: this._achseVonBis(naechte, "Raum am Morgen minus Absenkziel") };
    }

    _achseVonBis(reihe, mitte) {
      return [[0, this._kurzdatum(reihe[0][0])], [50, this._t(mitte)], [100, this._kurzdatum(reihe[reihe.length - 1][0])]];
    }

    /** Skala der Außentemperatur: links geheizt, der Strich ist die eingestellte Heizgrenze. */
    _spurHeizgrenze(b) {
      const eingestellt = (b.vergleich || {}).eingestellt;
      const werte = [b.wert, eingestellt].filter((w) => w !== null && w !== undefined);
      const von = Math.min(SKALA[0], Math.floor(Math.min(...werte) - 2));
      const bis = Math.max(SKALA[1], Math.ceil(Math.max(...werte) + 2));
      const lage = (wert) => ((wert - von) / (bis - von)) * 100;
      const mitEinstellung = eingestellt !== null && eingestellt !== undefined;
      // Die Marke trägt ihre Beschriftung zur freien Seite; am anderen Ende steht die Skala.
      const achse = [[0, `${von}\u202f°C`], [100, `${bis}\u202f°C`]];
      if (mitEinstellung) {
        const rechts = lage(eingestellt) >= 50;
        const text = this._tMit("eingestellt {wert}\u202f°C", { wert: this._befundZahl(eingestellt) });
        achse.splice(rechts ? 1 : 0, 1, [lage(eingestellt), text, rechts ? "re" : "li"]);
      }
      return {
        stuecke: [
          { gewicht: lage(b.wert), ton: menge(0.75), tipp: this._tMit("geheizt bis {wert}\u202f°C im Tagesmittel", { wert: this._befundZahl(b.wert) }) },
          { gewicht: 100 - lage(b.wert), ton: AUS, tipp: this._t("nicht geheizt") },
        ],
        marke: mitEinstellung ? lage(eingestellt) : null,
        achse,
      };
    }

    _spurEnergie(punkte) {
      const reihe = klassen(punkte);
      const hoch = Math.max(1, ...reihe.map((k) => k.wert));
      const stuecke = reihe.slice(-STUECKE_MAX).map((k) => ({
        gewicht: 1,
        ton: menge(k.wert / hoch),
        tipp: this._tMit("{von} bis {bis}\u202f°C außen: {kwh}\u202fkWh am Tag", { von: k.unten, bis: k.oben, kwh: this._befundZahl(k.wert) }),
      }));
      const erste = reihe.slice(-STUECKE_MAX)[0];
      return {
        stuecke,
        achse: [[0, `${erste.unten}\u202f°C`], [50, this._t("kWh am Tag nach Außentemperatur")], [100, `${reihe[reihe.length - 1].oben}\u202f°C`]],
      };
    }

    /** Starts je Gradtag in Schreib- und Rechenwochen als zwei Stücke, kräftiger heißt mehr. */
    _spurStarts(v) {
      const hoch = Math.max(v.schreibt || 0, v.haette || 0);
      const stueck = (wert, titel) => ({
        gewicht: Math.max(((wert || 0) / hoch) * 100, 1),
        ton: menge(hoch ? (wert || 0) / hoch : 0),
        tipp: this._tMit(titel, { s: this._befundZahl(wert, 2) }),
      });
      if (!(v.schreibt > 0) && !(v.haette > 0)) return null;
      return {
        stuecke: [
          stueck(v.schreibt, "{s} Starts je Gradtag, Automatik schreibt"),
          stueck(v.haette, "{s} Starts je Gradtag, Automatik rechnet nur"),
        ],
        achse: [[0, this._t("Automatik schreibt")], [100, this._t("rechnet nur")]],
      };
    }

    /** Eine Folge je Tag, zu Abschnitten gefasst: Stunden als Summe, Höchstwerte als Maximum, Messwerte als Mittel. */
    _spurFolge(b) {
      const form = {
        vorlauf: { summe: true, mitte: "Stunden unter Soll", text: "{datum}: {h}\u202fh unter Soll" },
        laufzeit: { summe: true, mitte: "Betriebsstunden", text: "{datum}: {h} Betriebsstunden" },
        abgas: { mitte: "Abgas über dem Bezug nach der Reinigung, in K", text: "{datum}: {wert}\u202fK gegenüber dem Bezug", gegen: "bezug_k" },
        arbeitszahl: { mal: 100, mitte: "Gütegrad in %", text: null },
        kesseltemperatur: { mitte: "Höchste Kesseltemperatur je Heiztag, in °C", text: "{datum}: {wert}\u202f°C" },
        wp_starts: { hoechst: true, mitte: "Starts je Stunde, höchstens je Tag", text: "{datum}: {wert} Starts je Stunde" },
        wp_volumenstrom: { hoechst: true, mitte: "Längste Dauer unter Minimum je Tag, in min", text: "{datum}: {wert}\u202fmin unter Minimum" },
        wp_eheizung: { hoechst: true, mitte: "E-Heizung in 24 Stunden, höchstens je Tag", text: "{datum}: {wert}\u202fh in 24 Stunden" },
      }[b.art];
      if (!form) return null;
      const reihe = b.angaben.je_tag;
      // Wie die Zahl der Kachel zeigt die Spur den Abstand zum Bezug, nicht den Messwert selbst.
      const bezug = form.gegen ? b.angaben[form.gegen] : null;
      const ab = typeof bezug === "number" ? bezug : 0;
      const teile = abschnitte(reihe).map((teil) => {
        const fassen = form.summe ? summe : form.hoechst ? (werte) => Math.max(...werte) : mittel;
        const roh = teil.werte.length ? fassen(teil.werte) : null;
        return { ...teil, wert: roh === null ? null : (roh - ab) * (form.mal || 1) };
      });
      const vorhanden = teile.map((teil) => teil.wert).filter((wert) => wert !== null);
      const abNull = form.summe || form.hoechst;
      const tief = abNull ? 0 : Math.min(...vorhanden);
      const hoch = Math.max(...vorhanden, tief + 1e-9);
      const stuecke = teile.map((teil) => {
        const tag = teil.von === teil.bis ? this._kurzdatum(teil.von) : `${this._kurzdatum(teil.von)}–${this._kurzdatum(teil.bis)}`;
        if (teil.wert === null) return { gewicht: 1, fehlt: true, tipp: this._tMit("{datum}: kein Wert", { datum: tag }) };
        const anteil = abNull ? teil.wert / hoch : 0.15 + (0.85 * (teil.wert - tief)) / (hoch - tief);
        return {
          gewicht: 1,
          ton: menge(anteil),
          tipp: form.text ? this._tMit(form.text, { datum: tag, h: this._befundZahl(teil.wert), wert: vorzeichen(form.gegen && teil.wert > 0) + this._befundZahl(teil.wert) }) : `${tag}: ${this._befundZahl(teil.wert)}\u202f%`,
        };
      });
      // Ohne eingetragene Reinigung bilden die ersten Tage mit Daten den Bezug.
      const mitte = b.art === "abgas" && b.angaben.ohne_reinigungsdatum ? "Abgas über dem Bezug der ersten Tage, in K" : form.mitte;
      return { stuecke, achse: this._achseVonBis(reihe, mitte) };
    }

    /** Frist bis zur nächsten Pflege: gefüllt ist, was seit der letzten noch bleibt. */
    _spurFrist(b) {
      const a = b.angaben || {};
      // Die Ascheaustragung läuft alle paar Tage von selbst; eine Frist gibt es nicht.
      if (a.rest_kg !== undefined) return null;
      if (!a.zuletzt || !(a.datum || a.ueber_jahr)) return null;
      const heute = heuteServer(this._hass);
      const ende = a.datum || tagNach(heute, JAHR_TAGE);
      // Zwei Jahre in einer Frist: Ohne Jahreszahl sähen beide Tage gleich aus.
      const tag = (wert) => (a.datum && a.datum.slice(0, 4) !== a.zuletzt.slice(0, 4) ? this._kalenderdatum(wert) : this._kurzdatum(wert));
      const rest = a.datum ? this._tMit("fällig {datum}", { datum: tag(a.datum) }) : this._tMit("Rest {h}\u202fh", { h: this._befundZahl(a.rest_h) });
      return this._fristSpur(a.zuletzt, ende, heute, b.status === "hinweis", {
        anfang: this._tMit("erledigt {datum}", { datum: tag(a.zuletzt) }),
        ende: rest,
        vergangen: this._tMit("seit {datum} vergangen", { datum: this._kalenderdatum(a.zuletzt) }),
        offen: a.datum ? this._tMit("bis {datum}", { datum: this._kalenderdatum(a.datum) }) : rest,
      });
    }

    /** Vorrat gegen den vollen Bestand oder, mit `voll_seit`, gegen den Stand der letzten Lieferung oder Zählung. */
    _spurVorrat(b) {
      const { bestand, voll, voll_seit: seit, einheit } = b.angaben || {};
      if (!(voll > 0) || !(bestand >= 0)) return null;
      const rest = Math.min(100, (bestand / voll) * 100);
      const stand = this._vorratText(voll, einheit);
      return this._restSpur(rest, b.status === "hinweis", this._vorratText(bestand, einheit), this._tMit(seit ? "{menge} verbraucht" : "{menge} frei", { menge: this._vorratText(Math.max(0, Math.round((voll - bestand) * 100) / 100), einheit) }), [
        this._t("leer"),
        seit ? this._tMit("{menge} am {datum}", { menge: stand, datum: this._kurzdatum(seit) }) : stand,
      ]);
    }

    _fristSpur(von, bis, heute, knapp, texte) {
      const dauer = Math.max(1, tageZwischen(von, bis));
      const vorbei = Math.max(0, Math.min(100, (tageZwischen(von, heute) / dauer) * 100));
      return this._restSpur(100 - vorbei, knapp, texte.offen, texte.vergangen, [texte.ende, texte.anfang]);
    }

    /** Gefüllt ist, was bleibt; links liegt das Ende, rechts der Anfang. */
    _restSpur(rest, knapp, offen, vergangen, [links, rechts]) {
      const stuecke = [];
      if (rest > 0) stuecke.push({ gewicht: rest, ton: knapp ? HINWEIS : GUT, tipp: offen });
      if (rest < 100) stuecke.push({ gewicht: 100 - rest, ton: AUS, tipp: vergangen });
      return { stuecke, achse: [[0, links], [100, rechts]] };
    }
  };
