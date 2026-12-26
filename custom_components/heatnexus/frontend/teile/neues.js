/**
 * Was neu ist: gelber Punkt für neue Einstellungen, grüner für ein Update, dazu die Zeile „HeatNexus“. Mixin von `heatnexus-panel.js`.
 * Der Server nennt je Einstellung, ob dieser Benutzer sie kennt; ob ein Update bereitsteht, sagt die Update-Entität.
 */

import { LESEN } from "./einstellungenspeichern.js";
import { knoten, roh } from "./einstellungsfelder.js";

const GESEHEN = "heatnexus/einstellungen/gesehen";
// Solange die Anlage einliest oder neu lädt, fragt das Panel nach: erst dicht, dann nur noch jede Minute.
const NACHFRAGEN_MS = 10000;
const NACHFRAGEN_SPAETER_MS = 60000;
const SCHNELLE_RUNDEN = 18;

export const NeuesMixin = (Basis) =>
  class extends Basis {
    // --- Holen -----------------------------------------------------------------

    /** Den Stand der Einstellungen holen; ohne Administratorrechte lehnt der Server ab. */
    async _neuesHolen() {
      if (!this._abrufDarf()) return;
      this._neuesOffen = true;
      let antwort = null;
      try {
        antwort = await this._hass.callWS({ type: LESEN });
      } catch (err) {
        console.warn("HeatNexus: Neue Einstellungen konnten nicht abgefragt werden", err);
      }
      if (this._abgebaut) return;
      this._neuesUebernehmen(antwort);
      this._neuesNachfragen(antwort);
      this._zeichnenAnOrt();
    }

    /** Eine Antwort des Servers übernehmen; was hier schon zu sehen war, gilt auch vor dem Speichern als gesehen. */
    _neuesUebernehmen(antwort) {
      if (!antwort || !antwort.eintraege) return;
      const { eintraege, nie_geoeffnet: nie, fassung, update, ablauf } = antwort;
      const vorher = this._ersterStartFaellig().map((eintrag) => eintrag.entry_id);
      const las = this._ersterStartLiest();
      const wartete = this._ersterStartWartet();
      const kennungen = this._neueKennungen(eintraege).filter((kennung) => !(this._neuGesehenHier || new Set()).has(kennung));
      this._neues = { eintraege, fassung, update, ablauf, nie: Boolean(nie) && !this._neuGesehenHier, kennungen: new Set(kennungen) };
      const faellig = this._ersterStartFaellig().map((eintrag) => eintrag.entry_id);
      const liest = this._ersterStartLiest();
      // Mit dem Ende des Einlesens stehen die ersten Restwerte bereit.
      if (wartete && !this._ersterStartWartet()) this._befundNachSchreiben();
      if (las === liest && this._inhaltGleich(vorher, faellig)) return;
      if (!this._einstellungenOffen()) this._gebaut = false;
      // Beim Öffnen des Panels war die Anlage womöglich erst zur Hälfte eingelesen.
      if (faellig.length || (las && !liest)) this._datenHolen();
    }

    _neueKennungen(eintraege) {
      const felder = eintraege.flatMap(({ alle, steuerungen }) => [...alle, ...steuerungen.flatMap((s) => s.felder)]);
      return [...new Set(felder.filter(({ neu }) => neu).map(({ kennung }) => kennung))];
    }

    /** Später erneut fragen: vor der Karte „Erster Start“, nach ihrem Speichern und nach einem Fehler. */
    _neuesNachfragen(antwort) {
      const eintraege = (antwort && antwort.eintraege) || [];
      const zustaende = eintraege.flatMap(({ steuerungen }) => steuerungen.map(({ zustand }) => zustand));
      if (this._neuesLaedt) {
        // Auch wenn eine Steuerung ausbleibt, sollen die Werte der anderen erscheinen.
        if (zustaende.includes("verbunden")) this._datenHolen();
        this._neuesLaedt = !zustaende.length || zustaende.some((zustand) => zustand !== "verbunden");
      }
      this._neuesOffen = !antwort || this._neuesLaedt || this._ersterStartWartet();
      if (this._neuesOffen) this._neuesSpaeter();
      else this._neuesRunden = 0;
    }

    _neuesSpaeter() {
      this._neuesRunden = (this._neuesRunden || 0) + 1;
      this._zeitgeberLoesen(this._neuesUhr);
      this._neuesUhr = this._zeitgeber(() => this._neuesHolen(), this._neuesRunden > SCHNELLE_RUNDEN ? NACHFRAGEN_SPAETER_MS : NACHFRAGEN_MS);
    }

    /** Nach dem Speichern der Karte: Der Eintrag lädt neu, danach stimmen die Anlagendaten nicht mehr. */
    _neuesNachLaden() {
      this._neuesLaedt = true;
      this._neuesOffen = true;
      this._neuesRunden = 0;
      this._neuesSpaeter();
    }

    /** Der Abbau hat die Uhr gelöst; war noch etwas offen, geht es nach dem Einhängen weiter. */
    _neuesFortsetzen() {
      if (this._neuesOffen) this._neuesHolen();
    }

    // --- Gelb: neue Einstellungen ----------------------------------------------

    /** Ob es eine Einstellung gibt, die dieser Benutzer noch nicht kennt, oder er die Seite nie geöffnet hat. */
    _neuesDa() {
      const neues = this._neues;
      return Boolean(neues) && this._abrufDarf() && (neues.nie || neues.kennungen.size > 0);
    }

    /** Diese Kennungen gelten ab jetzt als gesehen, auch auf den anderen Geräten des Benutzers. */
    _neuGesehen(kennungen) {
      this._neuGesehenHier = new Set([...(this._neuGesehenHier || []), ...kennungen]);
      if (this._neues) {
        this._neues.nie = false;
        kennungen.forEach((kennung) => this._neues.kennungen.delete(kennung));
      }
      this._esStellen();
      this._hass.callWS({ type: GESEHEN, kennungen: [...kennungen] }).catch((err) => {
        console.warn("HeatNexus: Gesehene Einstellungen konnten nicht gespeichert werden", err);
      });
    }

    /** Im Kopf der Einstellungen: alle gelben Punkte auf einmal erledigen; ohne Neues ist die Taste nicht da. */
    _neuLesetaste() {
      const taste = knoten("button", "neu-lesetaste");
      const titel = this._t("Alle als gelesen markieren");
      taste.type = "button";
      taste.title = titel;
      taste.setAttribute("aria-label", titel);
      taste.append(this._symbolKnoten("mdi:check-all"), knoten("span", "", titel));
      taste.addEventListener("click", () => this._neuAllesGelesen());
      this._esBinden(() => (taste.hidden = !this._neues || !this._neues.kennungen.size));
      return taste;
    }

    _neuAllesGelesen() {
      this._es.neu.clear();
      this._neuGesehen([...this._neues.kennungen]);
      this.shadowRoot.querySelectorAll(".neu-wort").forEach((wort) => wort.remove());
      // Die Taste verschwindet; der Fokus bleibt auf der Seite.
      const kopf = this.shadowRoot.querySelector(".es-titel h1");
      if (kopf) kopf.focus({ preventScroll: true });
    }

    _neuPunkt(klasse = "") {
      const punkt = knoten("i", `neu-punkt ${klasse}`.trim());
      punkt.setAttribute("aria-hidden", "true");
      return punkt;
    }

    /** Der Punkt am Bereich, solange eine seiner Einstellungen neu ist. */
    _neuBereichspunkt(felder) {
      const punkt = this._neuPunkt();
      punkt.removeAttribute("aria-hidden");
      punkt.setAttribute("role", "img");
      punkt.setAttribute("aria-label", this._t("Neu"));
      this._esBinden(() => (punkt.hidden = !this._neues || !felder.some(({ feld }) => this._neues.kennungen.has(feld.kennung))));
      return punkt;
    }

    /** Das Wort „Neu“ an einer Einstellung; es bleibt stehen, bis die Seite wieder zu ist. */
    _neuWort(feld) {
      if (!this._es || !this._es.neu.has(feld.kennung)) return [];
      const wort = knoten("span", "neu-wort");
      wort.dataset.neu = feld.kennung;
      wort.append(this._neuPunkt(), knoten("span", "", this._t("Neu")));
      return [wort];
    }

    /** Gesehen ist eine Einstellung, sobald ihr Wort „Neu“ im Bild steht; zugeklappt steht es nicht da. */
    _neuBeobachten(seite) {
      const worte = [...seite.querySelectorAll(".neu-wort")];
      if (this._neues && this._neues.nie) this._neuGesehen([]);
      if (!worte.length) return;
      const offen = (kennungen) => kennungen.filter((kennung) => this._neues && this._neues.kennungen.has(kennung));
      const melden = (sichtbar) => {
        const kennungen = offen(sichtbar.map((wort) => wort.dataset.neu));
        if (kennungen.length) this._neuGesehen([...new Set(kennungen)]);
      };
      if (typeof IntersectionObserver !== "function") {
        melden(worte.filter((wort) => !wort.closest("details") || wort.closest("details").open));
        return;
      }
      const waechter = new IntersectionObserver((treffer) => melden(treffer.filter((t) => t.isIntersecting).map((t) => t.target)), { threshold: 0.9 });
      worte.forEach((wort) => waechter.observe(wort));
      this._aufbauAbbruch.signal.addEventListener("abort", () => waechter.disconnect());
    }

    // --- Grün: Update ------------------------------------------------------------

    /** Die neuere Version oder leer; eine übersprungene meldet Home Assistant nicht. */
    _updateVersion() {
      const zustand = this._neues && this._neues.update && this._zustand(this._neues.update);
      if (!zustand || zustand.state !== "on") return "";
      return String(zustand.attributes.latest_version || "").replace(/^v(?=\d)/, "");
    }

    // --- Menü ----------------------------------------------------------------------

    /** Die Taste mit den drei Punkten zeigt nur neue Einstellungen; Updates meldet Home Assistant selbst. */
    _neuesAmMenue(taste) {
      const punkt = this._neuPunkt();
      taste.appendChild(punkt);
      this._neuesBinden(() => {
        const neu = this._neuesDa();
        punkt.hidden = !neu;
        taste.setAttribute("aria-label", this._t(neu ? "Werkzeuge, neue Einstellungen" : "Werkzeuge"));
      });
    }

    /** Hinter „Einstellungen“ steht Gelb für neue Einstellungen, sonst Grün für ein Update. */
    _neuesAmEintrag(eintrag) {
      const punkt = this._neuPunkt();
      eintrag.appendChild(punkt);
      this._neuesBinden(() => {
        const neu = this._neuesDa();
        const update = !neu && Boolean(this._updateVersion());
        punkt.hidden = !neu && !update;
        punkt.classList.toggle("update", update);
        eintrag.setAttribute("aria-label", this._t(neu ? "Einstellungen, neu" : update ? "Einstellungen, Update verfügbar" : "Einstellungen"));
      });
    }

    _neuesBinden(stellen) {
      stellen();
      this._bindungen.push(stellen);
    }

    // --- Zeile „HeatNexus“ -----------------------------------------------------------

    /** Letzte Zeile der Einstellungen: die Version; ein Update öffnet das Fenster von Home Assistant. */
    _fassungskarte() {
      const { fassung, update } = this._neues || {};
      if (!fassung) return [];
      const karte = knoten("div", "karte es-liste");
      const neuere = this._updateVersion();
      const zeile = knoten(neuere ? "button" : "div", "es-listenzeile es-fassung");
      const name = knoten("span", "es-name", "HeatNexus");
      name.dataset.roh = "";
      if (!neuere) {
        zeile.append(name, roh("span", "es-kurz", fassung));
        karte.appendChild(zeile);
        return [karte];
      }
      zeile.type = "button";
      const text = knoten("span", "es-text");
      text.append(name, roh("span", "es-unter", this._tRoh("Installiert: {version}", { version: fassung })));
      const hinweis = knoten("span", "es-kurz");
      hinweis.append(this._neuPunkt("update"), roh("span", "", this._tRoh("{version} verfügbar", { version: neuere })));
      zeile.append(text, hinweis, this._symbolKnoten("mdi:chevron-right"));
      karte.appendChild(this._klickbar(zeile, update));
      return [karte];
    }
  };
