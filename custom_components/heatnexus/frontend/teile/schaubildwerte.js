/**
 * Die Zahlen im Schaubild und der Füllstand am Kessel. Unter dem Bild trägt jede Reihe
 * des Strangs eine Leiste mit einer Spalte je Anlagenteil. Eingebunden unter
 * `teile/schaubild.js`, damit Oberfläche und Karte beides haben.
 */

import { WERTEGROESSEN } from "../ordnung.js";
import { MODUL, teilAn } from "./strang.js";
import { KEIN_WERT, mitBindestrich } from "./werte.js";

// Schmaler steht ein Anlagenteil, rücken seine Zahlen bei „Automatisch“ unter das Bild.
const UNTER_AB = 100;
// Das bisherige Maß der Oberfläche; es gilt, wo es keine Darstellung gibt.
const FAKTOR_STANDARD = 1.25;
// Eine Kennung ohne Eintrag in der Registry; darunter schreibt `formatEntityState` das Attribut wie einen Sensor.
const FUEHLER = "sensor.heatnexus_raumtemperatur_vom_thermostat";

let bilder = 0;
/** Je Einbau eine eigene Kennung für die Beschneidung; dasselbe Bild steht mehrfach auf der Seite. */
const eigeneKennung = (bild) => {
  bilder += 1;
  return bild.replace(/(id="|url\(#)(vorrat-[^")]+)/g, `$1$2-${bilder}`);
};

export const SchaubildWerteMixin = (Basis) =>
  class extends Basis {
    /** Schriftmaß der Wertmarken nach der Darstellung. */
    _werteFaktor() {
      if (typeof this._stilwahl !== "function") return FAKTOR_STANDARD;
      const stufe = WERTEGROESSEN.find((eintrag) => eintrag.schluessel === this._stilwahl("werte_groesse"));
      return stufe ? stufe.faktor : FAKTOR_STANDARD;
    }

    /** Ob die Zahlen unter dem Bild stehen; maßgeblich ist die tatsächliche Breite eines Anlagenteils. */
    _werteUnter(massstab) {
      if (typeof this._stilwahl !== "function") return false;
      const lage = this._stilwahl("werte_lage");
      return lage === "unter" || (lage === "automatisch" && MODUL * massstab < UNTER_AB);
    }

    /** Ob der Puffer drei Temperaturen zeigt; ohne Darstellung bleibt es bei zwei. */
    _pufferDrei() {
      return typeof this._stilwahl === "function" && this._stilwahl("puffer_werte") === "drei";
    }

    /** Alle Zahlen eines Bildes: die Messwerte, auf Wunsch die Puffermitte, der Befüllgrad des Behälters. */
    _zahlwerte(anlage) {
      const werte = anlage.schema_werte || [];
      const gezeigt = new Set(werte.map((eintrag) => eintrag.entity));
      const mitte = this._pufferDrei()
        ? (anlage.schema_werte_mitte || []).filter((eintrag) => !gezeigt.has(eintrag.entity))
        : [];
      const fuellgrad = (anlage.schema_vorrat || [])
        .filter((eintrag) => eintrag.art === "fuellgrad")
        .map((eintrag) => ({ ...eintrag, name: this._t("Vorratsbehälter"), fuellgrad: true }));
      return [...werte, ...mitte, ...fuellgrad];
    }

    /** Ohne Wert keine Zahl; der Befüllgrad bleibt auch bei 0 % weg. */
    _wertDa(eintrag) {
      if (eintrag.attribut) return this._attributwert(eintrag) !== null;
      if (!this._hatWert(eintrag.entity)) return false;
      return !eintrag.fuellgrad || (this._zahl(eintrag.entity) || 0) > 0;
    }

    /** Die Raumtemperatur vom Thermostat: eine Zahl aus seinen Attributen, ohne sie `null`. */
    _attributwert(eintrag) {
      const zustand = this._zustand(eintrag.entity);
      const wert = zustand && zustand.attributes ? zustand.attributes[eintrag.attribut] : null;
      return wert === null || wert === undefined || !Number.isFinite(Number(wert)) ? null : Number(wert);
    }

    /**
     * Das Attribut des Thermostats, geschrieben wie ein Temperaturfühler daneben. Stellen wie
     * `ClimateEntity.precision` ab Werk: Zehntel in °C, ganze Grad in °F.
     */
    _markentext(eintrag) {
      if (!eintrag.attribut) return this._text(eintrag.entity);
      const wert = this._attributwert(eintrag);
      if (wert === null) return KEIN_WERT;
      const einheit = ((this._hass.config && this._hass.config.unit_system) || {}).temperature || "°C";
      const attributes = { unit_of_measurement: einheit, device_class: "temperature", state_class: "measurement" };
      const fuehler = { entity_id: FUEHLER, state: wert.toFixed(einheit === "°C" ? 1 : 0), attributes };
      const text = this._zahlZustand(FUEHLER, fuehler);
      const roh = this._hass.formatEntityState ? this._hass.formatEntityState(fuehler) : `${fuehler.state}\u202f${einheit}`;
      return this._anzeigetext(fuehler, text || roh);
    }

    /** Die Zahlen an den Anlagenteilen einer Reihe. */
    _werteDerReihe(anlage, erstes, anzahl) {
      const breite = Number(anlage.schema_breite) || 0;
      return this._zahlwerte(anlage).filter((eintrag) => {
        const teil = teilAn(eintrag.left, breite);
        return teil >= erstes && teil < erstes + anzahl;
      });
    }

    /** Die Werte je Wärmequelle mit mehr als einer Zahl, in der Reihenfolge Temperatur, Vorlauf, Rücklauf. */
    _quellengruppen(werte) {
      const gruppen = new Map();
      werte.filter((eintrag) => eintrag.quelle).forEach((eintrag) => {
        if (!gruppen.has(eintrag.left)) gruppen.set(eintrag.left, []);
        gruppen.get(eintrag.left).push(eintrag);
      });
      return [...gruppen.values()].filter((gruppe) => gruppe.length > 1);
    }

    /** Der Tooltip der Hauptmarke einer Quelle: jeder ihrer Werte mit Namen. */
    _quellentitel(gruppe) {
      return gruppe
        .filter((eintrag) => this._wertDa(eintrag))
        .map((eintrag) => `${eintrag.beschriftung || eintrag.name || ""} ${this._markentext(eintrag)}`.trim())
        .join(", ");
    }

    /** Die Zahlen als Marken auf der Fläche `huelle`. Am Handy zeigt eine Quelle nur ihre erste Marke mit Wert. */
    _wertmarken(huelle, anlage, werte = this._zahlwerte(anlage)) {
      const quellen = this._quellengruppen(werte);
      werte.forEach((eintrag) => {
        const marke = document.createElement("div");
        marke.className = eintrag.fuellgrad ? "marke-wert fuellgrad" : "marke-wert";
        const gruppe = quellen.find((werteDerQuelle) => werteDerQuelle.includes(eintrag));
        marke.style.left = eintrag.left;
        marke.style.top = eintrag.top;
        // Im Bild steht beim Behälter nur die Zahl; der Name erscheint beim Überfahren.
        if (eintrag.fuellgrad) marke.title = eintrag.name;
        huelle.appendChild(this._klickbar(marke, eintrag.entity));
        this._bindungen.push(() => {
          const haupt = gruppe && gruppe.find((werteDerQuelle) => this._wertDa(werteDerQuelle)) === eintrag;
          if (gruppe) {
            marke.classList.toggle("quelle-haupt", haupt);
            marke.classList.toggle("quelle-neben", !haupt);
            marke.title = "";
          }
          // Ohne Wert keine Marke: Ein „–" mitten im Heizkörper sah aus wie ein
          // Symbol und nicht wie ein fehlender Messwert.
          const da = this._wertDa(eintrag);
          marke.hidden = !da;
          marke.textContent = "";
          if (!da) return;
          // Am Heizkreis stehen zwei ähnliche Temperaturen übereinander; erst
          // die Beschriftung sagt, welche der Vorlauf ist und welche der Raum.
          if (eintrag.beschriftung) {
            const name = document.createElement("span");
            name.className = "marke-name";
            name.textContent = eintrag.beschriftung;
            marke.append(name, " ");
          }
          marke.append(this._markentext(eintrag));
          // Neben der Zeichnung ist klar, wozu die Zahl gehört; ein Vorleser braucht den Namen dazu.
          marke.setAttribute("aria-label", `${eintrag.name || eintrag.beschriftung || ""} ${this._markentext(eintrag)}`.trim());
          if (haupt) marke.title = this._quellentitel(gruppe);
        });
      });
    }

    /** Die Leiste unter einer Reihe: je Anlagenteil eine Spalte, darin jede Zahl mit ihrem Namen. */
    _wertleiste(anlage, [erstes, anzahl]) {
      const leiste = document.createElement("div");
      leiste.className = "wertleiste";
      leiste.style.setProperty("--hn-schrift", String(this._schriftmass()));
      leiste.style.gridTemplateColumns = `repeat(${anzahl}, minmax(0, 1fr))`;
      const spalten = [];
      for (let nr = 0; nr < anzahl; nr += 1) spalten.push(leiste.appendChild(document.createElement("div")));
      const breite = Number(anlage.schema_breite) || 0;
      this._zahlwerte(anlage).forEach((eintrag) => {
        const spalte = spalten[teilAn(eintrag.left, breite) - erstes];
        if (!spalte) return;
        const zeile = document.createElement("div");
        zeile.className = "leiste-wert";
        const name = document.createElement("span");
        name.className = "leiste-name";
        name.textContent = eintrag.name || eintrag.beschriftung || "";
        const zahl = document.createElement("span");
        zahl.className = "leiste-zahl";
        zeile.append(name, zahl);
        spalte.appendChild(this._klickbar(zeile, eintrag.entity));
        this._bindungen.push(() => {
          const da = this._wertDa(eintrag);
          zeile.hidden = !da;
          zahl.textContent = da ? this._markentext(eintrag) : "";
        });
      });
      return leiste;
    }

    /** Der Behälter steht so hoch wie gemeldet; ohne Befüllgrad bis zur festen Höhe der Zeichnung. */
    _fuellenNachAnteil(flaeche, eintrag) {
      const prozent = this._hatWert(eintrag.entity) ? this._zahl(eintrag.entity) || 0 : 0;
      const oben = prozent > 0 ? `${100 - Math.min(100, prozent)}%` : eintrag.fest;
      flaeche.dataset.stufe = "anteil";
      flaeche.hidden = false;
      flaeche.style.setProperty("--hn-leer", oben);
      flaeche.title = prozent > 0 ? `${this._t("Vorratsbehälter")} – ${mitBindestrich(this._text(eintrag.entity))}` : eintrag.titel;
    }

    /** Die Körnung füllt den Behälter bis zur Stufe; ein Fehler zeigt ihn leer mit orangem Umriss und „!“. */
    _vorratsbehaelter(huelle, anlage) {
      (anlage.schema_vorrat || [])
        .filter((eintrag) => eintrag.art === "behaelter")
        .forEach((eintrag) => {
          const flaeche = document.createElement("div");
          flaeche.className = "vorrat";
          Object.assign(flaeche.style, { left: eintrag.left, top: eintrag.top, width: eintrag.breite, height: eintrag.hoehe });
          // Dasselbe Bild zweimal: einmal beschnittene Körnung, einmal der Umriss für den Fehler.
          ["koerner", "umriss"].forEach((ebene) => {
            const teil = document.createElement("div");
            teil.className = ebene;
            teil.setAttribute("aria-hidden", "true");
            teil.innerHTML = eigeneKennung(eintrag.bild || "");
            flaeche.appendChild(teil);
          });
          huelle.appendChild(this._klickbar(flaeche, eintrag.entity));
          // Die Texte der Stufen tragen am Gerät mitunter ein Leerzeichen am Ende.
          const stufen = Object.fromEntries(Object.entries(eintrag.stufen || {}).map(([text, stufe]) => [text.trim(), stufe]));
          this._bindungen.push(() => {
            if (eintrag.anteil) {
              this._fuellenNachAnteil(flaeche, eintrag);
              return;
            }
            const zustand = this._zustand(eintrag.entity);
            const stufe = (zustand && stufen[String(zustand.state).trim()]) || "";
            flaeche.dataset.stufe = stufe;
            flaeche.hidden = !stufe;
            flaeche.title = `${eintrag.titel} – ${mitBindestrich(this._text(eintrag.entity))}`;
          });
        });
    }
  };
