/**
 * Menüansicht auf Zeit: Info-, Betreiber-, Service- und Werksebene eines Geräts lesen und stellen wie am Bediengerät.
 * Mixin von `heatnexus-panel.js`. Die Sitzung lebt am Server; das Panel liest nur, solange die Ansicht offen ist.
 * Service und Werk nur für Administratoren nach Warnung; sie nehmen Werte auch in Home Assistant auf.
 */

import { mitMinus, schmalVorGrad, stellenVon } from "./werte.js";
import { zahlHuelle } from "./zahlfeld.js";
import { uhrzeitText } from "./zeit.js";
import { ZAEHLER } from "./zaehler.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const HALTEN_MS = 3000;
// Erst ab hier gilt ein Druck als lang: Ring und Restzeit erscheinen, der Klick beim Loslassen wechselt nicht.
const VORLAUF_MS = 500;
const BEWEGUNG_PX = 10;
const AUFFRISCHEN_MS = 30000;
// Solange die Sitzung zum ersten Mal liest, fragt das Panel jede Sekunde nach dem Stand; der Server fragt dafür die Anlage nicht.
const LAUFEND_MS = 1000;
const RESTZEIT_MS = 15000;
// `ERR_CONNECTION_LOST` von home-assistant-js-websocket: Die Verbindung zu Home Assistant ist abgerissen.
const VERBINDUNG_WEG = 3;
// So jung gilt eine Antwort beim Wechsel in den Reiter noch als frisch.
const FRISCH_MS = 5000;
// So lange bleibt „Neu lesen“ nach einem Druck gesperrt; der Server hält dieselbe Frist.
const NACHLESEN_MS = 10000;

const SERVICE_REITER = { schluessel: "service", titel: t("Menüs"), symbol: "mdi:format-list-bulleted" };
const T_ADMIN = t("Nur Administratoren von Home Assistant können die Service- und Werksebene öffnen.");
const T_GESCHLOSSEN = t("Menüansicht geschlossen. Es gibt keine neuen Entitäten und keine zusätzlichen Abfragen.");
const T_UEBERNOMMEN = t("Menüansicht geschlossen. Home Assistant übernimmt {n} vorgemerkte Werte.");
const T_TITEL = t("Menüansicht");
// Abgelaufen oder mit dem Entladen des Eintrags beendet; geöffnet wird wieder im Reiter „Wartung“.
const T_ABGELAUFEN = t("Die Sitzung ist beendet. Öffne das Gerät erneut, um weiterzuarbeiten.");
const EBENEN = [
  ["info", t("Infoebene")],
  ["operate", t("Betreiberebene")],
  ["service", t("Serviceebene")],
  ["oem", t("Werksebene")],
];
// Nur für Administratoren und erst nach der Warnung.
const FACH = new Set(["service", "oem"]);
// In diesen Ebenen trägt ein schreibbarer Wert den Stift.
const STELLBAR = new Set(["operate", "service"]);
const T_KEIN_RECHT = t("Dein Benutzer darf diesen Wert nicht ändern.");
// Fehlercodes der WebSocket-Befehle; `unauthorized` sendet Home Assistant selbst.
const FEHLER = {
  unbekanntes_geraet: t("Das Gerät ist nicht geladen."),
  ohne_menues: t("Diese Steuerung liefert keine Menüs. Die Menüansicht lässt sich hier nicht öffnen."),
  nicht_erreichbar: t("Die Steuerung antwortet nicht."),
  nicht_lesbar: t("Die Steuerung hat ein Menü nicht geliefert."),
  zeitueberschreitung: t("Die Steuerung hat nicht alle Menüs rechtzeitig geliefert."),
  verbindung_weg: t("Die Verbindung zu Home Assistant ist unterbrochen."),
  keine_sitzung: T_ABGELAUFEN,
  unbekannter_wert: t("Der Wert fehlt in der Sitzung."),
  nur_lesbar: t("Dieser Wert ist nur lesbar."),
  nicht_aufnehmbar: t("Dieser Wert lässt sich nicht in Home Assistant aufnehmen."),
  ungueltiger_wert: t("Der Wert liegt außerhalb des erlaubten Bereichs."),
  kein_recht: T_KEIN_RECHT,
  unauthorized: T_ADMIN,
};
// Werte, nach denen die Heizung stehen oder ungeregelt laufen kann; „Ändern“ ist dann rot.
const HEIKEL = [
  ["/3/50/0", [0, 6, 7]], // Betriebswahl Heizkreis: Standby, WW-Betrieb, Handbetrieb
  ["/9/75/0", [0, 2, 4, 6]], // Betriebswahl Kessel: AUS, Handbetrieb, Aktorentest, Serviceausbrand
  ["/20/15/0", [0, 6]], // Betriebswahl Puffer: Standby, Handbetrieb
  ["/39/90/0", [1]], // Brenner sperren: Ja
];
const heikel = (oid, wert) => HEIKEL.some(([ende, werte]) => oid.endsWith(ende) && werte.includes(Number(wert)));
const FEHLER_SONST = t("Die Anfrage an Home Assistant ist fehlgeschlagen.");
const OHNE_ANTWORT = ["schreiben_ohne_antwort", "schreiben_nicht_erreichbar"];
// Warum ein Wert der Serviceebene nur lesbar ist; die Werksebene trägt dafür ihr Abzeichen „Nur lesen“.
const GRUND = {
  bridge: t("Über die LON-Bridge nur lesbar"),
  schreibschutz: t("Schreibschutz der Steuerung"),
  estrich: t("Estrichprogramm nur lesbar"),
  ohne_bereich: t("Kein Bereich von der Steuerung"),
  gesperrt: t("In HeatNexus gesperrt"),
  kein_recht: T_KEIN_RECHT,
};

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** Was von einer Frist noch bleibt; die Fristen zählen ab Empfang der Antwort, nicht nach der Uhr. */
const restMs = (frist) => frist - performance.now();

export const EbeneMixin = (Basis) =>
  class extends Basis {
    // -------------------------------------------------------------------
    // Geräte und Rechte
    // -------------------------------------------------------------------
    _ebeneDarf() {
      return Boolean(this._hass && this._hass.user && this._hass.user.is_admin);
    }

    /** Die Geräte der Anlagen mit Funktion; welche das sind, legt der Server fest. */
    _ebeneGeraete(anlagen) {
      return anlagen.flatMap((anlage) =>
        (anlage.geraete || []).filter((teil) => teil && teil.kennung).map((teil) => ({ teil, anlage }))
      );
    }

    _ebeneAnlage() {
      const offen = this._ebene;
      return (offen && this._anlagen().find((anlage) => anlage.name === offen.anlage)) || null;
    }

    _ebeneRufen(art, felder) {
      return this._hass.callWS({ type: `heatnexus/service/${art}`, ...felder });
    }

    /** Der Code eines Fehlers; eine abgerissene Verbindung weist die Bibliothek als Zahl oder Ergebnis mit `error` ab. */
    _ebeneCode(fehler) {
      if (fehler === VERBINDUNG_WEG || (fehler && fehler.error && fehler.error.code === VERBINDUNG_WEG)) return "verbindung_weg";
      return (fehler && (fehler.code || fehler.message)) || "";
    }

    _ebeneFehlertext(fehler) {
      return this._t(FEHLER[this._ebeneCode(fehler)] || FEHLER_SONST);
    }

    /** Ein Fehler der offenen Sitzung: Abgelaufen beendet sie (`null`), sonst der Text in der Sprache der Anlage. */
    _ebeneFehler(fehler) {
      if (this._ebeneCode(fehler) === "keine_sitzung") {
        this._ebeneBeenden(T_ABGELAUFEN);
        return null;
      }
      return this._sicht(this._ebeneAnlage())._ebeneFehlertext(fehler);
    }

    // -------------------------------------------------------------------
    // Einstieg: Karte im Reiter „Wartung“ und langer Druck auf den Reiter
    // -------------------------------------------------------------------
    /** Karte „Menüansicht“: je Gerät eine Zeile, für alle Nutzer; ohne Gerät keine Karte. */
    _ebeneKarte(anlage) {
      const geraete = this._ebeneGeraete([anlage]);
      if (!geraete.length) return null;
      const karte = this._karte(T_TITEL);
      karte.classList.add("eb-einstieg");
      geraete.forEach(({ teil }, nr) => {
        const zeile = knoten("button", "zeile eb-eintrag");
        zeile.type = "button";
        zeile.setAttribute("aria-label", this._tMit("Menüansicht von {name} öffnen", { name: teil.name }));
        const name = knoten("span", "titel", teil.name);
        name.dataset.roh = "";
        const oeffnen = knoten("span", "eb-oeffnen", this._t("Öffnen"));
        oeffnen.appendChild(this._symbolKnoten("mdi:chevron-right"));
        zeile.append(name, oeffnen);
        // Ein offenes Gerät führt direkt in seinen Reiter, jedes andere öffnet in der Infoebene.
        zeile.addEventListener("click", () => {
          if (this._ebene && this._ebene.geraet === teil.kennung) this._ebeneZeigen();
          else this._ebeneDirekt(geraete[nr]);
        });
        karte.appendChild(zeile);
      });
      return this._faltkarte(karte, { kennung: `${anlage.id}|ebene`, titel: T_TITEL, kopf: [this._faltText(this._t("Info- und Betreiberebene"))] });
    }

    /** Info- und Betreiberebene öffnen sich ohne Rückfrage; ein Fehler steht als Meldung. */
    async _ebeneDirekt(eintrag) {
      try {
        const daten = await this._ebeneRufen("oeffnen", { geraet: eintrag.teil.kennung, ebene: "info" });
        if (this._abgebaut) this._ebeneSchliessenSenden(eintrag.teil.kennung);
        else this._ebeneStarten(eintrag, daten);
      } catch (fehler) {
        this._melden(this._sicht(eintrag.anlage)._ebeneFehlertext(fehler));
      }
    }

    _ebeneZeigen() {
      this._reiter = "service";
      this._gebaut = false;
      this._zeichnen();
    }

    /** Drei Sekunden auf dem Reiter „Wartung“ öffnen die Rückfrage; Loslassen, Verschieben oder ein Neuaufbau bricht ab. */
    _ebeneHalten(taste) {
      if (this._anordnen || !this._ebeneDarf()) return;
      const anlagen = this._alleAnlagen() ? this._anlagen() : [this._aktuelleAnlage()].filter(Boolean);
      const geraete = this._ebeneGeraete(anlagen);
      if (!geraete.length) return;
      taste.classList.add("eb-halten");
      const ikone = taste.firstChild;
      const huelle = knoten("span", "eb-symbol");
      taste.insertBefore(huelle, ikone);
      huelle.append(ikone, this._ebeneRing());
      const signal = this._aufbauAbbruch.signal;
      let auftrag = null;
      let vorlauf = null;
      let takt = null;
      let start = null;
      const stopp = () => {
        [auftrag, vorlauf, takt].forEach((kennung) => kennung !== null && this._zeitgeberLoesen(kennung));
        auftrag = vorlauf = takt = start = null;
        taste.classList.remove("eb-haelt");
        this._ebeneBlase(null);
      };
      // Nach einem langen Druck wechselt der Klick beim Loslassen den Reiter nicht, auch nicht nach Abbruch.
      const schlucken = (ereignis) => {
        ereignis.stopImmediatePropagation();
        ereignis.preventDefault();
      };
      const freigeben = () => taste.removeEventListener("click", schlucken, { capture: true });
      const sperren = () => {
        taste.addEventListener("click", schlucken, { capture: true, once: true, signal });
        // Bleibt der Klick aus, gilt die Taste nach dem Loslassen wieder.
        window.addEventListener("pointerup", () => this._zeitgeber(freigeben, 0), { capture: true, once: true, signal });
      };
      taste.addEventListener("pointerdown", (ereignis) => {
        freigeben();
        if (ereignis.button || ereignis.isPrimary === false) return;
        stopp();
        start = { x: ereignis.clientX || 0, y: ereignis.clientY || 0 };
        const beginn = performance.now();
        const zeigen = () => this._ebeneBlase(taste, Math.ceil((HALTEN_MS - (performance.now() - beginn)) / 1000));
        vorlauf = this._zeitgeber(() => {
          vorlauf = null;
          sperren();
          taste.classList.add("eb-haelt");
          zeigen();
          takt = this._takt(zeigen, 1000);
        }, VORLAUF_MS);
        auftrag = this._zeitgeber(() => {
          auftrag = null;
          stopp();
          const offen = geraete.findIndex(({ teil }) => this._ebene && this._ebene.geraet === teil.kennung);
          this._ebeneRueckfrage(geraete, Math.max(offen, 0));
        }, HALTEN_MS);
      });
      taste.addEventListener("pointermove", (ereignis) => {
        if (!start) return;
        const weg = Math.hypot((ereignis.clientX || 0) - start.x, (ereignis.clientY || 0) - start.y);
        if (weg > BEWEGUNG_PX) stopp();
      });
      ["pointerup", "pointerleave", "pointercancel"].forEach((art) => taste.addEventListener(art, stopp));
      taste.addEventListener("contextmenu", (ereignis) => ereignis.preventDefault());
      signal.addEventListener("abort", stopp, { once: true });
    }

    _ebeneRing() {
      const raum = "http://www.w3.org/2000/svg";
      const ring = document.createElementNS(raum, "svg");
      ring.setAttribute("class", "eb-ring");
      ring.setAttribute("viewBox", "0 0 36 36");
      ring.setAttribute("aria-hidden", "true");
      ["eb-ring-spur", "eb-ring-bogen"].forEach((klasse) => {
        const kreis = document.createElementNS(raum, "circle");
        kreis.setAttribute("class", klasse);
        kreis.setAttribute("cx", "18");
        kreis.setAttribute("cy", "18");
        kreis.setAttribute("r", "16");
        kreis.setAttribute("pathLength", "100");
        ring.appendChild(kreis);
      });
      return ring;
    }

    /** Die Blase unter dem Reiter zählt die Sekunden herunter; ohne Taste verschwindet sie. */
    _ebeneBlase(taste, rest) {
      const wurzel = this.shadowRoot;
      let blase = wurzel.querySelector(".eb-blase");
      if (!taste) {
        if (blase) blase.remove();
        return;
      }
      if (!blase) {
        blase = knoten("div", "eb-blase");
        blase.setAttribute("role", "status");
        wurzel.appendChild(blase);
      }
      blase.textContent = this._tMit("Service- und Werksebene: noch {n} s halten", { n: rest });
      if (!taste.getBoundingClientRect) return;
      const rahmen = taste.getBoundingClientRect();
      const halb = (blase.offsetWidth || 0) / 2 + 8;
      const breite = window.innerWidth || rahmen.right + halb;
      blase.style.left = `${Math.min(Math.max(rahmen.left + rahmen.width / 2, halb), breite - halb)}px`;
      blase.style.top = `${rahmen.bottom + 6}px`;
    }

    /** Rückfrage vor dem Öffnen: Warnung, Wahl des Geräts; die Menüs liest der Server danach Menü für Menü. */
    async _ebeneRueckfrage(geraete, vorwahl = 0) {
      if (!this._ebeneDarf() || !geraete.length) return;
      const wahl = this._ebeneGeraetewahl(geraete, vorwahl);
      const warnung = this._ebeneWarnung();
      const lage = knoten("p", "eb-laeuft");
      lage.setAttribute("role", "status");
      const weiter = async (signal) => {
        const eintrag = wahl.gewaehlt();
        const kennung = eintrag.teil.kennung;
        wahl.sperren(true);
        lage.className = "eb-laeuft";
        lage.textContent = this._t("Die Menüs werden gelesen …");
        try {
          const daten = await this._ebeneRufen("oeffnen", { geraet: kennung, ebene: "service" });
          // Wer während des Lesens abbricht, lässt keine Sitzung zurück; eine schon offene bleibt.
          if (signal.aborted && !(this._ebene && this._ebene.geraet === kennung)) this._ebeneSchliessenSenden(kennung);
          return { eintrag, daten };
        } catch (fehler) {
          lage.className = "eb-fehler";
          lage.textContent = this._ebeneFehlertext(fehler);
          return undefined;
        } finally {
          wahl.sperren(false);
        }
      };
      const inhalt = [
        warnung,
        knoten("div", "eb-feldname", this._t("Gerät")),
        wahl.knoten,
        knoten("p", "eb-neben", this._t("HeatNexus liest die Werte nur, solange die Ansicht offen ist. Dabei entstehen keine Entitäten.")),
        lage,
      ];
      const titel = this._t("Service- und Werksebene öffnen");
      const offen = await this._bestaetigen(titel, null, null, { ja: "Öffnen", klasse: "eb-dialog", inhalt, weiter });
      if (offen) this._ebeneStarten(offen.eintrag, offen.daten, { fach: true });
    }

    _ebeneWarnung() {
      const warnung = knoten("p", "dialog-text");
      warnung.append(knoten("b", null, this._t("Nur für Fachkundige.")), ` ${this._t("Falsch gesetzte Werte können den Betrieb der Anlage stören.")}`);
      return warnung;
    }

    /** Vor der ersten Service- oder Werksebene einer Sitzung steht die Warnung; `true`, wenn sie bestätigt ist. */
    async _ebeneFachFreigeben(offen) {
      if (offen.fach) return true;
      const optionen = { ja: "Öffnen", klasse: "eb-dialog", inhalt: [this._ebeneWarnung()] };
      offen.fach = Boolean(await this._bestaetigen(this._t("Service- und Werksebene öffnen"), null, null, optionen));
      return offen.fach;
    }

    /**
     * Die Wahl des Geräts; stehen mehrere Anlagen zur Wahl, trägt jedes Gerät den Namen seiner Anlage.
     * Mit `beiWahl` wechselt ein Tipp das Gerät; die Markierung folgt erst dem neu gezeichneten, gelungenen Wechsel.
     */
    _ebeneGeraetewahl(geraete, vorwahl, beiWahl = null) {
      let gewaehlt = Math.min(Math.max(vorwahl, 0), geraete.length - 1);
      const mehrere = new Set(geraete.map(({ anlage }) => anlage)).size > 1;
      const wahl = knoten("div", "waehler eb-geraete");
      wahl.setAttribute("role", "tablist");
      wahl.setAttribute("aria-label", this._t("Gerät"));
      const tasten = geraete.map(({ teil, anlage }, nr) => {
        const taste = knoten("button", null, mehrere ? `${anlage.name || ""} · ${teil.name}` : teil.name);
        taste.type = "button";
        taste.dataset.roh = "";
        taste.setAttribute("role", "tab");
        taste.addEventListener("click", () => {
          if (beiWahl) {
            beiWahl(geraete[nr]);
            return;
          }
          gewaehlt = nr;
          markieren();
        });
        return taste;
      });
      const markieren = () =>
        tasten.forEach((taste, nr) => {
          taste.setAttribute("aria-selected", String(nr === gewaehlt));
          taste.setAttribute("tabindex", nr === gewaehlt ? "0" : "-1");
        });
      wahl.append(...tasten);
      this._reiterTastatur(wahl);
      markieren();
      return {
        knoten: wahl,
        gewaehlt: () => geraete[gewaehlt],
        sperren: (an) => tasten.forEach((taste) => (taste.disabled = an)),
      };
    }

    /** Die Ansicht eines Geräts; beim Wechsel bleiben Ebene, Wahl der Bereiche und Freigabe (`behalten`). */
    _ebeneStarten({ teil, anlage }, daten, behalten = {}) {
      const vorher = this._ebene;
      if (vorher && vorher.geraet !== teil.kennung) this._ebeneSchliessenSenden(vorher.geraet);
      const ebene = daten.ebene || "info";
      const offen = {
        geraet: teil.kennung,
        name: teil.name,
        anlage: anlage.name || "",
        ebene,
        daten: { [ebene]: daten },
        wahl: { ...(behalten.wahl || {}) },
        fach: Boolean(behalten.fach),
        vorgemerkt: daten.vorgemerkt || 0,
        meldung: null,
        fehler: null,
        schreibt: null,
        frisch: null,
        laeuft: false,
        liest: false,
        fortschritt: null,
        gelesen: performance.now(),
      };
      this._ebeneZeiten(offen, daten);
      this._ebene = offen;
      this._ebeneStand(offen, daten);
      // Die Restzeit läuft mit der Sitzung, auch auf anderen Reitern.
      if (!this._ebeneRestTakt) this._ebeneRestTakt = this._takt(() => this._ebeneRestzeit(), RESTZEIT_MS);
      this._ebeneTaktAnpassen();
      this._ebeneZeigen();
    }

    /** Stand des ersten Lesens aus einer Antwort: ob es läuft, wie weit, und woran es scheiterte. */
    _ebeneStand(offen, daten) {
      offen.liest = Boolean(daten && daten.liest);
      offen.fortschritt = (daten && daten.fortschritt) || null;
      offen.fehler = daten && daten.fehler ? this._sicht(this._ebeneAnlage())._ebeneFehlertext({ code: daten.fehler }) : null;
    }

    /** Ein anderes Gerät derselben Anlage öffnen, ohne die Ansicht zu verlassen; die bisherige Sitzung schließt danach. */
    async _ebeneWechseln(eintrag) {
      const offen = this._ebene;
      if (!offen || offen.schreibt || offen.wechselt || eintrag.teil.kennung === offen.geraet) return;
      offen.wechselt = true;
      try {
        const daten = await this._ebeneRufen("oeffnen", { geraet: eintrag.teil.kennung, ebene: offen.ebene });
        if (this._ebene !== offen) {
          if (!(this._ebene && this._ebene.geraet === eintrag.teil.kennung)) this._ebeneSchliessenSenden(eintrag.teil.kennung);
          return;
        }
        this._ebeneStarten(eintrag, daten, { wahl: offen.wahl, fach: offen.fach });
      } catch (fehler) {
        if (this._ebene !== offen) return;
        const text = this._ebeneFehler(fehler);
        if (text === null) return;
        offen.fehler = text;
        this._ebeneNeuZeichnen();
      } finally {
        offen.wechselt = false;
      }
    }

    // -------------------------------------------------------------------
    // Reiter „Menüs“ und Zeitgeber
    // -------------------------------------------------------------------
    _reiterHaken() {
      const haken = super._reiterHaken ? super._reiterHaken() : {};
      return { ...haken, wartung: { schmuck: (taste) => this._ebeneHalten(taste) } };
    }

    /** Der Reiter „Menüs“ steht hinter „Wartung“, solange eine Sitzung offen ist; beim Bearbeiten nicht. */
    _reiterZusatz() {
      const zusatz = super._reiterZusatz ? super._reiterZusatz() : [];
      if (!this._ebene || this._anordnen) {
        // Ohne den Reiter fällt die Wahl auf „Wartung“, nicht auf den ersten Reiter.
        if (this._reiter === "service") this._reiter = "wartung";
        return zusatz;
      }
      const reiter = {
        ...SERVICE_REITER,
        nach: "wartung",
        flaeche: () => this._ebeneFlaeche(),
        schmuck: (taste) => this._ebeneReiterRestzeit(taste),
        sichtbar: (an) => this._ebeneSichtbar(an),
      };
      return [...zusatz, reiter];
    }

    /** Gelesen wird nur, solange der Reiter „Menüs“ zu sehen ist; eine ältere Antwort holt der Wechsel sofort nach. */
    _ebeneSichtbar(an) {
      if (this._ebeneLeseTakt) this._zeitgeberLoesen(this._ebeneLeseTakt);
      this._ebeneLeseTakt = null;
      const offen = this._ebene;
      if (!an || !offen) return;
      this._ebeneLeseTakt = this._takt(() => this._ebeneLesen(), offen.liest ? LAUFEND_MS : AUFFRISCHEN_MS);
      if (performance.now() - offen.gelesen > FRISCH_MS) this._ebeneLesen();
    }

    /** Der Takt folgt der Sitzung: schnell, solange sie zum ersten Mal liest; nur wenn der Reiter zu sehen ist. */
    _ebeneTaktAnpassen() {
      if (this._ebeneLeseTakt) this._ebeneSichtbar(true);
    }

    /** Auf einem anderen Reiter steht die Restzeit am Reiter „Menüs“. */
    _ebeneReiterRestzeit(taste) {
      if (!this._ebene || this._reiter === "service") return;
      taste.appendChild(knoten("span", "eb-restzeit", this._ebeneRestText(this._ebene)));
    }

    _ebeneRestText(offen) {
      return this._tMit("noch {n}\u202fmin", { n: Math.max(1, Math.ceil(restMs(offen.endet) / 60000)) });
    }

    _ebeneFristText(offen) {
      const rest = restMs(offen.spaetestens);
      const zeit = uhrzeitText(Date.now() + rest, this._hass, this._panelSprache());
      return this._tMit("Noch {n}\u202fmin, bis spätestens {zeit}", { n: Math.max(0, Math.ceil(rest / 60000)), zeit });
    }

    _ebeneRestzeit() {
      const offen = this._ebene;
      if (!offen) return;
      if (restMs(offen.endet) <= 0) {
        this._ebeneBeenden(T_ABGELAUFEN);
        return;
      }
      const wurzel = this.shadowRoot;
      wurzel.querySelectorAll(".eb-restzeit").forEach((el) => (el.textContent = this._ebeneRestText(offen)));
      const sicht = this._sicht(this._ebeneAnlage());
      wurzel.querySelectorAll(".eb-frist-text").forEach((el) => (el.textContent = sicht._ebeneFristText(offen)));
    }

    /** Die Fristen ab Empfang der Antwort; der Rest in Sekunden braucht keine Uhr des Servers. */
    _ebeneZeiten(offen, daten) {
      const jetzt = performance.now();
      if (daten && Number.isFinite(daten.rest_s)) offen.endet = jetzt + daten.rest_s * 1000;
      if (daten && Number.isFinite(daten.rest_spaetestens_s)) offen.spaetestens = jetzt + daten.rest_spaetestens_s * 1000;
    }

    /** Liest die gewählte Ebene neu, beim ersten Lesen nur dessen Stand; das zählt am Server als Lebenszeichen. */
    async _ebeneLesen() {
      const offen = this._ebene;
      if (!offen || offen.schreibt || document.visibilityState === "hidden") return;
      if (offen.laeuft) {
        offen.nochmal = true;
        return;
      }
      offen.laeuft = true;
      const ebene = offen.ebene;
      const [liestVorher, fehlerVorher] = [offen.liest, offen.fehler];
      let aenderung = null;
      try {
        const daten = await this._ebeneRufen("lesen", { geraet: offen.geraet, ebene });
        if (this._ebene !== offen) return;
        this._ebeneZeiten(offen, daten);
        offen.gelesen = performance.now();
        const gelesen = daten.ebene || ebene;
        aenderung = this._ebeneAenderung(offen.daten[gelesen], daten);
        offen.daten[gelesen] = daten;
        offen.vorgemerkt = daten.vorgemerkt ?? offen.vorgemerkt;
        this._ebeneStand(offen, daten);
      } catch (fehler) {
        if (this._ebene !== offen) return;
        const text = this._ebeneFehler(fehler);
        if (text === null) return;
        offen.fehler = text;
        aenderung = [];
      } finally {
        offen.laeuft = false;
      }
      // Erscheint oder verschwindet eine Zeile (Fortschritt, Meldung), entsteht die Karte neu.
      if (offen.liest !== liestVorher || offen.fehler !== fehlerVorher) aenderung = null;
      if (offen.liest !== liestVorher) this._ebeneTaktAnpassen();
      if (offen.ebene === ebene) this._ebeneAuffrischen(aenderung);
      if (offen.nochmal || offen.ebene !== ebene) {
        offen.nochmal = false;
        this._ebeneLesen();
      }
    }

    /** Der gezeigte Bereich der gewählten Ebene, wie `_ebeneZwei` ihn wählt; ohne Werte `null`. */
    _ebeneGezeigt(offen) {
      const bereiche = ((offen.daten[offen.ebene] || {}).bereiche) || [];
      const gewaehlt = offen.wahl[offen.ebene];
      return bereiche.find((bereich) => (bereich.name || "") === gewaehlt) || bereiche[0] || null;
    }

    /** „Neu lesen“: die Menüs des gezeigten Bereichs sofort von der Anlage, danach zehn Sekunden Pause. */
    async _ebeneNeuLesen() {
      const offen = this._ebene;
      const bereich = offen && this._ebeneGezeigt(offen);
      if (!bereich || offen.liest || performance.now() < (offen.nachlesenBis || 0)) return;
      const ebene = offen.ebene;
      offen.nachlesenBis = performance.now() + NACHLESEN_MS;
      offen.nachliest = true;
      this._ebeneNeuLesenAuffrischen();
      this._zeitgeber(() => this._ebeneNeuLesenAuffrischen(), NACHLESEN_MS);
      try {
        const daten = await this._ebeneRufen("lesen", { geraet: offen.geraet, ebene, bereich: bereich.name || "" });
        if (this._ebene !== offen) return;
        this._ebeneZeiten(offen, daten);
        offen.daten[daten.ebene || ebene] = daten;
        if (daten.nachgelesen) offen.nachgelesen = { ebene, bereich: bereich.name || "", zeit: daten.nachgelesen };
      } catch (fehler) {
        if (this._ebene !== offen) return;
        const text = this._ebeneFehler(fehler);
        if (text !== null) offen.fehler = text;
      } finally {
        offen.nachliest = false;
      }
      if (offen.ebene === ebene) this._ebeneNeuZeichnen();
    }

    _ebeneNeuLesenZustand(taste, offen) {
      const gesperrt = Boolean(offen.nachliest) || performance.now() < (offen.nachlesenBis || 0);
      taste.disabled = gesperrt || Boolean(offen.liest);
      taste.classList.toggle("laedt", Boolean(offen.nachliest));
      taste.setAttribute("aria-busy", String(Boolean(offen.nachliest)));
    }

    _ebeneNeuLesenAuffrischen() {
      const taste = this.shadowRoot.querySelector(".eb-neu-lesen");
      if (taste && this._ebene) this._ebeneNeuLesenZustand(taste, this._ebene);
    }

    /** Die Einträge mit neuem Wert, solange Menüs und Einträge gleich blieben; sonst `null`. */
    _ebeneAenderung(alt, neu) {
      if (!alt) return null;
      const gerippe = (daten) =>
        JSON.stringify((daten.bereiche || []).map((bereich) => [bereich.name, bereich.werte.map(({ wert, text, ...rest }) => rest)]));
      if (gerippe(alt) !== gerippe(neu)) return null;
      const vorher = new Map((alt.bereiche || []).flatMap((bereich) => bereich.werte.map((eintrag) => [eintrag.oid, eintrag])));
      return (neu.bereiche || [])
        .flatMap((bereich) => bereich.werte)
        .filter((eintrag) => vorher.get(eintrag.oid).wert !== eintrag.wert || vorher.get(eintrag.oid).text !== eintrag.text);
    }

    /** Nach dem Lesen: Ohne Änderung bleibt die Karte stehen, sonst nur die neuen Werte; `null` baut sie neu. */
    _ebeneAuffrischen(aenderung) {
      const karte = this.shadowRoot.querySelector(".eb-karte");
      if (!karte || !this._ebene) return;
      if (aenderung === null) {
        this._ebeneNeuZeichnen();
        return;
      }
      const sicht = this._sicht(this._ebeneAnlage());
      aenderung.forEach((eintrag) => {
        const zeile = karte.querySelector(`[data-oid="${eintrag.oid}"]`);
        const wert = zeile && zeile.querySelector(".wert");
        if (wert) wert.textContent = sicht._ebeneWertText(eintrag);
      });
      const stand = karte.querySelector(".eb-stand");
      const daten = this._ebene.daten[this._ebene.ebene];
      if (stand && stand.dataset.nach === undefined && daten && daten.stand) stand.textContent = sicht._ebeneStandText(daten.stand);
      const fortschritt = karte.querySelector(".eb-fortschritt");
      if (fortschritt) sicht._ebeneFortschrittSetzen(fortschritt, this._ebene);
    }

    async _ebeneVerlaengern() {
      const offen = this._ebene;
      if (!offen) return;
      try {
        const zeiten = await this._ebeneRufen("verlaengern", { geraet: offen.geraet });
        if (this._ebene !== offen) return;
        this._ebeneZeiten(offen, zeiten);
        this._ebeneRestzeit();
      } catch (fehler) {
        if (this._ebene !== offen) return;
        const text = this._ebeneFehler(fehler);
        if (text !== null) this._melden(text);
      }
    }

    /** Sitzung beenden: lösen, Reiter weg, zurück in die Wartung. */
    _ebeneBeenden(meldung) {
      if (!this._ebeneLoesen()) return;
      if (meldung) this._melden(this._t(meldung));
      this._gebaut = false;
      this._zeichnen();
    }

    /** Am Server schließen und die Takte anhalten; `true`, wenn eine Sitzung offen war. */
    _ebeneLoesen() {
      const offen = this._ebene;
      if (!offen) return false;
      this._ebene = null;
      this._ebeneSichtbar(false);
      if (this._ebeneRestTakt) this._zeitgeberLoesen(this._ebeneRestTakt);
      this._ebeneRestTakt = null;
      if (this._reiter === "service") this._reiter = "wartung";
      this._ebeneSchliessenSenden(offen.geraet);
      return true;
    }

    /** Beim Abbau der Oberfläche: Die Ansicht ist zu, die Sitzung auch. */
    disconnectedCallback() {
      if (super.disconnectedCallback) super.disconnectedCallback();
      this._ebeneLoesen();
    }

    async _ebeneSchliessenSenden(geraet) {
      try {
        await this._ebeneRufen("schliessen", { geraet });
      } catch (fehler) {
        console.warn("HeatNexus: Sitzung der Service- und Werksebene nicht geschlossen", fehler);
      }
    }

    // -------------------------------------------------------------------
    // Die offene Ansicht
    // -------------------------------------------------------------------
    /** Die Fläche des Reiters „Service“: eine Karte über die ganze Breite, in der Sprache ihrer Anlage. */
    _ebeneFlaeche() {
      const anlage = this._ebeneAnlage();
      const karte = this._inSprache(anlage, (sicht) => sicht._ebeneKarteOffen());
      return this._raster(null, [{ id: "ebene-offen", titel: T_TITEL, knoten: karte, voll: true }], "");
    }

    _ebeneKarteOffen() {
      const karte = knoten("div", "karte eb-karte");
      karte.append(...this._ebeneInhalt(this._ebene));
      return karte;
    }

    /** Baut den Inhalt der Karte neu; Fokus und Lage der Menüleiste bleiben. */
    _ebeneNeuZeichnen(fokusWahl) {
      const karte = this.shadowRoot.querySelector(".eb-karte");
      if (!karte || !this._ebene) return;
      const aktiv = this.shadowRoot.activeElement;
      const fokus = fokusWahl || (aktiv && karte.contains(aktiv) ? this._ebeneFokusWahl(aktiv) : null);
      const menues = karte.querySelector(".eb-menues");
      const gerollt = menues ? menues.scrollLeft : 0;
      const neu = this._inSprache(this._ebeneAnlage(), (sicht) => sicht._ebeneKarteOffen());
      karte.replaceChildren(...[...neu.childNodes]);
      const neueMenues = karte.querySelector(".eb-menues");
      if (neueMenues) neueMenues.scrollLeft = gerollt;
      const ziel = fokus && karte.querySelector(fokus);
      if (ziel) ziel.focus({ preventScroll: true });
    }

    _ebeneFokusWahl(element) {
      const merkmal = ["aufnahme", "oid", "bereich", "ebene", "aktion"].find((name) => element.dataset && element.dataset[name] !== undefined);
      return merkmal ? `[data-${merkmal}="${element.dataset[merkmal]}"]` : null;
    }

    _ebeneInhalt(offen) {
      const kopf = knoten("div", "kartenkopf");
      const name = knoten("h2", null, offen.name);
      name.dataset.roh = "";
      kopf.appendChild(name);
      if (offen.anlage) {
        const anlage = knoten("span", "karten-anlage", offen.anlage);
        anlage.dataset.roh = "";
        kopf.appendChild(anlage);
      }
      const neuLesen = this._ebeneTaste("neu_lesen", this._t("Neu lesen"), "mdi:refresh", () => this._ebeneNeuLesen());
      neuLesen.classList.add("eb-neu-lesen");
      this._ebeneNeuLesenZustand(neuLesen, offen);
      kopf.append(
        knoten("span", "abzeichen eb-abzeichen", this._t("Sitzung offen")),
        neuLesen,
        this._ebeneTaste("schliessen", this._t("Schließen"), "mdi:close", () => this._ebeneBeenden(this._ebeneSchlusstext(offen)))
      );
      const frist = knoten("div", "eb-frist");
      frist.append(
        knoten("span", "eb-frist-text", this._ebeneFristText(offen)),
        this._ebeneTaste("verlaengern", this._t("Verlängern"), "mdi:timer-refresh-outline", () => this._ebeneVerlaengern())
      );
      const teile = [kopf];
      const geraete = this._ebeneGeraete([this._ebeneAnlage()].filter(Boolean));
      if (geraete.length > 1) {
        const stelle = geraete.findIndex(({ teil }) => teil.kennung === offen.geraet);
        const wahl = this._ebeneGeraetewahl(geraete, stelle, (eintrag) => this._ebeneWechseln(eintrag));
        if (offen.schreibt || offen.wechselt) wahl.sperren(true);
        teile.push(wahl.knoten);
      }
      teile.push(
        knoten("p", "eb-neben", this._t("Die Sitzung endet beim Schließen oder 15\u202fmin, nachdem die Ansicht verlassen wurde.")),
        frist
      );
      if (offen.vorgemerkt) teile.push(knoten("p", "eb-neben eb-vorgemerkt", this._tMit("{n} vorgemerkte Werte übernimmt Home Assistant, sobald die Sitzung endet.", { n: offen.vorgemerkt })));
      if (offen.liest) teile.push(this._ebeneFortschritt(offen));
      teile.push(this._ebeneSegment(offen));
      const meldung = this._ebeneMeldung(offen);
      if (meldung) teile.push(meldung);
      teile.push(this._ebeneZwei(offen));
      return teile;
    }

    /** Wie weit das erste Lesen ist: „3 von 10 Menüs gelesen“ mit einem schmalen Balken; die Werte stehen schon darunter. */
    _ebeneFortschritt(offen) {
      const zeile = knoten("div", "eb-fortschritt");
      const text = knoten("span", "eb-fortschritt-text");
      text.setAttribute("role", "status");
      const balken = knoten("div", "eb-balken");
      balken.setAttribute("aria-hidden", "true");
      balken.appendChild(knoten("i"));
      zeile.append(text, balken);
      this._ebeneFortschrittSetzen(zeile, offen);
      return zeile;
    }

    _ebeneFortschrittSetzen(zeile, offen) {
      const { gelesen = 0, menues = null } = offen.fortschritt || {};
      zeile.querySelector(".eb-fortschritt-text").textContent = menues
        ? this._tMit("{gelesen} von {menues} Menüs gelesen", { gelesen, menues })
        : this._t("Die Menüs werden gelesen …");
      zeile.querySelector(".eb-balken").firstChild.style.width = `${menues ? Math.round((100 * gelesen) / menues) : 0}%`;
    }

    _ebeneTaste(aktion, text, symbol, beiKlick) {
      const taste = knoten("button", "zp-taste");
      taste.type = "button";
      taste.dataset.aktion = aktion;
      taste.append(this._symbolKnoten(symbol), knoten("span", null, text));
      taste.addEventListener("click", beiKlick);
      return taste;
    }

    _ebeneSegment(offen) {
      const segment = knoten("div", "zp-reiter eb-segment");
      segment.setAttribute("role", "tablist");
      segment.setAttribute("aria-label", this._t("Ebene"));
      EBENEN.filter(([schluessel]) => !FACH.has(schluessel) || this._ebeneDarf()).forEach(([schluessel, titel]) => {
        const taste = knoten("button", null, this._t(titel));
        taste.type = "button";
        taste.dataset.ebene = schluessel;
        taste.setAttribute("role", "tab");
        taste.setAttribute("aria-selected", String(offen.ebene === schluessel));
        taste.addEventListener("click", () => this._ebeneEbeneWaehlen(schluessel));
        segment.appendChild(taste);
      });
      this._reiterTastatur(segment);
      return segment;
    }

    async _ebeneEbeneWaehlen(ebene) {
      const offen = this._ebene;
      if (!offen || offen.ebene === ebene) return;
      if (FACH.has(ebene) && !(await this._ebeneFachFreigeben(offen))) return;
      if (this._ebene !== offen) return;
      offen.ebene = ebene;
      offen.meldung = null;
      this._ebeneNeuZeichnen(`[data-ebene="${ebene}"]`);
      this._ebeneLesen();
    }

    /** Eine Zeile zum Schreiben, zum letzten Lesefehler oder zum letzten Ergebnis; Texte stehen schon in ihrer Sprache. */
    _ebeneMeldung(offen) {
      let art = "";
      let text = null;
      if (offen.schreibt) text = this._t("Der Wert wird übertragen …");
      else if (offen.fehler) [art, text] = ["warm", offen.fehler];
      else if (offen.meldung) ({ art, text } = offen.meldung);
      if (!text) return null;
      const meldung = knoten("p", `eb-meldung ${art}`.trim(), text);
      meldung.setAttribute("role", "status");
      meldung.dataset.roh = "";
      return meldung;
    }

    _ebeneZwei(offen) {
      const daten = offen.daten[offen.ebene];
      if (!daten) return knoten("p", "eb-leer", this._t("Die Menüs werden gelesen …"));
      const bereiche = daten.bereiche || [];
      if (!bereiche.length) {
        return knoten("p", "eb-leer", this._tMit("Dieses Gerät meldet in der {ebene} keine Werte.", { ebene: this._ebeneName(offen.ebene) }));
      }
      const gewaehlt = offen.wahl[offen.ebene];
      const nr = Math.max(0, bereiche.findIndex((bereich) => (bereich.name || "") === gewaehlt));
      const menues = knoten("div", "waehler eb-menues");
      menues.setAttribute("role", "tablist");
      menues.setAttribute("aria-label", this._t("Menü"));
      bereiche.forEach((bereich, stelle) => {
        const taste = knoten("button", null, bereich.name || this._t("Weitere Werte"));
        if (bereich.name) taste.dataset.roh = "";
        taste.type = "button";
        taste.dataset.bereich = String(stelle);
        taste.setAttribute("role", "tab");
        taste.setAttribute("aria-selected", String(stelle === nr));
        taste.addEventListener("click", () => {
          offen.wahl[offen.ebene] = bereich.name || "";
          this._ebeneNeuZeichnen(`[data-bereich="${stelle}"]`);
        });
        menues.appendChild(taste);
      });
      this._reiterTastatur(menues);
      this._ebenePfeileSenkrecht(menues);
      const zwei = knoten("div", "eb-zwei");
      zwei.append(menues, this._ebeneWerte(offen, daten, bereiche[nr]));
      return zwei;
    }

    /** Auf breiten Bildschirmen stehen die Menüs untereinander; dort bewegen auch Pfeil hoch und runter den Fokus. */
    _ebenePfeileSenkrecht(liste) {
      liste.addEventListener("keydown", (ereignis) => {
        if (ereignis.key !== "ArrowUp" && ereignis.key !== "ArrowDown") return;
        const tasten = [...liste.querySelectorAll('[role="tab"]')];
        const stelle = tasten.indexOf(ereignis.target);
        if (stelle < 0) return;
        ereignis.preventDefault();
        this._pfeilZiel(tasten, stelle, ereignis.key, false).focus();
      });
    }

    _ebeneWerte(offen, daten, bereich) {
      const werte = knoten("div", "eb-werte");
      werte.setAttribute("role", "tabpanel");
      const kopf = knoten("div", "eb-werte-kopf");
      const titel = knoten("h3", null, bereich.name || this._t("Weitere Werte"));
      if (bereich.name) titel.dataset.roh = "";
      kopf.appendChild(titel);
      const service = STELLBAR.has(offen.ebene);
      const stellbar = bereich.werte.map((eintrag) => service && Boolean(eintrag.schreibbar));
      // Ein noch ungelesener Wert ohne festen Grund kann schreibbar werden; dann steht das Abzeichen noch nicht.
      const offenBleibt = bereich.werte.some((eintrag) => service && eintrag.gelesen === false && !eintrag.nur_lesen);
      if (!stellbar.some(Boolean) && !offenBleibt) kopf.appendChild(knoten("span", "abzeichen eb-abzeichen eb-nurlesen", this._t("Nur lesen")));
      const nach = offen.nachgelesen;
      if (nach && nach.ebene === offen.ebene && nach.bereich === (bereich.name || "")) {
        const zeit = uhrzeitText(nach.zeit, this._hass, this._panelSprache(), true);
        const gelesen = knoten("span", "eb-stand", this._tMit("Gelesen um {zeit}", { zeit }));
        gelesen.dataset.nach = "";
        kopf.appendChild(gelesen);
      } else if (daten.stand) kopf.appendChild(knoten("span", "eb-stand", this._ebeneStandText(daten.stand)));
      werte.appendChild(kopf);
      // Teilen alle Werte denselben Grund, steht er einmal unter dem Kopf statt an jeder Zeile.
      const gruende = bereich.werte.map((eintrag) => (service && GRUND[eintrag.nur_lesen]) || null);
      const gemeinsam = gruende.length && gruende.every((grund) => grund && grund === gruende[0]) ? gruende[0] : null;
      if (gemeinsam) werte.appendChild(knoten("p", "eb-grund", this._t(gemeinsam)));
      bereich.werte.forEach((eintrag, nr) => werte.appendChild(this._ebeneZeile(offen, eintrag, stellbar[nr], gemeinsam ? null : gruende[nr])));
      return werte;
    }

    _ebeneStandText(stand) {
      return this._tMit("Stand {zeit}", { zeit: uhrzeitText(stand, this._hass, this._panelSprache()) });
    }

    /** Eine Wertzeile wie im Systemstatus; einen Stift trägt nur, was die Sitzung schreiben darf. */
    _ebeneZeile(offen, eintrag, stellbar, grund) {
      const zeile = knoten(stellbar ? "button" : "div", "status-zeile");
      zeile.dataset.oid = eintrag.oid;
      const titel = knoten("span", "titel");
      const name = knoten("span", null, eintrag.name);
      const wert = knoten("span", "wert", this._ebeneWertText(eintrag));
      name.dataset.roh = wert.dataset.roh = "";
      titel.appendChild(name);
      if (grund) titel.appendChild(knoten("span", "eb-grund", this._t(grund)));
      // Geschrieben, aber nicht zurückgelesen: Der Wert ist der zuletzt gelesene, bis die Anlage ihn neu meldet.
      if (eintrag.unbestaetigt) titel.appendChild(knoten("span", "eb-grund", this._t("Nicht bestätigt")));
      zeile.append(titel, wert);
      if (stellbar) this._ebeneStift(offen, eintrag, zeile);
      return eintrag.aufnahme ? this._ebeneMitAufnahme(offen, eintrag, zeile, titel) : zeile;
    }

    _ebeneStift(offen, eintrag, zeile) {
      zeile.type = "button";
      zeile.classList.add("stellbar");
      zeile.classList.toggle("frisch", offen.frisch === eintrag.oid);
      zeile.disabled = Boolean(offen.schreibt);
      zeile.appendChild(this._symbolKnoten("mdi:pencil-outline", "eb-stift"));
      // Die Karte frischt Werte an Ort und Stelle auf; die Eingabe beginnt beim aktuellen.
      zeile.addEventListener("click", () => this._ebeneEingabe(this._ebeneEintrag(eintrag.oid) || eintrag));
    }

    _ebeneName(ebene) {
      return this._t((EBENEN.find(([schluessel]) => schluessel === ebene) || [ebene, ebene])[1]);
    }

    _ebeneSchlusstext(offen) {
      return offen && offen.vorgemerkt ? this._tMit(T_UEBERNOMMEN, { n: offen.vorgemerkt }) : T_GESCHLOSSEN;
    }

    // -------------------------------------------------------------------
    // Aufnehmen: Werte dauerhaft in Home Assistant, nur Administratoren
    // -------------------------------------------------------------------
    /** Ob der Wert nach dem Ende der Sitzung in Home Assistant steht: die Vormerkung, sonst der Zustand. */
    _ebeneDrin(aufnahme) {
      if (aufnahme.vorgemerkt === true || aufnahme.vorgemerkt === false) return aufnahme.vorgemerkt;
      return aufnahme.zustand === "an" || aufnahme.zustand === "wartet";
    }

    /** Die Zeile mit der Taste daneben; unter dem Namen stehen Vormerkung oder Kosten. */
    _ebeneMitAufnahme(offen, eintrag, zeile, titel) {
      const aufnahme = eintrag.aufnahme;
      const drin = this._ebeneDrin(aufnahme);
      const vorgemerkt = aufnahme.vorgemerkt === true || aufnahme.vorgemerkt === false;
      let hinweis = null;
      if (vorgemerkt) hinweis = this._t("Gilt, sobald die Sitzung endet");
      else if (aufnahme.zustand === "wartet") hinweis = this._t("Entsteht beim nächsten Einlesen");
      else if (!drin && aufnahme.kosten > 0) hinweis = this._tMit("+{n} Abfragen je Durchlauf", { n: this._zahlText(aufnahme.kosten, aufnahme.kosten < 0.1 ? 2 : 1) });
      if (hinweis) {
        const text = knoten("span", "eb-grund eb-aufnahme-hinweis", hinweis);
        text.dataset.roh = "";
        titel.appendChild(text);
      }
      const taste = knoten("button", `zp-taste eb-aufnahme${vorgemerkt ? " vorgemerkt" : ""}`);
      taste.type = "button";
      taste.dataset.aufnahme = eintrag.oid;
      taste.disabled = Boolean(offen.schreibt);
      taste.setAttribute("aria-pressed", String(drin));
      const name = drin ? "{name} aus Home Assistant herausnehmen" : "{name} in Home Assistant aufnehmen";
      taste.setAttribute("aria-label", this._tMit(name, { name: eintrag.name }));
      taste.append(this._symbolKnoten(drin ? "mdi:check-circle" : "mdi:plus-circle-outline"), knoten("span", null, this._t(drin ? t("Aufgenommen") : t("Aufnehmen"))));
      taste.addEventListener("click", () => this._ebeneAufnehmen(eintrag.oid, !drin));
      const huelle = knoten("div", "eb-zeile");
      huelle.append(zeile, taste);
      return huelle;
    }

    /** Den Tipp am Server vormerken; er gilt erst mit dem Ende der Sitzung. */
    async _ebeneAufnehmen(oid, an) {
      const offen = this._ebene;
      if (!offen || offen.schreibt) return;
      try {
        const antwort = await this._ebeneRufen("aufnehmen", { geraet: offen.geraet, oid, an });
        if (this._ebene !== offen) return;
        offen.vorgemerkt = antwort.vorgemerkt || 0;
        Object.values(offen.daten).forEach((daten) =>
          ((daten && daten.bereiche) || []).forEach((bereich) =>
            bereich.werte.forEach((eintrag) => {
              if (eintrag.oid === oid) eintrag.aufnahme = antwort.aufnahme;
            })
          )
        );
      } catch (fehler) {
        if (this._ebene !== offen) return;
        const text = this._ebeneFehler(fehler);
        if (text === null) return;
        offen.meldung = { art: "warm", text };
      }
      this._ebeneNeuZeichnen(`[data-aufnahme="${oid}"]`);
    }

    _ebeneEintrag(oid) {
      const offen = this._ebene;
      const daten = offen && offen.daten[offen.ebene];
      return ((daten && daten.bereiche) || []).flatMap((bereich) => bereich.werte).find((eintrag) => eintrag.oid === oid) || null;
    }

    /** Ein Wert zum Lesen: Auswahl als Text, Zahl mit Einheit und den Stellen ihres Schritts. */
    _ebeneWertText(eintrag, roh = eintrag.wert) {
      if (roh === null || roh === undefined || roh === "") return "–";
      const zahl = Number(roh);
      if (eintrag.art === "auswahl" && Number.isFinite(zahl)) {
        const wahl = (eintrag.auswahl || []).find((moeglich) => moeglich.wert === zahl);
        if (wahl) return wahl.text;
      }
      if (String(roh) === String(eintrag.wert) && eintrag.text) return Number.isFinite(zahl) ? mitMinus(eintrag.text) : eintrag.text;
      if (!Number.isFinite(zahl) || !/^\s*-?\d/.test(String(roh))) return String(roh);
      const stellen = eintrag.art === "zahl" ? stellenVon(eintrag.schritt) : stellenVon(zahl);
      const text = this._zahlText(zahl, stellen);
      return eintrag.einheit ? `${text}\u202f${eintrag.einheit}` : text;
    }

    // -------------------------------------------------------------------
    // Schreiben: Eingabe, Rückfrage, Ergebnis
    // -------------------------------------------------------------------
    /** Eine Zahl auf den Schritt der Anlage gerundet, gezählt ab `min` wie am Server; außerhalb des Bereichs `null`. */
    _ebeneRunden(eintrag, eingabe) {
      const text = String(eingabe ?? "").trim().replace(",", ".");
      const zahl = Number(text);
      if (!text || !Number.isFinite(zahl)) return null;
      const { min, max, schritt } = eintrag;
      const stufen = Math.round((zahl - min) / schritt);
      const gerundet = Number((min + stufen * schritt).toFixed(stellenVon(schritt)));
      return gerundet < min || gerundet > max ? null : gerundet;
    }

    async _ebeneEingabe(eintrag, vorgabe) {
      if (!this._ebene || this._ebene.schreibt) return;
      const feld = eintrag.art === "auswahl" ? this._ebeneAuswahlfeld(eintrag, vorgabe) : this._ebeneZahlfeld(eintrag, vorgabe);
      const fehler = knoten("p", "eb-fehler");
      fehler.setAttribute("role", "alert");
      const weiter = () => {
        const wert = feld.lesen();
        if (wert !== null) return wert;
        fehler.textContent = this._t(FEHLER.ungueltiger_wert);
        return undefined;
      };
      const optionen = { ja: "Weiter", klasse: "eb-dialog", roh: true, inhalt: [...feld.knoten, fehler], fokus: feld.fokus, weiter };
      const neu = await this._bestaetigen(eintrag.name, null, null, optionen);
      if (neu === false || String(neu) === String(Number(eintrag.wert))) return;
      this._ebeneAendernFragen(eintrag, neu);
    }

    /** Die Auswahl der Anlage; es zählt nur, was in ihrer Liste steht. */
    _ebeneAuswahlfeld(eintrag, vorgabe) {
      const wahl = document.createElement("select");
      wahl.setAttribute("aria-label", eintrag.name);
      const jetzt = Number(vorgabe ?? eintrag.wert);
      eintrag.auswahl.forEach((moeglich) => {
        const option = knoten("option", null, moeglich.text);
        option.value = String(moeglich.wert);
        option.dataset.roh = "";
        option.selected = moeglich.wert === jetzt;
        wahl.appendChild(option);
      });
      const lesen = () => {
        const wert = Number(wahl.value);
        return eintrag.auswahl.some((moeglich) => moeglich.wert === wert) ? wert : null;
      };
      return { knoten: [wahl], fokus: wahl, lesen };
    }

    /** Minus, Feld, Plus; das Feld nimmt auch eine getippte Zahl, gerundet auf den Schritt. */
    _ebeneZahlfeld(eintrag, vorgabe) {
      const eingabe = document.createElement("input");
      eingabe.type = "number";
      eingabe.min = String(eintrag.min);
      eingabe.max = String(eintrag.max);
      eingabe.step = String(eintrag.schritt);
      eingabe.setAttribute("aria-label", eintrag.name);
      const start = this._ebeneRunden(eintrag, vorgabe ?? eintrag.wert);
      eingabe.value = String(start ?? eintrag.min);
      const schieben = (richtung) => {
        const jetzt = this._ebeneRunden(eintrag, eingabe.value) ?? eintrag.min;
        const neu = Math.min(eintrag.max, Math.max(eintrag.min, jetzt + richtung * eintrag.schritt));
        eingabe.value = String(Number(neu.toFixed(stellenVon(eintrag.schritt))));
      };
      const feld = zahlHuelle(eingabe, { t: (text) => this._t(text), name: eintrag.name, schieben });
      feld.classList.add("eb-zahlfeld");
      // Bereich und Schritt formatiert der Server in der Sprache der Anlage.
      const bereich = knoten("p", "eb-neben", schmalVorGrad(eintrag.bereich_text || ""));
      bereich.dataset.roh = "";
      const teile = [feld, bereich];
      const aktuell = Number(eintrag.wert);
      if (eintrag.wert !== null && eintrag.wert !== "" && Number.isFinite(aktuell) && (aktuell < eintrag.min || aktuell > eintrag.max)) {
        const hinweis = knoten("p", "eb-hinweis", this._tMit("Der aktuelle Wert {wert} liegt außerhalb des Bereichs.", { wert: this._ebeneWertText(eintrag) }));
        hinweis.dataset.roh = "";
        teile.push(hinweis);
      }
      return { knoten: teile, fokus: eingabe, lesen: () => this._ebeneRunden(eintrag, eingabe.value) };
    }

    async _ebeneAendernFragen(eintrag, neu) {
      const offen = this._ebene;
      if (!offen) return;
      const vergleich = knoten("dl", "dialog-vergleich");
      [
        [this._t("bisher"), this._ebeneWertText(eintrag)],
        [this._t("neu"), this._ebeneWertText(eintrag, neu)],
      ].forEach(([begriff, wert]) => {
        const angabe = knoten("dd", null, wert);
        angabe.dataset.roh = "";
        vergleich.append(knoten("dt", null, begriff), angabe);
      });
      const hinweis = knoten("p", "eb-neben", this._tMit("{geraet}, {ebene}. Die Änderung steht danach im Logbuch.", { geraet: offen.name, ebene: this._ebeneName(offen.ebene) }));
      hinweis.dataset.roh = "";
      const optionen = { ja: "Ändern", zurueck: "Zurück", art: heikel(eintrag.oid, neu) ? "verwerfen" : "akzent", klasse: "eb-dialog", roh: true, inhalt: [vergleich, hinweis] };
      const aendern = await this._bestaetigen(this._t("Wert ändern?"), eintrag.name, null, optionen);
      if (this._ebene !== offen) return;
      if (aendern) this._ebeneSchreiben(eintrag, neu);
      else this._ebeneEingabe(eintrag, neu);
    }

    async _ebeneSchreiben(eintrag, neu) {
      const offen = this._ebene;
      if (!offen || offen.schreibt) return;
      offen.schreibt = eintrag.oid;
      offen.meldung = null;
      offen.fehler = null;
      offen.frisch = null;
      this._ebeneNeuZeichnen();
      let meldung;
      try {
        const antwort = await this._ebeneRufen("schreiben", { geraet: offen.geraet, oid: eintrag.oid, wert: neu });
        meldung = this._ebeneErgebnis(eintrag, neu, antwort);
        if (antwort.wert) this._ebeneEintragSetzen(offen, antwort.wert);
        if (antwort.geschrieben && antwort.bestaetigt) offen.frisch = eintrag.oid;
      } catch (fehler) {
        if (this._ebene !== offen) return;
        const text = this._ebeneFehler(fehler);
        if (text === null) return;
        meldung = { art: "warm", text };
      } finally {
        offen.schreibt = null;
      }
      if (this._ebene !== offen) return;
      offen.meldung = meldung;
      this._ebeneNeuZeichnen(`[data-oid="${eintrag.oid}"]`);
      // Während des Schreibens ruht das Lesen; eine inzwischen gewählte Ebene ist noch leer.
      if (!offen.daten[offen.ebene]) this._ebeneLesen();
    }

    /** Der Eintrag aus der Antwort ersetzt den gelesenen; die nächste Auffrischung bestätigt ihn. */
    _ebeneEintragSetzen(offen, neu) {
      Object.values(offen.daten).forEach((daten) =>
        ((daten && daten.bereiche) || []).forEach((bereich) => {
          bereich.werte = bereich.werte.map((eintrag) => (eintrag.oid === neu.oid ? neu : eintrag));
        })
      );
    }

    /** Die Meldung nach dem Schreiben; angenommen ohne Rücklesung ist kein Fehler, nur noch offen. */
    _ebeneErgebnis(eintrag, neu, antwort) {
      const neuText = this._ebeneWertText(eintrag, neu);
      const jetzt = antwort.wert || eintrag;
      if (antwort.geschrieben) {
        if (antwort.bestaetigt) return { art: "gut", text: this._tMit("Geändert auf {wert}. Der Eintrag steht im Logbuch.", { wert: neuText }) };
        return { art: "", text: this._tMit("Der Wert {wert} ist geschrieben, aber von der Anlage noch nicht bestätigt. Der Eintrag steht im Logbuch.", { wert: neuText }) };
      }
      const werte = { neu: neuText, alt: this._ebeneWertText(jetzt), grund: antwort.grund, status: antwort.status };
      if (antwort.schluessel === "wert_abgelehnt" && antwort.status) {
        const text = antwort.grund
          ? this._tMit("Die Anlage hat {neu} nicht angenommen und meldet „{grund}“ (HTTP {status}). Es gilt weiter {alt}.", werte)
          : this._tMit("Die Anlage hat {neu} nicht angenommen (HTTP {status}). Es gilt weiter {alt}.", werte);
        return { art: "warm", text };
      }
      if (OHNE_ANTWORT.includes(antwort.schluessel)) {
        return { art: "warm", text: this._tMit("Die Anlage hat nicht geantwortet. Ob {neu} gilt, steht nach dem nächsten Lesen fest.", werte) };
      }
      if (antwort.schluessel === "modul_stumm") {
        return { art: "warm", text: this._tMit("Das Modul antwortet nicht. {neu} wurde nicht geschrieben.", werte) };
      }
      if (ZAEHLER[antwort.schluessel]) {
        const zahl = (roh) => (roh === null || roh === undefined ? "" : this._ebeneWertText(jetzt, roh));
        const angaben = { wert: neuText, stand: zahl(antwort.stand), max: zahl(antwort.max) };
        return { art: "warm", text: this._tMit(ZAEHLER[antwort.schluessel], angaben) };
      }
      return { art: "warm", text: this._tMit("{neu} wurde nicht geschrieben. Es gilt weiter {alt}.", werte) };
    }
  };
