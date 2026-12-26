/**
 * Seite „Einstellungen“, Bereich „Wärmequellen“: hinzufügen, ändern und entfernen. Mixin von `heatnexus-panel.js`.
 * Felder, Vorgaben, Auswahl, Prüfung und Texte kommen aus dem Ablauf von Home Assistant.
 */

import { knoten, roh } from "./einstellungsfelder.js";
import { ABGELAUFEN, Ablauf } from "./steuerungsablauf.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const ABLAUF = "config/config_entries/subentries/flow";
const LOESCHEN = "config_entries/subentries/delete";
const TYP = "waermequelle";
// Die Schritte des Ablaufs: Der erste fragt die Steuerung ab, der letzte nennt seine Entität in der Frage.
const SCHRITT_STEUERUNG = "user";
const SCHRITT_LETZTER = "regel";
const T_ENTFERNEN = t("HeatNexus entfernt auch Gerät und Entitäten dieser Wärmequelle. Das lässt sich nicht rückgängig machen.");
const T_MIT_BUCH = t("HeatNexus entfernt auch Gerät und Entitäten dieser Wärmequelle, dazu gezählte Säcke und Reinigungen. Das lässt sich nicht rückgängig machen.");

const T_UNGEWISS = t("Die Verbindung war unterbrochen. Prüfe die Wärmequelle in der Liste.");

const STAND = { on: t("liefert gerade Wärme"), off: t("liefert gerade keine Wärme") };

const istLeer = (wert) => wert === null || wert === undefined || wert === "" || (Array.isArray(wert) && !wert.length);
const hatFehler = ({ errors }) => Object.keys(errors || {}).length > 0;

export const QuellenMixin = (Basis) =>
  class extends Basis {
    // --- Zeilen auf der Seite --------------------------------------------------

    _esQuellenkurz({ quellen = [] }) {
      return quellen.length ? String(quellen.length) : this._t("keine");
    }

    /** Je Quelle eine Zeile, darunter das Hinzufügen oder der Grund, warum keine weitere geht. */
    _esQuellenzeilen(eintrag, { adresse, quellen, quellen_voll: voll }) {
      const zeilen = quellen.map((quelle) => this._esQuellenzeile(eintrag, quelle));
      if (voll) return [...zeilen, this._esZeile(roh("div", "es-unter", this._esAblauftexte().quellen["abort.zu_viele"]), [], null)];
      const zeile = knoten("button", "es-zeile es-weiter es-tun");
      zeile.append(this._symbolKnoten("mdi:plus"), knoten("span", "es-name", this._t("Wärmequelle hinzufügen")));
      return [...zeilen, this._esAblauftaste(zeile, `quelle-neu|${eintrag}|${adresse}`, () => this._esQuelleHinzufuegen(eintrag, adresse))];
    }

    _esQuellenzeile(eintrag, quelle) {
      const { id, name, art, lieferung } = quelle;
      const zustand = lieferung && this._zustand(lieferung);
      const stand = STAND[zustand && zustand.state];
      const unter = [this._t(art), ...(stand ? [this._t(stand)] : [])].join(" · ");
      const aendern = knoten("button", "dialog-taste es-taste", this._t("Ändern"));
      aendern.setAttribute("aria-label", this._tRoh("{name} ändern", { name }));
      const entfernen = knoten("button", "menue-taste");
      entfernen.title = this._t("Entfernen");
      entfernen.setAttribute("aria-label", this._tRoh("{name} entfernen", { name }));
      entfernen.appendChild(this._symbolKnoten("mdi:trash-can-outline"));
      const tasten = knoten("div", "es-quellentasten");
      tasten.append(
        this._esAblauftaste(aendern, `quelle-aendern|${id}`, () => this._esQuelleAendern(eintrag, quelle)),
        this._esAblauftaste(entfernen, `quelle-entfernen|${id}`, () => this._esQuelleEntfernen(eintrag, quelle))
      );
      const zeile = this._esZeile(roh("div", "es-name", name), [roh("div", "es-unter", unter)], tasten);
      zeile.classList.add("es-quelle");
      return zeile;
    }

    // --- Abläufe -----------------------------------------------------------------

    _esQuelleHinzufuegen(eintrag, adresse) {
      return this._esQuellenfenster({
        titel: this._t("Wärmequelle hinzufügen"),
        ja: t("Hinzufügen"),
        beginn: { handler: [eintrag, TYP] },
        adresse,
        fertig: ({ type }) => type === "create_entry" && this._t("Die Wärmequelle ist hinzugefügt."),
      });
    }

    _esQuelleAendern(eintrag, { id, name }) {
      return this._esQuellenfenster({
        titel: this._tRoh("{name} ändern", { name }),
        ja: t("Speichern"),
        beginn: { handler: [eintrag, TYP], subentry_id: id },
        fertig: ({ reason }) => reason === "reconfigure_successful" && this._esAblauftexte().quellen[`abort.${reason}`],
      });
    }

    async _esQuelleEntfernen(eintrag, { id, name, buch }) {
      await this._bestaetigen(this._tRoh("{name} entfernen?", { name }), this._t(buch ? T_MIT_BUCH : T_ENTFERNEN), null, {
        ja: "Wärmequelle entfernen",
        art: "verwerfen",
        klasse: "es-dialog",
        roh: true,
        weiter: async () => {
          try {
            await this._hass.callWS({ type: LOESCHEN, entry_id: eintrag, subentry_id: id });
          } catch (err) {
            console.warn("HeatNexus: Wärmequelle konnte nicht entfernt werden", err);
            this._melden("Die Wärmequelle konnte nicht entfernt werden.");
            this._esLesen();
            return false;
          }
          this._esAblaufFertig("laedt_neu", "Die Wärmequelle ist entfernt.");
          return true;
        },
      });
    }

    /** Ein Fenster für alle Schritte; es bleibt offen, bis der Ablauf fertig ist, Schließen beendet ihn. */
    async _esQuellenfenster({ titel, ja, beginn, adresse, fertig }) {
      const es = this._es;
      const ablauf = new Ablauf(this._hass, ABLAUF, []);
      const senden = async (eingabe) => {
        const antwort = await this._esAblaufSenden(ablauf, eingabe);
        // Vergisst Home Assistant den Ablauf, spielt er die angenommenen Eingaben zuerst wieder ein.
        if (antwort && antwort.type === "form" && !hatFehler(antwort)) ablauf.anfang.push(eingabe);
        return antwort;
      };
      let schritt = await senden(beginn);
      if (schritt && schritt.step_id === SCHRITT_STEUERUNG) schritt = await senden({ host: adresse });
      if (this._es !== es || !schritt || !schritt.data_schema) {
        ablauf.beenden();
        if (schritt && this._es === es) this._melden(this._esQuellenmeldungen(schritt).base);
        return;
      }
      const formular = knoten("div", "es-fenster");
      const stand = knoten("div", "es-unter es-fensterstand es-fehler");
      stand.setAttribute("role", "status");
      let felder = [];
      let absenden = null;
      const zeigen = () => {
        felder = schritt.data_schema.map((angabe) => this._esQuellenfeld(schritt.step_id, angabe));
        const letzter = schritt.step_id === SCHRITT_LETZTER;
        const frage = letzter ? [roh("div", "dialog-text", this._esQuellentext(`step.${SCHRITT_LETZTER}.description`, schritt.description_placeholders))] : [];
        formular.replaceChildren(...frage, ...felder.map(({ element }) => element), stand);
        if (absenden) absenden.textContent = this._t(letzter ? ja : "Weiter");
      };
      const melden = (meldungen) => {
        felder.forEach((feld) => feld.melden(meldungen[feld.name] || ""));
        const erstes = felder.find(({ name }) => meldungen[name]);
        const rest = Object.keys(meldungen).find((ort) => !felder.some(({ name }) => name === ort));
        stand.textContent = rest ? meldungen[rest] : "";
        if (erstes) erstes.eingabe.focus();
      };
      formular.addEventListener("keydown", ({ key, target }) => {
        if (key === "Enter" && ["text", "number"].includes(target.type) && !target.getAttribute("list") && !absenden.disabled) absenden.click();
      });
      zeigen();
      const angenommen = await this._bestaetigen(titel, null, null, {
        ja: "Weiter",
        art: "akzent",
        klasse: "es-dialog",
        roh: true,
        inhalt: [formular],
        fokus: felder[0].eingabe,
        taste: (taste) => (absenden = taste),
        weiter: async () => {
          melden({});
          const eingabe = felder.map(({ name, lesen }) => [name, lesen()]).filter(([, wert]) => wert !== undefined);
          const antwort = await senden(Object.fromEntries(eingabe));
          if (!antwort) return undefined;
          const meldung = fertig(antwort);
          if (meldung) {
            this._esAblaufFertig("laedt_neu", meldung);
            return true;
          }
          if (antwort.reason === ABGELAUFEN) {
            this._melden(T_UNGEWISS);
            this._esLesen();
            return false;
          }
          if (antwort.step_id && antwort.step_id !== schritt.step_id && hatFehler(antwort)) {
            schritt = antwort;
            zeigen();
          }
          if (antwort.type !== "form" || hatFehler(antwort)) {
            melden(this._esQuellenmeldungen(antwort));
            return undefined;
          }
          schritt = antwort;
          zeigen();
          felder[0].eingabe.focus();
          return undefined;
        },
      });
      if (!angenommen) ablauf.beenden();
    }

    // --- Felder -----------------------------------------------------------------------

    /** Ein Feld aus dem `data_schema` des Ablaufs, mit den Bedienteilen der Seite. */
    _esQuellenfeld(schritt, angabe) {
      const { name, required: pflicht } = angabe;
      const feld = this._esFeldAusSchema(schritt, angabe);
      let { wert } = feld;
      let stellen = () => {};
      const zugriff = {
        schluessel: `quelle|${name}`,
        wert: () => wert,
        setzen: (neu) => {
          wert = neu;
          stellen();
        },
      };
      const platz = knoten("div");
      const bauen = () => {
        const bedienung = this._esBedienteil(feld, zugriff);
        stellen = bedienung.stellen;
        platz.replaceChildren(bedienung.teil);
        stellen();
      };
      bauen();
      const element = knoten("div", feld.art === "schalter" ? "es-fensterfeld quer" : "es-fensterfeld");
      const titel = knoten("div", "es-name");
      const hilfe = this._esAblauftexte().quellen[`step.${schritt}.data_description.${name}`];
      titel.append(roh("span", "", feld.name), ...(hilfe ? [this._fragezeichen(feld.name, hilfe)] : []));
      const fehler = roh("div", "es-unter es-fehler", "");
      fehler.id = `es-fensterfehler-${name}`;
      fehler.hidden = true;
      const eigener = angabe.selector && (angabe.selector.select || {}).custom_value ? this._esEigenerWert(feld, zugriff, bauen) : null;
      element.append(titel, platz, ...(eigener ? [eigener.element] : []), fehler);
      // Das Textfeld bleibt stehen, wenn die Auswahl darüber neu entsteht.
      const eingabe = eigener ? eigener.eingabe : platz.querySelector("input") || platz.querySelector("select") || platz.querySelector("button");
      eingabe.setAttribute("aria-describedby", fehler.id);
      const melden = (text) => {
        fehler.textContent = text;
        fehler.hidden = !text;
        eingabe.setAttribute("aria-invalid", String(Boolean(text)));
      };
      // Ein leeres Feld fehlt in der Eingabe; ob es fehlen darf, entscheidet Home Assistant.
      const lesen = () => {
        if (eigener) eigener.uebernehmen();
        // Eine unlesbare Zahl geht als leerer Text mit, damit der Server sie ablehnt.
        if (!istLeer(wert) || (feld.art === "zahl" && wert === "")) return wert;
        if (pflicht) return feld.art === "text" ? "" : undefined;
        return Array.isArray(wert) ? [] : undefined;
      };
      return { name, element, eingabe, melden, lesen };
    }

    /** Die Angaben eines Felds in der Form, die `_esBedienteil` zeichnet. */
    _esFeldAusSchema(schritt, { name, type, selector, default: vorgabe, description }) {
      const texte = this._esAblauftexte().quellen;
      const [quelle, wahl] = selector ? Object.entries(selector)[0] : [type, {}];
      const art = { boolean: "schalter", entity: "entitaet", number: "zahl", select: wahl.multiple ? "mehrfach" : "auswahl" }[quelle] || "text";
      const { min, max, step: schritte, unit_of_measurement: einheit, domain, device_class } = wahl;
      const auswahl = (wahl.options || []).map((eintrag) =>
        typeof eintrag === "string" ? { wert: eintrag, name: texte[`${wahl.translation_key}.options.${eintrag}`] || eintrag } : { wert: eintrag.value, name: eintrag.label }
      );
      const wert = (description && description.suggested_value) ?? vorgabe ?? (art === "mehrfach" ? [] : null);
      return { kennung: name, name: texte[`step.${schritt}.data.${name}`] || name, art, wert, auswahl, grenzen: { min, max, schritt: schritte, einheit, domain, device_class } };
    }

    /** Ein Wert, der nicht in der Auswahl steht; ein getippter gilt auch ohne „Übernehmen“. */
    _esEigenerWert(feld, zugriff, bauen) {
      const element = knoten("div", "es-eigener");
      const eingabe = knoten("input", "es-eingabe");
      eingabe.type = "text";
      eingabe.placeholder = this._t("Weiterer Zustand");
      eingabe.setAttribute("aria-label", this._t("Weiterer Zustand"));
      const taste = knoten("button", "dialog-taste es-taste", this._t("Übernehmen"));
      taste.type = "button";
      const uebernehmen = () => {
        const wert = eingabe.value.trim();
        eingabe.value = "";
        if (!wert) return;
        if (!feld.auswahl.some((eintrag) => eintrag.wert === wert)) feld.auswahl.push({ wert, name: wert });
        if (!zugriff.wert().includes(wert)) zugriff.setzen([...zugriff.wert(), wert]);
        bauen();
      };
      taste.addEventListener("click", uebernehmen);
      eingabe.addEventListener("keydown", (ereignis) => {
        if (ereignis.key !== "Enter") return;
        ereignis.stopPropagation();
        uebernehmen();
      });
      element.append(eingabe, taste);
      return { element, eingabe, uebernehmen };
    }

    // --- Texte des Ablaufs ----------------------------------------------------------------

    _esQuellentext(schluessel, werte) {
      const vorlage = this._esAblauftexte().quellen[schluessel] || "";
      return Object.entries(werte || {}).reduce((satz, [name, wert]) => satz.split(`{${name}}`).join(wert), vorlage);
    }

    /** Je Feld eine Meldung; was keinem Feld gehört, steht unter `base`. */
    _esQuellenmeldungen({ reason, errors }) {
      const texte = this._esAblauftexte().quellen;
      const unbekannt = this._t("Unerwarteter Fehler. Einzelheiten stehen im Protokoll von Home Assistant.");
      if (reason) return { base: texte[`abort.${reason}`] || unbekannt };
      if (!hatFehler({ errors })) return { base: unbekannt };
      const text = (ort, grund) => {
        if (ort === "base") return unbekannt;
        return this._t(String(grund).startsWith("required key") ? "Dieses Feld ist nötig." : "Dieser Wert passt nicht in das Feld.");
      };
      return Object.fromEntries(Object.entries(errors).map(([ort, grund]) => [ort, texte[`error.${grund}`] || text(ort, grund)]));
    }
  };
