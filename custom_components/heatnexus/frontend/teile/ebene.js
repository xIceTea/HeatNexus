/**
 * Service- und Werksebene auf Zeit: ein Gerät öffnen, seine Menüs lesen, Einstellwerte der Serviceebene schreiben.
 * Mixin von `heatnexus-panel.js`. Die Sitzung lebt am Server; das Panel liest nur, solange die Ansicht offen ist.
 */

import { schmalVorGrad } from "./werte.js";
import { uhrzeitText } from "./zeit.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const HALTEN_MS = 5000;
const BEWEGUNG_PX = 10;
const AUFFRISCHEN_MS = 30000;
const RESTZEIT_MS = 15000;
// So jung gilt eine Antwort beim Wechsel in den Reiter noch als frisch.
const FRISCH_MS = 5000;
// Die Laufzeit einer Antwort steckt im Uhrversatz; so viel rundet nicht auf die nächste Minute.
const SPIEL_MS = 5000;

const SERVICE_REITER = { schluessel: "service", titel: t("Service"), symbol: "mdi:lock-open-variant-outline" };
const T_ADMIN = t("Nur Administratoren von Home Assistant können die Service- und Werksebene öffnen.");
const T_GESCHLOSSEN = t("Service- und Werksebene geschlossen. Es bleiben weder Entitäten noch zusätzliche Abrufe zurück.");
// Abgelaufen oder mit dem Entladen des Eintrags beendet; geöffnet wird wieder im Reiter „Wartung“.
const T_ABGELAUFEN = t("Die Sitzung ist beendet. Öffne das Gerät erneut, um weiterzuarbeiten.");
const EBENEN = [
  ["service", t("Serviceebene")],
  ["oem", t("Werksebene")],
];
// Fehlercodes der WebSocket-Befehle; `unauthorized` sendet Home Assistant selbst.
const FEHLER = {
  unbekanntes_geraet: t("Das Gerät ist nicht geladen."),
  ohne_menues: t("Diese Steuerung liefert keine Menüs. Service- und Werksebene lassen sich hier nicht öffnen."),
  nicht_erreichbar: t("Die Steuerung antwortet nicht."),
  nicht_lesbar: t("Die Steuerung hat ein Menü nicht geliefert."),
  keine_sitzung: T_ABGELAUFEN,
  unbekannter_wert: t("Der Wert fehlt in der Sitzung."),
  nur_lesbar: t("Dieser Wert ist nur lesbar."),
  ungueltiger_wert: t("Der Wert liegt außerhalb des erlaubten Bereichs."),
  unauthorized: T_ADMIN,
};
const FEHLER_SONST = t("Die Anfrage an Home Assistant ist fehlgeschlagen.");
const OHNE_ANTWORT = ["schreiben_ohne_antwort", "schreiben_nicht_erreichbar"];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

/** Volle Minuten bis zu einem Zeitpunkt, aufgerundet. */
function minutenBis(zeitpunkt) {
  return Math.ceil((zeitpunkt - Date.now() - SPIEL_MS) / 60000);
}

/** Nachkommastellen einer Zahl, so wie JavaScript sie schreibt. */
function stellenVon(zahl) {
  const text = String(zahl ?? "");
  const punkt = text.indexOf(".");
  return punkt < 0 ? 0 : text.length - punkt - 1;
}

export const EbeneMixin = (Basis) =>
  class extends Basis {
    // -------------------------------------------------------------------
    // Geräte und Rechte
    // -------------------------------------------------------------------
    _ebeneDarf() {
      return Boolean(this._hass && this._hass.user && this._hass.user.is_admin);
    }

    /** Die Geräte der Anlagen mit Funktion, wie sie der Reiter „Wartung“ mitbringt. */
    _ebeneGeraete(anlagen) {
      return anlagen.flatMap((anlage) =>
        ((anlage.wartung && anlage.wartung.geraete) || [])
          .filter((teil) => teil && teil.kennung)
          .map((teil) => ({ teil, anlage }))
      );
    }

    _ebeneAnlagenImBlick() {
      return this._alleAnlagen() ? this._anlagen() : [this._aktuelleAnlage()].filter(Boolean);
    }

    _ebeneAnlage() {
      const offen = this._ebene;
      return (offen && this._anlagen().find((anlage) => anlage.name === offen.anlage)) || null;
    }

    _ebeneRufen(art, felder) {
      return this._hass.callWS({ type: `heatnexus/service/${art}`, ...felder });
    }

    _ebeneCode(fehler) {
      return (fehler && (fehler.code || fehler.message)) || "";
    }

    _ebeneFehlertext(fehler) {
      return this._t(FEHLER[this._ebeneCode(fehler)] || FEHLER_SONST);
    }

    // -------------------------------------------------------------------
    // Einstieg: Karte im Reiter „Wartung“ und langer Druck auf den Reiter
    // -------------------------------------------------------------------
    /** Karte „Service- und Werksebene“: je Gerät eine Zeile; ohne Gerät keine Karte. */
    _ebeneKarte(anlage) {
      const geraete = this._ebeneGeraete([anlage]);
      if (!geraete.length) return null;
      const darf = this._ebeneDarf();
      const karte = this._karte(t("Service- und Werksebene"));
      karte.classList.add("eb-einstieg");
      karte.appendChild(knoten("p", "eb-neben", this._t(darf ? t("Nur für Fachkundige. Jedes Gerät öffnet sich einzeln und auf Zeit.") : T_ADMIN)));
      geraete.forEach(({ teil }, nr) => {
        const zeile = knoten("button", "zeile eb-eintrag");
        zeile.type = "button";
        zeile.disabled = !darf;
        zeile.setAttribute("aria-label", this._tMit("Service- und Werksebene von {name} öffnen", { name: teil.name }));
        const name = knoten("span", "titel", teil.name);
        name.dataset.roh = "";
        const oeffnen = knoten("span", "eb-oeffnen", this._t("Öffnen"));
        oeffnen.appendChild(this._symbolKnoten("mdi:chevron-right"));
        zeile.append(name, oeffnen);
        zeile.addEventListener("click", () => this._ebeneWaehlen(geraete, nr));
        karte.appendChild(zeile);
      });
      return karte;
    }

    /** Ein offenes Gerät führt direkt in seinen Reiter, jedes andere über die Rückfrage. */
    _ebeneWaehlen(geraete, nr) {
      const offen = this._ebene;
      if (offen && offen.geraet === geraete[nr].teil.kennung) {
        this._ebeneZeigen();
        return;
      }
      this._ebeneRueckfrage(geraete, nr);
    }

    _ebeneZeigen() {
      this._reiter = "service";
      this._gebaut = false;
      this._zeichnen();
    }

    /** Fünf Sekunden auf dem Reiter „Wartung“ öffnen die Rückfrage; Loslassen oder Verschieben bricht ab. */
    _ebeneHalten(taste) {
      if (!this._ebeneDarf()) return;
      const geraete = this._ebeneGeraete(this._ebeneAnlagenImBlick());
      if (!geraete.length) return;
      taste.classList.add("eb-halten");
      const ikone = taste.firstChild;
      const huelle = knoten("span", "eb-symbol");
      taste.insertBefore(huelle, ikone);
      huelle.append(ikone, this._ebeneRing());
      let auftrag = null;
      let takt = null;
      let start = null;
      const stopp = () => {
        if (auftrag !== null) this._zeitgeberLoesen(auftrag);
        if (takt !== null) this._zeitgeberLoesen(takt);
        auftrag = takt = start = null;
        taste.classList.remove("eb-haelt");
        this._ebeneBlase(null);
      };
      taste.addEventListener("pointerdown", (ereignis) => {
        delete taste.dataset.gehalten;
        if (ereignis.button || ereignis.isPrimary === false) return;
        stopp();
        start = { x: ereignis.clientX || 0, y: ereignis.clientY || 0 };
        let rest = HALTEN_MS / 1000;
        taste.classList.add("eb-haelt");
        this._ebeneBlase(taste, rest);
        takt = this._takt(() => {
          rest -= 1;
          if (rest > 0) this._ebeneBlase(taste, rest);
        }, 1000);
        auftrag = this._zeitgeber(() => {
          auftrag = null;
          stopp();
          // Der Klick beim Loslassen wechselt sonst den Reiter unter der Rückfrage.
          taste.dataset.gehalten = "1";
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

    /** Rückfrage vor dem Öffnen: Warnung, Wahl des Geräts; der Server liest dabei alle Menüs. */
    _ebeneRueckfrage(geraete, vorwahl = 0) {
      if (!this._ebeneDarf() || !geraete.length) return;
      let gewaehlt = Math.min(Math.max(vorwahl, 0), geraete.length - 1);
      const mehrere = new Set(geraete.map(({ anlage }) => anlage)).size > 1;
      const schleier = knoten("div", "schleier");
      const dialog = knoten("div", "dialog eb-dialog");
      const titel = knoten("h3", "dialog-titel", this._t("Service- und Werksebene öffnen"));
      const warnung = knoten("p", "dialog-text");
      warnung.append(knoten("b", null, this._t("Nur für Fachkundige.")), ` ${this._t("Falsch gesetzte Werte können den Betrieb der Anlage stören.")}`);
      const wahl = knoten("div", "waehler eb-geraete");
      wahl.setAttribute("role", "tablist");
      wahl.setAttribute("aria-label", this._t("Gerät"));
      const tasten = geraete.map(({ teil, anlage }, nr) => {
        const taste = knoten("button", null, mehrere ? `${anlage.name || ""} · ${teil.name}` : teil.name);
        taste.type = "button";
        taste.dataset.roh = "";
        taste.setAttribute("role", "tab");
        taste.addEventListener("click", () => {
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
      const lage = knoten("p", "eb-laeuft");
      lage.setAttribute("role", "status");
      const leiste = knoten("div", "dialog-leiste");
      const abbrechen = knoten("button", "dialog-taste", this._t("Abbrechen"));
      const oeffnen = knoten("button", "dialog-taste akzent", this._t("Öffnen"));
      abbrechen.type = oeffnen.type = "button";
      leiste.append(abbrechen, oeffnen);
      dialog.append(
        titel,
        warnung,
        knoten("div", "eb-feldname", this._t("Gerät")),
        wahl,
        knoten("p", "eb-neben", this._t("HeatNexus liest die Werte nur, solange die Ansicht offen ist. Dabei entstehen keine Entitäten.")),
        lage,
        leiste
      );
      schleier.appendChild(dialog);
      let abgebrochen = false;
      const zu = this._dialogOeffnen(schleier, { fokus: oeffnen, beiAbbruch: () => (abgebrochen = true) });
      abbrechen.addEventListener("click", () => {
        abgebrochen = true;
        zu();
      });
      oeffnen.addEventListener("click", async () => {
        const eintrag = geraete[gewaehlt];
        [oeffnen, ...tasten].forEach((taste) => (taste.disabled = true));
        lage.className = "eb-laeuft";
        lage.textContent = this._t("Die Menüs werden gelesen …");
        let daten = null;
        try {
          daten = await this._ebeneRufen("oeffnen", { geraet: eintrag.teil.kennung });
        } catch (fehler) {
          if (abgebrochen) return;
          lage.className = "eb-fehler";
          lage.textContent = this._ebeneFehlertext(fehler);
          [oeffnen, ...tasten].forEach((taste) => (taste.disabled = false));
          return;
        }
        // Wer während des Lesens abbricht, will keine offene Sitzung zurücklassen.
        if (abgebrochen) {
          this._ebeneSchliessenSenden(eintrag.teil.kennung);
          return;
        }
        zu();
        this._ebeneStarten(eintrag, daten);
      });
    }

    _ebeneStarten({ teil, anlage }, daten) {
      const vorher = this._ebene;
      if (vorher && vorher.geraet !== teil.kennung) this._ebeneSchliessenSenden(vorher.geraet);
      const offen = {
        geraet: teil.kennung,
        name: teil.name,
        anlage: anlage.name || "",
        ebene: "service",
        daten: { service: daten },
        wahl: {},
        meldung: null,
        fehler: null,
        schreibt: null,
        frisch: null,
        laeuft: false,
      };
      this._ebeneZeiten(offen, daten);
      this._ebene = offen;
      this._ebeneZeigen();
    }

    // -------------------------------------------------------------------
    // Reiter „Service“ und Zeitgeber
    // -------------------------------------------------------------------
    /** Ohne Sitzung und beim Bearbeiten gibt es den Reiter nicht; die Wahl fällt auf „Wartung“. */
    _ebeneReiterPruefen() {
      if (this._reiter === "service" && (!this._ebene || this._anordnen)) this._reiter = "wartung";
    }

    _ebeneReiterEinfuegen(liste) {
      if (!this._ebene || this._anordnen) return liste;
      const stelle = liste.findIndex((reiter) => reiter.schluessel === "wartung");
      const neu = [...liste];
      neu.splice(stelle < 0 ? neu.length : stelle + 1, 0, SERVICE_REITER);
      return neu;
    }

    /** Auf einem anderen Reiter steht die Restzeit am Reiter „Service“. */
    _ebeneReiterRestzeit(taste) {
      if (!this._ebene || this._reiter === "service") return;
      taste.appendChild(knoten("span", "eb-restzeit", this._ebeneRestText(this._ebene)));
    }

    _ebeneRestText(offen) {
      const minuten = Math.max(1, minutenBis(offen.endet));
      return this._tMit("noch {n} min", { n: minuten });
    }

    _ebeneFristText(offen) {
      const minuten = Math.max(0, minutenBis(offen.spaetestens));
      const zeit = uhrzeitText(offen.spaetestens, this._hass, this._panelSprache());
      return this._tMit("Noch {n} min, bis spätestens {zeit}", { n: minuten, zeit });
    }

    /** Takte nach jedem Aufbau: die Restzeit immer, das Lesen nur, solange die Ansicht offen ist. */
    _ebeneTakte() {
      (this._ebeneTaktListe || []).forEach((kennung) => this._zeitgeberLoesen(kennung));
      this._ebeneTaktListe = [];
      if (!this._ebene) return;
      this._ebeneTaktListe.push(this._takt(() => this._ebeneRestzeit(), RESTZEIT_MS));
      if (this._reiter !== "service") return;
      this._ebeneTaktListe.push(this._takt(() => this._ebeneLesen(), AUFFRISCHEN_MS));
      if (Date.now() - (this._ebene.gelesen || 0) > FRISCH_MS) this._ebeneLesen();
    }

    _ebeneRestzeit() {
      const offen = this._ebene;
      if (!offen) return;
      if (Date.now() >= offen.endet) {
        this._ebeneBeenden(T_ABGELAUFEN);
        return;
      }
      const wurzel = this.shadowRoot;
      wurzel.querySelectorAll(".eb-restzeit").forEach((el) => (el.textContent = this._ebeneRestText(offen)));
      const sicht = this._sicht(this._ebeneAnlage());
      wurzel.querySelectorAll(".eb-frist-text").forEach((el) => (el.textContent = sicht._ebeneFristText(offen)));
    }

    /** Die Fristen als Zeit des Browsers; eine Antwort ohne `jetzt` behält den letzten Versatz. */
    _ebeneZeiten(offen, daten) {
      if (daten && daten.jetzt) offen.versatz = Date.now() - Date.parse(daten.jetzt);
      const versatz = offen.versatz || 0;
      if (daten && daten.endet) offen.endet = Date.parse(daten.endet) + versatz;
      if (daten && daten.spaetestens) offen.spaetestens = Date.parse(daten.spaetestens) + versatz;
      offen.gelesen = Date.now();
    }

    /** Liest die gewählte Ebene neu; das zählt am Server als Lebenszeichen der Sitzung. */
    async _ebeneLesen() {
      const offen = this._ebene;
      if (!offen || offen.schreibt || document.visibilityState === "hidden") return;
      if (offen.laeuft) {
        offen.nochmal = true;
        return;
      }
      offen.laeuft = true;
      const ebene = offen.ebene;
      try {
        const daten = await this._ebeneRufen("lesen", { geraet: offen.geraet, ebene });
        if (this._ebene !== offen) return;
        this._ebeneZeiten(offen, daten);
        offen.daten[daten.ebene || ebene] = daten;
        offen.fehler = null;
      } catch (fehler) {
        if (this._ebene !== offen) return;
        if (this._ebeneCode(fehler) === "keine_sitzung") {
          this._ebeneBeenden(T_ABGELAUFEN);
          return;
        }
        offen.fehler = this._ebeneFehlertext(fehler);
      } finally {
        offen.laeuft = false;
      }
      this._ebeneNeuZeichnen();
      if (offen.nochmal || offen.ebene !== ebene) {
        offen.nochmal = false;
        this._ebeneLesen();
      }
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
        if (this._ebeneCode(fehler) === "keine_sitzung") this._ebeneBeenden(T_ABGELAUFEN);
        else this._melden(this._ebeneFehlertext(fehler));
      }
    }

    /** Sitzung beenden: am Server schließen, Reiter weg, zurück in die Wartung. */
    _ebeneBeenden(meldung) {
      const offen = this._ebene;
      if (!offen) return;
      this._ebene = null;
      this._ebeneSchliessenSenden(offen.geraet);
      if (meldung) this._melden(this._t(meldung));
      if (this._reiter === "service") this._reiter = "wartung";
      this._gebaut = false;
      this._zeichnen();
    }

    /** Beim Abbau der Oberfläche: Die Ansicht ist zu, die Sitzung auch. */
    _ebeneLoesen() {
      const offen = this._ebene;
      if (!offen) return;
      this._ebene = null;
      this._ebeneSchliessenSenden(offen.geraet);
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
      return this._raster(null, [{ id: "ebene-offen", titel: t("Service- und Werksebene"), knoten: karte, voll: true }], "");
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
      const merkmal = ["oid", "bereich", "ebene", "aktion"].find((name) => element.dataset && element.dataset[name] !== undefined);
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
      kopf.append(
        knoten("span", "abzeichen eb-abzeichen", this._t("Sitzung offen")),
        this._ebeneTaste("schliessen", this._t("Schließen"), "mdi:close", () => this._ebeneBeenden(T_GESCHLOSSEN))
      );
      const frist = knoten("div", "eb-frist");
      frist.append(
        knoten("span", "eb-frist-text", this._ebeneFristText(offen)),
        this._ebeneTaste("verlaengern", this._t("Verlängern"), "mdi:timer-refresh-outline", () => this._ebeneVerlaengern())
      );
      const teile = [
        kopf,
        knoten("p", "eb-neben", this._t("Die Sitzung endet beim Schließen oder 15 min, nachdem die Ansicht verlassen wurde.")),
        frist,
        this._ebeneSegment(offen),
      ];
      const meldung = this._ebeneMeldung(offen);
      if (meldung) teile.push(meldung);
      teile.push(this._ebeneZwei(offen));
      return teile;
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
      EBENEN.forEach(([schluessel, titel]) => {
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

    _ebeneEbeneWaehlen(ebene) {
      const offen = this._ebene;
      if (!offen || offen.ebene === ebene) return;
      offen.ebene = ebene;
      this._ebeneNeuZeichnen(`[data-ebene="${ebene}"]`);
      this._ebeneLesen();
    }

    /** Eine Zeile zum Schreiben, sonst zum letzten Lesefehler; Texte stehen schon in ihrer Sprache. */
    _ebeneMeldung(offen) {
      let art = "";
      let text = null;
      if (offen.schreibt) text = this._t("Der Wert wird übertragen …");
      else if (offen.meldung) ({ art, text } = offen.meldung);
      else if (offen.fehler) [art, text] = ["warm", offen.fehler];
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
        return knoten("p", "eb-leer", this._t(offen.ebene === "oem" ? t("Dieses Gerät meldet in der Werksebene keine Werte.") : t("Dieses Gerät meldet in der Serviceebene keine Werte.")));
      }
      const gewaehlt = offen.wahl[offen.ebene];
      const nr = Math.max(0, bereiche.findIndex((bereich) => (bereich.name || "") === gewaehlt));
      const menues = knoten("div", "eb-menues");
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
      const zwei = knoten("div", "eb-zwei");
      zwei.append(menues, this._ebeneWerte(offen, daten, bereiche[nr]));
      return zwei;
    }

    _ebeneWerte(offen, daten, bereich) {
      const werte = knoten("div", "eb-werte");
      werte.setAttribute("role", "tabpanel");
      const kopf = knoten("div", "eb-werte-kopf");
      const titel = knoten("h3", null, bereich.name || this._t("Weitere Werte"));
      if (bereich.name) titel.dataset.roh = "";
      kopf.appendChild(titel);
      const stellbar = offen.ebene === "service" && bereich.werte.some((eintrag) => eintrag.schreibbar);
      if (!stellbar) kopf.appendChild(knoten("span", "abzeichen eb-abzeichen eb-nurlesen", this._t("Nur lesen")));
      if (daten.stand) {
        const zeit = uhrzeitText(daten.stand, this._hass, this._panelSprache());
        kopf.appendChild(knoten("span", "eb-stand", this._tMit("Stand {zeit}", { zeit })));
      }
      werte.appendChild(kopf);
      bereich.werte.forEach((eintrag) => werte.appendChild(this._ebeneZeile(offen, eintrag)));
      return werte;
    }

    /** Ein Stift steht nur an Werten, für die die Anlage Bereich und Schritt oder die Auswahl liefert. */
    _ebeneZeile(offen, eintrag) {
      const stellbar = eintrag.schreibbar && offen.ebene === "service";
      const zeile = knoten(stellbar ? "button" : "div", "eb-zeile");
      const name = knoten("span", "eb-name", eintrag.name);
      const wert = knoten("span", "eb-wert", this._ebeneWertText(eintrag));
      name.dataset.roh = wert.dataset.roh = "";
      zeile.append(name, wert);
      if (!stellbar) return zeile;
      zeile.type = "button";
      zeile.classList.add("stellbar");
      zeile.classList.toggle("frisch", offen.frisch === eintrag.oid);
      zeile.dataset.oid = eintrag.oid;
      zeile.disabled = Boolean(offen.schreibt);
      zeile.appendChild(this._symbolKnoten("mdi:pencil-outline", "eb-stift"));
      zeile.addEventListener("click", () => this._ebeneEingabe(eintrag));
      return zeile;
    }

    /** Ein Wert zum Lesen: Auswahl als Text, Zahl mit Einheit und den Stellen ihres Schritts. */
    _ebeneWertText(eintrag, roh = eintrag.wert) {
      if (roh === null || roh === undefined || roh === "") return "–";
      const zahl = Number(roh);
      if (eintrag.art === "auswahl" && Number.isFinite(zahl)) {
        const wahl = (eintrag.auswahl || []).find((moeglich) => moeglich.wert === zahl);
        if (wahl) return wahl.text;
      }
      if (String(roh) === String(eintrag.wert) && eintrag.text) return eintrag.text;
      if (!Number.isFinite(zahl) || !/^\s*-?\d/.test(String(roh))) return String(roh);
      const stellen = eintrag.art === "zahl" ? stellenVon(eintrag.schritt) : stellenVon(zahl);
      const text = this._zahlText(zahl, stellen);
      return eintrag.einheit ? schmalVorGrad(`${text} ${eintrag.einheit}`) : text;
    }

    // -------------------------------------------------------------------
    // Schreiben: Eingabe, Rückfrage, Ergebnis
    // -------------------------------------------------------------------
    /** Eine Zahl auf den Schritt der Anlage gerundet; außerhalb des Bereichs `null`. */
    _ebeneRunden(eintrag, eingabe) {
      const text = String(eingabe ?? "").trim().replace(",", ".");
      const zahl = Number(text);
      if (!text || !Number.isFinite(zahl)) return null;
      const { min, max, schritt } = eintrag;
      const stufen = Math.round((zahl - min) / schritt);
      const gerundet = Number((min + stufen * schritt).toFixed(stellenVon(schritt)));
      return gerundet < min || gerundet > max ? null : gerundet;
    }

    _ebeneEingabe(eintrag, vorgabe) {
      if (!this._ebene || this._ebene.schreibt) return;
      const schleier = knoten("div", "schleier");
      const dialog = knoten("div", "dialog eb-dialog");
      const titel = knoten("h3", "dialog-titel", eintrag.name);
      titel.dataset.roh = "";
      dialog.appendChild(titel);
      const fehler = knoten("p", "eb-fehler");
      fehler.setAttribute("role", "alert");
      let lesen;
      let fokus;
      if (eintrag.art === "auswahl") {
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
        dialog.appendChild(wahl);
        lesen = () => Number(wahl.value);
        fokus = wahl;
      } else {
        const feld = this._ebeneZahlfeld(eintrag, vorgabe);
        dialog.append(feld.knoten, knoten("p", "eb-neben", this._ebeneBereichText(eintrag)));
        lesen = () => this._ebeneRunden(eintrag, feld.eingabe.value);
        fokus = feld.eingabe;
      }
      const leiste = knoten("div", "dialog-leiste");
      const abbrechen = knoten("button", "dialog-taste", this._t("Abbrechen"));
      const weiter = knoten("button", "dialog-taste akzent", this._t("Weiter"));
      abbrechen.type = weiter.type = "button";
      leiste.append(abbrechen, weiter);
      dialog.append(fehler, leiste);
      schleier.appendChild(dialog);
      const zu = this._dialogOeffnen(schleier, { fokus });
      abbrechen.addEventListener("click", zu);
      weiter.addEventListener("click", () => {
        const neu = lesen();
        if (neu === null || !Number.isFinite(neu)) {
          fehler.textContent = this._t(FEHLER.ungueltiger_wert);
          return;
        }
        zu();
        if (String(neu) === String(Number(eintrag.wert))) return;
        this._ebeneAendernFragen(eintrag, neu);
      });
    }

    /** Minus, Feld, Plus; das Feld nimmt auch eine getippte Zahl, gerundet auf den Schritt. */
    _ebeneZahlfeld(eintrag, vorgabe) {
      const feld = knoten("div", "eb-zahlfeld");
      const eingabe = document.createElement("input");
      eingabe.type = "number";
      eingabe.inputMode = "decimal";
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
      const kleiner = knoten("button", null, "−");
      const groesser = knoten("button", null, "+");
      kleiner.type = groesser.type = "button";
      kleiner.setAttribute("aria-label", this._t("Kleiner"));
      groesser.setAttribute("aria-label", this._t("Größer"));
      kleiner.addEventListener("click", () => schieben(-1));
      groesser.addEventListener("click", () => schieben(1));
      feld.append(kleiner, eingabe, groesser);
      return { knoten: feld, eingabe };
    }

    _ebeneBereichText(eintrag) {
      const zahl = { ...eintrag, text: null };
      return this._tMit("{min} bis {max} in Schritten von {schritt}", {
        min: this._ebeneWertText({ ...zahl, einheit: null }, eintrag.min),
        max: this._ebeneWertText(zahl, eintrag.max),
        schritt: this._ebeneWertText({ ...zahl, art: "wert" }, eintrag.schritt),
      });
    }

    _ebeneAendernFragen(eintrag, neu) {
      const offen = this._ebene;
      if (!offen) return;
      const schleier = knoten("div", "schleier");
      const dialog = knoten("div", "dialog eb-dialog");
      const name = knoten("p", "dialog-text", eintrag.name);
      name.dataset.roh = "";
      const vergleich = knoten("dl", "eb-vergleich");
      [
        [this._t("bisher"), this._ebeneWertText(eintrag)],
        [this._t("neu"), this._ebeneWertText(eintrag, neu)],
      ].forEach(([begriff, wert]) => {
        const angabe = knoten("dd", null, wert);
        angabe.dataset.roh = "";
        vergleich.append(knoten("dt", null, begriff), angabe);
      });
      const hinweis = knoten("p", "eb-neben", this._tMit("{geraet}, Serviceebene. Die Änderung steht danach im Logbuch.", { geraet: offen.name }));
      hinweis.dataset.roh = "";
      const leiste = knoten("div", "dialog-leiste");
      const zurueck = knoten("button", "dialog-taste", this._t("Zurück"));
      const aendern = knoten("button", "dialog-taste akzent", this._t("Ändern"));
      zurueck.type = aendern.type = "button";
      leiste.append(zurueck, aendern);
      dialog.append(knoten("h3", "dialog-titel", this._t("Wert ändern?")), name, vergleich, hinweis, leiste);
      schleier.appendChild(dialog);
      const zu = this._dialogOeffnen(schleier, { fokus: aendern });
      zurueck.addEventListener("click", () => {
        zu();
        this._ebeneEingabe(eintrag, neu);
      });
      aendern.addEventListener("click", () => {
        zu();
        this._ebeneSchreiben(eintrag, neu);
      });
    }

    async _ebeneSchreiben(eintrag, neu) {
      const offen = this._ebene;
      if (!offen || offen.schreibt) return;
      offen.schreibt = eintrag.oid;
      offen.meldung = null;
      offen.frisch = null;
      this._ebeneNeuZeichnen();
      let meldung;
      try {
        const antwort = await this._ebeneRufen("schreiben", { geraet: offen.geraet, oid: eintrag.oid, wert: neu });
        meldung = this._ebeneErgebnis(eintrag, neu, antwort);
        if (antwort.wert) this._ebeneEintragSetzen(offen, antwort.wert);
        if (antwort.geschrieben && antwort.bestaetigt) offen.frisch = eintrag.oid;
      } catch (fehler) {
        if (this._ebene === offen && this._ebeneCode(fehler) === "keine_sitzung") {
          offen.schreibt = null;
          this._ebeneBeenden(T_ABGELAUFEN);
          return;
        }
        meldung = { art: "warm", text: this._ebeneFehlertext(fehler) };
      }
      offen.schreibt = null;
      if (this._ebene !== offen) return;
      offen.meldung = meldung;
      this._ebeneNeuZeichnen(`[data-oid="${eintrag.oid}"]`);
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
      return { art: "warm", text: this._tMit("{neu} wurde nicht geschrieben. Es gilt weiter {alt}.", werte) };
    }
  };
