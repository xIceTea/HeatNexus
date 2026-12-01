/**
 * Zustände lesen: Text, Zahl, Name, und ob etwas läuft.
 *
 * Kein Wissen über die Anlage, nur über `hass.states`. Deshalb eigene Datei –
 * Oberfläche und Lovelace-Karte brauchen dieselben Griffe.
 */

import { OHNE_WERT } from "../ordnung.js";

export const WerteMixin = (Basis) =>
  class extends Basis {
    _zustand(entity) {
      if (this._gelesen) this._gelesen.add(entity);
      return this._hass && this._hass.states ? this._hass.states[entity] : undefined;
    }

    _hatWert(entity) {
      const zustand = this._zustand(entity);
      return !!zustand && !OHNE_WERT.includes(String(zustand.state).toLowerCase());
    }

    _text(entity) {
      const zustand = this._zustand(entity);
      if (!this._hatWert(entity)) return "–";
      const eigen = this._eigenerZustand(entity, zustand.state);
      if (eigen) return eigen;
      if (this._hass.formatEntityState) return this._hass.formatEntityState(zustand);
      const einheit = zustand.attributes.unit_of_measurement;
      return einheit ? `${zustand.state} ${einheit}` : zustand.state;
    }

    /**
     * Der Zustandstext einer eigenen Entität in der Sprache des Panels. `formatEntityState`
     * beschriftet in der Sprache des Nutzers und mischte sonst zwei Sprachen auf einer Seite.
     */
    _eigenerZustand(entity, wert) {
      const eintrag = this._hass.entities && this._hass.entities[entity];
      if (!eintrag || eintrag.platform !== "heatnexus" || !eintrag.translation_key) return null;
      const texte = this._zustaende && this._zustaende[eintrag.translation_key];
      return (texte && texte[wert]) || null;
    }

    /** Derselbe Text ohne seine Einheit, für eine Zeile, die sie nicht führt. */
    _textOhneEinheit(entity) {
      const text = this._text(entity);
      const zustand = this._zustand(entity);
      const einheit = zustand && zustand.attributes.unit_of_measurement;
      if (!einheit || !text.endsWith(einheit)) return text;
      return text.slice(0, -einheit.length).trim();
    }

    _zahl(entity) {
      const zustand = this._zustand(entity);
      if (!this._hatWert(entity)) return null;
      const wert = Number.parseFloat(zustand.state);
      return Number.isNaN(wert) ? null : wert;
    }

    /** Eine Zahl mit dem Dezimalzeichen der Anlagensprache; ohne Wert ein Strich. */
    _zahlText(wert, stellen) {
      const zahl = Number(wert);
      if (wert === null || wert === undefined || wert === "" || !Number.isFinite(zahl)) return "–";
      const text = zahl.toFixed(stellen ?? (Number.isInteger(zahl) ? 0 : 1));
      return this._dezimalpunkt() ? text : text.replace(".", ",");
    }

    /** Ein fertiger Text mit dem Dezimalzeichen der Anlagensprache; Ziffern um ein Komma werden ein Punkt. */
    _dezimal(text) {
      return this._dezimalpunkt() ? String(text).replace(/(\d),(?=\d)/g, "$1.") : text;
    }

    /** Wie `texte.DEZIMALPUNKT` auf dem Server: Englisch schreibt einen Punkt, die übrigen ein Komma. */
    _dezimalpunkt() {
      const hass = this._hass || {};
      const gemeinsam = this._daten && this._daten.sprache;
      const sprache = this._sprache || gemeinsam || (hass.locale && hass.locale.language) || hass.language || "de";
      return String(sprache).toLowerCase().startsWith("en");
    }

    _name(entity) {
      const zustand = this._zustand(entity);
      return (zustand && zustand.attributes.friendly_name) || entity;
    }

    _istAn(entity) {
      const zustand = this._zustand(entity);
      return !!zustand && zustand.state === "on";
    }

    /**
     * Klick öffnet die Detailansicht über `hass-more-info`.
     *
     * Das Ereignis muss den Schattenbaum verlassen – daher `composed`.
     */
    _klickbar(element, entity) {
      if (!entity) return element;
      element.classList.add("klickbar");
      element.setAttribute("role", "button");
      element.setAttribute("tabindex", "0");
      const oeffnen = () => {
        this.dispatchEvent(
          new CustomEvent("hass-more-info", {
            detail: { entityId: entity },
            bubbles: true,
            composed: true,
          })
        );
      };
      element.addEventListener("click", oeffnen);
      element.addEventListener("keydown", (ereignis) => {
        if (ereignis.key === "Enter" || ereignis.key === " ") {
          ereignis.preventDefault();
          oeffnen();
        }
      });
      return element;
    }

    /** Ob eine Pumpe fördert. Manche melden keinen Zustand, sondern ihre Drehzahl. */
    _foerdert(entity) {
      const zahl = this._zahl(entity);
      return zahl !== null ? zahl > 0 : this._istAn(entity);
    }

    /**
     * Kennwertzeile. Ohne `aufbau` wie im Muster: links Anlagenteil, rechts der
     * große Wert und darunter klein, worum es sich handelt.
     */
    _wertzeile(entity, titel, bezeichnung, symbol, ersatzUnterNull, aufbau) {
      const form = aufbau || {};
      const art = form.aufbau || "wert_rechts";
      const ort = form.teil || (art === "kompakt" ? "aus" : "unter_name");
      const zeile = document.createElement("div");
      zeile.className = art === "kompakt" ? "zeile knapp" : "zeile";
      if (symbol) {
        const knoten = this._symbolKnoten(symbol);
        // Ohne Farbe folgt das Symbol dem Text; ein Farbname wird zur Marke.
        if (form.farbe) knoten.style.color = `var(--${form.farbe}-color)`;
        zeile.appendChild(knoten);
      }
      const text = document.createElement("div");
      text.className = "text";
      const oben = document.createElement("div");
      oben.className = "titel";
      const unter = document.createElement("div");
      unter.className = "unter";

      const rechts = document.createElement("div");
      rechts.className = "rechts";
      const wert = document.createElement("div");
      wert.className = "wert";
      const unten = document.createElement("div");
      unten.className = "bezeichnung";

      // Was oben steht, dreht sich mit dem Aufbau: entweder das Anlagenteil
      // und der Datenpunkt klein am Wert, oder umgekehrt.
      let untenText = "";
      if (art === "wert_rechts") {
        oben.textContent = titel;
        untenText = bezeichnung || "";
      } else {
        oben.textContent = bezeichnung || titel;
        if (art !== "kompakt" && ort === "unter_name") unter.textContent = titel;
        if (art !== "kompakt" && ort === "unter_wert") untenText = titel;
      }
      unten.textContent = untenText;
      text.append(oben);
      if (unter.textContent) text.append(unter);
      rechts.append(wert, unten);

      zeile.append(text, rechts);
      this._bindungen.push(() => {
        // Werte, die nur über null etwas bedeuten – die Wärmeanforderung des
        // Pumpen-/Relaismoduls. Liegt keine an, steht dort ein Strich statt
        // einer Zahl. Die Zeile verschwinden zu lassen nähme das Anlagenteil
        // ganz aus der Liste.
        const zahl = ersatzUnterNull ? this._zahl(entity) : null;
        const ohneAnforderung = ersatzUnterNull && !(zahl !== null && zahl > 0);
        const gemessen = form.einheit === false ? this._textOhneEinheit(entity) : this._text(entity);
        wert.textContent = ohneAnforderung ? ersatzUnterNull : gemessen;
        unten.textContent = untenText;
        // Lange Texte („Betriebsbereit") umbrechen statt zu schrumpfen.
        wert.classList.toggle("lang", wert.textContent.length > 8);
      });
      return form.klick === false ? zeile : this._klickbar(zeile, entity);
    }

    /** Ob an dieser Anlage gerade irgendeine Pumpe fördert. */
    _foerdertEtwas(anlage) {
      return (anlage.schema_pumpen || []).some((eintrag) => this._foerdert(eintrag.entity));
    }
  };
