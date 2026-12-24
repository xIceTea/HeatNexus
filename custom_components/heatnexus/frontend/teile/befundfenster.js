/**
 * Fenster eines Kennwerts der Auswertung: Zahl, Spur mit Achse, Bild, Tabelle, Listen und Tasten.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Kachel zeigt nur Name,
 * Zahl und Spur; alles Übrige und jede Eingabe steht hier.
 */

import { RAUMKLASSEN, raumanteile } from "./befundkachel.js";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const BefundFensterMixin = (Basis) =>
  class extends Basis {
    /** Das Fenster zu einer Kachel öffnen; es bleibt über einem Neuaufbau der Seite stehen. */
    _befundFensterOeffnen(stelle) {
      this._laufansicht = "laeufe";
      const schleier = knoten("div", "schleier");
      const dialog = knoten("div", "dialog befund-fenster");
      const titel = knoten("h3", "dialog-titel");
      const inhalt = knoten("div", "befund-detail");
      const leiste = knoten("div", "dialog-leiste");
      const schliessen = knoten("button", "dialog-taste", this._t("Schließen"));
      schliessen.type = "button";
      schliessen.addEventListener("click", () => this._befundFensterSchliessen());
      leiste.appendChild(schliessen);
      dialog.append(titel, inhalt, leiste);
      schleier.appendChild(dialog);
      const offen = { dialog, titel, inhalt, anlageId: stelle.anlageId, kennung: this._befundKennung(stelle), ort: stelle.ort };
      this._befundFensterFuellen(offen, stelle);
      offen.zu = this._dialogOeffnen(schleier, {
        fokus: schliessen,
        beiAbbruch: () => {
          if (this._befundOffen === offen) this._befundOffen = null;
        },
      });
      this._befundOffen = offen;
    }

    _befundFensterSchliessen() {
      const offen = this._befundOffen;
      this._befundOffen = null;
      if (offen) offen.zu();
    }

    /** Nach dem Laden zeigt ein offenes Fenster den neuen Stand; fehlt sein Kennwert, schließt es. */
    _befundFensterNeu() {
      const offen = this._befundOffen;
      if (!offen) return;
      const stelle = this._befundStelle(offen.anlageId, offen.kennung);
      if (!stelle) {
        this._befundFensterSchliessen();
        return;
      }
      const oben = offen.dialog.scrollTop;
      this._befundFensterFuellen(offen, { ...stelle, ort: offen.ort });
      this._uebersetzen(offen.inhalt);
      offen.dialog.scrollTop = oben;
    }

    /** Einen Kennwert im geladenen Stand wiederfinden. */
    _befundStelle(anlageId, kennung) {
      const stand = (this._befund || {})[anlageId];
      for (const abschnitt of (stand && stand.abschnitte) || []) {
        const b = abschnitt.befunde.find((befund) => `${abschnitt.kennung}|${befund.art}` === kennung);
        if (b) return { abschnitt, b, anlageId };
      }
      return null;
    }

    _befundFensterFuellen(offen, stelle) {
      offen.titel.textContent = this._befundTitel(stelle.b);
      while (offen.inhalt.firstChild) offen.inhalt.firstChild.remove();
      offen.inhalt.append(...this._befundDetail(stelle));
    }

    /** Alles unter dem Titel: Ort, Zahl, Spur, Bild, Tabelle, Listen und Tasten. */
    _befundDetail(stelle) {
      const b = stelle.b;
      const teile = [];
      if (stelle.ort) {
        const ort = knoten("div", "befund-leise befund-ort", stelle.ort);
        ort.dataset.roh = "";
        teile.push(ort);
      }
      if (b.art === "strompreis") return [...teile, this._spInhalt(b), this._befundDetailleiste(stelle)];
      if (b.art === "heizkosten") return [...teile, this._hkInhalt(b), this._befundDetailleiste(stelle)];
      teile.push(this._befundDetailkopf(b));
      const spur = this._befundLeer(b) ? this._spurLaeufe(b) : this._befundSpur(b);
      if (spur) {
        const bild = knoten("div", "befund-spur");
        bild.append(this._befundSpurKnoten(spur, { beschriftung: this._befundTitel(b) }), this._befundAchse(spur));
        teile.push(bild);
      }
      teile.push(
        this._befundLaeufe(b) || this._befundBildBenannt(b),
        this._befundTabelle(b),
        this._wartungBefuellgrad(stelle),
        this._befundVorschau(b),
        this._befundErledigt(b),
        this._befundLieferungen(b),
        b.art === "raeume" && (b.angaben || {}).zu_warm
          ? knoten("div", "befund-leise", this._t("Die Räume liegen meist mehr als 1\u202fK über dem Ziel. Der Heizkreis liefert mehr Wärme, als sie abnehmen. Laut Windhager-Anleitung hilft: Auslegungstemperatur oder Fußpunkt senken oder Behaglichkeit verringern."))
          : null,
        b.art === "heizgrenze" && b.status === "hinweis" ? this._befundHeizgrenzeHinweis(b) : null,
        this._befundDetailleiste(stelle)
      );
      return teile.filter(Boolean);
    }

    /** Die Ursache einer abweichenden Heizgrenze, sonst der Rat aus der Windhager-Anleitung. */
    _befundHeizgrenzeHinweis(b) {
      const a = b.angaben || {};
      const text = a.ursache === "raumsoll"
        ? this._tMit("Der Heizkreis schaltet schon bei {aus}\u202f°C aus. Die Steuerung schaltet auch aus, sobald es außen 1\u202fK wärmer ist als der Raumtemperatur-Sollwert. Dieser Sollwert liegt unter TA Heizbetrieb.", { aus: this._befundZahl(a.aus) })
        : this._t("Der Heizkreis heizt bei anderen Außentemperaturen als eingestellt. Laut Windhager-Anleitung hilft: Fühlerwerte, Betriebswahl und eingestellte Heizgrenzen prüfen.");
      return knoten("div", "befund-leise", text);
    }

    /** Zahl mit Beisatz und Zustandspunkt; ohne Ergebnis steht der Grund an ihrer Stelle. */
    _befundDetailkopf(b) {
      if (this._befundLeer(b)) {
        const ohne = knoten("div", "zp-ohne-fenster befund-ohne");
        ohne.appendChild(knoten("span", null, (b.angaben || {}).ereignis ? this._t("Noch kein Kaminkehrer-Einsatz.") : this._befundGrund(b)));
        return ohne;
      }
      const kopf = knoten("div", "befund-wert");
      const zahl = knoten("span", "zahl", this._befundKachelwert(b));
      const punkt = knoten("i", `befund-punkt st-${b.status}`);
      punkt.setAttribute("role", "img");
      punkt.setAttribute("aria-label", this._befundStandText(b.status));
      // Eine Frist ohne Datum nennt statt des Beisatzes, warum es fehlt.
      const ohneZahl = b.wert === null || b.wert === undefined;
      kopf.append(zahl, punkt, knoten("span", "neben", ohneZahl && !(b.angaben || {}).ereignis ? this._befundGrund(b) : this._befundBeisatz(b)));
      return kopf;
    }

    /** Die Tabelle des Fensters: Anteile der Räume, Vergleichswerte, Quelle und Verlässlichkeit. */
    _befundTabelle(b) {
      const zeilen = [...this._befundRaumzeilen(b), ...this._befundVergleichszeilen(b)];
      const liste = knoten("div", "befund-vergleich");
      zeilen.forEach(([text, wert, farbe]) => {
        const name = knoten("span");
        if (farbe) {
          const feld = knoten("i", "zp-feld");
          feld.style.background = farbe;
          name.appendChild(feld);
        }
        name.appendChild(knoten("span", null, text));
        liste.append(name, knoten("span", null, wert));
      });
      if (b.quelle) {
        const zustand = this._hass && this._hass.states[b.quelle];
        const quelle = knoten("span", "befund-quelle", (zustand && zustand.attributes.friendly_name) || this._t("Verlauf"));
        quelle.dataset.roh = "";
        liste.append(knoten("span", null, this._t("Quelle")), this._klickbar(quelle, b.quelle));
      }
      if (b.stufe && !this._befundLeer(b)) liste.append(knoten("span", null, this._t("Verlässlichkeit")), knoten("span", null, this._befundStufe(b.stufe)));
      return liste.children.length ? liste : null;
    }

    _befundRaumzeilen(b) {
      const jeRaum = (b.angaben || {}).je_raum;
      if (b.art !== "raeume" || !jeRaum) return [];
      const anteile = raumanteile(jeRaum);
      const zeilen = RAUMKLASSEN.map(([klasse, text, ton]) => [this._t(text), `${anteile[klasse]}\u202f%`, ton]);
      if (anteile.stunden) zeilen.push([this._t("Heizstunden"), this._tMit("{h}\u202fh", { h: this._befundZahl(anteile.stunden) }), null]);
      return zeilen;
    }

    /** Unten im Fenster: links die Eingaben, rechts leise die Wahl für die Übersicht, Verlauf und Erklärung. */
    _befundDetailleiste(stelle) {
      const b = stelle.b;
      const leiste = knoten("div", "befund-detailleiste");
      const eingabe = this._befundEingabe(b);
      if (eingabe) leiste.appendChild(eingabe);
      if (this._befundLeer(b) && ["raeume", "automatik", "messung"].includes(b.grund)) {
        const sprung = this._befundZurAutomatik();
        sprung.addEventListener("click", () => this._befundFensterSchliessen());
        leiste.appendChild(sprung);
      }
      leiste.append(knoten("span", "befund-luecke"), this._imBlickTaste(stelle));
      if (b.entity) {
        const verlauf = knoten("button", "zp-taste befund-leisetaste");
        verlauf.type = "button";
        verlauf.append(this._symbolKnoten("mdi:chart-line"), knoten("span", null, this._t("Verlauf")));
        leiste.appendChild(this._klickbar(verlauf, b.entity));
      }
      const hilfe = this._befundHilfe(b);
      if (hilfe) leiste.appendChild(this._fragezeichen(this._befundTitel(b), hilfe));
      return leiste;
    }
  };
