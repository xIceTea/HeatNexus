/**
 * Karte „Im Blick“ der Übersicht: Kennwerte aus Auswertung und Wartung, die der Nutzer dort sehen will.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Wahl gilt je Nutzer und
 * je Anlage und liegt bei den Einstellungen der Oberfläche; ohne eigene Wahl gilt eine Vorgabe.
 */

import { IM_BLICK_ANLAGEN, IM_BLICK_MAX } from "../ordnung.js";

const ALLE_GRUPPEN = ["heizkreis", "kessel", "waermepumpe", "pflege", "brennstoff"];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const BefundBlickMixin = (Basis) =>
  class extends Basis {
    /** Alle Kennwerte einer Anlage, wie Auswertung und Wartung sie zeigen. */
    _imBlickStellen(anlage) {
      return this._befundGruppenVon(anlage, ALLE_GRUPPEN).flatMap((gruppe) => gruppe.stellen);
    }

    /** Ohne eigene Wahl: der Vorrat, die nächste fällige Pflege und jeder Kennwert mit Hinweis. */
    _imBlickVorgabe(stellen) {
      const mitFrist = stellen.filter((s) => s.b.art.startsWith("pflege_") && s.b.wert !== null && s.b.wert !== undefined);
      const naechste = [...mitFrist].sort((a, b) => a.b.wert - b.b.wert)[0];
      const gewaehlt = [
        stellen.find((s) => s.b.art === "brennstoff"),
        naechste,
        ...stellen.filter((s) => s.b.status === "hinweis" && !this._befundLeer(s.b)),
      ].filter(Boolean);
      return [...new Set(gewaehlt.map((s) => this._befundKennung(s)))].slice(0, IM_BLICK_MAX);
    }

    /** Die Kennungen, die die Übersicht für eine Anlage zeigt: die eigene Wahl, sonst die Vorgabe. */
    _imBlickKennungen(anlageId, stellen) {
      const eigene = (this._einstellungen().im_blick || {})[anlageId];
      return Array.isArray(eigene) ? eigene : this._imBlickVorgabe(stellen);
    }

    _imBlickGewaehlt(stelle) {
      const anlage = this._imBlickAnlage(stelle.anlageId);
      return this._imBlickKennungen(anlage.id, this._imBlickStellen(anlage)).includes(this._befundKennung(stelle));
    }

    _imBlickAnlage(anlageId) {
      return this._anlagen().find((anlage) => anlage.id === anlageId) || { id: anlageId, name: "" };
    }

    /**
     * Einen Kennwert in die Übersicht legen oder herausnehmen. Der erste Klick übernimmt die
     * Vorgabe als eigene Wahl; so lässt sich auch ein vorgegebener Eintrag abwählen.
     */
    _imBlickUmschalten(stelle) {
      const anlage = this._imBlickAnlage(stelle.anlageId);
      const kennung = this._befundKennung(stelle);
      const jetzt = this._imBlickKennungen(anlage.id, this._imBlickStellen(anlage));
      const drin = jetzt.includes(kennung);
      const neu = drin ? jetzt.filter((k) => k !== kennung) : [...jetzt, kennung].slice(-IM_BLICK_MAX);
      // Die jüngste Anlage steht hinten; über der Grenze am Server fallen die ältesten weg.
      const bisher = Object.entries(this._einstellungen().im_blick || {}).filter(([id]) => id !== anlage.id);
      const imBlick = Object.fromEntries([...bisher, [anlage.id, neu]].slice(-IM_BLICK_ANLAGEN));
      this._einstellungSetzen({ im_blick: imBlick }, "Die Auswahl für die Übersicht konnte nicht gespeichert werden.");
      this._befundFensterNeu();
      this._melden(this._t(drin ? "Aus der Übersicht entfernt." : "Steht jetzt in der Übersicht unter „Im Blick“."));
    }

    /** Die Taste im Fenster eines Kennwerts. */
    _imBlickTaste(stelle) {
      const drin = this._imBlickGewaehlt(stelle);
      const taste = knoten("button", "zp-taste befund-leisetaste befund-nadel");
      taste.type = "button";
      taste.setAttribute("aria-pressed", String(drin));
      taste.append(this._symbolKnoten(drin ? "mdi:pin" : "mdi:pin-outline"), knoten("span", null, this._t(drin ? "In Übersicht" : "In Übersicht anzeigen")));
      taste.addEventListener("click", () => this._imBlickUmschalten(stelle));
      return taste;
    }

    /**
     * Die Karte der Übersicht. Sie steht sofort da und füllt sich, sobald die Auswertung
     * geladen ist; ohne Auswertung für die Anlage verschwindet sie.
     */
    _imBlick(anlage) {
      const karte = this._karte("Im Blick");
      karte.classList.add("befund-karte");
      const inhalt = knoten("div", "befund-imblick");
      karte.appendChild(inhalt);
      const eintrag = { anlage, karte, inhalt, sicht: this };
      this._imBlickKarten = [...(this._imBlickKarten || []), eintrag];
      this._imBlickFuellen(eintrag);
      return karte;
    }

    /** Nach dem Laden der Auswertung jede sichtbare Karte „Im Blick“ neu füllen. */
    _imBlickAlle() {
      (this._imBlickKarten || []).forEach((eintrag) => eintrag.sicht._imBlickFuellen(eintrag));
    }

    _imBlickFuellen({ anlage, karte, inhalt }) {
      while (inhalt.firstChild) inhalt.firstChild.remove();
      const stellen = this._imBlickStellen(anlage);
      if (this._befund === undefined) {
        inhalt.appendChild(knoten("div", "befund-leise", this._t("Die Auswertung lädt …")));
        return;
      }
      karte.hidden = !stellen.length;
      if (!stellen.length) return;
      const gewaehlt = this._imBlickKennungen(anlage.id, stellen)
        .map((kennung) => stellen.find((s) => this._befundKennung(s) === kennung))
        .filter(Boolean);
      if (!gewaehlt.length) {
        const leer = knoten("div", "zp-ohne-fenster befund-ohne");
        leer.appendChild(knoten("span", null, this._t("Noch nichts gewählt. Im Fenster eines Kennwerts steht „In Übersicht anzeigen“.")));
        inhalt.appendChild(leer);
        return;
      }
      const kacheln = knoten("div", "befund-kacheln");
      // Derselbe Kennwert mehrerer Heizkreise oder Kessel trägt seinen Ort im Namen.
      const mehrfach = (stelle) => gewaehlt.filter((s) => s.b.art === stelle.b.art).length > 1;
      gewaehlt.forEach((stelle) => {
        const name = mehrfach(stelle) ? `${this._befundTitel(stelle.b)} · ${stelle.ort}` : null;
        kacheln.appendChild(this._befundKachel(stelle, name));
      });
      inhalt.appendChild(kacheln);
    }
  };
