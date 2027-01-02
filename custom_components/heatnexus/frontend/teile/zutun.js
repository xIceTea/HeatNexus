/**
 * Karte „Zu tun“ oben im Reiter „Wartung“: was jetzt eine Handlung verlangt, je Punkt eine Zeile mit Taste.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Karte rechnet nichts selbst: Meldungen,
 * Neustart und Ausfall kommen aus der Anlage, fällige Pflege und Vorrat aus dem Stand der Auswertung. Steht
 * nichts an, ist die Karte ausgeblendet.
 */

import { knoten } from "./einstellungsfelder.js";
import { STUFEN } from "./uebersicht.js";

const REPARATUREN = "/config/repairs";
// Eine Info-Meldung verlangt keine Handlung und steht nur in der Übersicht.
const MELDUNGSSTUFEN = ["alarm", "fehler"];

const hatZahl = (wert) => wert !== null && wert !== undefined;

export const ZuTunMixin = (Basis) =>
  class extends Basis {
    /** Die Karte, ausgeblendet bis etwas ansteht; mit dem Anlagenzustand erscheint auch ein späterer Ausfall.
        `pflege` ohne, was der Kessel selbst erledigt. */
    _zuTun(anlage, pflege, lager) {
      const zeilen = () => this._zuTunZeilen(anlage, pflege, lager);
      if (!anlage.anlagenzustand && !pflege.length && !lager.length && !zeilen().length) return null;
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
        karte.hidden = !offen.length;
        zahl.textContent = this._tMit(offen.length === 1 ? "{n} Hinweis" : "{n} Hinweise", { n: offen.length });
        const dringend = offen.some((zeile) => zeile.dringend);
        zahl.classList.toggle("alarm", dringend);
        zahl.classList.toggle("fehler", !dringend);
        liste.replaceChildren(...offen.map((zeile) => this._zuTunZeile(zeile)));
      });
      return karte;
    }

    /** Alle Punkte, Dringendes zuerst. */
    _zuTunZeilen(anlage, pflege, lager) {
      const faellig = [...pflege, ...lager].filter((stelle) => this._befundZaehltAlsHinweis(stelle, new Set()));
      return [
        ...this._zuTunAusfall(anlage),
        ...this._zuTunModul(anlage),
        ...this._zuTunMeldung(anlage),
        ...this._zuTunAbruf((anlage.wartung || {}).abruf),
        ...this._zuTunZufuehrung(anlage),
        ...faellig.sort((a, b) => (a.b.wert ?? 0) - (b.b.wert ?? 0)).map((stelle) => this._zuTunFaellig(stelle)),
      ].sort((a, b) => Number(Boolean(b.dringend)) - Number(Boolean(a.dringend)));
    }

    /** Die Steuerung schweigt; ohne sie stimmt auch der übrige Stand nur bis zu diesem Zeitpunkt. */
    _zuTunAusfall(anlage) {
      const ausfall = this._ausfall(anlage);
      if (!ausfall) return [];
      const mit = "Seit {zeit} Uhr. Strom und Netzwerk der Steuerung prüfen.";
      const angabe = this._ausfallSatz(ausfall, mit, "Strom und Netzwerk der Steuerung prüfen.");
      return [{ titel: this._ausfallTitel(ausfall, "Steuerung antwortet nicht"), angabe, dringend: true, taste: this._zuTunAusfallweg(anlage) }];
    }

    /** Den Sender schaltet der Nutzer auf der Seite der Bridge ein; alles andere erklärt der Hinweis. */
    _zuTunAusfallweg(anlage) {
      const { grund } = this._ausfall(anlage);
      if (!anlage.bridge_seite || grund !== "lon_sender_aus") return this._zuTunReparatur();
      return { art: "bridge", seite: anlage.bridge_seite };
    }

    /** Module, die nicht antworten, während die Steuerung selbst erreichbar ist. */
    _zuTunModul(anlage) {
      const module = this._stummeModule(anlage);
      if (!module.length) return [];
      const angabe = `${module.join(" · ")} · ${this._t("Stromversorgung und Busleitung prüfen.")}`;
      return [{ titel: this._t("Modul antwortet nicht"), angabe, dringend: true, taste: this._zuTunReparatur() }];
    }

    /** Der Weg zum Hinweis unter Reparaturen; den sieht nur, wer Administrator ist. */
    _zuTunReparatur() {
      return this._abrufDarf() ? { text: this._t("Zum Hinweis"), art: "reparaturen" } : null;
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
          taste: this._zuTunReparatur(),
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
        titel: this._t("Sperrzeit der Zuführung prüfen"),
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
      return zuletzt ? this._tMit("zuletzt am {datum}", { datum: this._kalenderdatum(zuletzt) }) : "";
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

    /** Dieselbe Taste wie am Fuß der Kachel; lässt sich nichts eintragen, öffnet sie das Fenster des Kennwerts. */
    _zuTunTaste({ b }) {
      const aktion = this._befundAktion(b);
      return aktion ? { text: aktion.text, art: "eintragen" } : { text: this._t("Ansehen"), art: "fenster" };
    }

    _zuTunAusfuehren({ taste, stelle }) {
      if (taste.oeffnen) return taste.oeffnen();
      if (taste.art === "eintragen") return this._befundAktion(stelle.b).tun();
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
      if (taste && taste.art === "bridge") zeile.appendChild(this._bridgeSeitenlink(taste.seite));
      else if (taste && taste.art === "reparaturen") zeile.appendChild(this._abrufLink(taste.text, REPARATUREN));
      else if (taste) {
        const knopf = this._wartungTaste(taste.text, () => this._zuTunAusfuehren(eintrag));
        knopf.setAttribute("aria-label", `${taste.text}: ${eintrag.titel}`);
        zeile.appendChild(taste.art === "eintragen" ? this._vorgangAn(knopf, eintrag.stelle.b, eintrag.titel) : knopf);
      }
      return zeile;
    }
  };
