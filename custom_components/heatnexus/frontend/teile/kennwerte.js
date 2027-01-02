/**
 * Reiter „Automatik“: die Kennwerte als Kacheln mit Skala.
 *
 * Jede Kachel nennt ihre Zahlen mit Beschriftung und zeigt auf einer Skala,
 * wo die Schaltpunkte liegen. Teil der Oberfläche `heatnexus-panel.js`; als Mixin.
 */

import { VERALTET_STUNDEN, kelvin, zahl } from "./automatik.js";
import { tagMonatIn, zeitzone } from "./zeit.js";
import { KEIN_WERT, wertZeigen } from "./werte.js";

// Was die adaptive Heizkurve je Raum meldet; ein Eingriff folgt daraus nicht.
const KURVE_HINWEISE = {
  nicht_warm: "{raum} fordert an und wird nicht warm. Heizkörper oder Ventil prüfen.",
  kalt_ohne_anforderung: "{raum} ist kalt und fordert nichts an. Thermostat prüfen.",
  stoerung: "Mindestens drei Viertel der Räume fordern Wärme an und werden nicht warm. Heizkreis prüfen.",
};
// Warum das Nachspiel keinen Tag zählte; nach einer abgelaufenen Woche nennt die Kachel nichts.
const KURVE_GRUENDE = {
  rekorder: "Nicht vorberechnet: kein Rekorder.",
  betriebsart: "Nicht vorberechnet: Betriebsart des Heizkreises fehlt im Verlauf.",
  frist: "Nicht vorberechnet: Verlauf nicht innerhalb von 60\u202fs gelesen.",
  fehler: "Nicht vorberechnet: Verlauf nicht lesbar.",
  keine_werte: "Nicht vorberechnet: zu wenige Werte der Räume im Rekorder.",
};
const KURVE_HILFE =
  "Die Automatik verschiebt den Raumsollwert des Heizkreises in Schritten von 0,5\u202fK nach dem Bedarf der Raumthermostate. Sie senkt, solange alle Räume ihr Ziel halten und wenig anfordern. Fordert ein Raum voll an und bleibt kalt, hebt sie wieder. Über das Programm hebt sie nie.";

/** Lage eines Werts auf einer Skala in Prozent, an den Rändern begrenzt. */
export function skalaProzent(wert, von, bis) {
  if (wert === null || wert === undefined || Number.isNaN(Number(wert)) || bis <= von) return null;
  const anteil = ((Number(wert) - von) / (bis - von)) * 100;
  return Math.round(Math.max(0, Math.min(100, anteil)) * 10) / 10;
}

/** Bereich der Außentemperatur-Skala: um die Heizgrenze der Steuerung, sonst 5 bis 25 Grad. */
export function aussenBereich(grenze) {
  if (grenze === null || grenze === undefined || Number.isNaN(Number(grenze))) return [5, 25];
  return [Number(grenze) - 12, Number(grenze) + 8];
}

/** Schaltpunkt für die Achse: ganze Grad ohne Nachkommastelle, sonst mit einer. */
export function schaltpunkt(wert) {
  const gerundet = Math.round(Number(wert) * 10) / 10;
  return zahl(gerundet, Number.isInteger(gerundet) ? 0 : 1);
}

function knoten(tag, klasse = "", text = null) {
  const element = document.createElement(tag);
  if (klasse) element.className = klasse;
  if (text !== null) element.textContent = text;
  return element;
}

function vorhanden(wert) {
  return wert !== null && wert !== undefined && !Number.isNaN(Number(wert));
}

/** Ein Raum, den die Automatik nicht mitrechnet: Sein Fühler fehlt oder hängt. */
const ohneWert = (raum) => raum.veraltet || !vorhanden(raum.wert);

export const KennwerteMixin = (Basis) =>
  class extends Basis {
    _automatikKennwerte(kreis) {
      const raster = knoten("div", "automatik-werte");
      raster.append(
        ...[
          this._kachelAussen(kreis),
          this._kachelSonne(kreis),
          this._kachelRaeume(kreis),
          this._kachelHeizkurve(kreis),
          this._befundKompakt(kreis),
        ].filter(Boolean)
      );
      return raster;
    }

    /** Eine Kachel: Titel, große Zahl mit Beisatz, Skala oder Liste, Fußzeilen. */
    _kachel(art, titel, zahl, beisatz, inhalt, fuss = []) {
      const kachel = knoten("div", `automatik-wert ${art}`);
      kachel.appendChild(knoten("div", "titel", this._t(titel)));
      const reihe = knoten("div", "werte");
      const wert = knoten("div", "zahl");
      wertZeigen(wert, zahl);
      reihe.appendChild(wert);
      if (beisatz) reihe.appendChild(knoten("div", "neben", beisatz));
      kachel.appendChild(reihe);
      if (inhalt) kachel.appendChild(inhalt);
      kachel.append(...fuss.filter(Boolean));
      return kachel;
    }

    /** Die große Zahl öffnet ihre Entität; ein Vorleser nennt den Titel der Kachel dazu. */
    _zahlKlickbar(kachel, titel, entity) {
      const zahl = this._klickbar(kachel.querySelector(".zahl"), entity);
      if (entity) zahl.setAttribute("aria-label", `${this._t(titel)}: ${zahl.textContent}`);
    }

    /** Zonen als Flächen, Marken als Linien, Werte als Punkt oder Strich. */
    _skala({ von, bis, zonen = [], marken = [], punkte = [], achse = [], wertText = null }) {
      const rahmen = knoten("div", "automatik-skala");
      const bahn = knoten("div", "bahn");
      zonen.forEach(([anfang, ende, klasse]) => {
        const links = skalaProzent(anfang, von, bis);
        const rechts = skalaProzent(ende, von, bis);
        if (links === null || rechts === null || rechts <= links) return;
        const zone = knoten("div", `zone ${klasse}`);
        zone.style.left = `${links}%`;
        zone.style.width = `${rechts - links}%`;
        bahn.appendChild(zone);
      });
      [...marken.map((m) => [...m, "marke"]), ...punkte.map((p) => [...p, "punkt"])].forEach(
        ([wert, klasse, titel, form]) => {
          const lage = skalaProzent(wert, von, bis);
          if (lage === null) return;
          const zeichen = knoten("div", `${form} ${klasse}`);
          zeichen.style.left = `${lage}%`;
          if (titel) zeichen.title = titel;
          bahn.appendChild(zeichen);
          if (form === "punkt" && wertText) {
            const text = knoten("div", "punkt-wert", wertText);
            text.style.left = `${lage}%`;
            // Am Rand der Skala bleibt der Text in der Karte, in der Mitte steht er über dem Punkt.
            text.style.transform = `translateX(-${lage}%)`;
            bahn.appendChild(text);
          }
        }
      );
      const beschriftung = knoten("div", "achse");
      achse.forEach((eintrag) => {
        const [text, klasse] = Array.isArray(eintrag) ? eintrag : [eintrag, ""];
        beschriftung.appendChild(knoten("span", klasse, text));
      });
      rahmen.append(bahn, beschriftung);
      return rahmen;
    }

    _kachelAussen(kreis) {
      const k = kreis.kennwerte || {};
      const steuerung = vorhanden(k.grenze_steuerung) ? Number(k.grenze_steuerung) : null;
      const bezug = steuerung ?? (vorhanden(k.heizgrenze) ? Number(k.heizgrenze) : null);
      const hysterese = vorhanden(k.hysterese) ? Number(k.hysterese) : 1;
      const [von, bis] = aussenBereich(bezug);
      const eigene = vorhanden(k.heizgrenze) && steuerung !== null && Math.abs(k.heizgrenze - steuerung) >= 0.05;
      const skala = this._skala({
        von,
        bis,
        zonen:
          bezug === null
            ? []
            : [
                [von, bezug - hysterese, "heizt"],
                [bezug - hysterese, bezug + hysterese, "hysterese"],
                [bezug + hysterese, bis, "aus"],
              ],
        marken: eigene ? [[k.heizgrenze, "automatik", this._t("Grenze der Automatik")]] : [],
        punkte: [
          [k.at_gedaempft, "gedaempft", this._t("gedämpft (Automatik)")],
          [k.at, "jetzt", this._t("jetzt")],
        ],
        achse:
          bezug === null
            ? []
            : [
                this._tMit("Heizt unter {ein}\u202f°C", { ein: schaltpunkt(bezug - hysterese) }),
                this._tMit("Aus über {aus}\u202f°C", { aus: schaltpunkt(bezug + hysterese) }),
              ],
      });
      const fuss = [];
      if (steuerung === null) fuss.push(knoten("div", "fuss", this._t("Heizgrenze der Steuerung nicht lesbar – es gilt 17\u202f°C.")));
      else if (eigene) {
        fuss.push(knoten("div", "fuss", this._tMit("Automatik: {grenze}\u202f°C, {versatz} zur Steuerung", { grenze: zahl(k.heizgrenze), versatz: kelvin(k.versatz) })));
      }
      const kachel = this._kachel(
        "aussentemperatur",
        "Außentemperatur",
        vorhanden(k.at) ? this._dezimal(`${zahl(k.at)}\u202f°C`) : KEIN_WERT,
        vorhanden(k.at_gedaempft) ? this._tMit("gedämpft {wert}\u202f°C", { wert: zahl(k.at_gedaempft) }) : "",
        skala,
        fuss
      );
      const hinweis = "Die gedämpfte Außentemperatur entscheidet über nur Warmwasser. Die Steuerung rechnet mit der aktuellen Außentemperatur.";
      kachel.querySelector(".titel").appendChild(this._fragezeichen("Außentemperatur", hinweis));
      this._zahlKlickbar(kachel, "Außentemperatur", (kreis.entitaeten || {}).aussen);
      const neben = kachel.querySelector(".neben");
      if (neben) this._klickbar(neben, (kreis.entitaeten || {}).gedaempft);
      return kachel;
    }

    /** Zwischen Sonnenuntergang und -aufgang „Nacht“, sonst der Zustand der Wetter-Entität. */
    _sonneJetzt(kreis) {
      const k = kreis.kennwerte || {};
      const auf = k.sonnenaufgang ? Date.parse(k.sonnenaufgang) : NaN;
      const unter = k.sonnenuntergang ? Date.parse(k.sonnenuntergang) : NaN;
      const jetzt = Date.now();
      if (!Number.isNaN(auf) && !Number.isNaN(unter) && (jetzt < auf || jetzt >= unter)) return this._t("Nacht");
      const wetter = (kreis.konfig || {}).wetter;
      if (!wetter || !this._hatWert(wetter)) return null;
      // Home Assistant beschriftet in der Sprache des Nutzers; bei anderer Sprache des Panels gelten dessen Wörter.
      const worte = /^weather\./.test(wetter) && this._fremdeSprache() ? this._wetterworte(this._panelSprache()) : null;
      const wort = worte && worte[this._zustand(wetter).state];
      return wort || this._text(wetter);
    }

    _kachelSonne(kreis) {
      const k = kreis.kennwerte || {};
      const w = kreis.werte || {};
      const schwelle = vorhanden(k.sonne_schwelle) ? k.sonne_schwelle : w.sonnenquote;
      let vorrang = "";
      if (k.vorrang) {
        vorrang = k.vorrang.laeuft
          ? this._t("Fremdwärmequelle liefert")
          : this._tMit("Fremdwärme {stunden}\u202fh", { stunden: zahl((k.vorrang.minuten || 0) / 60) });
      }
      const skala = this._skala({
        von: 0,
        bis: 100,
        zonen: vorhanden(k.sonnenquote) ? [[0, k.sonnenquote, "sonne"]] : [],
        marken: [
          [schwelle, "schwelle", this._t("Sonnentag ab")],
          ...(vorhanden(k.stark_quote) ? [[k.stark_quote, "stark", this._tMit("sehr sonnig ab {stark}\u202f%", { stark: zahl(k.stark_quote, 0) })]] : []),
        ],
        achse: [this._tMit("Sonnentag ab {ab}\u202f%", { ab: zahl(schwelle, 0) }), [vorrang, vorrang ? "vorrang-zeile" : ""]],
      });
      const aus = w.sonnentag === false ? knoten("div", "fuss", this._t("Sonnentag ausgeschaltet")) : null;
      const jetzt = this._sonneJetzt(kreis);
      const beisatz = jetzt ? this._tMit("Jetzt: {wetter}", { wetter: jetzt }) : this._t("Sonnenquote");
      const kachel = this._kachel("sonne", "Sonne heute", vorhanden(k.sonnenquote) ? `${zahl(k.sonnenquote, 0)}\u202f%` : KEIN_WERT, beisatz, skala, [aus]);
      this._zahlKlickbar(kachel, "Sonne heute", (kreis.entitaeten || {}).sonnenquote);
      if (jetzt) this._klickbar(kachel.querySelector(".neben"), (kreis.konfig || {}).wetter);
      const vorrangZeile = kachel.querySelector(".vorrang-zeile");
      if (vorrangZeile && k.vorrang) this._klickbar(vorrangZeile, k.vorrang.entity);
      return kachel;
    }

    /**
     * Skala um das Ziel mit den Zonen aus den Einstellungen; mit mehreren Räumen
     * oder eigenen Zielen darunter eine Zeile je Raum.
     */
    _kachelRaeume(kreis) {
      const k = kreis.kennwerte || {};
      const raeume = k.raeume || [];
      const minimum = k.raum_art === "minimum";
      const beisatz = this._dezimal(`${minimum ? this._t("kältester Raum") : "Ø"} ${zahl(k.raum)}\u202f°C`);
      const rk = vorhanden(k.rueckkehr_k) ? Number(k.rueckkehr_k) : 1;
      const sonnig = vorhanden(k.sonne_raum_k) ? Number(k.sonne_raum_k) : 0.5;
      const stark = vorhanden(k.stark_k) ? Number(k.stark_k) : null;
      // Außerhalb von ±2 K sitzt der Punkt am Rand; nur dann nennt ein Pfeil den Wert.
      const ab = vorhanden(k.abweichung) ? Number(k.abweichung) : null;
      let wertText = null;
      if (ab !== null && ab < -2) wertText = `‹ ${this._dezimal(kelvin(ab))}`;
      if (ab !== null && ab > 2) wertText = `${this._dezimal(kelvin(ab))} ›`;
      const skala = this._skala({
        von: -2,
        bis: 2,
        zonen: [
          [-2, -rk, "kalt"],
          [-rk, -sonnig, "neutral"],
          [-sonnig, 0, "moeglich"],
          [0, 2, "ueber"],
        ],
        wertText,
        marken: [
          [0, "ziel", this._t("Ziel")],
          [-sonnig, "schwelle", this._t("Sonnentag möglich ab")],
          ...(stark !== null ? [[stark, "stark", this._t("sehr sonnig ab")]] : []),
        ],
        punkte: [[k.abweichung, "raum", this._t("Räume")]],
        achse: [
          this._tMit("Zurück unter {wert}", { wert: kelvin(-rk) }),
          this._t("Ziel"),
          stark !== null ? this._tMit("Sehr sonnig ab {wert}", { wert: kelvin(stark) }) : "+2\u202fK",
        ],
      });
      const fuss = [];
      if (raeume.length > 1 || k.eigene_ziele || raeume.some(ohneWert)) fuss.push(this._raumliste(raeume), ...this._raumhinweise(raeume));
      else if (vorhanden(k.soll)) fuss.push(knoten("div", "fuss", this._tMit("Bezug: Sollwert des Heizkreises {soll}\u202f°C", { soll: zahl(k.soll) })));
      else fuss.push(knoten("div", "fuss", this._t("Ohne Programm in der Betriebswahl fehlt der Sollwert, an dem die Räume gemessen werden.")));
      return this._raumKlickbar(kreis, this._kachel("raum", "Räume zum Ziel", this._dezimal(kelvin(k.abweichung)), beisatz, skala, fuss));
    }

    /** Adaptive Heizkurve: Verschiebung bis zur Grenze, Begründung, führender Raum und Hinweise. */
    _kachelHeizkurve(kreis) {
      const h = kreis.heizkurve;
      if (!h || !h.aktiv) return null;
      const grenze = vorhanden(h.grenze_k) ? Number(h.grenze_k) : -2;
      const skala = this._skala({
        von: -2,
        bis: 0,
        zonen: [[grenze, 0, "moeglich"]],
        marken: vorhanden(h.boden) ? [[h.boden, "schwelle", this._t("Untergrenze")]] : [],
        punkte: [[h.verschiebung, "raum", this._t("Heizkurve")]],
        achse: [this._dezimal(kelvin(-2)), this._t("Programm")],
      });
      const fuss = [];
      if (h.begruendung) fuss.push(knoten("div", "fuss", h.begruendung));
      if (h.fuehrend) {
        fuss.push(knoten("div", "fuss", this._tMit("Führend: {raum} ({anteil}\u202f%)", { raum: h.fuehrend, anteil: zahl(h.fuehrend_anteil, 0) })));
      }
      // Was das Schreiben aufhält: Modus, eine Woche der Messung, sonst die Tage ohne Verlauf.
      if ((kreis.konfig || {}).modus !== "schalten") fuss.push(knoten("div", "fuss", this._t("Nur berechnet. Erst im Modus „Automatisch“ stellt die Automatik die Heizkurve selbst.")));
      else if (kreis.messblock === "haette") fuss.push(knoten("div", "fuss", this._t("Rechnet nur in dieser Woche der Messung.")));
      else if (!h.schreibt && h.schreibt_ab) {
        const datum = tagMonatIn(h.schreibt_ab, zeitzone(this._hass), this._hass, this._panelSprache());
        const vorlage = (h.vorlauf || {}).tage ? "Aus dem Verlauf vorberechnet, greift ab {datum} ein" : "Rechnet noch, greift ab {datum} ein";
        fuss.push(knoten("div", "fuss", this._tMit(vorlage, { datum })));
        const grund = KURVE_GRUENDE[(h.vorlauf || {}).grund];
        if (grund && !(h.vorlauf || {}).tage) fuss.push(knoten("div", "fuss", this._t(grund)));
      }
      (h.hinweise || []).forEach((hinweis) => {
        const vorlage = KURVE_HINWEISE[hinweis.art];
        if (vorlage) fuss.push(knoten("div", "fuss", this._tMit(vorlage, { raum: hinweis.raum || "" })));
      });
      const beisatz = this._t("Verschiebung des Raumsollwerts");
      const kachel = this._kachel("heizkurve", "Adaptive Heizkurve", this._dezimal(kelvin(h.verschiebung)), beisatz, skala, fuss);
      kachel.querySelector(".titel").appendChild(this._fragezeichen("Adaptive Heizkurve", KURVE_HILFE));
      return kachel;
    }

    /** Eine Zeile je Raum: Name, Ist → Ziel, ob er heizt. */
    _raumliste(raeume) {
      const liste = knoten("div", "raeume");
      raeume.forEach((raum) => {
        const zeile = knoten("div", raum.veraltet ? "raum veraltet" : "raum");
        zeile.appendChild(knoten("span", "name", raum.name));
        const wert = knoten("span", "wert");
        if (!vorhanden(raum.wert)) wert.textContent = KEIN_WERT;
        else if (raum.veraltet) wert.textContent = this._tMit("{wert}\u202f°C – veraltet", { wert: zahl(raum.wert) });
        else {
          const ziel = raum.ziel === null || raum.ziel === undefined ? "" : ` → ${zahl(raum.ziel)}`;
          wert.textContent = this._dezimal(`${zahl(raum.wert)}${ziel}\u202f°C`);
          if (raum.heizt) wert.appendChild(knoten("span", "heizt", ` · ${this._t("heizt")}`));
          if (raum.aus) wert.appendChild(knoten("span", "aus", ` · ${this._t("aus")}`));
        }
        zeile.appendChild(wert);
        liste.appendChild(zeile);
      });
      return liste;
    }

    /** Je Raum ohne brauchbaren Wert, was an seinem Fühler nicht stimmt. */
    _raumhinweise(raeume) {
      return raeume.filter(ohneWert).map((raum) => {
        const satz = vorhanden(raum.wert)
          ? "{raum}: seit über {stunden} Stunden derselbe Wert. Batterie und Funk des Fühlers prüfen."
          : "{raum}: Fühler nicht verfügbar. Batterie und Funk des Fühlers prüfen.";
        return knoten("div", "fuss", this._tMit(satz, { raum: raum.name, stunden: VERALTET_STUNDEN }));
      });
    }

    /** Die Abweichung öffnet die Entität der Automatik, jeder Raum seine eigene. */
    _raumKlickbar(kreis, kachel) {
      this._zahlKlickbar(kachel, "Räume zum Ziel", (kreis.entitaeten || {}).abweichung);
      const raeume = (kreis.kennwerte || {}).raeume || [];
      kachel.querySelectorAll(".raeume .raum").forEach((zeile, i) => this._klickbar(zeile, (raeume[i] || {}).entity_id));
      return kachel;
    }
  };
