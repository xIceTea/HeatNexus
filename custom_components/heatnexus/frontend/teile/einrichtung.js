/**
 * Reiter „Automatik“: Einladung, Einrichtungsdialog und Einstellungen.
 *
 * Der Dialog holt seine Auswahllisten über `heatnexus/automatik/kandidaten`
 * und schreibt über `heatnexus/automatik/einrichten` bzw. `einstellen`.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin.
 */

import { AUSRICHTUNGEN, FELDER, HEIZFLAECHEN, PROFILE, PROFIL_JE_FLAECHE, VERALTET_STUNDEN, schalterKnopf, zahl } from "./automatik.js";
import { mitBindestrich } from "./werte.js";
import { zahlHuelle } from "./zahlfeld.js";

// So lange steht „übernommen ✓“ neben den Tasten.
const GESPEICHERT_MS = 4000;
// Ab so vielen Einträgen steht über einer Hakenliste ein Suchfeld.
const SUCHE_AB = 7;

/** Text für den Vergleich mit einer Eingabe: klein, mit „-“ und gewöhnlichen Leerzeichen. */
const suchtext = (text) => mitBindestrich(text).replace(/[\u00a0\u202f]/g, " ").toLowerCase();

// Die Einstellungen in Gruppen; „heizbetrieb“ und „absenkbetrieb“ sind die Heizgrenzen der Steuerung.
export const EINSTELLUNGSGRUPPEN = [
  ["Heizgrenze", ["profil", "heizbetrieb", "absenkbetrieb", "grenze_versatz", "hysterese", "tau_h"]],
  ["Sonnentag", ["sonnenquote", "sonnentag", "absenkung_k", "sonne_voll_at", "sonne_frost_at", "stark", "stark_k"]],
  ["Zeitplan", ["beginn_art", "beginn_uhrzeit", "beginn_laeufe", "ende_laeufe", "halten_min", "mindestdauer_h", "budget"]],
  ["Schutz und Prognose", ["rueckkehr_k", "spielraum_k", "ruhe_h", "fenster_k_je_h", "raum_fehlt_min", "anpassen", "lernfenster"]],
  ["Benachrichtigungen", ["melden", "befund_melden"]],
  ["Wirkung", ["messung"]],
];

// So viele Einträge nimmt der Server je Liste an (`automatik/konfig.py`, `LISTEN_MAX`).
const LISTEN_MAX = [
  ["raeume", 10, "Räume"],
  ["personen", 10, "Personen"],
  ["fenster", 20, "Fensterkontakte"],
  ["vorrang", 5, "Fremdwärme"],
];

/** Ob die Eingabe etwas anderes sagt als `anfang`; „18.0“ ist dasselbe wie „18“. */
function geaendert(eingabe, anfang) {
  const { value } = eingabe;
  const vorher = anfang.get(eingabe);
  if (unlesbar(eingabe)) return true;
  if (eingabe.type !== "number" || value === "" || vorher === "") return value !== vorher;
  return Number(value) !== Number(vorher);
}

/** Eine unlesbare Eingabe liefert der Browser als leeren Text. */
const unlesbar = (eingabe) => !!(eingabe.validity || {}).badInput;

export const EinrichtungMixin = (Basis) =>
  class extends Basis {
    // --- Einstellungen -------------------------------------------------
    /**
     * Karte „Einstellungen“ in vier Gruppen. Speichern ist erst aktiv, wenn ein
     * Feld vom gespeicherten Wert abweicht; die Heizgrenzen gehen an die Steuerung.
     */
    _automatikErweitert(kreis, daten, darf) {
      const bereich = document.createElement("details");
      bereich.className = "karte automatik-erweitert";
      // Offen bleibt offen, auch wenn Speichern oder Nachladen die Karte neu baut.
      this._automatikOffen = this._automatikOffen || new Set();
      bereich.open = this._automatikOffen.has(kreis.heizkreis);
      bereich.addEventListener("toggle", () => {
        if (bereich.open) this._automatikOffen.add(kreis.heizkreis);
        else {
          // Zuklappen verwirft, was nicht gespeichert ist, und gibt das Nachladen frei.
          this._automatikOffen.delete(kreis.heizkreis);
          namen.forEach((name, eingabe) => {
            if (eingabe.value === anfang.get(eingabe)) return;
            eingabe.value = anfang.get(eingabe);
            eingabe.dispatchEvent(new Event("change"));
          });
          this._automatikEntwurfVerwerfen(kreis.heizkreis);
        }
      });
      const felder = this._automatikEinstellungsfelder(kreis, daten, darf);
      const { eingaben, grenzen, anfang } = felder;

      const tasten = document.createElement("div");
      tasten.className = "automatik-einstellungstasten";
      const zuruecksetzen = this._automatikTaste("Profilwerte wiederherstellen", "automatik-knopf leise");
      zuruecksetzen.addEventListener("click", () => this._automatikSpeichern(kreis, { eigene: {} }));
      const speichern = this._automatikTaste("Speichern", "automatik-knopf speichern");
      speichern.addEventListener("click", () => this._automatikAllesSpeichern(kreis, eingaben, grenzen, anfang));
      // Das Hinweiszeichen nach dem Neuaufbau sagt, dass das Speichern geklappt hat.
      if (this._automatikGespeichert === kreis.heizkreis) {
        this._automatikGespeichert = null;
        const hinweis = document.createElement("span");
        hinweis.className = "automatik-gespeichert";
        hinweis.textContent = this._t("übernommen ✓");
        tasten.append(hinweis);
        this._zeitgeber(() => hinweis.remove(), GESPEICHERT_MS);
      }
      tasten.append(zuruecksetzen, speichern);
      bereich.append(this._automatikEinstellungskopf(kreis, felder.abweichend), tasten);

      // Ein Entwurf überdauert jeden Neuaufbau, bis gespeichert oder zugeklappt wird.
      const entwurf = this._automatikEntwurf(kreis.heizkreis);
      const namen = new Map([...Object.entries(eingaben).map(([n, [, e]]) => [e, n]), ...Object.entries(grenzen).map(([n, e]) => [e, n])]);
      const pruefen = () => {
        // Ein Feld, das beim Neuaufbau den Fokus verliert, meldet sich noch einmal; es zählt nicht mehr.
        if (this._automatikFormulare[kreis.heizkreis] !== pruefen) return;
        const gesendet = (this._automatikSpeichert || {})[kreis.heizkreis];
        namen.forEach((name, eingabe) => {
          // Während des Speicherns ist auch der alte Wert eine Änderung am gesendeten.
          const unterwegs = gesendet && name in gesendet && name in entwurf;
          if (!geaendert(eingabe, anfang) && !unterwegs) delete entwurf[name];
          else entwurf[name] = eingabe.value;
        });
        speichern.disabled = !darf || !!gesendet || !Object.keys(entwurf).length;
        zuruecksetzen.disabled = !darf || !!gesendet || !felder.abweichend;
        this._automatikBearbeitet = this._automatikHatEntwurf();
      };
      this._automatikFormulare = { ...this._automatikFormulare, [kreis.heizkreis]: pruefen };
      namen.forEach((name, eingabe) => {
        eingabe.dataset.feld = `${kreis.heizkreis}|${name}`;
        if (name in entwurf) eingabe.value = entwurf[name];
        eingabe.addEventListener("input", pruefen);
        eingabe.addEventListener("change", pruefen);
      });
      pruefen();
      this._automatikUhrzeitSperren(eingaben, felder.zeilen, darf);

      // Der Schalter der Auswertung gilt sofort und bleibt beim Zurücksetzen der Werte.
      const melden = !!kreis.konfig.befund_melden;
      const befund = this._automatikFeld("Hinweise der Auswertung in der Seitenleiste melden", "");
      const befundSchalter = schalterKnopf(melden, darf);
      befundSchalter.setAttribute("aria-label", this._t("Hinweise der Auswertung in der Seitenleiste melden"));
      befundSchalter.addEventListener("click", () => this._automatikEinstellen(kreis, { befund_melden: !melden }));
      befund.querySelector(".eingabe").appendChild(befundSchalter);

      // Die Messung gilt ebenso sofort; sie wechselt Schreib- und Rechenwochen.
      const misst = !!kreis.konfig.messung;
      const messung = this._automatikFeld("Wirkung messen", "Die Automatik schreibt im Wechsel eine Woche lang und rechnet in der nächsten Woche nur. Die Auswertung vergleicht die Brennerstarts je Gradtag beider Arten von Wochen.");
      const messSchalter = schalterKnopf(misst, darf);
      messSchalter.setAttribute("aria-label", this._t("Wirkung messen"));
      messSchalter.addEventListener("click", () => this._automatikEinstellen(kreis, { messung: !misst }));
      messung.querySelector(".eingabe").appendChild(messSchalter);

      const gruppen = document.createElement("div");
      gruppen.className = "automatik-gruppen";
      const zeilen = { ...felder.zeilen, befund_melden: befund, messung };
      EINSTELLUNGSGRUPPEN.forEach(([ueberschrift, gruppenNamen]) => {
        const gruppe = document.createElement("section");
        gruppe.className = "automatik-einstellungsgruppe";
        const kopfzeile = document.createElement("h4");
        kopfzeile.textContent = this._t(ueberschrift);
        gruppe.appendChild(kopfzeile);
        gruppenNamen.forEach((name) => zeilen[name] && gruppe.appendChild(zeilen[name]));
        gruppen.appendChild(gruppe);
      });
      bereich.appendChild(gruppen);

      const leiste = document.createElement("div");
      leiste.className = "automatik-leiste";
      const entfernen = this._automatikTaste("Automatik entfernen", "automatik-knopf leise warnung");
      entfernen.disabled = !darf;
      entfernen.addEventListener("click", () => this._automatikEntfernen(kreis));
      const neuLernen = this._automatikTaste("Hausmodell neu lernen", "automatik-knopf leise");
      neuLernen.disabled = !darf;
      neuLernen.addEventListener("click", () => this._automatikHausmodellNeu(kreis));
      leiste.append(neuLernen, entfernen);
      bereich.appendChild(leiste);
      return bereich;
    }

    /** Die Zeilen der Einstellungen mit ihren Eingaben und dem gespeicherten Stand. */
    _automatikEinstellungsfelder(kreis, daten, darf) {
      const vorgabe = kreis.vorgabe || (daten.profile || {})[kreis.konfig.profil] || {};
      const k = kreis.kennwerte || {};
      const eingaben = {};
      const grenzen = {};
      const zeilen = { profil: this._automatikProfilZeile(kreis, darf) };
      zeilen.heizbetrieb = this._automatikGrenzZeile("Heizbetrieb bis", k.grenze_steuerung, 0, 30, darf, grenzen, "heizbetrieb");
      zeilen.absenkbetrieb = this._automatikGrenzZeile("Absenkbetrieb bis", k.grenze_absenk, -10, 20, darf, grenzen, "absenkbetrieb");
      let abweichend = 0;
      FELDER.forEach((feld) => {
        const wert = (kreis.werte || {})[feld.name];
        const basis = vorgabe[feld.name];
        const geaendert = wert !== basis;
        if (geaendert) abweichend += 1;
        const basisText = typeof basis === "number" ? this._dezimal(zahl(basis, Number.isInteger(basis) ? 0 : 1)) : basis || "–";
        const anzeige = feld.art === "janein" ? this._t(basis ? "Ein" : "Aus") : `${basisText}\u202f${feld.einheit ? this._t(feld.einheit) : ""}`.trim();
        const unter = geaendert ? this._tMit("Profil: {wert}", { wert: anzeige || "–" }) : feld.unter ? this._t(feld.unter) : "";
        const zeile = this._automatikFeld(feld.titel, unter, geaendert, feld.hilfe);
        const eingabe = this._automatikEingabe(feld, wert, darf);
        eingabe.setAttribute("aria-label", this._t(feld.titel));
        eingaben[feld.name] = [feld, eingabe];
        const platz = zeile.querySelector(".eingabe");
        if (eingabe.type === "number") {
          [eingabe.min, eingabe.max] = ((kreis.bereiche || {})[feld.name] || ["", ""]).map(String);
          platz.appendChild(zahlHuelle(eingabe, { t: (text) => this._t(text), name: this._t(feld.titel), einheit: feld.einheit || null, start: basis }));
        } else {
          platz.appendChild(eingabe);
          if (feld.einheit && feld.art !== "wahl") {
            const einheit = document.createElement("span");
            einheit.className = "einheit";
            einheit.textContent = this._t(feld.einheit);
            platz.appendChild(einheit);
          }
        }
        zeilen[feld.name] = zeile;
      });
      const anfang = new Map(
        [...Object.values(eingaben).map(([, e]) => e), ...Object.values(grenzen)].map((e) => [e, e.value])
      );
      return { zeilen, eingaben, grenzen, anfang, abweichend };
    }

    /** Die feste Uhrzeit gilt nur, wenn sie als frühester Beginn gewählt ist; sonst grau. */
    _automatikUhrzeitSperren(eingaben, zeilen, darf) {
      const [, art] = eingaben.beginn_art || [];
      const [, uhr] = eingaben.beginn_uhrzeit || [];
      if (!art || !uhr) return;
      const sperren = () => {
        const aus = art.value !== "uhrzeit";
        uhr.disabled = !darf || aus;
        zeilen.beginn_uhrzeit.classList.toggle("gesperrt", aus);
      };
      art.addEventListener("change", sperren);
      sperren();
    }

    /** Kopf der Karte: Titel, das Profil mit der Zahl eigener Werte und der Pfeil. */
    _automatikEinstellungskopf(kreis, abweichend) {
      const kopf = document.createElement("summary");
      kopf.className = "automatik-einstellungskopf";
      const titelblock = document.createElement("div");
      titelblock.className = "titelblock";
      const titel = document.createElement("h3");
      titel.textContent = this._t("Einstellungen");
      const unter = document.createElement("div");
      unter.className = "unter";
      const profil = PROFILE.find(([name]) => name === kreis.konfig.profil);
      const profilText = this._tMit("Profil „{profil}“", { profil: this._t(profil ? profil[1] : kreis.konfig.profil || "–") });
      unter.textContent = abweichend
        ? `${profilText} · ${this._tMit(abweichend === 1 ? "{zahl} Wert weicht ab" : "{zahl} Werte weichen ab", { zahl: abweichend })}`
        : profilText;
      titelblock.append(titel, unter);
      kopf.append(titelblock, this._symbolKnoten("mdi:chevron-down", "pfeil"));
      return kopf;
    }

    /** Der nicht gespeicherte Stand eines Kreises, Feldname → Eingabe. */
    _automatikEntwurf(heizkreis) {
      this._automatikEntwuerfe = this._automatikEntwuerfe || {};
      this._automatikEntwuerfe[heizkreis] = this._automatikEntwuerfe[heizkreis] || {};
      return this._automatikEntwuerfe[heizkreis];
    }

    _automatikHatEntwurf() {
      return Object.values(this._automatikEntwuerfe || {}).some((entwurf) => Object.keys(entwurf).length);
    }

    /** Den Entwurf leeren; mit `stand` nur, was seitdem unverändert ist. */
    _automatikEntwurfVerwerfen(heizkreis, stand = null) {
      const entwurf = this._automatikEntwurf(heizkreis);
      Object.keys(entwurf).forEach((name) => {
        if (!stand || entwurf[name] === stand[name]) delete entwurf[name];
      });
      this._automatikBearbeitet = this._automatikHatEntwurf();
    }

    _automatikTaste(text, klasse) {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = klasse;
      taste.textContent = this._t(text);
      return taste;
    }

    _automatikProfilZeile(kreis, darf) {
      const zeile = this._automatikFeld(
        "Profil",
        "",
        false,
        "Das Profil stellt alle Werte passend zu den Heizflächen ein. Eigene Werte darunter überschreiben einzelne Felder; „Profilwerte wiederherstellen“ nimmt sie zurück."
      );
      zeile.classList.add("breit");
      const wahl = document.createElement("select");
      wahl.disabled = !darf;
      wahl.setAttribute("aria-label", this._t("Profil"));
      PROFILE.forEach(([name, titel]) => {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = this._t(titel);
        option.selected = name === kreis.konfig.profil;
        wahl.appendChild(option);
      });
      wahl.addEventListener("change", async () => {
        // Gespeicherte eigene Werte bleiben; nur offene Eingaben gingen beim Neuaufbau verloren.
        const stand = { ...this._automatikEntwurf(kreis.heizkreis) };
        const ja =
          !Object.keys(stand).length ||
          (await this._bestaetigen(
            this._t("Profil wechseln?"),
            this._t("Nicht gespeicherte Änderungen gehen dabei verloren."),
            null,
            { ja: this._t("Wechseln"), art: "verwerfen" }
          ));
        if (!ja) {
          wahl.value = kreis.konfig.profil;
          return;
        }
        const verwerfen = () => this._automatikEntwurfVerwerfen(kreis.heizkreis, stand);
        if (!(await this._automatikEinstellen(kreis, { profil: wahl.value }, null, verwerfen))) wahl.value = kreis.konfig.profil;
      });
      zeile.querySelector(".eingabe").appendChild(wahl);
      return zeile;
    }

    /** Heizgrenze der Steuerung als Zeile; gespeichert wird sie an der Steuerung, nicht in der Automatik. */
    _automatikGrenzZeile(titel, wert, min, max, darf, grenzen, name) {
      const zeile = this._automatikFeld(
        titel,
        "",
        false,
        "Die Steuerung schaltet 1\u202fK darüber ab und 1\u202fK darunter wieder ein, nach der aktuellen Außentemperatur. Die Automatik richtet sich nach der Grenze für den Heizbetrieb."
      );
      zeile.classList.add("grenze");
      const eingabe = document.createElement("input");
      eingabe.type = "number";
      eingabe.step = "0.5";
      eingabe.min = String(min);
      eingabe.max = String(max);
      eingabe.value = wert === null || wert === undefined ? "" : String(wert);
      eingabe.disabled = !darf;
      eingabe.setAttribute("aria-label", this._t(titel));
      zeile.querySelector(".eingabe").append(zahlHuelle(eingabe, { t: (text) => this._t(text), name: this._t(titel), einheit: "°C" }));
      grenzen[name] = eingabe;
      return zeile;
    }

    /** Ob die Eingabe lesbar ist und im Bereich ihres Felds liegt; sonst sagt eine Meldung, was fehlt. */
    _automatikGueltig(eingabe, einheit = "°C", leerErlaubt = false) {
      const { value, min, max, type } = eingabe;
      if (leerErlaubt && value === "" && !unlesbar(eingabe)) return true;
      const name = eingabe.getAttribute("aria-label");
      if (type === "time" && unlesbar(eingabe)) {
        this._melden(this._tMit("{name}: Die Uhrzeit ist unvollständig.", { name }));
        return false;
      }
      if (type !== "number" || (value !== "" && (max === "" || (Number(value) >= Number(min) && Number(value) <= Number(max))))) return true;
      const bis = `${this._dezimal(String(max))}\u202f${einheit ? this._t(einheit) : ""}`.trim();
      this._melden(this._tMit("{name}: Bitte gib einen Wert von {von} bis {bis} ein.", { name, von: this._dezimal(String(min)), bis }));
      return false;
    }

    /**
     * Nur Geändertes senden: erst die Heizgrenzen an die Steuerung, dann die eigenen Werte, danach
     * einmal nachladen. Scheitert ein Schritt, bleibt der Entwurf mit den Eingaben stehen.
     */
    async _automatikAllesSpeichern(kreis, eingaben, grenzen, anfang) {
      const { heizkreis } = kreis;
      this._automatikSpeichert = this._automatikSpeichert || {};
      if (this._automatikSpeichert[heizkreis]) return;
      const neueGrenzen = Object.entries(grenzen).filter(([, eingabe]) => geaendert(eingabe, anfang));
      const neueWerte = Object.entries(eingaben).filter(([, [, eingabe]]) => geaendert(eingabe, anfang));
      if (!neueWerte.every(([, [feld, eingabe]]) => this._automatikGueltig(eingabe, feld.einheit, true))) return;
      if (!neueGrenzen.every(([, eingabe]) => this._automatikGueltig(eingabe))) return;
      const auftraege = [];
      if (neueGrenzen.length) {
        const werte = Object.fromEntries(neueGrenzen.map(([name, eingabe]) => [name, Number(eingabe.value)]));
        auftraege.push({ type: "heatnexus/automatik/heizgrenzen", heizkreis, ...werte });
      }
      if (neueWerte.length) {
        auftraege.push({ type: "heatnexus/automatik/einstellen", heizkreis, eigene: this._automatikEigene(kreis, neueWerte) });
      }
      const gesendet = { ...this._automatikEntwurf(heizkreis) };
      this._automatikSpeichert[heizkreis] = gesendet;
      let fertig;
      this._automatikSpeichernEnde = new Promise((ja) => (fertig = ja));
      this._automatikFormulare[heizkreis]();
      let erledigt = 0;
      try {
        for (const auftrag of auftraege) {
          await this._hass.callWS(auftrag);
          erledigt += 1;
        }
      } catch (err) {
        this._melden((err && err.message) || this._t("Die Automatik hat die Änderung nicht übernommen."));
      }
      delete this._automatikSpeichert[heizkreis];
      const alles = erledigt === auftraege.length;
      if (alles) this._automatikEntwurfVerwerfen(heizkreis, gesendet);
      else if (this._reiter === "automatik") this._automatikNeuZeichnen();
      if (erledigt) await this._automatikHolen(true, alles ? heizkreis : null);
      fertig();
    }

    /** Speichern der eigenen Werte; nach dem Neuaufbau steht dort „übernommen ✓“. */
    async _automatikSpeichern(kreis, aenderung) {
      const stand = { ...this._automatikEntwurf(kreis.heizkreis) };
      const verwerfen = () => this._automatikEntwurfVerwerfen(kreis.heizkreis, stand);
      await this._automatikEinstellen(kreis, aenderung, kreis.heizkreis, verwerfen);
    }

    async _automatikHausmodellNeu(kreis) {
      const ja = await this._bestaetigen(
        this._t("Hausmodell neu lernen?"),
        this._t("Die Automatik verwirft die gelernten Hauswerte und rechnet sie aus der Aufzeichnung neu. Das lohnt sich nach geänderten Räumen oder Umbauten."),
        null,
        { ja: this._t("Neu lernen"), art: "verwerfen" }
      );
      if (!ja) return;
      await this._automatikAufruf({ type: "heatnexus/automatik/hausmodell_neu", heizkreis: kreis.heizkreis });
    }

    async _automatikEntfernen(kreis) {
      const ja = await this._bestaetigen(
        this._tMit("Automatik für {name} entfernen?", { name: kreis.name }),
        this._t("Eigene Eingriffe an der Steuerung werden zurückgenommen. Einstellungen und Protokoll gehen verloren."),
        null,
        { ja: this._t("Entfernen"), art: "verwerfen" }
      );
      if (!ja) return;
      const verwerfen = () => this._automatikEntwurfVerwerfen(kreis.heizkreis);
      await this._automatikAufruf({ type: "heatnexus/automatik/entfernen", heizkreis: kreis.heizkreis }, null, verwerfen);
    }

    /** Eine Zeile: Titel links (ein Klick erklärt ihn), darunter der Profilwert, rechts die Eingabe. */
    _automatikFeld(titel, unter, geaendert = false, hilfe = "") {
      const feld = document.createElement("div");
      feld.className = `automatik-feld${geaendert ? " geaendert" : ""}`;
      const text = document.createElement("div");
      text.className = "automatik-feldtext";
      const beschriftung = document.createElement(hilfe ? "button" : "span");
      beschriftung.className = "automatik-feldtitel";
      beschriftung.textContent = this._t(titel);
      if (hilfe) {
        beschriftung.type = "button";
        beschriftung.title = this._t(hilfe);
        beschriftung.setAttribute("aria-label", this._tMit("Erklärung zu {titel}", { titel: this._t(titel) }));
        beschriftung.addEventListener("click", () => this._erklaeren(titel, hilfe));
      }
      text.appendChild(beschriftung);
      if (unter) {
        const hinweis = document.createElement("div");
        hinweis.className = "profilwert";
        hinweis.textContent = unter;
        text.appendChild(hinweis);
      }
      const eingabe = document.createElement("div");
      eingabe.className = "eingabe";
      feld.append(text, eingabe);
      return feld;
    }

    _automatikEingabe(feld, wert, darf) {
      if (feld.art === "auswahl") {
        const wahl = this._automatikAuswahl(feld.optionen, wert);
        wahl.disabled = !darf;
        return wahl;
      }
      if (feld.art === "wahl") {
        const wahl = document.createElement("select");
        feld.optionen.forEach((option) => {
          const eintrag = document.createElement("option");
          eintrag.value = String(option);
          eintrag.textContent = feld.einheit ? `${option}\u202f${this._t(feld.einheit)}` : String(option);
          eintrag.selected = Number(wert) === option;
          wahl.appendChild(eintrag);
        });
        wahl.disabled = !darf;
        return wahl;
      }
      if (feld.art === "janein") return this._automatikJaNein(!!wert, darf);
      const eingabe = document.createElement("input");
      eingabe.disabled = !darf;
      if (feld.art === "zeit") {
        eingabe.type = "time";
        eingabe.value = wert || "";
      } else {
        eingabe.type = "number";
        eingabe.step = String(feld.schritt);
        eingabe.value = wert ?? "";
      }
      return eingabe;
    }

    /** Ein Schalter, der sich wie ein Eingabefeld liest: `value` ist "true" oder "false", ein Klick meldet `change`. */
    _automatikJaNein(an, darf) {
      const schalter = schalterKnopf(an, darf);
      let wert = String(an);
      Object.defineProperty(schalter, "value", {
        get: () => wert,
        set: (neu) => {
          wert = String(neu) === "true" ? "true" : "false";
          schalter.classList.toggle("an", wert === "true");
          schalter.setAttribute("aria-checked", wert);
        },
      });
      schalter.addEventListener("click", () => {
        schalter.value = wert === "true" ? "false" : "true";
        schalter.dispatchEvent(new Event("change"));
      });
      return schalter;
    }

    /** Die eigenen Werte im zuletzt geladenen Stand; die Karte kann bei offener Eingabe älter sein. */
    _automatikEigeneStand(kreis) {
      const neu = ((this._automatik || {}).heizkreise || []).find((k) => k.heizkreis === kreis.heizkreis);
      return { ...((neu || kreis).konfig || kreis.konfig).eigene };
    }

    /** Die geänderten Felder über den eigenen Werten; der Server ersetzt sie als Ganzes, ein leeres Feld folgt dem Profil. */
    _automatikEigene(kreis, geaendert) {
      const eigene = this._automatikEigeneStand(kreis);
      geaendert.forEach(([name, [feld, eingabe]]) => {
        if (feld.art === "janein") eigene[name] = eingabe.value === "true";
        else if (feld.art === "auswahl") eigene[name] = eingabe.value;
        else if (feld.art === "wahl") eigene[name] = Number(eingabe.value);
        else if (feld.art === "zeit") eigene[name] = eingabe.value || "";
        else if (eingabe.value !== "") eigene[name] = Number(eingabe.value);
        else delete eigene[name];
      });
      return eigene;
    }

    // --- Einrichten ----------------------------------------------------
    _automatikEinladung(kreis, daten) {
      const karte = this._karte(kreis.name);
      karte.classList.add("automatik-einladungskarte");
      const kopf = karte.querySelector(".kartenkopf");
      if (kopf) {
        const stand = document.createElement("span");
        stand.className = "automatik-stand";
        stand.textContent = this._t("Nicht eingerichtet");
        kopf.appendChild(stand);
      }
      const text = document.createElement("p");
      text.className = "automatik-einladung";
      text.textContent = this._t(
        "Senkt an sonnigen Tagen ab und schaltet in der Übergangszeit auf nur Warmwasser. Startet im Beobachtungsmodus."
      );
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "automatik-knopf umriss";
      taste.textContent = this._t("Automatik einrichten");
      taste.disabled = !daten.darf_aendern;
      taste.addEventListener("click", () => this._automatikDialog(kreis));
      karte.append(text, taste);
      return karte;
    }

    async _automatikDialog(kreis) {
      let kandidaten;
      try {
        kandidaten = await this._hass.callWS({ type: "heatnexus/automatik/kandidaten" });
      } catch (err) {
        this._melden(this._t("Die Auswahllisten konnten nicht geladen werden."));
        return;
      }
      const k = kreis.eingerichtet ? kreis.konfig : null;
      const { schleier, dialog, inhalt, kreuz } = this._automatikDialogRahmen(
        k
          ? this._tMit("Einrichtung von {name} ändern", { name: kreis.name })
          : this._tMit("Automatik für {name} einrichten", { name: kreis.name })
      );
      const felder = this._automatikDialogFelder(kandidaten, k);
      this._automatikDialogAbschnitte(felder).forEach(([ueberschrift, knoten]) => {
        const abschnitt = document.createElement("section");
        const kopf = document.createElement("h4");
        kopf.textContent = ueberschrift;
        abschnitt.append(kopf, ...knoten);
        inhalt.appendChild(abschnitt);
      });

      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const abbrechen = document.createElement("button");
      abbrechen.type = "button";
      abbrechen.className = "dialog-taste";
      abbrechen.textContent = this._t("Abbrechen");
      const einrichten = document.createElement("button");
      einrichten.type = "button";
      einrichten.className = "dialog-taste akzent";
      einrichten.textContent = k ? this._t("Übernehmen") : this._t("Einrichten");
      leiste.append(abbrechen, einrichten);
      dialog.appendChild(leiste);
      const weg = this._dialogOeffnen(schleier, { fokus: kreuz });
      abbrechen.addEventListener("click", weg);
      kreuz.addEventListener("click", weg);
      einrichten.addEventListener("click", async () => {
        const nachricht = this._automatikDialogNachricht(kreis, k, felder);
        if (!nachricht.raeume.length || !nachricht.wetter) {
          this._melden(this._t("Mindestens ein Raum und eine Wetter-Entität sind nötig."));
          return;
        }
        const zuviel = this._automatikZuviel(nachricht);
        if (zuviel) {
          this._melden(zuviel);
          return;
        }
        const kurve = nachricht.heizkurve;
        if (kurve && kurve.aktiv && !kurve.raeume.length) {
          this._melden(this._t("Für die adaptive Heizkurve mindestens ein Thermostat wählen."));
          return;
        }
        if (!this._automatikGueltig(felder.raumZiel, "°C", true)) return;
        einrichten.disabled = true;
        const ja = await this._automatikAufruf(nachricht);
        einrichten.disabled = false;
        if (ja) weg();
      });
    }

    /** Schleier, Dialog und fester Kopf; nur der Inhalt dazwischen scrollt. */
    _automatikDialogRahmen(titelText) {
      const schleier = document.createElement("div");
      schleier.className = "schleier";
      const dialog = document.createElement("div");
      dialog.className = "dialog automatik-dialog";
      const titel = document.createElement("h3");
      titel.className = "dialog-titel";
      titel.textContent = titelText;
      const kopfzeile = document.createElement("div");
      kopfzeile.className = "dialog-kopf";
      const kreuz = document.createElement("button");
      kreuz.type = "button";
      kreuz.className = "hilfe-zu";
      kreuz.appendChild(this._symbolKnoten("mdi:close"));
      kreuz.setAttribute("aria-label", this._t("Schließen"));
      kreuz.title = this._t("Schließen");
      kopfzeile.append(titel, kreuz);
      const inhalt = document.createElement("div");
      inhalt.className = "automatik-dialog-inhalt";
      dialog.append(kopfzeile, inhalt);
      schleier.appendChild(dialog);
      return { schleier, dialog, inhalt, kreuz };
    }

    /** Die Eingaben des Dialogs, vorbelegt mit der bestehenden Einrichtung `k`. */
    _automatikDialogFelder(kandidaten, k) {
      const mitKeine = (liste, gewaehlt) =>
        this._automatikMitGewaehlt([["", this._t("Keine")], ...(liste || []).map((e) => [e.entity_id, e.name])], gewaehlt);
      const raumZiel = this._automatikEingabe({ schritt: 0.5 }, k ? k.raum_ziel : null, true);
      raumZiel.min = "10";
      raumZiel.max = "30";
      const heizflaechen = this._automatikAuswahl(HEIZFLAECHEN, (k && k.heizflaechen) || "gemischt");
      heizflaechen.setAttribute("aria-label", this._t("Heizflächen"));
      const erkennung = document.createElement("input");
      erkennung.type = "checkbox";
      erkennung.checked = !!(k && k.fenster_erkennung);
      const kurve = (k && k.heizkurve) || {};
      const haken = (an) => {
        const eingabe = document.createElement("input");
        eingabe.type = "checkbox";
        eingabe.checked = !!an;
        return eingabe;
      };
      const thermostate = (kandidaten.temperatur || []).filter((e) => e.art === "thermostat");
      return {
        kurveAn: haken(kurve.aktiv),
        kurveRaeume: this._automatikHaken(thermostate, kurve.raeume || []),
        kurveAlle: haken(kurve.alle),
        heizflaechen,
        ausrichtung: this._automatikAuswahl(AUSRICHTUNGEN, (k && k.ausrichtung) || "ausgewogen"),
        raeume: this._automatikHaken(kandidaten.temperatur, k ? k.raeume : []),
        raumArt: this._automatikAuswahl(
          [
            ["mittel", this._t("Mittel der Räume")],
            ["minimum", this._t("Kältester Raum")],
          ],
          (k && k.raum_art) || "mittel"
        ),
        raumZiel,
        wetter: this._automatikAuswahl(
          this._automatikMitGewaehlt(kandidaten.wetter.map((e) => [e.entity_id, e.name]), k && k.wetter, this._t("ohne Vorhersage")),
          (k && k.wetter) || ""
        ),
        pv: this._automatikAuswahl(mitKeine(kandidaten.pv, k && k.pv), (k && k.pv) || ""),
        pvIst: this._automatikAuswahl(mitKeine(kandidaten.pv_ist, k && k.pv_ist), (k && k.pv_ist) || ""),
        personen: this._automatikHaken(kandidaten.personen, k ? k.personen : []),
        fenster: this._automatikHaken(kandidaten.fenster, k ? k.fenster : []),
        vorrang: this._automatikHaken(kandidaten.vorrang || [], k ? k.vorrang || [] : []),
        erkennung,
      };
    }

    /** Die sechs Abschnitte des Dialogs als Überschrift und Knoten. */
    _automatikDialogAbschnitte(f) {
      const b = (text, ...knoten) => this._automatikBeschriftet(this._t(text), ...knoten);
      return [
        [
          this._t("1 · Heizflächen und Ausrichtung"),
          [b("Heizflächen", f.heizflaechen), b("Stil", f.ausrichtung), b("Eco greift früher und kräftiger ein, Komfort später und sanfter. Ausgewogen nimmt die Werte der Heizflächen unverändert.")],
        ],
        [
          this._t("2 · Räume"),
          [
            b("Räume wählen, die dieser Heizkreis versorgt und die für das Haus typisch sind. Keller, Bad oder Wintergarten verfälschen das Mittel und das Hausmodell.", f.raeume),
            b("Zählt", f.raumArt),
            b("Wunschtemperatur für Temperaturfühler, °C (leer: Sollwert des Heizkreises)", zahlHuelle(f.raumZiel, { t: (text) => this._t(text), name: this._t("Wunschtemperatur"), einheit: "°C", start: 20 })),
          ],
        ],
        [
          this._t("3 · Wetter und PV-Prognose"),
          [b("Wetter", f.wetter), b("PV-Prognose, Tagesertrag (optional)", f.pv), b("PV-Ertrag tatsächlich, zum Anpassen (optional)", f.pvIst)],
        ],
        [
          this._t("4 · Optional: Anwesenheit und Fenster"),
          [
            b("Personen", f.personen),
            b("Fensterkontakte", this._automatikMitText(f.erkennung, this._t("Fenster aus Temperatursturz erkennen")), f.fenster),
          ],
        ],
        [
          this._t("5 · Optional: Fremdwärme"),
          [
            b("Sobald eine dieser Quellen liefert, zählt der Tag als Sonnentag. Die Absenkung beginnt nur bei eingeschaltetem Sonnentag und spätestens drei Stunden vor Sonnenuntergang. Solange die gedämpfte Außentemperatur unter „Sonnentag ohne Hausmodell ab“ liegt, bleibt der Heizkreis im Programm."),
            b("An milden Tagen ist auch eine Heizpause möglich, sobald eine Quelle seit einer Stunde liefert."),
            b("Stunden, in denen ein Ofen liefert, zählen nicht zum Lernen des Hausmodells. Bei der adaptiven Heizkurve gilt ein Raum im Bereich des Ofens nicht als Grund zum Senken. Das bleibt so, bis der Raum wieder Wärme anfordert, höchstens zwölf Stunden nach dem Abschalten."),
            b("Den Bereich des Ofens legst du in Home Assistant an seinem Gerät fest. Ohne Bereich gilt das für alle Räume.", f.vorrang),
          ],
        ],
        [
          this._t("6 · Optional: Adaptive Heizkurve"),
          [
            b(
              "Die Steuerung stellt die Vorlauftemperatur nach der Außentemperatur ein. Mit der adaptiven Heizkurve senkt die Automatik sie zusätzlich, solange alle Räume warm genug sind. Braucht ein Raum mehr Wärme, hebt sie die Temperatur wieder an. Dafür liest sie die Raumthermostate.",
              this._automatikMitText(f.kurveAn, this._t("Adaptive Heizkurve einschalten"))
            ),
            b(
              "Alle Räume wählen, die dieser Heizkreis heizt, auch Bad, Schlafzimmer und Räume, die nicht richtig warm werden. Fehlt ein kalter Raum, senkt die Automatik weiter, und er wird noch kälter. Ein einzelnes Thermostat gehört nicht in einen Raum mit Sonne oder Ofen.",
              f.kurveRaeume
            ),
            b(
              "Räume ohne Thermostat sieht die Automatik nicht. Ohne diesen Haken senkt sie deshalb höchstens um 1\u202fK. In den ersten Tagen prüfen, ob diese Räume warm genug bleiben.",
              this._automatikMitText(f.kurveAlle, this._t("Alle Räume dieses Heizkreises haben ein Thermostat in der Liste"))
            ),
            this._hinweisKnoten(
              this._t("Die Automatik braucht zuerst Messwerte aus sieben Tagen. Fehlen Tage im Rekorder, beobachtet sie so lange nur. Danach setzt sie im Modus „Automatisch“ Vorgaben für höchstens 3 Stunden. Änderst du die Vorgabe an der Klima-Karte oder am Bediengerät, pausiert die Automatik bis zum nächsten Morgen.")
            ),
          ],
        ],
      ];
    }

    /** Welche Liste mehr Einträge hat, als der Server annimmt; sonst `null`. */
    _automatikZuviel(nachricht) {
      const zuviel = LISTEN_MAX.find(([feld, max]) => (nachricht[feld] || []).length > max);
      return zuviel ? this._tMit("{liste}: höchstens {max} Einträge wählen.", { liste: this._t(zuviel[2]), max: zuviel[1] }) : null;
    }

    /** Die Nachricht an den Server aus den Eingaben des Dialogs. */
    _automatikDialogNachricht(kreis, k, f) {
      const gewaehlt = (liste) => Array.from(liste.querySelectorAll("input:checked")).map((e) => e.value);
      const nachricht = {
        type: k ? "heatnexus/automatik/einstellen" : "heatnexus/automatik/einrichten",
        heizkreis: kreis.heizkreis,
        heizflaechen: f.heizflaechen.value,
        ausrichtung: f.ausrichtung.value,
        raeume: gewaehlt(f.raeume),
        raum_art: f.raumArt.value,
        raum_ziel: f.raumZiel.value === "" ? null : Number(f.raumZiel.value),
        wetter: f.wetter.value,
        pv: f.pv.value || null,
        pv_ist: f.pvIst.value || null,
        personen: gewaehlt(f.personen),
        fenster: gewaehlt(f.fenster),
        vorrang: gewaehlt(f.vorrang),
        fenster_erkennung: f.erkennung.checked,
        heizkurve: { aktiv: f.kurveAn.checked, raeume: gewaehlt(f.kurveRaeume), alle: f.kurveAlle.checked },
      };
      // Andere Heizflächen heißen anderes Profil; eigene Werte gehen ihm weiter vor.
      if (k && nachricht.heizflaechen !== k.heizflaechen) {
        nachricht.profil = PROFIL_JE_FLAECHE[nachricht.heizflaechen];
      }
      return nachricht;
    }

    _automatikAuswahl(eintraege, vorgabe) {
      const wahl = document.createElement("select");
      eintraege.forEach(([wert, titel]) => {
        const option = document.createElement("option");
        option.value = wert;
        option.textContent = this._t(titel);
        option.selected = wert === vorgabe;
        wahl.appendChild(option);
      });
      return wahl;
    }

    _automatikHaken(eintraege, gewaehlt = []) {
      const liste = document.createElement("div");
      liste.className = "automatik-haken";
      const bekannt = new Set(eintraege.map((e) => e.entity_id));
      const fremd = gewaehlt.filter((id) => !bekannt.has(id)).map((id) => ({ entity_id: id, name: this._name(id), bereich: "" }));
      // Gewählte Einträge stehen oben, sonst sucht man sie in einer langen Liste.
      const alle = [...fremd, ...eintraege.filter((e) => gewaehlt.includes(e.entity_id)), ...eintraege.filter((e) => !gewaehlt.includes(e.entity_id))];
      if (!alle.length) liste.appendChild(this._hinweisKnoten(this._t("Keine passenden Entitäten gefunden.")));
      alle.forEach((eintrag) => {
        const haken = document.createElement("input");
        haken.type = "checkbox";
        haken.value = eintrag.entity_id;
        haken.checked = gewaehlt.includes(eintrag.entity_id);
        const art = eintrag.art === "thermostat" ? this._t("Thermostat") : eintrag.bauart ? this._t(eintrag.bauart) : "";
        const teile = [eintrag.name, eintrag.bereich, art, this._automatikListenwert(eintrag)].filter(Boolean);
        const alter = eintrag.seit ? (Date.now() - Date.parse(eintrag.seit)) / 3600000 : 0;
        if (alter > VERALTET_STUNDEN) {
          teile.push(
            alter >= 48
              ? this._tMit("seit {tage} Tagen unverändert", { tage: Math.floor(alter / 24) })
              : this._tMit("seit {stunden}\u202fh unverändert", { stunden: Math.floor(alter) })
          );
        }
        const zeile = this._automatikMitText(haken, teile.join(" · "));
        if (alter > VERALTET_STUNDEN) zeile.classList.add("veraltet");
        zeile.dataset.suche = suchtext([...teile, eintrag.entity_id].join(" "));
        liste.appendChild(zeile);
      });
      return alle.length < SUCHE_AB ? liste : this._automatikSuche(liste);
    }

    /** Suchfeld über einer Hakenliste; ausgeblendete Zeilen bleiben im Dialog und behalten ihren Haken. */
    _automatikSuche(liste) {
      const rahmen = document.createElement("div");
      rahmen.className = "automatik-haken-rahmen";
      const feld = document.createElement("input");
      feld.type = "search";
      feld.className = "automatik-suche";
      feld.placeholder = this._t("Suchen …");
      feld.setAttribute("aria-label", this._t("Liste durchsuchen"));
      const leer = document.createElement("p");
      leer.className = "automatik-suche-leer";
      leer.textContent = this._t("Kein Eintrag passt zu dieser Suche.");
      leer.hidden = true;
      feld.addEventListener("input", () => {
        const wort = suchtext(feld.value.trim());
        let treffer = 0;
        liste.querySelectorAll(".automatik-haken-zeile").forEach((zeile) => {
          zeile.hidden = !!wort && !zeile.dataset.suche.includes(wort);
          if (!zeile.hidden) treffer += 1;
        });
        leer.hidden = treffer > 0;
      });
      rahmen.append(feld, liste, leer);
      return rahmen;
    }

    /** Der Wert einer Zeile wie im Panel: Zustände übersetzt, Zahlen im Format der Sprache. */
    _automatikListenwert(eintrag) {
      const zustand = this._hass && this._hass.states && this._hass.states[eintrag.entity_id];
      if (!zustand) return eintrag.wert;
      if (eintrag.art !== "thermostat") return this._text(eintrag.entity_id);
      const { current_temperature: ist, temperature: ziel } = zustand.attributes || {};
      if (ist === null || ist === undefined) return eintrag.wert;
      return ziel === null || ziel === undefined ? this._gradText(ist) : `${this._gradText(ist)} → ${this._gradText(ziel)}`;
    }

    _automatikBeschriftet(text, ...knoten) {
      const rahmen = document.createElement("div");
      rahmen.className = "automatik-beschriftet";
      const titel = document.createElement("div");
      titel.className = "automatik-unter";
      titel.textContent = text;
      knoten.filter((k) => ["SELECT", "INPUT"].includes(k.tagName)).forEach((k) => k.setAttribute("aria-label", text));
      rahmen.append(titel, ...knoten);
      return rahmen;
    }

    /** Die gewählte Entität bleibt wählbar, auch wenn sie nicht mehr zur Wahl steht; `zusatz` sagt, warum. */
    _automatikMitGewaehlt(eintraege, gewaehlt, zusatz = "") {
      if (!gewaehlt || eintraege.some(([wert]) => wert === gewaehlt)) return eintraege;
      return [...eintraege, [gewaehlt, zusatz ? `${gewaehlt} – ${zusatz}` : gewaehlt]];
    }

    _automatikMitText(eingabe, text) {
      const zeile = document.createElement("label");
      zeile.className = "automatik-haken-zeile";
      const titel = document.createElement("span");
      titel.textContent = text;
      zeile.append(eingabe, titel);
      return zeile;
    }
  };
