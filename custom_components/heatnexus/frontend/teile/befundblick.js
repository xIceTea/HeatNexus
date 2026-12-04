/**
 * Karte „Im Blick“ der Übersicht: Kennwerte aus Auswertung und Wartung, die der Nutzer dort sehen will.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Wahl gilt je Nutzer und
 * je Anlage und liegt bei den Einstellungen der Oberfläche; ohne eigene Wahl gilt eine Vorgabe.
 * Unter „Ansicht bearbeiten“ wählt „+“ aus allen Kennwerten; Kacheln lassen sich entfernen, ziehen und mit
 * den Pfeiltasten verschieben.
 */

import { IM_BLICK_ANLAGEN, IM_BLICK_MAX, ablegen } from "../ordnung.js";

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
    _imBlickVorgabe(alle) {
      const stellen = alle.filter((stelle) => !this._imBlickVerborgen(stelle));
      const mitFrist = stellen.filter((s) => s.b.art.startsWith("pflege_") && s.b.wert !== null && s.b.wert !== undefined);
      const naechste = [...mitFrist].sort((a, b) => a.b.wert - b.b.wert)[0];
      const gewaehlt = [
        stellen.find((s) => s.b.art === "brennstoff"),
        naechste,
        ...stellen.filter((s) => s.b.status === "hinweis" && !this._befundLeer(s.b)),
      ].filter(Boolean);
      return [...new Set(gewaehlt.map((s) => this._befundKennung(s)))].slice(0, IM_BLICK_MAX);
    }

    /** Ausgeblendet ist eine Gruppe der Auswertung oder in der Wartung die Karte Pflege oder Brennstoff. */
    _imBlickVerborgen(stelle) {
      if (this._befundGruppenVersteckt().has(stelle.gruppe)) return true;
      const art = String(stelle.gruppe || "").split("|")[1];
      if (art !== "pflege" && art !== "brennstoff") return false;
      const karten = ((this._anordnung || {}).wartung || {}).versteckt || [];
      return karten.includes(`${stelle.anlageId}|${art}`);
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
    _imBlickUmschalten(stelle, { melden = true } = {}) {
      const anlage = this._imBlickAnlage(stelle.anlageId);
      const kennung = this._befundKennung(stelle);
      const jetzt = this._imBlickKennungen(anlage.id, this._imBlickStellen(anlage));
      const drin = jetzt.includes(kennung);
      // Bei voller Liste bleibt die Wahl, wie sie ist; das „+“ bleibt offen, weil die Auswahl auch abheftet.
      if (!drin && jetzt.length >= IM_BLICK_MAX) {
        this._melden(this._tMit("„Im Blick“ zeigt höchstens {max} Kennwerte. Erst einen entfernen, dann anheften.", { max: IM_BLICK_MAX }));
        return;
      }
      this._imBlickSetzen(anlage.id, drin ? jetzt.filter((k) => k !== kennung) : [...jetzt, kennung]);
      this._befundFensterNeu();
      if (melden) this._melden(this._t(drin ? "Aus der Übersicht entfernt." : "Steht jetzt in der Übersicht unter „Im Blick“."));
    }

    /** Die Wahl einer Anlage speichern. */
    _imBlickSetzen(anlageId, kennungen) {
      // Die jüngste Anlage steht hinten; über der Grenze am Server fallen die ältesten weg.
      const bisher = Object.entries(this._einstellungen().im_blick || {}).filter(([id]) => id !== anlageId);
      const imBlick = Object.fromEntries([...bisher, [anlageId, kennungen]].slice(-IM_BLICK_ANLAGEN));
      this._einstellungSetzen({ im_blick: imBlick }, "Die Auswahl für die Übersicht konnte nicht gespeichert werden.");
    }

    /** Die Taste im Fenster eines Kennwerts. */
    _imBlickTaste(stelle) {
      const drin = this._imBlickGewaehlt(stelle);
      const taste = knoten("button", "zp-taste befund-leisetaste befund-nadel");
      taste.type = "button";
      taste.setAttribute("aria-pressed", String(drin));
      taste.append(this._symbolKnoten(drin ? "mdi:check" : "mdi:pin-outline"), knoten("span", null, this._t(drin ? "In Übersicht" : "In Übersicht anzeigen")));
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
      const plus = this._anordnen ? this._imBlickPlus(anlage) : null;
      if (plus) karte.querySelector(".kartenkopf").appendChild(plus);
      const eintrag = { anlage, karte, inhalt, plus, sicht: this };
      this._imBlickKarten = [...(this._imBlickKarten || []), eintrag];
      this._imBlickFuellen(eintrag);
      return karte;
    }

    /** Nach dem Laden der Auswertung jede sichtbare Karte „Im Blick“ neu füllen. */
    _imBlickAlle() {
      (this._imBlickKarten || []).forEach((eintrag) => eintrag.sicht._imBlickFuellen(eintrag));
    }

    _imBlickFuellen({ anlage, karte, inhalt, plus }) {
      while (inhalt.firstChild) inhalt.firstChild.remove();
      const stellen = this._imBlickStellen(anlage);
      if (this._befund === undefined) {
        inhalt.appendChild(knoten("div", "befund-leise", this._t("Die Auswertung lädt …")));
        return;
      }
      karte.hidden = !stellen.length;
      if (!stellen.length) return;
      const kennungen = this._imBlickKennungen(anlage.id, stellen);
      const gewaehlt = kennungen.map((kennung) => stellen.find((s) => this._befundKennung(s) === kennung)).filter(Boolean);
      // Ohne Kachel steht das „+“ allein im Hinweis statt im Kopf.
      if (plus) plus.hidden = !gewaehlt.length;
      if (!gewaehlt.length) {
        const leer = knoten("div", "zp-ohne-fenster befund-ohne");
        if (plus) leer.append(this._imBlickPlus(anlage), knoten("span", null, this._t("Kennwerte aus Auswertung und Wartung hier anheften.")));
        else leer.appendChild(knoten("span", null, this._t("Noch nichts gewählt. Im Fenster eines Kennwerts steht „In Übersicht anzeigen“.")));
        inhalt.appendChild(leer);
        return;
      }
      const kacheln = knoten("div", "befund-kacheln");
      // Derselbe Kennwert mehrerer Heizkreise oder Kessel trägt seinen Ort im Namen.
      const mehrfach = (stelle) => gewaehlt.filter((s) => s.b.art === stelle.b.art).length > 1;
      const sichtbar = (stelle) => this._befundKennung(stelle);
      gewaehlt.forEach((stelle) => {
        const name = mehrfach(stelle) ? `${this._befundTitel(stelle.b)} · ${stelle.ort}` : null;
        // Unter „Bearbeiten“ verschieben die Pfeile die Kachel; die Spur bleibt dann still.
        const kachel = this._befundKachel(stelle, name, { spurTasten: !plus });
        kacheln.appendChild(plus ? this._imBlickEintrag(anlage, stelle, kachel, kennungen, gewaehlt.map(sichtbar)) : kachel);
      });
      if (plus) kacheln.appendChild(this._imBlickNeueKachel(anlage));
      inhalt.appendChild(kacheln);
    }

    /** Am Ende der Reihe unter „Ansicht bearbeiten“: eine leere Kachel, die die Auswahl öffnet. */
    _imBlickNeueKachel(anlage) {
      const kachel = knoten("button", "befund-kachel plus");
      kachel.type = "button";
      const kreis = knoten("span", "plus-kreis");
      kreis.appendChild(this._symbolKnoten("mdi:plus"));
      kachel.append(kreis, knoten("span", "plus-text", this._t("Kennwert hinzufügen")));
      kachel.addEventListener("click", () => this._imBlickAuswahl(anlage));
      return kachel;
    }

    /** Die Taste „+ Kennwert“; beschriftet, weil die Leiste darüber ein „+“ für die Breite trägt. */
    _imBlickPlus(anlage) {
      const taste = knoten("button", "befund-plus");
      taste.type = "button";
      taste.title = this._t("Kennwert hinzufügen");
      taste.setAttribute("aria-label", this._t("Kennwert hinzufügen"));
      taste.textContent = this._t("+ Kennwert");
      taste.addEventListener("click", () => this._imBlickAuswahl(anlage));
      return taste;
    }

    /** Eine angeheftete Kachel unter „Ansicht bearbeiten“: mit Entfernen, zum Ziehen wie die Karten. */
    _imBlickEintrag(anlage, stelle, kachel, kennungen, sichtbar) {
      const kennung = this._befundKennung(stelle);
      const eintrag = knoten("div", "befund-imblick-eintrag");
      eintrag.draggable = true;
      const weg = knoten("button", "befund-weg");
      weg.type = "button";
      weg.title = this._t("Entfernen");
      weg.setAttribute("aria-label", this._t("Entfernen"));
      weg.appendChild(this._symbolKnoten("mdi:close"));
      weg.addEventListener("click", () => this._imBlickSetzen(anlage.id, kennungen.filter((k) => k !== kennung)));
      eintrag.append(kachel, weg, this._imBlickSchiebetasten(anlage, kennung, kennungen, sichtbar));
      this._imBlickZiehen(eintrag, anlage, kennung, kennungen);
      this._imBlickPfeile(kachel, anlage, kennung, kennungen, sichtbar);
      return eintrag;
    }

    /** „Nach vorn“ und „Nach hinten“ wie am Griff der Karten; am Handy gibt es kein Ziehen. */
    _imBlickSchiebetasten(anlage, kennung, kennungen, sichtbar) {
      const leiste = knoten("div", "befund-schieben");
      const stelle = sichtbar.indexOf(kennung);
      [
        ["mdi:chevron-left", "Nach vorn", -1],
        ["mdi:chevron-right", "Nach hinten", 1],
      ].forEach(([symbol, beschriftung, richtung]) => {
        const taste = knoten("button");
        taste.type = "button";
        taste.title = this._t(beschriftung);
        taste.setAttribute("aria-label", this._t(beschriftung));
        taste.disabled = !sichtbar[stelle + richtung];
        taste.dataset.schieben = `${kennung}|${richtung}`;
        taste.appendChild(this._symbolKnoten(symbol));
        taste.addEventListener("click", () => {
          // Nach dem Neuzeichnen bleibt der Fokus an der Kachel; am Rand an ihrer anderen Taste.
          const weiter = sichtbar[stelle + 2 * richtung] ? richtung : -richtung;
          this._tastaturFokus = `[data-schieben="${kennung}|${weiter}"]`;
          this._imBlickSchieben(anlage, kennung, kennungen, sichtbar, richtung);
        });
        leiste.appendChild(taste);
      });
      return leiste;
    }

    /** Tauscht die Kachel mit ihrer sichtbaren Nachbarin; am Rand bleibt alles, wie es ist. */
    _imBlickSchieben(anlage, kennung, kennungen, sichtbar, richtung) {
      const nachbarin = sichtbar[sichtbar.indexOf(kennung) + richtung];
      if (!nachbarin) return false;
      this._imBlickSetzen(anlage.id, ablegen(kennungen, kennung, nachbarin, richtung < 0));
      return true;
    }

    /**
     * Ohne Maus: Pfeil links und rechts tauschen die Kachel mit ihrer sichtbaren Nachbarin; der Fokus
     * bleibt an ihr. Gespeicherte Kennwerte ohne Kachel behalten ihren Platz in der Liste.
     */
    _imBlickPfeile(kachel, anlage, kennung, kennungen, sichtbar) {
      kachel.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight");
      kachel.addEventListener("keydown", (ereignis) => {
        const richtung = { ArrowLeft: -1, ArrowRight: 1 }[ereignis.key];
        if (!richtung) return;
        ereignis.preventDefault();
        if (!sichtbar[sichtbar.indexOf(kennung) + richtung]) return;
        this._tastaturFokus = `.befund-imblick-eintrag [data-kennwert="${kennung}"]`;
        this._imBlickSchieben(anlage, kennung, kennungen, sichtbar, richtung);
      });
    }

    /** Ziehen und Ablegen innerhalb der Karte; die Karte darum zieht nur an ihrem Griff. */
    _imBlickZiehen(eintrag, anlage, kennung, kennungen) {
      const meins = () => this._imBlickGezogen && kennungen.includes(this._imBlickGezogen);
      eintrag.addEventListener("dragstart", (ereignis) => {
        ereignis.stopPropagation();
        this._imBlickGezogen = kennung;
        ereignis.dataTransfer.effectAllowed = "move";
        ereignis.dataTransfer.setData("text/plain", kennung);
      });
      eintrag.addEventListener("dragend", () => (this._imBlickGezogen = null));
      eintrag.addEventListener("dragover", (ereignis) => {
        if (!meins() || this._imBlickGezogen === kennung) return;
        ereignis.preventDefault();
        ereignis.stopPropagation();
        const feld = eintrag.getBoundingClientRect();
        const davor = ereignis.clientX < feld.left + feld.width / 2;
        eintrag.classList.toggle("ziel-vor", davor);
        eintrag.classList.toggle("ziel-nach", !davor);
      });
      eintrag.addEventListener("dragleave", () => eintrag.classList.remove("ziel-vor", "ziel-nach"));
      eintrag.addEventListener("drop", (ereignis) => {
        const davor = eintrag.classList.contains("ziel-vor");
        eintrag.classList.remove("ziel-vor", "ziel-nach");
        if (!meins()) return;
        ereignis.preventDefault();
        ereignis.stopPropagation();
        const gezogen = this._imBlickGezogen;
        this._imBlickGezogen = null;
        if (gezogen !== kennung) this._imBlickSetzen(anlage.id, ablegen(kennungen, gezogen, kennung, davor));
      });
    }

    /** Alle Kennwerte der Anlage nach Gruppe, je mit Wert und Häkchen; Antippen heftet an oder ab. */
    _imBlickAuswahl(anlage) {
      const schleier = knoten("div", "schleier");
      const dialog = knoten("div", "dialog befund-fenster imblick-auswahl");
      const ort = knoten("div", "befund-leise befund-ort", anlage.name || "");
      ort.dataset.roh = "";
      const liste = knoten("div", "imblick-liste");
      liste.appendChild(knoten("div", "befund-leise", this._t("Antippen heftet an oder ab.")));
      const zeilen = [];
      this._befundGruppenVon(anlage, ALLE_GRUPPEN).forEach((gruppe) => {
        const kopf = knoten("div", "imblick-gruppe", gruppe.stellen[0].ort);
        kopf.dataset.roh = "";
        liste.appendChild(kopf);
        gruppe.stellen.forEach((stelle) => {
          const zeile = this._imBlickZeile(stelle);
          zeilen.push([zeile, stelle]);
          liste.appendChild(zeile);
        });
      });
      const auffrischen = () => zeilen.forEach(([zeile, stelle]) => zeile.setAttribute("aria-pressed", String(this._imBlickGewaehlt(stelle))));
      zeilen.forEach(([zeile, stelle]) =>
        zeile.addEventListener("click", () => {
          this._imBlickUmschalten(stelle, { melden: false });
          auffrischen();
        })
      );
      auffrischen();
      const leiste = knoten("div", "dialog-leiste");
      const schliessen = knoten("button", "dialog-taste", this._t("Schließen"));
      schliessen.type = "button";
      leiste.appendChild(schliessen);
      dialog.append(knoten("h3", "dialog-titel", this._t("Im Blick")), ort, liste, leiste);
      schleier.appendChild(dialog);
      const zu = this._dialogOeffnen(schleier, { fokus: schliessen });
      schliessen.addEventListener("click", zu);
    }

    /** Eine Zeile der Auswahl: Häkchen, Name und der Wert wie auf der Kachel. */
    _imBlickZeile(stelle) {
      const b = stelle.b;
      const zeile = knoten("button", "imblick-zeile");
      zeile.type = "button";
      const haken = knoten("span", "imblick-haken");
      haken.appendChild(this._symbolKnoten("mdi:check"));
      const leer = this._befundLeer(b);
      const wert = leer ? this._befundGrundKurz(b) : this._befundKachelwert(b);
      zeile.append(haken, knoten("span", "imblick-name", this._befundTitel(b)), knoten("span", `imblick-wert${leer ? " befund-leise" : ""}`, wert));
      return zeile;
    }
  };
