/**
 * Rückmeldung an der Taste eines Kennwerts: nach „Erledigt“ und „Anpassen“ zeigt sie, was gerade geschieht.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Der Stand hängt am Kennwert statt an
 * der Taste, weil die Kachel mit jedem neuen Stand neu entsteht.
 */

import { RUECKMELDUNG_MS } from "../ordnung.js";

// Wann nach dem Zurücksetzen nachgesehen wird; im Schongang kommt der nächste Abruf erst nach einer Minute.
const NACHSEHEN_S = [4, 10, 20, 40, 70];
const AUFGEBEN_S = 90;

const HOLEN = "wird aktualisiert …";
const FERTIG = "aktualisiert ✓";

const schluessel = (b) => `${b.art}|${(b.eingabe || {}).entity}`;

export const VorgangMixin = (Basis) =>
  class extends Basis {
    // Je Kennwert: `text` an der Taste und, solange der Kessel noch nicht geantwortet hat, sein Stand `vorher`.
    _vorgaenge = new Map();

    /** Mit dem Abbau enden die Zeitgeber; ohne sie bliebe die Taste nach dem Wiedereinhängen gesperrt. */
    disconnectedCallback() {
      if (super.disconnectedCallback) super.disconnectedCallback();
      this._vorgaenge.clear();
    }

    /** Die Taste zeigt den laufenden Vorgang ihres Kennwerts, sonst ihre Beschriftung. */
    _vorgangAn(taste, b, name = "") {
      const text = taste.textContent;
      taste.dataset.vorgang = schluessel(b);
      taste._vorgangZeigen = () => {
        const vorgang = this._vorgaenge.get(schluessel(b));
        taste.textContent = vorgang ? this._t(vorgang.text) : text;
        taste.disabled = Boolean(vorgang);
        taste.classList.toggle("laeuft", Boolean(vorgang && vorgang.vorher));
        taste.classList.toggle("erfolg", Boolean(vorgang && !vorgang.vorher));
        if (name) taste.setAttribute("aria-label", `${taste.textContent}: ${name}`);
      };
      taste._vorgangZeigen();
      return taste;
    }

    _vorgaengeZeigen() {
      this.shadowRoot.querySelectorAll("[data-vorgang]").forEach((taste) => taste._vorgangZeigen && taste._vorgangZeigen());
    }

    /** Eingetragen ist sofort gültig; die Taste bestätigt es kurz. */
    _vorgangFertig(b) {
      const vorgang = { text: FERTIG };
      this._vorgaenge.set(schluessel(b), vorgang);
      this._vorgaengeZeigen();
      this._zeitgeber(() => this._vorgangBeenden(b, vorgang), RUECKMELDUNG_MS);
    }

    /** Der Kessel hat angenommen; seinen neuen Zähler meldet erst ein späterer Abruf. */
    _vorgangHolen(b) {
      const vorgang = { text: HOLEN, vorher: { ...(b.angaben || {}) }, b };
      this._vorgaenge.set(schluessel(b), vorgang);
      this._vorgaengeZeigen();
      const offen = () => this._vorgaenge.get(schluessel(b)) === vorgang;
      NACHSEHEN_S.forEach((s) => this._zeitgeber(() => offen() && this._befundLaden(), s * 1000));
      this._zeitgeber(() => {
        if (!offen()) return;
        this._vorgangBeenden(b, vorgang);
        this._melden(this._t("Der Kessel hat noch keinen neuen Zählerstand gemeldet."));
      }, AUFGEBEN_S * 1000);
    }

    _vorgangBeenden(b, vorgang) {
      if (this._vorgaenge.get(schluessel(b)) !== vorgang) return;
      this._vorgaenge.delete(schluessel(b));
      this._vorgaengeZeigen();
    }

    /** Nach jedem Laden: Wo der Zähler neu begonnen hat oder der Tag eingetragen ist, ist der Vorgang fertig. */
    _vorgaengePruefen() {
      const wartend = [...this._vorgaenge.values()].filter((vorgang) => vorgang.vorher);
      if (!wartend.length) return;
      const alle = Object.values(this._befund || {}).flatMap((stand) => (stand.abschnitte || []).flatMap((a) => a.befunde));
      wartend.forEach(({ b, vorher }) => {
        const neu = alle.find((befund) => schluessel(befund) === schluessel(b));
        const jetzt = (neu && neu.angaben) || null;
        if (jetzt && (jetzt.zuletzt !== vorher.zuletzt || Number(jetzt.rest_h) > Number(vorher.rest_h))) this._vorgangFertig(b);
      });
    }
  };
