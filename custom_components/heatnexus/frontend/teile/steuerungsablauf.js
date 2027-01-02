/**
 * Seite „Einstellungen“: Adresse ändern, Steuerung hinzufügen und entfernen. Mixin von `heatnexus-panel.js`.
 * Prüfen und Speichern übernehmen die Abläufe von Home Assistant; hier stehen nur die Fenster dazu.
 */

import { knoten, roh } from "./einstellungsfelder.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const EINTRAG_AENDERN = "config/config_entries/flow";
const OPTIONEN = "config/config_entries/options/flow";

// An welchem Feld eine Meldung des Ablaufs steht; jede andere steht unter den Feldern.
const FELD_ZUR_MELDUNG = {
  cannot_connect: "host",
  reserviertes_netz: "host",
  name_unbekannt: "host",
  already_configured: "host",
  andere_steuerung: "host",
  steuerung_eingerichtet: "host",
  ungueltige_adresse: "host",
  ungueltiger_port: "port",
  invalid_auth: "password",
};
const T_BLEIBT = t("Leer lassen, wenn es gleich bleibt.");
const T_ENTFERNEN = t("HeatNexus entfernt auch Geräte, Entitäten und Automatik dieser Steuerung. Das lässt sich nicht rückgängig machen.");
const T_MIT_AUTOMATIK = t("HeatNexus entfernt auch Geräte, Entitäten und Automatik dieser Steuerung. Vorher nimmt die Automatik ihre Eingriffe an der Heizung zurück. Das Entfernen lässt sich nicht rückgängig machen.");
const T_ABGELAUFEN = t("Die Rückfrage ist abgelaufen, zum Beispiel durch einen Neustart von Home Assistant. Die Steuerung wurde nicht entfernt. Bitte entferne sie noch einmal.");
const T_UNGEWISS = t("Die Verbindung war unterbrochen. Prüfe die Steuerung in der Liste.");
export const ABGELAUFEN = "abgelaufen";
// Steuerung und LON-Bridge
const UEBLICHE_PORTS = [80, 7654];
const OHNE_ANGABE = ["", "0", "–"];

/** Ein Ablauf von Home Assistant. Er beginnt mit der ersten Eingabe; `beenden` räumt ihn dort wieder ab. */
export class Ablauf {
  constructor(hass, pfad, anfang) {
    Object.assign(this, { hass, pfad, anfang, kennung: null, beendet: false, namensfeld: null, ungewiss: false });
  }

  /** Eine Eingabe schicken; `null`, wenn der Ablauf inzwischen beendet ist. Eine Zustimmung beginnt nie einen neuen. */
  async senden(eingabe, { neuBeginnen = true } = {}) {
    const lief = Boolean(this.kennung);
    try {
      for (const [stelle, schritt] of lief ? [] : [...this.anfang.entries()]) {
        const antwort = await this._schicken(schritt);
        if (!this.kennung) return antwort;
        if (!Object.keys(antwort.errors || {}).length) continue;
        // Was Home Assistant jetzt ablehnt, fragt sein Formular neu.
        this.anfang.length = stelle;
        return antwort;
      }
      return await this._schicken(eingabe);
    } catch (err) {
      if (this.beendet) return null;
      const { status_code: status, body } = err || {};
      if (status === 400 && body && body.errors) return { type: "form", errors: body.errors };
      // Blieb eine Antwort aus, kann die Eingabe angekommen sein; ein Neubeginn legte alles doppelt an.
      if (status !== 404) this.ungewiss = true;
      if (status !== 404 || !lief) throw err;
      // Nach einem Neustart kennt Home Assistant den Ablauf nicht mehr.
      this.kennung = null;
      return neuBeginnen && !this.ungewiss ? this.senden(eingabe) : { type: "abort", reason: ABGELAUFEN };
    }
  }

  /** Den Benutzernamen nimmt Home Assistant nur an, solange sein Formular danach fragt. */
  async _schicken({ username, ...eingabe }) {
    const daten = this.namensfeld && username !== undefined ? { ...eingabe, username } : eingabe;
    const antwort = await this.hass.callApi("POST", this.kennung ? `${this.pfad}/${this.kennung}` : this.pfad, daten);
    this.kennung = ["abort", "create_entry"].includes(antwort.type) ? null : antwort.flow_id;
    this.namensfeld = (antwort.data_schema || []).find(({ name }) => name === "username") || null;
    if (!this.beendet || !this.kennung) return antwort;
    this.beenden();
    return null;
  }

  beenden() {
    this.beendet = true;
    const { kennung } = this;
    this.kennung = null;
    if (!kennung) return;
    this.hass.callApi("DELETE", `${this.pfad}/${kennung}`).catch((err) => {
      if (!err || err.status_code !== 404) console.warn("HeatNexus: Ablauf konnte nicht beendet werden", err && err.status_code);
    });
  }
}

export const SteuerungsablaufMixin = (Basis) =>
  class extends Basis {
    // --- Zeilen auf der Seite --------------------------------------------------

    _esAdresstaste(eintrag, stelle, steuerung) {
      const taste = knoten("button", "dialog-taste es-taste", this._t("Adresse oder Passwort ändern"));
      return this._esAblauftaste(taste, `adresse|${eintrag}|${stelle}`, () => this._esAdresseAendern(eintrag, stelle, steuerung));
    }

    _esHinzufuegenzeile(eintrag) {
      const zeile = knoten("button", "es-listenzeile es-tun");
      zeile.append(this._symbolKnoten("mdi:plus"), knoten("span", "es-name", this._t("Steuerung hinzufügen")));
      return this._esAblauftaste(zeile, `neu|${eintrag}`, () => this._esSteuerungHinzufuegen(eintrag));
    }

    _esEntfernenzeile(eintrag, steuerung) {
      const zeile = knoten("button", "es-zeile es-weiter es-gefahr");
      zeile.appendChild(knoten("span", "es-name", this._t("Steuerung entfernen")));
      return this._esAblauftaste(zeile, `entfernen|${eintrag}|${steuerung.adresse}`, () => this._esSteuerungEntfernen(eintrag, steuerung));
    }

    /** Eine Taste, die einen Ablauf öffnet; solange der Eintrag neu lädt, ist sie gesperrt. */
    _esAblauftaste(taste, feld, tun) {
      taste.type = "button";
      taste.dataset.feld = feld;
      taste.disabled = Boolean(this._es.wartetBis);
      taste.addEventListener("click", async () => {
        if (this._es.speichert || taste.disabled) return;
        taste.disabled = true;
        try {
          await tun();
        } finally {
          taste.disabled = Boolean(this._es && this._es.wartetBis);
          // Gesperrt nahm die Taste den Fokus beim Schließen des Fensters nicht an.
          if (!taste.disabled && !this.shadowRoot.activeElement) taste.focus();
        }
      });
      return taste;
    }

    // --- Abläufe -----------------------------------------------------------------

    _esAdresseAendern(eintrag, stelle, { adresse, port, zugang, lon_bridge: bridge }) {
      return this._esZugangsfenster({
        titel: t("Adresse oder Passwort ändern"),
        frage: this._t("Geräte, Entitäten und Verlauf bleiben erhalten."),
        ja: t("Prüfen und speichern"),
        vorgabe: { host: adresse, port, password: "" },
        hinweise: { password: T_BLEIBT },
        namen: bridge ? { host: t("IP-Adresse der LON-Bridge") } : {},
        ablauf: new Ablauf(this._hass, EINTRAG_AENDERN, [{ handler: "heatnexus", entry_id: eintrag }]),
        senden: ({ password, ...werte }) => ({ anlage: adresse, ...werte, ...(password ? { password } : {}) }),
        erfolg: "reconfigure_successful",
        fertig: ({ host, username }) => {
          if (this._es) this._es.umzug = host === adresse ? null : { eintrag, stelle, alt: adresse };
          this._esAblaufFertig(host === adresse && (username === undefined || username === zugang) ? "laedt_neu" : "liest_neu_ein", "Einstellungen gespeichert.");
        },
      });
    }

    _esSteuerungHinzufuegen(eintrag) {
      return this._esZugangsfenster({
        titel: t("Steuerung hinzufügen"),
        ja: t("Prüfen und hinzufügen"),
        vorgabe: { label: "", host: "", port: 80, password: "" },
        ablauf: new Ablauf(this._hass, OPTIONEN, [{ handler: eintrag }, { next_step_id: "steuerung_neu" }]),
        senden: (werte) => werte,
        erfolg: "steuerung_hinzugefuegt",
        fertig: () => this._esAblaufFertig("liest_neu_ein", this._esAblauftexte().meldungen.steuerung_hinzugefuegt),
      });
    }

    /** Der Ablauf nennt zuerst, was an der Steuerung hängt; entfernt wird sie erst nach der Rückfrage. */
    async _esSteuerungEntfernen(eintrag, { name, adresse }) {
      const es = this._es;
      const ablauf = new Ablauf(this._hass, OPTIONEN, [{ handler: eintrag }, { next_step_id: "steuerung_entfernen" }]);
      const auskunft = await this._esAblaufSenden(ablauf, { host: adresse });
      const angaben = auskunft && auskunft.description_placeholders;
      if (this._es !== es || !angaben || !("geraete" in angaben)) {
        ablauf.beenden();
        if (auskunft && this._es === es) this._melden(this._esAblaufmeldung(auskunft).text);
        return;
      }
      const liste = knoten("dl", "dialog-vergleich");
      [["Geräte", angaben.geraete], ["Automatik", angaben.automatiken], ["Wärmequellen", angaben.quellen]]
        .filter(([, wert]) => !OHNE_ANGABE.includes(String(wert)))
        .forEach(([titel, wert]) => liste.append(knoten("dt", "", this._t(titel)), roh("dd", "", wert)));
      const frage = this._t(OHNE_ANGABE.includes(String(angaben.automatiken)) ? T_ENTFERNEN : T_MIT_AUTOMATIK);
      const entfernt = await this._bestaetigen(this._tRoh("{name} entfernen?", { name }), frage, null, {
        ja: "Steuerung entfernen",
        art: "verwerfen",
        klasse: "es-dialog",
        roh: true,
        inhalt: liste.children.length ? [liste] : [],
        weiter: async () => {
          const antwort = await this._esAblaufSenden(ablauf, { verstanden: true }, { neuBeginnen: false });
          if (!antwort) return undefined;
          const { schluessel, text } = this._esAblaufmeldung(antwort);
          if (schluessel !== "steuerung_entfernt") {
            this._melden(text);
            return false;
          }
          if (this._es) this._es.ziel = null;
          this._esEntwurfVerwerfen(eintrag, adresse);
          this._esAblaufFertig("laedt_neu", text);
          return true;
        },
      });
      if (!entfernt) ablauf.beenden();
    }

    /** Home Assistant lädt den Eintrag neu; auch wer die Seite verlässt, bekommt danach den neuen Stand. */
    _esAblaufFertig(folge, meldung) {
      if (this._abgebaut) return;
      this._neuesNachLaden();
      if (this._es) this._esAuffrischen(folge, meldung);
      else this._melden(meldung);
    }

    // --- Fenster mit Adresse und Zugang --------------------------------------------

    /** Das Fenster bleibt offen, bis der Ablauf die Eingabe annimmt; Schließen beendet ihn. */
    async _esZugangsfenster({ titel, frage = null, ja, vorgabe, hinweise = {}, namen = {}, ablauf, senden, erfolg, fertig }) {
      const felder = Object.entries(vorgabe).map(([name, wert]) => this._esFensterfeld(name, wert, hinweise[name], namen[name]));
      const stand = knoten("div", "es-unter es-fensterstand");
      stand.setAttribute("role", "status");
      const formular = knoten("div", "es-fenster");
      formular.append(...felder.map((feld) => (feld.name === "port" ? this._esPortklappe(feld) : feld.element)), stand);
      let absenden = null;
      formular.addEventListener("keydown", (ereignis) => {
        if (ereignis.key === "Enter" && ereignis.target.tagName === "INPUT" && !absenden.disabled) absenden.click();
      });
      const melden = (feld, text) => {
        felder.forEach((f) => f.melden(f.name === feld ? text : ""));
        const ort = felder.find((f) => f.name === feld);
        stand.textContent = ort ? "" : text;
        stand.classList.toggle("es-fehler", !ort && Boolean(text));
        if (text) (ort || felder[0]).eingabe.focus();
      };
      // Nach einer abgelehnten Anmeldung fragt der Ablauf auch nach dem Benutzernamen.
      const namensfeldAbgleichen = () => {
        const stelle = felder.findIndex(({ name }) => name === "username");
        if (Boolean(ablauf.namensfeld) === stelle >= 0) return;
        if (stelle >= 0) {
          felder.splice(stelle, 1)[0].element.remove();
          return;
        }
        const passwort = felder.findIndex(({ name }) => name === "password");
        const feld = this._esFensterfeld("username", ablauf.namensfeld.default || "");
        formular.insertBefore(feld.element, felder[passwort].element);
        felder.splice(passwort, 0, feld);
      };
      const angenommen = await this._bestaetigen(this._t(titel), frage, null, {
        ja,
        klasse: "es-dialog",
        inhalt: [formular],
        fokus: felder[0].eingabe,
        taste: (taste) => (absenden = taste),
        weiter: async () => {
          melden("", "");
          stand.textContent = this._t("Die Verbindung wird geprüft …");
          const werte = Object.fromEntries(felder.map(({ name, wert }) => [name, wert()]));
          // Der Ablauf führt den Port in einem eigenen Abschnitt.
          const { port, ...zugang } = werte;
          const antwort = await this._esAblaufSenden(ablauf, senden({ ...zugang, anschluss: { port } }));
          if (!antwort) return undefined;
          if (antwort.reason === ABGELAUFEN) {
            this._melden(T_UNGEWISS);
            this._esLesen();
            return false;
          }
          const { schluessel, feld, text } = this._esAblaufmeldung(antwort);
          if (antwort.type === "abort" && schluessel === erfolg) {
            fertig(werte);
            return true;
          }
          namensfeldAbgleichen();
          melden(feld, text);
          return undefined;
        },
      });
      felder.forEach(({ name, eingabe }) => name === "password" && (eingabe.value = ""));
      if (!angenommen) ablauf.beenden();
    }

    /** Der Port steht eingeklappt, solange er üblich ist; eine Meldung dazu klappt ihn auf. */
    _esPortklappe(feld) {
      const klappe = knoten("details", "es-klappliste es-portklappe");
      klappe.open = !UEBLICHE_PORTS.includes(Number(feld.eingabe.value));
      const kopf = knoten("summary");
      kopf.append(knoten("span", null, this._t("Anderer Port")), this._symbolKnoten("mdi:chevron-down", "pfeil"));
      klappe.append(kopf, feld.element);
      const { melden } = feld;
      feld.melden = (text) => {
        if (text) klappe.open = true;
        melden(text);
      };
      return klappe;
    }

    _esFensterfeld(name, vorgabe, hinweis, eigenerName = null) {
      const element = knoten("div", "es-fensterfeld");
      const titel = roh("label", "es-name", eigenerName ? this._t(eigenerName) : name === "password" ? this._t("Passwort") : this._esAblauftexte().felder[name] || name);
      const fehler = knoten("div", "es-unter es-fehler");
      fehler.id = `es-fensterfehler-${name}`;
      fehler.dataset.roh = "";
      fehler.hidden = true;
      const eingabe = this._esFenstereingabe(name, vorgabe);
      eingabe.id = titel.htmlFor = `es-fenster-${name}`;
      element.append(titel, eingabe, ...(hinweis ? [knoten("div", "es-unter", this._t(hinweis))] : []), fehler);
      const melden = (text) => {
        fehler.textContent = text;
        fehler.hidden = !text;
        eingabe.setAttribute("aria-invalid", String(Boolean(text)));
        eingabe.setAttribute("aria-describedby", fehler.id);
      };
      const wert = () => (name === "port" ? Number(eingabe.value) : name === "password" ? eingabe.value : eingabe.value.trim());
      return { name, element, melden, eingabe, wert };
    }

    _esFenstereingabe(name, vorgabe) {
      const eingabe = knoten("input", "es-eingabe");
      eingabe.type = { port: "number", password: "password" }[name] || "text";
      // „new-password“ hält den Browser davon ab, das Passwort von Home Assistant einzusetzen.
      eingabe.setAttribute("autocomplete", name === "password" ? "new-password" : "off");
      eingabe.value = String(vorgabe);
      return eingabe;
    }

    // --- Antworten --------------------------------------------------------------------

    /** Feldnamen und Meldungen vom Server, in der Sprache der Oberfläche. */
    _esAblauftexte() {
      return { felder: {}, meldungen: {}, quellen: {}, ...((this._neues && this._neues.ablauf) || {}) };
    }

    /** Senden, ohne zu werfen. Ins Protokoll kommt nur der Status, nie die Eingabe. */
    async _esAblaufSenden(ablauf, eingabe, optionen) {
      try {
        return await ablauf.senden(eingabe, optionen);
      } catch (err) {
        console.warn("HeatNexus: Ablauf von Home Assistant fehlgeschlagen", err && err.status_code);
        return { type: "form", errors: { base: "unknown" } };
      }
    }

    /** Schlüssel, Feld und Text zu einer Antwort; ein Fehler aus dem Formular trägt den Namen seines Felds. */
    _esAblaufmeldung({ reason, errors, description_placeholders: werte }) {
      const meldungen = { ...this._esAblauftexte().meldungen, [ABGELAUFEN]: this._t(T_ABGELAUFEN) };
      const [ort, grund] = reason ? ["base", reason] : Object.entries(errors || {})[0] || ["base", "unknown"];
      // Einen Fehler im Abschnitt „Anderer Port“ meldet Home Assistant ohne Feld, nur mit dem Pfad im Text.
      const amPort = ort === "base" ? /\bport\b/.test(String(grund)) : ["port", "anschluss"].includes(ort);
      const gemeint = amPort ? "ungueltiger_port" : ort === "base" ? String(grund) : "unknown";
      const schluessel = gemeint in meldungen ? gemeint : "unknown";
      const vorlage = meldungen[schluessel] || this._t("Unerwarteter Fehler. Einzelheiten stehen im Protokoll von Home Assistant.");
      const text = Object.entries(werte || {}).reduce((satz, [name, wert]) => satz.split(`{${name}}`).join(wert), vorlage);
      return { schluessel: gemeint, feld: FELD_ZUR_MELDUNG[schluessel] || "", text };
    }
  };
