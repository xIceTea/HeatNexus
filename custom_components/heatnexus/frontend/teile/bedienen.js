/**
 * Bedienen: nachfragen, übertragen, zurückmelden.
 *
 * Alles, was zwischen einem Tastendruck und der Antwort der Anlage liegt:
 * die Rückfrage vor teuren Eingriffen, der Dienstaufruf selbst und die
 * dreistufige Rückmeldung, die auf die Bestätigung der Anlage wartet.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { BESTAETIGUNG_MAX_MS, NACHFASS_PLAN, RUECKMELDUNG_MS } from "../ordnung.js";
import { zahlHuelle } from "./zahlfeld.js";
import { zeitpunktText } from "./zeit.js";

export const BedienenMixin = (Basis) =>
  class extends Basis {
  /**
   * Die beteiligten Entitäten sofort neu abfragen.
   *
   * Die Anlage wird nur alle 30 s abgerufen. Nach einem Eingriff stünde die
   * Anzeige bis dahin auf dem alten Stand – gerade beim Abbrechen, wo die
   * Betriebswahl den Ausschlag gibt, wirkte die Taste dadurch wirkungslos.
   */
  _nachfassen(eintrag) {
    const entitaeten = [
      eintrag.betriebswahl,
      eintrag.zustand_an,
      eintrag.zustand_pumpe,
      eintrag.entity,
    ].filter(Boolean);
    if (!entitaeten.length) return;
    // Zustand und Sollwert, mehr nicht: Eine laufende Restzeit zählt bei
    // jedem Abruf herunter und beendete das Nachfassen nach der ersten Runde.
    // Die geschriebene Entität zählt nicht: Ihre Anzeige trifft oft erst nach
    // dem Aufruf ein und sagt nichts über die nachgezogenen Werte.
    const abbild = () =>
      entitaeten
        .filter((kennung) => kennung !== eintrag.geschrieben)
        .map((kennung) => {
          const zustand = this._zustand(kennung);
          if (!zustand) return "";
          return `${zustand.state}/${(zustand.attributes || {}).temperature}`;
        })
        .join(";");
    const anfang = abbild();
    // Das Thermostat liest Betriebswahl und Restzeit ohnehin mit.
    const klima = entitaeten.filter((kennung) => kennung.startsWith("climate."));
    const zuLesen = klima.length ? klima : entitaeten;
    let laeuft = false;
    const lesen = async () => {
      // Nichts mehr nachzufassen, sobald sich etwas bewegt hat; keine zweite
      // Runde, solange die Steuerung die vorige noch beantwortet.
      if (laeuft || abbild() !== anfang) return;
      laeuft = true;
      try {
        await this._hass.callService("homeassistant", "update_entity", { entity_id: zuLesen });
      } catch (err) {
        console.warn("HeatNexus: Nachfassen fehlgeschlagen", err);
      } finally {
        laeuft = false;
      }
    };
    NACHFASS_PLAN.forEach((sekunden) => {
      if (sekunden === 0) lesen();
      else this._zeitgeber(lesen, sekunden * 1000);
    });
  }

  /**
   * Die erste Auswahlmöglichkeit einer Entität, die zu einem Muster passt.
   *
   * Welche Einträge eine Betriebswahl anbietet, meldet die Anlage selbst –
   * eine feste Liste im Quelltext ginge bei der nächsten Baureihe daneben.
   */
  _optionWie(entity, muster) {
    const zustand = this._zustand(entity);
    const optionen = (zustand && zustand.attributes.options) || [];
    const regex = new RegExp(muster, "i");
    return optionen.find((option) => regex.test(option)) || null;
  }

  // -------------------------------------------------------------------
  // Bedienen: nachfragen, übertragen, zurückmelden
  // -------------------------------------------------------------------

  /**
   * Rückfrage vor einem Eingriff, der die Anlage wirklich etwas kostet.
   * `art: "verwerfen"` (rot), wo etwas gelöscht, zurückgesetzt oder abgebrochen wird oder die Heizung stehen kann.
   *
   * Bewusst ein eigener Dialog statt `window.confirm`: Der blockiert den
   * Browser und sieht in Home Assistant wie ein Fremdkörper aus.
   */
  _bestaetigen(titel, frage, zahl, optionen = {}) {
    // Ein einzelnes Feld darf weiter als Objekt kommen; mehrere stehen als
    // Liste. Die Antwort hat dieselbe Form wie die Vorgabe.
    const mehrere = Array.isArray(zahl);
    const vorgaben = zahl ? (mehrere ? zahl : [zahl]) : [];
    const { ja, zurueck, art = "akzent", klasse = "", roh = false, inhalt = [], fokus = null, weiter = null, taste = null } = optionen || {};
    return new Promise((antworten) => {
      const eingaben = [];
      const schleier = document.createElement("div");
      schleier.className = "schleier";
      const dialog = document.createElement("div");
      dialog.className = `dialog ${klasse}`.trim();
      dialog.setAttribute("role", "alertdialog");

      // `roh`: Titel und Frage stammen von der Anlage und bleiben beim Übersetzen, wie sie sind.
      const ueberschrift = document.createElement("h3");
      ueberschrift.className = "dialog-titel";
      ueberschrift.textContent = titel;
      const text = document.createElement("div");
      text.className = "dialog-text";
      text.textContent = frage;
      if (roh) ueberschrift.dataset.roh = text.dataset.roh = "";

      // Werte, die zum Vorgang gehören und vorher feststehen müssen – die
      // Kaminkehrer-Leistung etwa gilt für die ganze Messung.
      for (const vorgabe of vorgaben) {
        const feld = document.createElement("input");
        feld.type = "number";
        feld.className = "dialog-zahl";
        if (vorgabe.min != null) feld.min = vorgabe.min;
        if (vorgabe.max != null) feld.max = vorgabe.max;
        feld.step = vorgabe.step != null ? vorgabe.step : 1;
        feld.value = vorgabe.wert != null ? vorgabe.wert : "";
        const name = vorgabe.beschriftung || this._t("Wert");
        feld.setAttribute("aria-label", name);
        const beschriftung = document.createElement("div");
        beschriftung.className = "dialog-zahl-zeile";
        beschriftung.append(name, zahlHuelle(feld, { t: (wort) => this._t(wort), name, einheit: vorgabe.einheit || null, start: vorgabe.min }));
        const hinweis = document.createElement("div");
        hinweis.className = "dialog-hinweis";
        hinweis.setAttribute("role", "alert");
        hinweis.hidden = true;
        feld.addEventListener("input", () => {
          hinweis.hidden = true;
        });
        eingaben.push({ feld, zeile: beschriftung, hinweis, vorgabe: { ...vorgabe, name } });
      }

      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const abbrechen = document.createElement("button");
      abbrechen.type = "button";
      abbrechen.className = "dialog-taste";
      // Im Beendendialog wäre „Abbrechen" zweideutig: Es liest sich als
      // Abbruch des laufenden Vorgangs statt als Abbruch der Rückfrage.
      abbrechen.textContent = this._t(zurueck || "Abbrechen");
      const ausloesen = document.createElement("button");
      ausloesen.type = "button";
      ausloesen.className = `dialog-taste ${art}`;
      ausloesen.textContent = this._t(ja || "Ausführen");
      leiste.append(abbrechen, ausloesen);
      // `taste` bekommt die Bestätigungstaste, etwa um sie bei unplausibler Eingabe zu sperren.
      if (taste) taste(ausloesen);

      dialog.appendChild(ueberschrift);
      if (frage !== null && frage !== undefined) dialog.appendChild(text);
      dialog.append(...inhalt);
      for (const { zeile, hinweis } of eingaben) dialog.append(zeile, hinweis);
      dialog.appendChild(leiste);
      schleier.appendChild(dialog);

      // Das Signal endet mit dem Fenster; ein laufendes `weiter` erfährt so vom Abbruch.
      const ende = new AbortController();
      const schliessen = (antwort) => {
        ende.abort();
        zu();
        antworten(antwort);
      };
      const abgebrochen = () => (zahl ? null : false);
      const bestaetigt = () => {
        if (!zahl) return true;
        // Das Fenster bleibt mit der Eingabe offen, bis jedes Feld einen zulässigen Wert trägt.
        const maengel = eingaben.map(({ feld, vorgabe }) => this._zahlMangel(feld, vorgabe));
        eingaben.forEach(({ hinweis }, i) => {
          hinweis.textContent = maengel[i] || "";
          hinweis.hidden = !maengel[i];
        });
        const falsch = maengel.findIndex((mangel) => mangel !== null);
        if (falsch >= 0) {
          eingaben[falsch].feld.focus();
          return undefined;
        }
        const werte = eingaben.map(({ feld }) => Number(feld.value));
        return mehrere ? werte : werte[0];
      };
      // `weiter` prüft vor dem Schließen und darf warten; `undefined` lässt das Fenster offen.
      const pruefen = async () => {
        ausloesen.disabled = true;
        try {
          const antwort = await weiter(ende.signal);
          if (antwort !== undefined && !ende.signal.aborted) schliessen(antwort);
        } finally {
          ausloesen.disabled = false;
        }
      };
      abbrechen.addEventListener("click", () => schliessen(abgebrochen()));
      ausloesen.addEventListener("click", () => {
        if (weiter) return pruefen();
        const antwort = bestaetigt();
        return antwort === undefined ? undefined : schliessen(antwort);
      });
      const zu = this._dialogOeffnen(schleier, {
        // Wo etwas verloren geht, bricht die Eingabetaste ab.
        fokus: fokus || (art === "verwerfen" ? abbrechen : ausloesen),
        beiAbbruch: () => {
          ende.abort();
          antworten(abgebrochen());
        },
      });
    });
  }

  /** Was an der Zahl eines Felds nicht stimmt; `null`, wenn sie gilt. Ein leeres Feld ist keine 0. */
  _zahlMangel(feld, { min, max, name, einheit, pruefen }) {
    const wert = feld.value === "" ? NaN : Number(feld.value);
    const begrenzt = min != null && max != null;
    if (Number.isFinite(wert) && !(begrenzt && (wert < min || wert > max))) return (pruefen && pruefen(wert)) || null;
    if (!begrenzt) return this._t("Bitte gib einen Wert ein.");
    const bis = `${this._zahlText(max)}\u202f${einheit || ""}`.trim();
    return this._tMit("{name}: Bitte gib einen Wert von {von} bis {bis} ein.", { name, von: this._zahlText(min), bis });
  }

  /**
   * Einen eingestellten Wert schreiben. Schließt die Seite gerade, geht er als Anfrage mit `keepalive`
   * hinaus; die überdauert die Seite, anders als die Verbindung hinter `callService`.
   */
  _stellen(bereich, dienst, daten, melden) {
    if (document.visibilityState === "hidden" && this._hass.fetchWithAuth) {
      return this._hass
        .fetchWithAuth(`/api/services/${bereich}/${dienst}`, {
          method: "POST",
          keepalive: true,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(daten),
        })
        .then((antwort) => {
          if (!antwort.ok) throw new Error(`HTTP ${antwort.status}`);
        });
    }
    return this._hass.callService(bereich, dienst, daten, undefined, melden);
  }

  /**
   * Einen Dienstaufruf ausführen und den Verlauf sichtbar machen.
   *
   * Die Anlage wird nur alle 30 s abgefragt; ohne Rückmeldung drückt man und
   * nichts passiert. Deshalb drei Stufen: „wird übertragen" während des
   * Aufrufs, danach „wird ausgeführt …", solange die Anlage den neuen Zustand
   * noch nicht zurückmeldet, und erst dann „übernommen ✓".
   *
   * Ohne `bestaetigt` bleibt es bei den ersten beiden Stufen – bei einer
   * Taste ohne Zustand gibt es nichts, worauf man warten könnte.
   */
  async _uebertragen(anzeige, aufruf, bestaetigt, kennung) {
    // Ein neuer Auftrag löst den alten ab – sonst hinge die Anzeige an einer
    // Bestätigung, auf die niemand mehr wartet. Das gilt **auch über Tasten
    // hinweg**, wenn beide dieselbe Entität stellen: Wer den Sollwert
    // verschiebt und dann Eco drückt, hat den ersten Auftrag selbst
    // überstimmt. Der wartete bis dahin drei Minuten auf eine Temperatur, die
    // nie mehr kommt, und „wird ausgeführt …" blieb daneben stehen.
    this._wartend = this._wartend.filter((vorgang) => {
      const abgeloest =
        vorgang.anzeige === anzeige || (!!kennung && vorgang.kennung === kennung);
      if (abgeloest && vorgang.anzeige !== anzeige) this._loeschen(vorgang.anzeige);
      return !abgeloest;
    });
    const auftrag = { anzeige, kennung, nachfolger: null };
    this._unterwegs.forEach((frueher) => {
      if (frueher.anzeige === anzeige || (!!kennung && frueher.kennung === kennung)) frueher.nachfolger = auftrag;
    });
    this._unterwegs.add(auftrag);
    anzeige.freigabe = null;
    anzeige.dataset.belegt = "1";
    anzeige.className = "rueckmeldung laeuft";
    anzeige.textContent = this._t("wird übertragen …");
    try {
      await aufruf();
    } catch (err) {
      console.warn("HeatNexus: Befehl abgelehnt", err);
      // Die Zeile gehört schon dem nächsten Auftrag.
      if (auftrag.nachfolger && auftrag.nachfolger.anzeige === anzeige) return false;
      anzeige.className = "rueckmeldung fehler";
      anzeige.textContent = this._t("nicht übernommen");
      this._freigeben(anzeige, RUECKMELDUNG_MS);
      return false;
    } finally {
      this._unterwegs.delete(auftrag);
    }

    // Überholt, während der Aufruf lief: Auf diesen Stand wartet niemand mehr.
    if (auftrag.nachfolger) {
      if (auftrag.nachfolger.anzeige !== anzeige) this._loeschen(anzeige);
      return true;
    }

    if (!bestaetigt) {
      anzeige.className = "rueckmeldung erfolg";
      anzeige.textContent = this._t("übertragen ✓");
      this._freigeben(anzeige, RUECKMELDUNG_MS);
      return true;
    }

    anzeige.className = "rueckmeldung wartet";
    anzeige.textContent = this._t("wird ausgeführt …");
    // Die Sicht der Anlage geht mit: Bestätigt wird später, aus der ganzen Fläche heraus.
    this._wartend.push({ anzeige, bestaetigt, kennung, seit: Date.now(), sicht: this });
    this._pruefeWartende();
    return true;
  }

  /** Eine Rückmeldung sofort räumen – ohne Text, ohne Wartezeit. */
  _loeschen(anzeige) {
    delete anzeige.dataset.belegt;
    anzeige.className = "rueckmeldung";
    anzeige.textContent = "";
  }

  /**
   * Die Anzeige nach kurzer Zeit wieder dem Zustand überlassen.
   *
   * Der Text wird hier gelöscht, nicht von den Bindungen. Nur die wenigsten
   * schreiben die Zeile ohnehin neu – bei den übrigen blieb „übernommen ✓"
   * für immer stehen, zuletzt beim Abbrechen einer Vorgabe. Wer die Zeile
   * besitzt, füllt sie im gleich folgenden `_aktualisieren` wieder.
   */
  _freigeben(anzeige, verzoegerung) {
    const freigabe = {};
    anzeige.freigabe = freigabe;
    this._zeitgeber(() => {
      // Ein neuer Auftrag an derselben Zeile hat die Anzeige inzwischen übernommen.
      if (anzeige.freigabe !== freigabe) return;
      delete anzeige.dataset.belegt;
      anzeige.className = "rueckmeldung";
      anzeige.textContent = "";
      this._aktualisieren();
    }, verzoegerung);
  }

  /**
   * Laufende Vorgänge prüfen.
   *
   * Läuft bei jedem Zustandswechsel mit – die Anlage meldet ihren neuen
   * Zustand mit dem nächsten Abruf, und genau darauf wird gewartet.
   */
  _pruefeWartende() {
    if (!this._wartend.length) return;
    const offen = [];
    this._wartend.forEach((vorgang) => {
      let fertig = false;
      try {
        fertig = vorgang.bestaetigt();
      } catch (err) {
        console.warn("HeatNexus: Zustand nicht prüfbar", err);
        fertig = true;
      }
      const sicht = vorgang.sicht || this;
      if (fertig) {
        vorgang.anzeige.className = "rueckmeldung erfolg";
        vorgang.anzeige.textContent = sicht._t("übernommen ✓");
        this._freigeben(vorgang.anzeige, RUECKMELDUNG_MS);
        return;
      }
      if (Date.now() - vorgang.seit > BESTAETIGUNG_MAX_MS) {
        vorgang.anzeige.className = "rueckmeldung";
        vorgang.anzeige.textContent = sicht._t("keine Rückmeldung");
        this._freigeben(vorgang.anzeige, RUECKMELDUNG_MS);
        return;
      }
      offen.push(vorgang);
    });
    this._wartend = offen;
  }

  /** Was unter einer Taste steht, wenn gerade nichts übertragen wird. */
  _tastenZustand(bereich, zustand, laeuft) {
    if (!zustand || zustand.state === "unavailable") return "";
    if (bereich === "button") {
      const zeitpunkt = new Date(zustand.state);
      if (Number.isNaN(zeitpunkt.getTime())) return this._t("noch nie ausgelöst");
      return this._zuletztText(zeitpunkt);
    }
    return this._t(laeuft ? "läuft" : "aus");
  }

  _zuletztText(zeitpunkt) {
    return this._tMit("zuletzt {zeit}", { zeit: zeitpunktText(zeitpunkt, this._hass, undefined, this._panelSprache()) });
  }

  /** „zuletzt …“ nach dem Beginn, den der Sensor der Freigabe führt; er zählt auch Befüllungen vom Bediengerät. */
  _zuletztLautAnlage(entity) {
    const zustand = entity && this._zustand(entity);
    const beginn = zustand && zustand.attributes && zustand.attributes.letzte_befuellung;
    return beginn ? this._zuletztText(new Date(beginn)) : "";
  }
  };
