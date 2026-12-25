/**
 * Reiter „Wartung“.
 *
 * Oben „Zu tun“ (`zutun.js`), Pflege und Brennstoff als Kacheln aus dem Stand der Auswertung, dazu
 * Zählerstände und weitere Werte als Listen, die die Integration fertig
 * zusammenstellt. Was die Auswertung für einen Kessel nicht kennt, bleibt Liste.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { HILFE_ANZAHL } from "./stoerspeicher.js";
import { ohneGruppen } from "./werte.js";
import { ZAEHLER, stellen, zaehlerPruefen } from "./zaehler.js";
import { zeitpunktText } from "./zeit.js";

// `43/78` Befüllgrad Lagerraum: rechnet die Steuerung selbst, unabhängig vom Vorrat der Auswertung.
const BEFUELLGRAD_LAGERRAUM = "43/78";
// Für den Kopf der Zählerstände: Betriebsstunden und Starts des Wärmeerzeugers, der gebräuchlichste Zähler zuerst.
const BETRIEBSSTUNDEN = ["2/81", "56/29", "52/50"];
const STARTS = ["2/80", "52/56", "59/71", "52/49"];
// `52/50` Betriebsstunden Heizen zählt nur den Heizbetrieb.
const NUR_HEIZEN = "52/50";
// Pflege nur mit Datum: Die Steuerung meldet dazu keinen Restwert.
const VERDAMPFER = "pflege_verdampfer";
const T_SONDER =
  "Auf eigene Gefahr. Ein Zählerstand lässt sich nur erhöhen. Rückgängig machen geht nur in der ersten Stunde und bis zum nächsten Neustart, bei sehr kleinen Beträgen gar nicht. Garantie und Wartung richten sich nach den Betriebsstunden. Sinkt der Stand um mehr als 10\u202f%, zählt die Langzeitstatistik von Home Assistant den neuen Stand ganz dazu.";
// So lange wartet ein Fenster auf den Stand der Steuerung; ohne Verbindung antwortet Home Assistant nie.
const NACHTRAEGE_WARTEN_MS = 10000;
// Läuft ohne Zutun; steht als Zeile unter den Kacheln.
const VON_SELBST = "pflege_ascheaustragung";

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const WartungMixin = (Basis) =>
  class extends Basis {
    // -------------------------------------------------------------------
    // Reiter „Wartung"
    // -------------------------------------------------------------------
    _wartung(anlage) {
      const wartung = anlage.wartung || {};
      const pflege = this._befundGruppenVon(anlage, ["pflege"]);
      const lager = this._befundGruppenVon(anlage, ["brennstoff"]);
      const { brennstoff, zaehler } = this._wartungZaehlerTrennen(anlage, lager, wartung);
      // Wo die Auswertung die Pflege eines Kessels kennt, steht sein Restwert im Fenster der Kachel.
      const mitRest = pflege.filter((gruppe) => gruppe.stellen.some((stelle) => stelle.b.art !== VERDAMPFER));
      const mitPflege = new Set(mitRest.map((gruppe) => gruppe.stellen[0].abschnitt.kennung));
      const rest = (wartung.restlaufzeiten || []).filter((zeile) => !mitPflege.has(zeile.geraet));
      const mehrere = (anlage.erzeuger || []).length > 1;
      const offene = [
        { id: "pflege", titel: "Pflege", knoten: this._wartungPflege(pflege) },
        { id: "restlaufzeiten", titel: "Restlaufzeiten", knoten: this._wartungListe("Restlaufzeiten", rest, mehrere) },
        { id: "brennstoff", titel: "Brennstoff", knoten: this._wartungBrennstoff(lager, { ...wartung, brennstoff }, mehrere) },
        { id: "meldungsliste", titel: "Meldungen", knoten: this._wartungMeldungen(anlage), hilfe: this._meldungszahl(anlage) && HILFE_ANZAHL },
        { id: "weiteres", titel: "Weiteres", knoten: this._wartungListe("Weiteres", wartung.weitere, mehrere) },
      ];
      // Steht sonst nichts im Reiter, sind die Zählerstände offen; solange die Auswertung lädt, ist das noch nicht bekannt.
      const allein = offene.some((karte) => karte.knoten) ? "" : this._befund === undefined ? null : "allein";
      const stellen = (gruppen) => gruppen.flatMap((gruppe) => gruppe.stellen);
      const zuTun = this._zuTun(anlage, stellen(pflege).filter((stelle) => stelle.b.art !== VON_SELBST), stellen(lager));
      return [
        { id: "zutun", titel: "Zu tun", knoten: zuTun, voll: true },
        ...offene,
        { id: "zaehler", titel: "Zählerstände", knoten: this._wartungZaehler(anlage, zaehler, allein) },
        { id: "abruf", titel: "Abruf", knoten: this._abrufKarte(anlage) },
        { id: "ebene", titel: "Menüansicht", knoten: this._ebeneKarte(anlage) },
      ];
    }

    /**
     * Die Brennstoffzähler eines Kessels mit Vorratskachel ziehen zu den Zählerständen. Hat der
     * Nutzer diese Karte ausgeblendet, bleiben sie beim Brennstoff.
     */
    _wartungZaehlerTrennen(anlage, lager, wartung) {
      const brennstoff = wartung.brennstoff || [];
      const zaehler = [...(wartung.zaehler || [])];
      if (this._karteAusgeblendet("wartung", anlage, "zaehler")) return { brennstoff, zaehler };
      const geraete = new Set(lager.map((gruppe) => gruppe.stellen[0].abschnitt.kennung));
      const zieht = (zeile) => zeile.zaehler && geraete.has(zeile.geraet);
      brennstoff.filter(zieht).forEach((zeile) => {
        // Hinter die Zähler desselben Anlagenteils, damit seine Zwischenzeile einmal steht.
        const letzte = zaehler.map((z) => z.teil).lastIndexOf(zeile.teil);
        zaehler.splice(letzte < 0 ? zaehler.length : letzte + 1, 0, zeile);
      });
      return { brennstoff: brennstoff.filter((zeile) => !zieht(zeile)), zaehler };
    }

    /** Karte „Zählerstände“, zugeklappt mit Betriebsstunden und Starts im Kopf. */
    _wartungZaehler(anlage, zeilen, anlass) {
      const karte = this._wartungListe("Zählerstände", zeilen, (anlage.erzeuger || []).length > 1);
      if (!karte) return null;
      const stand = this._faltText("");
      this._bindungen.push(() => (stand.textContent = this._wartungZaehlerstand(zeilen)));
      return this._faltkarte(karte, { kennung: `${anlage.id}|zaehler`, titel: "Zählerstände", kopf: [stand], anlass });
    }

    /** „7.787 h · 3.698 Starts“; bei mehreren Wärmeerzeugern oder ohne diese Zähler ihre Anzahl. */
    _wartungZaehlerstand(zeilen) {
      const suchen = (adressen) => {
        const treffer = zeilen.filter((zeile) => adressen.includes(zeile.adresse) && this._hatWert(zeile.entity));
        return treffer.sort((a, b) => adressen.indexOf(a.adresse) - adressen.indexOf(b.adresse));
      };
      const stunden = suchen(BETRIEBSSTUNDEN);
      const starts = suchen(STARTS);
      const zahl = (zeile) => this._abrufZahl(this._zustand(zeile.entity).state);
      // Eingesetzt ohne `_tMit`, das den Tausenderpunkt sonst als Dezimalzeichen läse.
      const text = (muster, zeile) => this._t(muster).split("{n}").join(zahl(zeile));
      const teile = [];
      if (new Set([...stunden, ...starts].map((zeile) => zeile.geraet || zeile.teil)).size === 1) {
        if (stunden.length) teile.push(text(stunden[0].adresse === NUR_HEIZEN ? "{n}\u202fh Heizen" : "{n}\u202fh", stunden[0]));
        if (starts.length) teile.push(text("{n} Starts", starts[0]));
      }
      if (teile.length) return teile.join(" · ");
      return this._tMit("{n} Zähler", { n: zeilen.length });
    }

    /** Eine Karte mit Wertzeilen; ohne Zeilen keine Karte. */
    _wartungListe(titel, zeilen, mehrere = false) {
      if (!zeilen || !zeilen.length) return null;
      const karte = this._karte(titel);
      this._wartungZeilen(karte, zeilen, mehrere);
      return karte;
    }

    _wartungZeilen(karte, zeilen, mehrere = false) {
      // Mischt eine Karte mehrere Anlagenteile oder hat die Anlage mehrere Erzeuger, trennt sie
      // eine Zwischenzeile mit dem Namen – sonst bliebe offen, ob ein Zähler zum Kessel oder zur
      // Wärmepumpe gehört.
      const gemischt = mehrere || new Set(zeilen.map((zeile) => zeile.teil)).size > 1;
      let vorher = null;
      zeilen.forEach((zeile) => {
        if (gemischt && zeile.teil !== vorher) {
          const kopf = document.createElement("div");
          kopf.className = "status-abschnitt";
          kopf.textContent = zeile.teil;
          karte.appendChild(kopf);
          vorher = zeile.teil;
        }
        karte.appendChild(this._statuszeile(zeile.entity, zeile.titel));
      });
    }

    /**
     * Wie viele Kacheln einer Karte einen Hinweis tragen; ohne Hinweis „unauffällig“.
     * Fehlt einer Kachel der Wert, nennt `ohneWert` das statt „unauffällig“.
     */
    _wartungKopfzahl(karte, stellen, ohneWert = null) {
      const hinweise = stellen.filter((s) => s.b.status === "hinweis" && !this._befundLeer(s.b)).length;
      const offen = !hinweise && ohneWert !== null && stellen.some((s) => this._befundLeer(s.b));
      const marke = knoten("span", "befund-kopfzahl");
      const text = hinweise
        ? this._tMit(hinweise === 1 ? "{n} Hinweis" : "{n} Hinweise", { n: hinweise })
        : offen ? ohneWert : this._t("unauffällig");
      const stand = hinweise ? "hinweis" : offen ? "offen" : "unauffaellig";
      marke.append(knoten("i", `befund-punkt st-${stand}`), knoten("span", null, text));
      const kopf = karte.querySelector(".kartenkopf");
      kopf.insertBefore(marke, kopf.querySelector(".fragezeichen"));
    }

    /** Der Gerätename über den Kacheln, wenn eine Karte mehrere Kessel zeigt. */
    _wartungGeraet(karte, gruppe, mehrere) {
      if (!mehrere || !gruppe.name) return;
      const name = knoten("div", "befund-gruppenname", gruppe.name);
      name.dataset.roh = "";
      karte.appendChild(name);
    }

    /** Karte „Pflege“: je Pflege eine Kachel mit der Frist als Spur. */
    _wartungPflege(gruppen) {
      if (!gruppen.length) return null;
      const karte = this._karte("Pflege");
      karte.classList.add("befund-karte");
      const alle = gruppen.flatMap((gruppe) => gruppe.stellen).filter((stelle) => stelle.b.art !== VON_SELBST);
      this._wartungKopfzahl(karte, alle, alle.some((stelle) => this._befundLeer(stelle.b) && (stelle.b.grund === "zuletzt" || stelle.b.art === VERDAMPFER)) ? this._t("Datum fehlt") : null);
      gruppen.forEach((gruppe) => {
        this._wartungGeraet(karte, gruppe, gruppen.length > 1);
        const selbst = gruppe.stellen.filter((stelle) => stelle.b.art === VON_SELBST);
        karte.appendChild(this._befundGruppenteile({ ...gruppe, stellen: gruppe.stellen.filter((stelle) => !selbst.includes(stelle)) })[1]);
        // Ohne gelesenen Wert sagt die Zeile nichts.
        selbst.filter((stelle) => stelle.b.grund !== "pflege").forEach((stelle) => karte.appendChild(this._wartungVonSelbst(stelle)));
        const verdampfer = gruppe.stellen.find((stelle) => stelle.b.art === VERDAMPFER);
        if (verdampfer) karte.append(...this._wartungVerdampfer(verdampfer.b));
      });
      return karte;
    }

    /** Leise Zeile „Läuft von selbst: Ascheaustragung · 3 Tage“; ein Tipp öffnet das Fenster des Kennwerts. */
    _wartungVonSelbst(stelle) {
      const { b } = stelle;
      const stand = this._befundLeer(b) ? this._befundGrundKurz(b) : (b.angaben || {}).datum ? this._befundBeisatz(b) : this._befundKachelwert(b);
      const zeile = knoten("button", "befund-vonselbst");
      zeile.type = "button";
      zeile.dataset.kennwert = this._befundKennung(stelle);
      zeile.dataset.anlage = stelle.anlageId || "";
      zeile.append(knoten("span", null, `${this._t("Läuft von selbst")}: ${this._befundTitel(b)}`), knoten("span", null, stand));
      zeile.addEventListener("click", () => this._befundFensterOeffnen(stelle));
      return zeile;
    }

    /** Die Taste unter der Kachel; dieselbe Entität wie in Home Assistant. */
    _wartungVerdampfer(b) {
      const { erledigt } = b.eingabe || {};
      if (!erledigt) return [];
      const leiste = knoten("div", "zp-karteleiste befund-lagertasten");
      leiste.appendChild(this._wartungTaste(this._t("Verdampfer gereinigt"), () => this._befundErledigtDruecken(erledigt, b)));
      return [leiste];
    }

    /**
     * Karte „Brennstoff“: je Kessel der Vorrat im Lager als Kachel, daneben seine Werte von
     * der Steuerung, am Fuß die Eingaben. Ohne Lager in der Auswertung bleibt die Liste.
     */
    _wartungBrennstoff(gruppen, wartung, mehrere = false) {
      const zeilen = wartung.brennstoff || [];
      if (!gruppen.length) return this._wartungListe("Brennstoff", zeilen, mehrere);
      const karte = this._karte("Brennstoff");
      karte.classList.add("befund-karte");
      this._wartungKopfzahl(karte, gruppen.flatMap((gruppe) => gruppe.stellen), this._t("Vorrat fehlt"));
      const geraete = new Set();
      gruppen.forEach((gruppe) => {
        const [stelle] = gruppe.stellen;
        const geraet = stelle.abschnitt.kennung;
        geraete.add(geraet);
        this._wartungGeraet(karte, gruppe, gruppen.length > 1);
        const kacheln = knoten("div", "befund-kacheln");
        kacheln.appendChild(this._befundKachel(stelle));
        // Vorrat und Reichweite rechnet die Auswertung selbst; die Kachel zeigt sie schon.
        const eigene = [stelle.b.entity, (stelle.b.eingabe || {}).entity];
        // Mit bekanntem Vorrat steht der Befüllgrad der Steuerung im Fenster; ohne ist er die einzige Angabe.
        const vorrat = !this._befundLeer(stelle.b);
        const werte = zeilen.filter((zeile) => zeile.geraet === geraet && !eigene.includes(zeile.entity) && !(vorrat && zeile.adresse === BEFUELLGRAD_LAGERRAUM));
        werte.forEach((zeile) => kacheln.appendChild(this._wartungWertkachel(zeile)));
        const tasten = (wartung.tasten || []).filter((taste) => taste.geraet === geraet);
        const saecke = this._wartungSaecke((wartung.saecke || []).filter((sack) => sack.geraet === geraet));
        karte.append(...[kacheln, saecke, this._wartungLagertasten(stelle.b, tasten)].filter(Boolean));
      });
      const uebrige = zeilen.filter((zeile) => !geraete.has(zeile.geraet));
      if (uebrige.length) this._wartungZeilen(karte, uebrige, mehrere);
      return karte;
    }

    /** Im Fenster des Vorrats: der Befüllgrad Lagerraum der Steuerung; ein Tipp öffnet seinen Verlauf. */
    _wartungBefuellgrad(stelle) {
      if (stelle.b.art !== "brennstoff" || this._befundLeer(stelle.b)) return null;
      const anlage = this._anlagen().find((a) => a.id === stelle.anlageId) || {};
      const zeile = ((anlage.wartung || {}).brennstoff || []).find((z) => z.adresse === BEFUELLGRAD_LAGERRAUM && z.geraet === stelle.abschnitt.kennung);
      if (!zeile) return null;
      const liste = knoten("div", "befund-vergleich");
      const wert = knoten("span", "befund-quelle", this._text(zeile.entity));
      wert.dataset.roh = "";
      liste.append(knoten("span", null, this._t("Befüllgrad Lagerraum laut Steuerung")), this._klickbar(wert, zeile.entity));
      return liste;
    }

    /** Ein Wert der Steuerung als Kachel; ein Tipp öffnet seinen Verlauf. */
    _wartungWertkachel(zeile) {
      const kachel = knoten("div", "befund-kachel wert");
      const name = knoten("span", "befund-kachelname", zeile.titel);
      name.dataset.roh = "";
      const kopf = knoten("span", "befund-kachelkopf");
      kopf.appendChild(name);
      const wert = knoten("span", "befund-kachelwert");
      kachel.append(kopf, wert);
      this._bindungen.push(() => {
        wert.textContent = this._text(zeile.entity);
      });
      return this._klickbar(kachel, zeile.entity);
    }

    /** Die Tasten am Lager stehen immer da, auch bevor ein Vorrat bekannt ist. */
    _wartungLagertasten(b, tasten) {
      const leiste = knoten("div", "zp-karteleiste befund-lagertasten");
      const eingabe = b.eingabe && b.eingabe.entity ? b.eingabe : null;
      if (eingabe) {
        leiste.append(
          this._wartungTaste(this._t("Lieferung eintragen"), () => this._befundBefuellung(eingabe.entity, b), true),
          this._wartungTaste(this._t("Vorrat zählen"), () => this._befundBestand(eingabe.entity, b))
        );
      }
      tasten.forEach((taste) => leiste.appendChild(this._wartungBehaelter(taste)));
      return leiste.children.length ? leiste : null;
    }

    _wartungTaste(text, beiKlick, betont = false) {
      const taste = knoten("button", `zp-taste${betont ? " betont" : ""}`, text);
      taste.type = "button";
      taste.addEventListener("click", beiKlick);
      return taste;
    }

    /** „Vorratsbehälter befüllt“ der BioWIN: Rückfrage, dann die Taste der Steuerung drücken. */
    _wartungBehaelter(eintrag) {
      const taste = this._wartungTaste(eintrag.titel, async () => {
        const frage = this._t("Den Vorratsbehälter als befüllt bestätigen? Die Steuerung zählt den Verbrauch ab jetzt neu.");
        if (!(await this._bestaetigen(eintrag.titel, frage))) return;
        try {
          await this._hass.callService("button", "press", { entity_id: eintrag.entity });
          this._melden(this._t("An die Steuerung übertragen."));
        } catch (err) {
          console.warn("HeatNexus: Vorratsbehälter nicht bestätigt", err);
          this._melden(this._t("Die Steuerung hat die Eingabe nicht angenommen."));
        }
      });
      taste.dataset.roh = "";
      // Mit Saugturbine sperrt die Integration die Taste; dann ist sie auch hier nicht bedienbar.
      this._bindungen.push(() => {
        const zustand = this._zustand(eintrag.entity);
        taste.disabled = !zustand || zustand.state === "unavailable";
      });
      return taste;
    }

    /** Je Sackgröße einer Wärmequelle eine Taste, die größte zuerst; rechts daran die Rücknahme von heute. */
    _wartungSaecke(saecke) {
      if (!saecke.length) return null;
      const gewicht = (sack) => Number(((this._zustand(sack.entity) || {}).attributes || {}).gewicht_kg) || 0;
      const reihe = knoten("div", "befund-saecke");
      [...saecke].sort((a, b) => gewicht(b) - gewicht(a)).forEach((sack) => {
        const kg = () => this._befundZahl(gewicht(sack));
        const buchen = this._wartungTaste(sack.titel, () => this._wartungSack(sack, "press", kg()));
        buchen.dataset.roh = "";
        const zurueck = knoten("button", "zp-taste befund-sackzurueck");
        zurueck.type = "button";
        zurueck.appendChild(this._symbolKnoten("mdi:undo-variant"));
        zurueck.addEventListener("click", () => this._wartungSack(sack, "zuruecknehmen", kg()));
        const paar = knoten("span", "befund-sack");
        paar.append(buchen, zurueck);
        reihe.appendChild(paar);
        this._bindungen.push(() => {
          const zustand = this._zustand(sack.entity);
          buchen.disabled = zurueck.disabled = !zustand || zustand.state === "unavailable";
          zurueck.title = this._tMit("Einen Sack mit {kg}\u202fkg zurücknehmen", { kg: kg() });
          zurueck.setAttribute("aria-label", zurueck.title);
        });
      });
      return reihe;
    }

    /** Einen Sack buchen oder einen von heute zurücknehmen; die Meldung bestätigt es. */
    async _wartungSack(sack, art, kg) {
      try {
        // Die eigene Meldung ersetzt die allgemeine Fehlermeldung von Home Assistant.
        if (art === "press") await this._hass.callService("button", "press", { entity_id: sack.entity }, undefined, false);
        else await this._hass.callService("heatnexus", "brennstoff_sack_zuruecknehmen", {}, { entity_id: sack.entity }, false);
        this._melden(art === "press" ? this._tMit("Sack mit {kg}\u202fkg gebucht.", { kg }) : this._tMit("Sack mit {kg}\u202fkg zurückgenommen.", { kg }));
        this._befundLaden();
      } catch (err) {
        console.warn("HeatNexus: Sack nicht gebucht", err);
        const keiner = err && err.translation_key === "sack_nicht_zurueck";
        this._melden(keiner ? this._t("Heute ist kein Sack dieser Größe gebucht.") : this._t("Die Eingabe konnte nicht gespeichert werden."));
      }
    }

    // -------------------------------------------------------------------
    // Gesamtzähler nachtragen und einen Nachtrag rückgängig machen
    // -------------------------------------------------------------------
    /** Karte „Sondereinstellungen“ am Ende der Einstellungen: Gesamtzähler, die den Dienst annehmen. */
    _sonderkarte() {
      const anlagen = this._anlagen();
      const zaehler = (anlage) => Object.values(anlage.wartung || {}).flat().filter((zeile) => zeile && zeile.nachtrag);
      if (!this._es.nachtraege) this._nachtraegeLaden();
      const { zaehler: nachtraege, staende, fehler } = this._es.nachtraege;
      const eintraege = anlagen.flatMap((anlage) => zaehler(anlage).map((zeile) => [zeile, anlagen.length > 1 ? anlage.name : ""]));
      // Ein Zähler mit Zahlenfeld wird an seiner Entität nachgetragen; hier steht er nur mit seinen Nachträgen.
      Object.keys(nachtraege).forEach((entity) => {
        if (eintraege.some(([zeile]) => zeile.entity === entity)) return;
        const { attributes: { friendly_name: titel = entity } = {} } = this._zustand(entity) || {};
        eintraege.push([{ entity, titel }, (anlagen.length > 1 && (staende[entity] || {}).anlage) || ""]);
      });
      const zeilen = eintraege.flatMap(([zeile, anlage]) => [
        this._sonderzeile(zeile, anlage),
        ...this._nachtragzeilen(zeile, anlage, nachtraege[zeile.entity] || []),
      ]);
      if (fehler) zeilen.unshift(knoten("p", "es-sonderwarnung", this._t("Die Nachträge konnten nicht geladen werden.")));
      if (!zeilen.length) return [];
      const karte = knoten("details", "karte klappkarte es-karte es-sonder");
      const kopf = knoten("summary", "es-kartenkopf");
      kopf.append(knoten("h3", "", this._t("Sondereinstellungen")), this._symbolKnoten("mdi:chevron-down", "pfeil"));
      const warnung = knoten("p", "es-sonderwarnung", this._t(T_SONDER));
      karte.append(kopf, warnung, ...zeilen);
      this._esAufklappen(karte, "sondereinstellungen");
      return [karte];
    }

    _sonderzeile(zeile, anlage) {
      const name = knoten("div", "es-name", zeile.titel);
      name.dataset.roh = "";
      const unter = knoten("div", "es-unter");
      unter.dataset.roh = "";
      const taste = knoten("button", "dialog-taste es-taste", this._t("Nachtragen"));
      taste.type = "button";
      taste.setAttribute("aria-label", `${this._t("Zählerstand nachtragen")}: ${zeile.titel}`);
      taste.dataset.feld = `nachtragen|${zeile.entity}`;
      taste.addEventListener("click", () => this._zaehlerFenster(zeile, anlage));
      this._bindungen.push(() => {
        const zustand = this._zustand(zeile.entity);
        unter.textContent = [anlage, zeile.teil, this._text(zeile.entity)].filter(Boolean).join(" · ");
        taste.disabled = !zustand || zustand.state === "unavailable";
      });
      return this._esZeile(name, [unter], zeile.nachtrag ? taste : null);
    }

    /** Nachträge, Stände und Einheiten aller Gesamtzähler holen. */
    async _nachtraegeLaden() {
      const es = this._es;
      if (!es) return;
      es.nachtraege = es.nachtraege || { zaehler: {}, staende: {}, fehler: false };
      let antwort;
      let uhr;
      try {
        const frist = new Promise((_, nein) => {
          uhr = setTimeout(() => nein(new Error("frist")), NACHTRAEGE_WARTEN_MS);
        });
        antwort = await Promise.race([this._hass.callWS({ type: "heatnexus/nachtraege" }), frist]);
      } catch (err) {
        console.warn("HeatNexus: Nachträge nicht geladen", err);
        antwort = { fehler: true };
      } finally {
        clearTimeout(uhr);
      }
      if (this._es === es) this._nachtraegeZeigen(antwort);
    }

    /** Neu gezeichnet wird nur, wenn sich an der Liste etwas geändert hat; die Stände laufen ständig weiter. */
    _nachtraegeZeigen(antwort) {
      if (!this._es) return;
      const { zaehler = {}, staende = {}, fehler = false } = antwort || {};
      const alt = this._es.nachtraege;
      this._es.nachtraege = { zaehler, staende, fehler };
      if (!this._inhaltGleich([zaehler, fehler], [alt.zaehler, alt.fehler])) this._esNeuZeichnen();
    }

    /** Stand und Einheit der Steuerung für ein Fenster: Die Entität kann in einer anderen Einheit anzeigen. `null`, solange schon gefragt wird, und nach einer Meldung ohne Antwort. */
    async _zaehlerstand(entity) {
      if (this._zaehlerFragt) return null;
      this._zaehlerFragt = true;
      try {
        await this._nachtraegeLaden();
      } finally {
        this._zaehlerFragt = false;
      }
      if (!this._es) return null;
      const { staende, fehler } = this._es.nachtraege;
      if (fehler) {
        this._melden(this._t("Die Nachträge konnten nicht geladen werden."));
        return null;
      }
      return staende[entity] || { stand: null, einheit: "" };
    }

    /** Je Nachtrag eine Zeile unter seinem Zähler, neueste zuerst; zurücknehmen lässt sich nur der neueste offene. */
    _nachtragzeilen(zeile, anlage, nachtraege) {
      const offen = nachtraege.find((n) => !n.zurueck && !n.verfallen);
      const zaehlerstand = this._es.nachtraege.staende[zeile.entity] || {};
      const wann = (zeit, benutzer) => {
        const wer = benutzer === null ? this._t("Automation") : benutzer || this._t("gelöschter Benutzer");
        return `${zeitpunktText(new Date(zeit), this._hass, undefined, this._panelSprache())} · ${wer}`;
      };
      return nachtraege.map((n) => {
        const [von, auf] = [n.von, n.auf].map((stand) => this._zaehlerText(stand, this._nachtragStellen(zaehlerstand.stand, n), zaehlerstand.einheit));
        const name = knoten("div", "es-name", `${von} → ${auf}`);
        const unter = [knoten("div", "es-unter", wann(n.zeit, n.benutzer))];
        if (n.zurueck) unter.push(knoten("div", "es-unter", this._tRoh("Rückgängig gemacht: {wann}", { wann: wann(n.zurueck, n.zurueck_benutzer) })));
        if (n.verfallen) unter.push(knoten("div", "es-unter", this._t("Lässt sich nicht mehr rückgängig machen.")));
        [name, ...unter].forEach((element) => (element.dataset.roh = ""));
        const taste = n === offen ? knoten("button", "dialog-taste es-taste", this._t("Rückgängig machen")) : null;
        if (taste) {
          taste.type = "button";
          taste.setAttribute("aria-label", `${this._t("Nachtrag rückgängig machen")}: ${zeile.titel}`);
          taste.addEventListener("click", () => this._ruecknahmeFenster(zeile, anlage, n));
          this._bindungen.push(() => {
            const zustand = this._zustand(zeile.entity);
            taste.disabled = !zustand || !Number.isFinite(Number(zustand.state));
          });
        }
        const eintrag = this._esZeile(name, unter, taste);
        eintrag.classList.add("es-nachtrag");
        // Ohne offenen Nachtrag gibt es keine Taste mehr; der Fokus geht dann auf die neueste Zeile.
        const stelle = offen ? taste : n === nachtraege[0] && eintrag;
        if (stelle) stelle.dataset.feld = `ruecknahme|${zeile.entity}`;
        if (stelle === eintrag) eintrag.setAttribute("tabindex", "-1");
        return eintrag;
      });
    }

    _nachtragStellen(stand, { von, auf }) {
      return Math.max(...[stand, von, auf].map((wert) => stellen(wert ?? "")));
    }

    /** Ein Zählerstand mit festen Nachkommastellen und der Einheit der Steuerung. */
    _zaehlerText(wert, nachkomma, einheit = "") {
      if (wert === null || !Number.isFinite(Number(wert))) return "–";
      const format = { minimumFractionDigits: nachkomma, maximumFractionDigits: nachkomma, ...ohneGruppen(this._hass) };
      return `${Number(wert).toLocaleString(this._zahlSprache(), format)}${einheit ? `\u202f${einheit}` : ""}`;
    }

    /** Rückfrage vor der Rücknahme mit Ist und neuem Stand; das Fenster bleibt offen, bis der Server geantwortet hat. */
    async _ruecknahmeFenster(zeile, anlage, nachtrag) {
      const zaehlerstand = await this._zaehlerstand(zeile.entity);
      if (!zaehlerstand) return undefined;
      const { stand, einheit } = zaehlerstand;
      const ist = stand === null ? null : Number(stand);
      const nachkomma = this._nachtragStellen(stand, nachtrag);
      const zahl = (wert, ziffern) => this._zaehlerText(wert, ziffern, einheit);
      const passt = ist !== null && ist >= nachtrag.auf;
      const ort = knoten("div", "dialog-text", [anlage, zeile.teil, zeile.titel].filter(Boolean).join(" · "));
      ort.dataset.roh = "";
      const neu = passt ? zahl(ist - (nachtrag.auf - nachtrag.von), nachkomma) : "–";
      const ergebnis = knoten("div", "zn-ergebnis", this._tRoh("Ist {ist} → neu {neu}", { ist: zahl(ist, nachkomma), neu }));
      const bleibt = knoten("p", "zn-lage", this._t("Was der Zähler seit dem Nachtrag gezählt hat, bleibt erhalten."));
      const grund = knoten("p", "zn-grund");
      grund.setAttribute("role", "alert");
      const lage = knoten("p", "zn-lage", this._t("Wird übertragen …"));
      lage.setAttribute("role", "status");
      lage.hidden = true;
      const abweisen = (err) => {
        grund.textContent = err ? this._zaehlerAbweisung(err, nachkomma, zahl) : "";
        grund.hidden = !err;
      };
      const abweisung = ist === null
        ? { translation_key: "zaehler_stand_unbekannt" }
        : { translation_key: "nachtrag_passt_nicht", translation_placeholders: { stand: ist, wert: nachtrag.auf } };
      abweisen(passt ? null : abweisung);
      const weiter = async (signal) => {
        abweisen(null);
        lage.hidden = false;
        try {
          return await this._hass.callWS({ type: "heatnexus/nachtraege/zuruecknehmen", entity_id: zeile.entity, zeit: nachtrag.zeit });
        } catch (err) {
          console.warn("HeatNexus: Nachtrag nicht rückgängig gemacht", err);
          if (!signal.aborted) {
            lage.hidden = true;
            abweisen(err);
          }
          return undefined;
        }
      };
      const antwort = await this._bestaetigen(this._t("Nachtrag rückgängig machen?"), null, null, {
        ja: "Rückgängig machen",
        klasse: "zn-dialog",
        inhalt: [ort, ergebnis, bleibt, grund, lage],
        weiter,
        taste: (taste) => (taste.disabled = !passt),
      });
      if (!antwort) return this._nachtraegeLaden();
      this._melden(this._t("Nachtrag rückgängig gemacht."));
      return this._nachtraegeZeigen(antwort);
    }

    /** Fenster „Zählerstand nachtragen“: Endstand oder Zuschlag, darunter Ist und neuer Stand; Unplausibles sperrt die Taste. */
    async _zaehlerFenster(zeile, anlage = "") {
      const zaehlerstand = await this._zaehlerstand(zeile.entity);
      if (!zaehlerstand) return;
      const { stand, einheit, klein = null } = zaehlerstand;
      const { hoechst = null, beschreibbar = true } = zeile.nachtrag || {};
      let modus = "endstand";
      let knopf = null;
      const ort = knoten("div", "dialog-text", [anlage, zeile.teil, zeile.titel].filter(Boolean).join(" · "));
      ort.dataset.roh = "";
      const beschriftung = knoten("span", null, this._t("Neuer Stand"));
      const feld = knoten("input", "dialog-zahl zn-feld");
      feld.type = "text";
      feld.inputMode = "decimal";
      feld.autocomplete = "off";
      const feldzeile = knoten("label", "dialog-zahl-zeile");
      feldzeile.append(beschriftung, feld, knoten("span", null, einheit));
      const umschalter = this._umschalter([
        [this._t("Neuer Stand"), () => wechseln("endstand", "Neuer Stand")],
        [this._t("Erhöhen um"), () => wechseln("zuschlag", "Erhöhen um")],
      ]);
      const ergebnis = knoten("div", "zn-ergebnis");
      const grund = knoten("p", "zn-grund");
      grund.setAttribute("role", "alert");
      const lage = knoten("p", "zn-lage", this._t("Wird übertragen …"));
      lage.setAttribute("role", "status");
      lage.hidden = true;
      const endgueltig = knoten("p", "zn-endgueltig", this._t("Ein so kleiner Betrag lässt sich danach nicht rückgängig machen."));
      endgueltig.setAttribute("role", "status");
      endgueltig.hidden = true;

      const zahl = (wert, ziffern) => this._zaehlerText(wert, ziffern, einheit);
      let pruefung = null;
      const zeigen = (abweisung = null) => {
        pruefung = zaehlerPruefen({ stand, eingabe: feld.value, modus, hoechst, beschreibbar, dezimal: this._dezimalpunkt() ? "." : "," });
        const { neu, text: eingabe, stellen, schritt } = pruefung;
        const ist = pruefung.grund === "zaehler_stand_unbekannt" ? "–" : zahl(Number(stand), stellen);
        ergebnis.textContent = this._tRoh("Ist {ist} → neu {neu}", { ist, neu: neu === null ? "–" : zahl(neu, stellen) });
        const text = abweisung || (ZAEHLER[pruefung.grund]
          ? this._tRoh(ZAEHLER[pruefung.grund], {
            wert: pruefung.grund === "zaehler_schritt" ? zahl(Number(eingabe), (eingabe.split(".")[1] || "").length) : zahl(neu, stellen),
            stand: ist,
            max: zahl(hoechst, stellen),
            schritt: zahl(schritt, stellen),
            beispiel: Number(stand).toLocaleString(this._zahlSprache(), { useGrouping: false, minimumFractionDigits: stellen, maximumFractionDigits: stellen }),
          })
          : "");
        grund.textContent = text;
        grund.hidden = !text;
        // Gerundet wie am Server, der den Sprung mit derselben Grenze vergleicht.
        endgueltig.hidden = Boolean(text || pruefung.grund) || klein === null || Number((neu - Number(stand)).toFixed(6)) > klein;
        const dialog = ergebnis.closest(".dialog");
        if (dialog) dialog.classList.toggle("falsch", Boolean(text));
        if (knopf) knopf.disabled = Boolean(pruefung.grund);
      };
      const wechseln = (ziel, text) => {
        modus = ziel;
        beschriftung.textContent = this._t(text);
        zeigen();
      };
      feld.addEventListener("input", () => zeigen());
      // Das Fenster bleibt offen, bis der Server den Stand angenommen hat; eine Abweisung steht darin.
      const weiter = async (signal) => {
        if (pruefung.grund) return undefined;
        lage.hidden = false;
        const daten = modus === "zuschlag" ? { dazu: Number(pruefung.text) } : { wert: pruefung.neu };
        try {
          await this._hass.callService("heatnexus", "zaehler_nachtragen", daten, { entity_id: zeile.entity });
          return true;
        } catch (err) {
          console.warn("HeatNexus: Zählerstand nicht nachgetragen", err);
          if (!signal.aborted) {
            lage.hidden = true;
            zeigen(this._zaehlerAbweisung(err, pruefung.stellen, zahl));
          }
          return undefined;
        }
      };
      const antwort = this._bestaetigen(this._t("Zählerstand nachtragen"), null, null, {
        ja: "Nachtragen",
        art: "akzent",
        klasse: "zn-dialog",
        inhalt: [ort, umschalter, feldzeile, ergebnis, endgueltig, grund, lage],
        fokus: feld,
        weiter,
        taste: (taste) => (knopf = taste),
      });
      zeigen();
      if (await antwort) this._melden(this._t("An die Steuerung übertragen."));
      // Auch nach einem Abbruch: Ohne Antwort der Steuerung kann der Nachtrag trotzdem stehen.
      this._nachtraegeLaden();
    }

    /** Der Grund einer Abweisung vom Server in der Sprache der Anlage, sonst seine Meldung. */
    _zaehlerAbweisung(err, stellen, zahl) {
      const schluessel = err && err.translation_key;
      if (ZAEHLER[schluessel]) {
        const werte = (err.translation_placeholders) || {};
        const ziffern = (roh) => Math.max(stellen, (String(roh ?? "").split(".")[1] || "").length);
        const mitEinheit = (roh) => (roh === undefined || roh === null || roh === "" ? "–" : zahl(Number(roh), ziffern(roh)));
        const angaben = { wert: mitEinheit(werte.wert), stand: mitEinheit(werte.stand), max: mitEinheit(werte.max), schritt: mitEinheit(werte.schritt) };
        return this._tRoh(ZAEHLER[schluessel], angaben);
      }
      return (err && err.message) || this._t("Die Eingabe konnte nicht gespeichert werden.");
    }
  };
