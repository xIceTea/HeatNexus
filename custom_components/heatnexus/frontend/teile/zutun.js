/**
 * Karte „Zu tun“ oben im Reiter „Wartung“: was jetzt eine Handlung verlangt, je Punkt eine Zeile mit Taste.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Karte rechnet nichts selbst: Meldungen,
 * Neustart und Ausfall kommen aus der Anlage, fällige Pflege und Vorrat aus dem Stand der Auswertung.
 */

import { STUFEN } from "./uebersicht.js";
import { kalenderdatumText } from "./zeit.js";

const REPARATUREN = "/config/repairs";
// Eine Info-Meldung verlangt keine Handlung und steht nur in der Übersicht.
const MELDUNGSSTUFEN = ["alarm", "fehler"];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

const hatZahl = (wert) => wert !== null && wert !== undefined;

export const ZuTunMixin = (Basis) =>
  class extends Basis {
    /** Die Karte; ohne Pflege, Vorrat und Anlass gibt es keine. `pflege` ohne, was der Kessel selbst erledigt. */
    _zuTun(anlage, pflege, lager) {
      const zeilen = () => this._zuTunZeilen(anlage, pflege, lager);
      if (!pflege.length && !lager.length && !zeilen().length) return null;
      const karte = this._karte("Zu tun");
      const zahl = knoten("span", "abzeichen fehler");
      karte.querySelector(".kartenkopf").appendChild(zahl);
      const liste = knoten("div", "zutun-liste");
      karte.appendChild(liste);
      // Neu gebaut wird nur bei geändertem Inhalt; sonst verlöre eine Taste bei jedem Abruf den Fokus.
      let stand = null;
      this._bindungen.push(() => {
        const offen = zeilen();
        const neu = JSON.stringify(offen, (feld, wert) => (feld === "stelle" ? undefined : wert));
        if (neu === stand) return;
        stand = neu;
        zahl.hidden = !offen.length;
        zahl.textContent = this._tMit(offen.length === 1 ? "{n} Hinweis" : "{n} Hinweise", { n: offen.length });
        const dringend = offen.some((zeile) => zeile.dringend);
        zahl.classList.toggle("alarm", dringend);
        zahl.classList.toggle("fehler", !dringend);
        liste.replaceChildren(...(offen.length ? offen.map((zeile) => this._zuTunZeile(zeile)) : [this._zuTunLeer(pflege)]));
      });
      return karte;
    }

    /** Alle Punkte, Dringendes zuerst. */
    _zuTunZeilen(anlage, pflege, lager) {
      const faellig = [...pflege, ...lager].filter((stelle) => this._befundZaehltAlsHinweis(stelle, new Set()));
      return [
        ...this._zuTunMeldung(anlage),
        ...this._zuTunAbruf((anlage.wartung || {}).abruf),
        ...this._zuTunZufuehrung(anlage),
        ...faellig.sort((a, b) => (a.b.wert ?? 0) - (b.b.wert ?? 0)).map((stelle) => this._zuTunFaellig(stelle)),
      ].sort((a, b) => Number(Boolean(b.dringend)) - Number(Boolean(a.dringend)));
    }

    /** Eine anliegende Fehler- oder Alarm-Meldung mit ihrem Klartext; Einzelheiten stehen in der Übersicht. */
    _zuTunMeldung(anlage) {
      const stufe = this._stoerungsstufe(anlage);
      if (!MELDUNGSSTUFEN.includes(stufe)) return [];
      const geraete = (anlage.stoerungen || []).filter((s) => this._stoerungAktiv(s)).map((s) => this._text(s.entity));
      const speicher = this._stoerspeicherEintraege(anlage.stoerspeicher).filter((e) => e.aktiv).map((e) => e.text);
      const texte = [...new Set((geraete.length ? geraete : speicher).filter(Boolean))];
      const taste = this._zuTunMeldungstaste(anlage);
      return [{ titel: this._t(STUFEN[stufe].haupt), angabe: texte.join(" · "), dringend: stufe === "alarm", taste }];
    }

    /** Der Weg zur Meldung: die Übersicht, wenn sie die Karte zeigt, sonst das Fenster der Meldungsliste. */
    _zuTunMeldungstaste(anlage) {
      const gezeigt = !this._reiterVersteckt().has("uebersicht") && !this._karteAusgeblendet("uebersicht", anlage, "stoerungen");
      if (gezeigt) return { text: this._t("Zur Übersicht"), art: "uebersicht" };
      if (!anlage.stoerspeicher) return null;
      return { text: this._t("Meldungsliste öffnen"), oeffnen: () => this._stoerspeicherFenster(anlage) };
    }

    /** Ein fälliger Neustart des InfoWIN Touch und ein Ausfall von Modbus TCP. */
    _zuTunAbruf(abruf) {
      if (!abruf) return [];
      const zeilen = [];
      const stufe = this._abrufStufe(abruf.touch ? abruf.protokoll : null);
      if (stufe) {
        zeilen.push({
          titel: this._t(stufe === "dringend" ? "Neustart dringend" : "Neustart fällig"),
          angabe: this._t("InfoWIN Touch · Die Heizung kurz stromlos machen."),
          dringend: stufe === "dringend",
          // Reparaturen sieht nur, wer Administrator ist.
          taste: this._abrufDarf() ? { text: this._t("Zum Hinweis"), art: "reparaturen" } : null,
        });
      }
      if ((abruf.modbus || {}).ausfall) {
        zeilen.push({ titel: this._t("Modbus TCP antwortet nicht"), angabe: this._t("HeatNexus ruft die Werte so lange über HTTP ab.") });
      }
      return zeilen;
    }

    /** Die Freigabezeit sperrt die Saugzuführung länger, als eine Vollbefüllung bei Nennleistung reicht. */
    _zuTunZufuehrung(anlage) {
      return (((this._befund || {})[anlage.id] || {}).zufuehrung || []).map(({ geraet, von, bis, reicht_h: n }) => ({
        titel: this._t("Zuführung länger gesperrt, als eine Füllung reicht"),
        angabe: [
          geraet,
          this._tMit("gesperrt von {von} bis {bis} Uhr", { von, bis }),
          this._tMit("eine Füllung reicht bei Nennleistung {n} Stunden", { n }),
        ].join(" · "),
      }));
    }

    /** Eine fällige Pflege oder ein Vorrat, der zu Ende geht. */
    _zuTunFaellig(stelle) {
      const { b } = stelle;
      const vorrat = b.art === "brennstoff";
      // Der Termin steht im Titel; darunter der Rest, ohne Rest der Tag der letzten Pflege.
      const rest = vorrat ? this._befundKachelwert(b) : this._pflegerest(b) || this._zuTunZuletzt(b);
      return {
        titel: vorrat ? this._zuTunVorrat(b) : this._zuTunFrist(b),
        angabe: [stelle.abschnitt.titel, rest].filter(Boolean).join(" · "),
        taste: this._zuTunTaste(stelle),
        stelle,
      };
    }

    _zuTunZuletzt(b) {
      const { zuletzt } = b.angaben || {};
      return zuletzt ? this._tMit("zuletzt am {datum}", { datum: kalenderdatumText(zuletzt, this._hass, this._panelSprache()) }) : "";
    }

    /** „Reinigung in 3 Tagen fällig“; ohne Termin nur, dass sie fällig ist. */
    _zuTunFrist(b) {
      const name = this._befundTitel(b);
      if (!hatZahl(b.wert)) return this._tMit("{name} fällig", { name });
      const n = Math.round(b.wert);
      if (n === 0) return this._tMit("{name} heute fällig", { name });
      if (n > 0) return this._tMit(n === 1 ? "{name} morgen fällig" : "{name} in {n} Tagen fällig", { name, n });
      return this._tMit(n === -1 ? "{name} seit gestern fällig" : "{name} seit {n} Tagen fällig", { name, n: -n });
    }

    _zuTunVorrat(b) {
      const n = Math.round(b.wert ?? 0);
      if ((b.angaben || {}).leer || n <= 0) return this._t("Der Vorrat im Lager ist rechnerisch aufgebraucht");
      return this._tMit(n === 1 ? "Der Vorrat im Lager reicht noch {n} Tag" : "Der Vorrat im Lager reicht noch {n} Tage", { n });
    }

    /** Was sich hier eintragen lässt, trägt die Taste ein; sonst öffnet sie das Fenster des Kennwerts. */
    _zuTunTaste({ b }) {
      const eingabe = b.eingabe || {};
      if (b.art === "brennstoff" && eingabe.entity) return { text: this._t("Lieferung eintragen"), art: "lieferung" };
      if (eingabe.erledigt) return { text: this._t("Reinigung erledigt"), art: "erledigt" };
      return { text: this._t("Ansehen"), art: "fenster" };
    }

    _zuTunAusfuehren({ taste, stelle }) {
      if (taste.oeffnen) return taste.oeffnen();
      const b = stelle && stelle.b;
      if (taste.art === "lieferung") return this._befundBefuellung(b.eingabe.entity, b);
      if (taste.art === "erledigt") return this._befundErledigtDruecken(b.eingabe.erledigt, b);
      if (taste.art === "fenster") return this._befundFensterOeffnen(stelle);
      this._reiter = "uebersicht";
      this._gebaut = false;
      return this._zeichnen();
    }

    _zuTunZeile(eintrag) {
      const zeile = knoten("div", `zutun-zeile${eintrag.dringend ? " dringend" : ""}`);
      const text = knoten("div", "befund-band-text");
      const angabe = knoten("span", "befund-band-angabe", eintrag.angabe);
      angabe.dataset.roh = "";
      text.append(knoten("span", "befund-band-titel", eintrag.titel), angabe);
      zeile.append(knoten("i", "befund-punkt st-hinweis"), text);
      const { taste } = eintrag;
      if (taste && taste.art === "reparaturen") zeile.appendChild(this._abrufLink(taste.text, REPARATUREN));
      else if (taste) {
        const knopf = this._wartungTaste(taste.text, () => this._zuTunAusfuehren(eintrag));
        knopf.setAttribute("aria-label", `${taste.text}: ${eintrag.titel}`);
        zeile.appendChild(knopf);
      }
      return zeile;
    }

    /** „Nichts zu tun“ mit der nächsten Pflege, soweit ein Termin oder Rest bekannt ist; ohne jedes Datum fehlt die Grundlage. */
    _zuTunLeer(pflege) {
      const nach = (feld) => pflege.filter((stelle) => hatZahl(feld(stelle.b))).sort((x, y) => feld(x.b) - feld(y.b))[0];
      const mitTermin = nach((b) => b.wert);
      const naechste = mitTermin || nach((b) => (b.angaben || {}).rest_h);
      const zeile = knoten("div", "zutun-leer");
      const text = knoten("div", "befund-band-text");
      const unbekannt = !naechste && pflege.length > 0 && pflege.every((stelle) => stelle.b.grund === "zuletzt");
      text.appendChild(knoten("span", "befund-band-titel", this._t(unbekannt ? "Datum der letzten Pflege fehlt" : "Nichts zu tun")));
      if (naechste) {
        const name = this._befundTitel(naechste.b);
        const n = Math.round(naechste.b.wert);
        const angabe = mitTermin
          ? this._tMit(n === 1 ? "Nächste Pflege: {name} morgen" : "Nächste Pflege: {name} in {n} Tagen", { name, n })
          : this._tMit("Nächste Pflege: {name}, {rest}", { name, rest: this._befundFrist(naechste.b) });
        text.appendChild(knoten("span", "befund-band-angabe", angabe));
        const ohneDatum = [...new Set(pflege.filter((stelle) => stelle.b.grund === "zuletzt").map((stelle) => this._befundTitel(stelle.b)))];
        if (ohneDatum.length) text.appendChild(knoten("span", "befund-band-angabe", this._tMit("Datum fehlt: {name}", { name: ohneDatum.join(", ") })));
      }
      zeile.append(knoten("i", `befund-punkt st-${unbekannt ? "braucht_daten" : "unauffaellig"}`), text);
      return zeile;
    }
  };
