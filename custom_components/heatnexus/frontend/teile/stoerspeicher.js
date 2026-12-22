/**
 * Meldungsliste des Bediengeräts.
 *
 * Die Übersicht zeigt anliegende Einträge als Kachel, mit der Taste, die das
 * Bediengerät dafür anbietet. Die Karte „Meldungen“ der Wartung zählt je Störung
 * und öffnet die ganze Liste als Fenster. Was erlaubt ist, entscheidet der Server.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin.
 */

import { kalenderdatumText, meldezeitText } from "./zeit.js";

// Art des Eintrags nach dem Kennbuchstaben der Meldung: Alarm, Fehler, Info.
const ARTEN = {
  A: ["mdi:alert-octagon-outline", "alarm"],
  E: ["mdi:alert-outline", "fehler"],
  I: ["mdi:information-outline", "info"],
};

export const HILFE_ANZAHL =
  "Wie oft jede Störung in den letzten zwölf Monaten kam. HeatNexus zählt selbst weiter, auch wenn die Liste am Bediengerät geleert wird. „Verbindung Bediengerät“ betrifft die Leitung zwischen Bediengerät und Kessel, nicht den Kessel selbst.";

export const StoerspeicherMixin = (Basis) =>
  class extends Basis {
    _stoerspeicherEintraege(entity) {
      const zustand = entity && this._zustand(entity);
      return (zustand && zustand.attributes.eintraege) || [];
    }

    /** Was die Auswertung für diese Anlage gezählt hat, sonst nichts. */
    _meldungszahl(anlage) {
      return ((this._befund || {})[anlage.id] || {}).meldungen || null;
    }

    /** Karte „Meldungen“ der Wartung: die Zählung je Störung und der Weg zur Meldungsliste; ohne beides keine Karte. */
    _wartungMeldungen(anlage) {
      const stand = this._meldungszahl(anlage);
      if (!stand && !anlage.stoerspeicher) return null;
      const karte = this._karte(this._t("Meldungen"), stand ? this._t(HILFE_ANZAHL) : undefined);
      karte.classList.add("meldungen-karte");
      karte.dataset.anlage = anlage.id;
      if (stand) this._meldungszahlZeilen(karte, stand);
      if (anlage.stoerspeicher) {
        karte.appendChild(this._stoerspeicherSprung(this._t("Meldungsliste öffnen"), () => this._stoerspeicherFenster(anlage)));
        // Liest den Sensor mit, damit ein offenes Fenster jede Änderung bekommt.
        this._bindungen.push(() => this._stoerspeicherEintraege(anlage.stoerspeicher) && this._stoerspeicherFensterNeu());
      }
      return karte;
    }

    /** Je Störung eine Zeile: wie oft sie kam und wann zuletzt. */
    _meldungszahlZeilen(karte, stand) {
      const datum = (tag) => kalenderdatumText(tag, this._hass, this._panelSprache());
      const element = (klasse, text) => {
        const el = document.createElement("div");
        el.className = klasse;
        el.textContent = text;
        return el;
      };
      const seit = stand.seit ? this._tMit("seit {datum}", { datum: datum(stand.seit) }) : this._t("in den letzten 12 Monaten");
      karte.appendChild(element("stoerspeicher-herkunft", stand.zeilen.length ? seit : `${this._t("Keine Störung")} ${seit}`));
      stand.zeilen.forEach((zeile) => {
        const reihe = element("status-zeile meldung-anzahl", "");
        const links = element("titel", "");
        const text = element("stoerspeicher-text", zeile.verbindung ? this._t("Verbindung Bediengerät") : zeile.text);
        text.dataset.roh = "";
        links.append(text, element("stoerspeicher-herkunft", `${zeile.code} · ${this._tMit("zuletzt am {datum}", { datum: datum(zeile.zuletzt) })}`));
        reihe.append(links, element("wert", this._tMit("{n}-mal", { n: zeile.anzahl })));
        karte.appendChild(reihe);
      });
    }

    /** Übersicht: anliegende Einträge als Kacheln, darunter der Weg zu allen Meldungen. */
    _stoerspeicherAnliegend(karte, anlage) {
      const entity = anlage.stoerspeicher;
      const kacheln = document.createElement("div");
      kacheln.className = "stoerspeicher-kacheln";
      const weg = this._stoerspeicherSprung("", () => (this._wartungZeigtMeldungen(anlage) ? this._zurWartungMeldungen(anlage) : this._stoerspeicherFenster(anlage)));
      karte.append(kacheln, weg);
      let stand = null;
      this._bindungen.push(() => {
        const dort = this._wartungZeigtMeldungen(anlage);
        weg.hidden = !entity && !(dort && this._meldungszahl(anlage));
        weg.textContent = this._t(dort ? "Alle Meldungen in der Wartung" : "Meldungsliste öffnen");
        this._stoerspeicherFensterNeu();
        const eintraege = this._stoerspeicherEintraege(entity).filter((eintrag) => eintrag.aktiv);
        const neu = JSON.stringify(eintraege);
        if (neu === stand) return;
        stand = neu;
        kacheln.replaceChildren(...eintraege.map((eintrag) => this._stoerspeicherKachel(eintrag, entity)));
      });
    }

    _stoerspeicherSprung(text, beiKlick) {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "befund-sprung";
      taste.textContent = text;
      taste.addEventListener("click", beiKlick);
      return taste;
    }

    /** Ob der Nutzer weder den Reiter „Wartung“ noch dort die Karte „Meldungen“ ausgeblendet hat. */
    _wartungZeigtMeldungen(anlage) {
      const karten = ((this._anordnung || {}).wartung || {}).versteckt || [];
      return !this._reiterVersteckt().has("wartung") && !karten.includes(`${this._kartenVorwahl(anlage)}meldungsliste`);
    }

    /** Die Wartung öffnen und dort zur Karte „Meldungen“ dieser Anlage rollen. */
    _zurWartungMeldungen(anlage) {
      this._reiter = "wartung";
      this._gebaut = false;
      this._zeichnen();
      const karte = [...this.shadowRoot.querySelectorAll(".meldungen-karte")].find((k) => k.dataset.anlage === anlage.id);
      if (!karte) return;
      if (karte.scrollIntoView) karte.scrollIntoView({ block: "center" });
      const taste = karte.querySelector(".befund-sprung");
      if (taste) taste.focus({ preventScroll: true });
    }

    /** Fenster „Meldungsliste“: alle Einträge wie am Bediengerät, Anliegendes oben. */
    _stoerspeicherFenster(anlage) {
      const schleier = document.createElement("div");
      schleier.className = "schleier";
      const dialog = document.createElement("div");
      dialog.className = "dialog befund-fenster";
      const titel = document.createElement("h3");
      titel.className = "dialog-titel";
      titel.textContent = this._t("Meldungsliste");
      const inhalt = document.createElement("div");
      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const schliessen = document.createElement("button");
      schliessen.type = "button";
      schliessen.className = "dialog-taste";
      schliessen.textContent = this._t("Schließen");
      leiste.appendChild(schliessen);
      dialog.append(titel, inhalt, leiste);
      schleier.appendChild(dialog);
      this._stoerspeicherOffen = { entity: anlage.stoerspeicher, inhalt, schleier, stand: null };
      this._stoerspeicherFensterNeu();
      schliessen.addEventListener("click", this._dialogOeffnen(schleier, { fokus: schliessen }));
    }

    /** Ein offenes Fenster zeigt den neuen Stand; die Karte dahinter ruft das bei jeder Änderung. */
    _stoerspeicherFensterNeu() {
      const offen = this._stoerspeicherOffen;
      if (!offen) return;
      const eintraege = this._stoerspeicherEintraege(offen.entity);
      const neu = JSON.stringify(eintraege);
      if (neu === offen.stand) return;
      // Nach dem ersten Füllen hängt das Fenster in der Oberfläche; fehlt es dort, ist es geschlossen.
      if (offen.stand !== null && !this.shadowRoot.contains(offen.schleier)) {
        this._stoerspeicherOffen = null;
        return;
      }
      offen.stand = neu;
      offen.inhalt.replaceChildren(...this._stoerspeicherListe(eintraege, offen.entity));
    }

    /** Anliegendes als Kacheln, darunter der Verlauf mit der Taste zum Löschen. */
    _stoerspeicherListe(eintraege, entity) {
      if (!eintraege.length) return [this._hinweisKnoten(this._t("Keine Meldungen vorhanden"))];
      const anliegend = eintraege.filter((eintrag) => eintrag.aktiv);
      const verlauf = eintraege.filter((eintrag) => !eintrag.aktiv);
      const kacheln = document.createElement("div");
      kacheln.className = "stoerspeicher-kacheln";
      kacheln.append(...anliegend.map((eintrag) => this._stoerspeicherKachel(eintrag, entity)));
      if (!verlauf.length) return [kacheln];
      const kopf = document.createElement("div");
      kopf.className = "stoerspeicher-kopf";
      const titel = document.createElement("span");
      titel.textContent = this._t("Verlauf");
      kopf.appendChild(titel);
      if (verlauf.some((eintrag) => eintrag.loeschbar)) {
        const leeren = document.createElement("button");
        leeren.type = "button";
        leeren.className = "stoerspeicher-leeren";
        leeren.textContent = this._t("Erledigte löschen");
        leeren.addEventListener("click", () => this._stoerspeicherLeeren(entity));
        kopf.appendChild(leeren);
      }
      const liste = document.createElement("div");
      liste.className = "stoerspeicher";
      liste.append(...verlauf.map((eintrag) => this._stoerspeicherZeile(eintrag, entity)));
      return anliegend.length ? [kacheln, kopf, liste] : [kopf, liste];
    }

    _stoerspeicherZeit(iso, mitJahr) {
      if (!iso || Number.isNaN(new Date(iso).getTime())) return iso || "";
      return meldezeitText(iso, this._hass, { sprache: this._panelSprache(), mitJahr: !!mitJahr });
    }

    _stoerspeicherHerkunft(eintrag) {
      return [eintrag.geraet, [eintrag.art, eintrag.code].filter(Boolean).join(" ")].filter(Boolean).join(" · ");
    }

    /** Symbol in einem Feld, getönt nach Art; erledigte Einträge grau. */
    _stoerspeicherSymbol(eintrag, getoent) {
      const [symbol, art] = ARTEN[eintrag.symbol] || ARTEN.E;
      const feld = document.createElement("div");
      feld.className = `stoerspeicher-symbol ${getoent ? art : "erledigt"}`;
      feld.appendChild(this._symbolKnoten(symbol));
      return feld;
    }

    _stoerspeicherOeffnen(knoten, eintrag, entity) {
      knoten.tabIndex = 0;
      knoten.setAttribute("role", "button");
      const oeffnen = () => this._stoerspeicherDetail(eintrag, entity);
      knoten.addEventListener("click", oeffnen);
      knoten.addEventListener("keydown", (ereignis) => {
        if (ereignis.key === "Enter" || ereignis.key === " ") {
          ereignis.preventDefault();
          oeffnen();
        }
      });
    }

    /** Eine Zeile im gemeinsamen Raster: Symbol, Klartext mit Herkunft und Zeit, Taste. */
    _stoerspeicherReihe(klasse, eintrag, entity, symbol, taste) {
      const reihe = document.createElement("div");
      reihe.className = klasse;
      const mitte = document.createElement("div");
      mitte.className = "stoerspeicher-mitte";
      const text = document.createElement("div");
      text.className = "stoerspeicher-text";
      text.textContent = eintrag.text || "";
      const herkunft = document.createElement("div");
      herkunft.className = "stoerspeicher-herkunft";
      herkunft.textContent = [this._stoerspeicherHerkunft(eintrag), this._stoerspeicherZeit(eintrag.zuerst)]
        .filter(Boolean)
        .join(" · ");
      mitte.append(text, herkunft);
      const ende = document.createElement("div");
      ende.className = "stoerspeicher-ende";
      if (taste) ende.appendChild(taste);
      reihe.append(symbol, mitte, ende);
      this._stoerspeicherOeffnen(reihe, eintrag, entity);
      return reihe;
    }

    /** Eine Taste als Symbol in der letzten Spalte; der Klick öffnet nicht zusätzlich das Detail. */
    _stoerspeicherTaste(klasse, symbol, beschriftung, aktion, eintrag, entity) {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = klasse;
      taste.title = this._t(beschriftung);
      taste.setAttribute("aria-label", this._t(beschriftung));
      taste.appendChild(this._symbolKnoten(symbol));
      taste.addEventListener("click", (ereignis) => {
        ereignis.stopPropagation();
        this._stoerspeicherAktion(aktion, eintrag, entity);
      });
      return taste;
    }

    /** Die eine Aktion eines Eintrags; der Reset am Kessel schließt die Meldung mit. */
    _stoerspeicherWahl(eintrag, mitLoeschen) {
      if (eintrag.zuruecksetzbar) return ["zuruecksetzen", "Störung am Kessel zurücksetzen"];
      if (eintrag.quittierbar) return ["quittieren", "Meldung zurücksetzen"];
      return mitLoeschen && eintrag.loeschbar ? ["loeschen", "Löschen"] : [null, null];
    }

    /** Ein anliegender Eintrag: dieselbe Zeile, getönt mit Farbleiste, die erste erlaubte Taste rechts. */
    _stoerspeicherKachel(eintrag, entity) {
      const art = (ARTEN[eintrag.symbol] || ARTEN.E)[1];
      const [aktion, beschriftung] = this._stoerspeicherWahl(eintrag, false);
      const taste =
        aktion &&
        this._stoerspeicherTaste(
          "stoerspeicher-taste",
          aktion === "zuruecksetzen" ? "mdi:restore" : "mdi:check",
          beschriftung,
          aktion,
          eintrag,
          entity
        );
      const symbol = this._stoerspeicherSymbol(eintrag, true);
      return this._stoerspeicherReihe(`stoerspeicher-kachel ${art}`, eintrag, entity, symbol, taste);
    }

    /** Ein erledigter Eintrag im Verlauf; die letzte Spalte bleibt auch ohne Papierkorb frei. */
    _stoerspeicherZeile(eintrag, entity) {
      const taste =
        eintrag.loeschbar &&
        this._stoerspeicherTaste("stoerspeicher-muell", "mdi:delete-outline", "Meldung löschen", "loeschen", eintrag, entity);
      const symbol = this._stoerspeicherSymbol(eintrag, false);
      return this._stoerspeicherReihe("stoerspeicher-zeile", eintrag, entity, symbol, taste);
    }

    /** Das Detail wie am Bediengerät: Klartext, Abhilfe und die Tasten, die für diesen Eintrag gelten. */
    _stoerspeicherDetail(eintrag, entity) {
      const schleier = document.createElement("div");
      schleier.className = "schleier";
      const dialog = document.createElement("div");
      dialog.className = "dialog";
      const titel = document.createElement("h3");
      titel.className = "dialog-titel";
      titel.textContent = eintrag.text || [eintrag.art, eintrag.code].filter(Boolean).join(" ");
      const herkunft = document.createElement("div");
      herkunft.className = "stoerspeicher-herkunft";
      herkunft.textContent = [this._stoerspeicherHerkunft(eintrag), this._stoerspeicherZeit(eintrag.zuerst, true)]
        .filter(Boolean)
        .join(" · ");
      dialog.append(titel, herkunft);
      const abhilfe = eintrag.behebung || eintrag.info;
      if (abhilfe) {
        const kopf = document.createElement("div");
        kopf.className = "stoerspeicher-kopf";
        kopf.textContent = this._t("Abhilfe");
        const text = document.createElement("div");
        text.className = "dialog-text";
        text.textContent = abhilfe;
        dialog.append(kopf, text);
      }
      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const schliessen = document.createElement("button");
      schliessen.type = "button";
      schliessen.className = "dialog-taste";
      schliessen.textContent = this._t("Schließen");
      leiste.appendChild(schliessen);
      // Eine Aktionstaste neben „Schließen“: Drei Tasten passen am Handy nicht in die Leiste.
      const [aktion, beschriftung] = this._stoerspeicherWahl(eintrag, true);
      let zu = () => {};
      if (aktion) {
        const taste = document.createElement("button");
        taste.type = "button";
        taste.className = "dialog-taste betont";
        taste.textContent = this._t(beschriftung);
        taste.addEventListener("click", async () => {
          zu();
          await this._stoerspeicherAktion(aktion, eintrag, entity);
        });
        leiste.appendChild(taste);
      }
      dialog.appendChild(leiste);
      schleier.appendChild(dialog);
      zu = this._dialogOeffnen(schleier, { fokus: schliessen });
      schliessen.addEventListener("click", zu);
    }

    /** Alle erledigten Einträge auf einmal; anliegende bleiben, die Steuerung lehnt sie ab. */
    async _stoerspeicherLeeren(entity) {
      const frage = "Alle erledigten Einträge verschwinden aus der Meldungsliste des Bediengeräts. Anliegende Störungen bleiben erhalten.";
      if (!(await this._bestaetigen(this._t("Erledigte löschen"), this._t(frage)))) return;
      try {
        await this._hass.callService("heatnexus", "meldungen_loeschen", { entity_id: entity });
      } catch (fehler) {
        this._melden((fehler && fehler.message) || String(fehler));
      }
    }

    /** Rückfrage, dann der Dienst; ein Fehler erscheint in der Leiste von Home Assistant. */
    async _stoerspeicherAktion(aktion, eintrag, entity) {
      const fragen = {
        zuruecksetzen: [
          "Störung am Kessel zurücksetzen",
          "Die Steuerung setzt die Störung am Kessel zurück. Steuerungen ab Fassung 2 heben sie damit auf, auch eine verriegelnde. Ist die Ursache behoben?",
        ],
        quittieren: [
          "Meldung zurücksetzen",
          "Die Meldung gilt als erledigt und schließt sich am Bediengerät. Eine Störung am Kessel bleibt bestehen, solange ihre Ursache anliegt.",
        ],
        loeschen: ["Meldung löschen", "Der Eintrag verschwindet aus der Meldungsliste des Bediengeräts."],
      };
      const [titel, frage] = fragen[aktion];
      if (!(await this._bestaetigen(this._t(titel), this._t(frage)))) return;
      try {
        await this._hass.callService("heatnexus", `stoerung_${aktion}`, {
          entity_id: entity,
          eintrag: eintrag.id,
        });
      } catch (fehler) {
        this._melden((fehler && fehler.message) || String(fehler));
      }
    }
  };
