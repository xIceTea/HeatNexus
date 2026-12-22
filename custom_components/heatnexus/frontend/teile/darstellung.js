/**
 * Fenster „Darstellung“ und Anfang der Kopfzeile; Mixin von `heatnexus-panel.js`.
 * Die Einstellungen gelten für alle Reiter und stehen deshalb nicht in der Anordnung.
 */

import {
  BESCHRIFTUNG,
  BESCHRIFTUNG_FARBEN,
  DARSTELLUNG,
  ERZEUGER_MAX,
  FARBSAETZE,
  FREIE_FARBEN,
  KOPFSTILE,
  PALETTEN,
  ZP_EIGENE,
  ZP_EIGENE_FARBEN,
  beschriftungLesbar,
  darstellungSpeicher,
  darstellungWahl,
} from "../ordnung.js";
import { zeichenKnoten } from "../zeichen.js";
import { farbe } from "../zeitprogramm.js";

// Wahlen ohne Vorschaubild: eine schmale Leiste aus Tasten nebeneinander.
const KOMPAKT = new Set([
  "helligkeit", "strang_groesse", "werte_lage", "werte_groesse", "puffer_werte", "verbindung", "verbindung_ms", "plaketten", "zeitprogramme", "zp_karten",
]);

// Die Vorschau einer Farbskala: Warmwasser in gleichen Schritten über die ganze Spanne.
const SKALA_VORSCHAU = [40, 45, 50, 55, 60, 65];

// Satz und Helligkeit werden zusammen gespeichert; ein Satz allein gälte am Server als alter Wert.
const FARBPAAR = ["farbsatz", "helligkeit"];

/** Die geänderten Schlüssel; ist einer des Farbpaars dabei, kommt der andere mit. */
function mitFarbpaar(schluessel) {
  return schluessel.some((s) => FARBPAAR.includes(s)) ? [...new Set([...schluessel, ...FARBPAAR])] : schluessel;
}

export const DarstellungMixin = (Basis) =>
  class extends Basis {
    /**
     * Eine Wahl der Darstellung: gespeichert oder vorab aus dem Browser, damit nichts umspringt.
     * Ein unbekannter Wert fällt auf den Standard zurück, sonst auf den ersten Eintrag der Liste.
     */
    _stilwahl(schluessel) {
      return (this._vorschau && this._vorschau[schluessel]) || this._stilGespeichert(schluessel);
    }

    /** Die gespeicherte Wahl, ohne die Vorschau des offenen Fensters. */
    _stilGespeichert(schluessel) {
      return darstellungWahl(this._einstellungen(), schluessel);
    }

    /** Die Darstellung im Browser ablegen; ein gesperrter Speicher darf nichts umwerfen. */
    _einstellungenMerken() {
      const einstellungen = this._einstellungen();
      try {
        for (const schluessel of [...Object.keys(DARSTELLUNG), ...Object.keys(FREIE_FARBEN)]) {
          const wert = einstellungen[schluessel];
          if (wert) window.localStorage.setItem(darstellungSpeicher(schluessel), wert);
          else window.localStorage.removeItem(darstellungSpeicher(schluessel));
        }
      } catch (err) {
        /* Ohne Browserspeicher bleibt es beim Flackern, nicht bei einem Fehler. */
      }
    }

    /** Farbskala der Zeitprogramme samt eigenen Farben, wie `farbe()` sie braucht; `wert` liest eine Einstellung. */
    _zpFarbwahl(wert) {
      return { farbskala: wert("zp_farbskala"), eigene: Object.keys(ZP_EIGENE).map(wert) };
    }

    /** Der Farbsatz von Oberfläche und Schaubild. */
    _farbsatz() {
      return this._stilwahl("farbsatz");
    }

    /** Hell, dunkel oder automatisch nach Home Assistant. */
    _helligkeit() {
      return this._stilwahl("helligkeit");
    }

    /** Die Marke in der Kopfzeile. */
    _kopfstil() {
      return this._stilwahl("kopf");
    }

    /** Ob das Zeichen selbst die Seitenleiste öffnet oder eine eigene Menütaste davor steht. */
    _menuestil() {
      return this._stilwahl("menue");
    }

    /** Wie „Alle“ mehrere Anlagen zeigt: jede für sich oder gleiche Karten in einem Rahmen. */
    _alleStil() {
      return this._stilwahl("alle");
    }

    /** Was ein Kopfstil zeigt: Name in Farbe, Hersteller darunter. */
    _kopfmerkmale(stil) {
      return KOPFSTILE.find((eintrag) => eintrag.schluessel === stil) || KOPFSTILE[0];
    }

    /** Ob ein Erzeuger im Systemstatus offen steht: die gemerkte Wahl, sonst die Vorgabe. */
    _erzeugerOffen(schluessel, vorgabe) {
      const gemerkt = (this._einstellungen().erzeuger || {})[schluessel];
      return typeof gemerkt === "boolean" ? gemerkt : vorgabe;
    }

    /** Die Wahl je Erzeuger und Ansicht speichern; die Oberfläche steht schon richtig und baut nicht neu. */
    _erzeugerMerken(schluessel, offen) {
      // Die jüngste Wahl steht hinten; über der Grenze am Server fallen die ältesten weg.
      const bisher = Object.entries(this._einstellungen().erzeuger || {}).filter(([k]) => k !== schluessel);
      const erzeuger = Object.fromEntries([...bisher, [schluessel, offen]].slice(-ERZEUGER_MAX));
      this._anordnung = { ...this._anordnung, einstellungen: { ...this._einstellungen(), erzeuger } };
      this._hass.callWS({ type: "heatnexus/anordnung/einstellungen", einstellungen: { erzeuger } }).catch((err) => {
        console.warn("HeatNexus: Einstellung konnte nicht gespeichert werden", err);
        this._melden("Die Darstellung konnte nicht gespeichert werden.");
      });
    }

    _darstellungSetzen(teil) {
      this._einstellungSetzen(teil, "Die Darstellung konnte nicht gespeichert werden.");
    }

    /** Menütaste, Zeichen und Wortmarke am Anfang der Kopfzeile. */
    _kopfanfang() {
      const stil = this._kopfstil();
      const { farbig, unterzeile } = this._kopfmerkmale(stil);
      const block = document.createElement("div");
      block.className = ["markenblock", farbig && "farbig", !unterzeile && "kurz"].filter(Boolean).join(" ");
      block.dataset.roh = "";
      const knoten = [block];
      if (this._menuestil() === "taste") {
        const taste = this._seitenleisteTaste("seitenleiste-taste");
        taste.appendChild(this._symbolKnoten("mdi:menu"));
        knoten.unshift(taste);
        block.appendChild(zeichenKnoten());
      } else {
        const taste = this._seitenleisteTaste("zeichen-taste");
        taste.appendChild(zeichenKnoten());
        block.appendChild(taste);
      }
      block.appendChild(this._wortmarke(stil));
      return knoten;
    }

    /**
     * Klappt die Seitenleiste von Home Assistant ein und aus, mit dem Ereignis der
     * eigenen Ansichten von Home Assistant; `composed` lässt es aus dem Schattenbaum.
     */
    _seitenleisteTaste(klasse) {
      const taste = document.createElement("button");
      taste.className = `menue-taste ${klasse}`;
      taste.type = "button";
      taste.title = this._t("Seitenleiste anzeigen (Karten, Energie, Einstellungen)");
      taste.setAttribute("aria-label", this._t("Seitenleiste anzeigen"));
      taste.addEventListener("click", () => {
        this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
      });
      return taste;
    }

    /** „HeatNexus“ je nach Kopfstil: einfarbig oder im Verlauf des Zeichens, mit oder ohne Hersteller darunter. */
    _wortmarke(stil) {
      const { farbig, unterzeile } = this._kopfmerkmale(stil);
      const schrift = document.createElement("div");
      schrift.className = farbig ? "wortmarke farbig" : "wortmarke";
      const marke = document.createElement("div");
      marke.className = "marke";
      if (farbig) {
        for (const [klasse, text] of [["heat", "Heat"], ["nexus", "Nexus"]]) {
          const teil = document.createElement("span");
          teil.className = klasse;
          teil.textContent = text;
          marke.appendChild(teil);
        }
      } else {
        marke.textContent = "HeatNexus";
      }
      schrift.appendChild(marke);
      if (unterzeile) {
        const hersteller = document.createElement("div");
        hersteller.className = "unterzeile";
        hersteller.textContent = "Windhager";
        schrift.appendChild(hersteller);
      }
      return schrift;
    }

    /** Die Oberfläche zeigt den Entwurf als Vorschau; `null` beendet sie. Gespeichert wird nichts. */
    _vorschauZeigen(entwurf) {
      if (!entwurf && !this._vorschau) return;
      this._vorschau = entwurf ? { ...entwurf } : null;
      this._gebaut = false;
      if (this._abgebaut) return;
      // Ohne gehaltene Scrolllage verrutscht der Hintergrund bei jeder Wahl.
      this._zeichnenAnOrt();
    }

    /**
     * Das Fenster „Darstellung“: Ein Klick zeigt die Wahl sofort, auch in der Vorschau daneben;
     * „Übernehmen“ speichert, „Verwerfen“ stellt zurück.
     */
    _darstellungOeffnen() {
      const schleier = document.createElement("div");
      schleier.className = "schleier mit-vorschau";
      const dialog = document.createElement("div");
      dialog.className = "dialog darstellung mit-vorschau";
      const inhalt = document.createElement("div");
      inhalt.className = "d-inhalt";

      const ueberschrift = document.createElement("h3");
      ueberschrift.className = "dialog-titel";
      ueberschrift.textContent = this._t("Darstellung");
      const hinweis = document.createElement("p");
      hinweis.className = "dialog-text";
      hinweis.textContent = this._t("Gilt für alle Reiter und das Schaubild, nur für dich.");
      const entwurf = {};
      const wert = (schluessel) => (schluessel in entwurf ? entwurf[schluessel] : this._stilGespeichert(schluessel));
      const vorschau = this._vorschaubildBauen(dialog, wert);
      inhalt.append(ueberschrift, hinweis);
      const geaendert = () =>
        mitFarbpaar(Object.keys(entwurf).filter((schluessel) => entwurf[schluessel] !== this._stilGespeichert(schluessel)));

      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const schliessen = document.createElement("button");
      schliessen.type = "button";
      schliessen.className = "dialog-taste";
      const uebernehmen = document.createElement("button");
      uebernehmen.type = "button";
      uebernehmen.className = "dialog-taste akzent";
      uebernehmen.textContent = this._t("Übernehmen");
      leiste.append(schliessen, uebernehmen);
      const leisteStellen = () => {
        const offen = geaendert().length > 0;
        uebernehmen.hidden = !offen;
        schliessen.textContent = this._t(offen ? "Verwerfen" : "Schließen");
        schliessen.classList.toggle("verwerfen", offen);
      };
      leisteStellen();

      const nachWahl = [leisteStellen, () => this._vorschauZeigen(entwurf), vorschau.zeichnen];
      // Safari verschiebt beim Neuzeichnen die Stelle in der Liste; sie wird danach und im nächsten Bild zurückgesetzt.
      const nachWahlStellen = () => {
        const lagen = [inhalt, dialog].map((element) => [element, element.scrollTop]);
        nachWahl.forEach((stellen) => stellen());
        const halten = () => lagen.forEach(([element, oben]) => { if (element.scrollTop !== oben) element.scrollTop = oben; });
        halten();
        if (typeof requestAnimationFrame === "function") requestAnimationFrame(halten);
      };
      const wahl = (name, art, schluessel) => {
        const waehlen = (stil) => {
          if (FARBPAAR.includes(schluessel)) FARBPAAR.forEach((s) => (entwurf[s] = wert(s)));
          entwurf[schluessel] = stil;
          nachWahlStellen();
        };
        return this._darstellungGruppe(name, art, DARSTELLUNG[schluessel], () => wert(schluessel), waehlen);
      };
      const groesse = this._darstellungUnterwahl(
        this._t("Nur bei „Umbrechen“"),
        wahl(this._t("Größe je Anlagenteil"), "strang_groesse", "strang_groesse")
      );
      const groesseStellen = () => this._unterwahlStellen(groesse, wert("strang") === "umbrechen");
      nachWahl.push(groesseStellen);
      groesseStellen();

      const aussehen = [
        [
          this._t("Farbsatz"),
          this._t("Gilt für Oberfläche und Schaubild."),
          wahl(this._t("Farbsatz"), "farben", "farbsatz"),
          this._helligkeitWahl(wahl, wert, nachWahl),
        ],
        [this._t("Kopfzeile"), this._t("Legt Zeichen und Namen oben links fest."), wahl(this._t("Kopfzeile"), "kopf", "kopf")],
        [this._t("Seitenleiste"), this._t("Legt fest, wie sich die Seitenleiste öffnet."), wahl(this._t("Seitenleiste"), "menue", "menue")],
      ];
      const schaubild = [
        [
          this._t("Bei wenig Platz"),
          this._t("Legt fest, wie die Anlagenteile bei wenig Platz stehen."),
          wahl(this._t("Bei wenig Platz"), "strang", "strang"),
          groesse,
        ],
        [
          this._t("Werte"),
          this._t("Legt fest, wo und wie groß die Zahlen im Schaubild stehen."),
          ...this._werteWahl(wahl),
        ],
        [
          this._t("Beschriftung"),
          this._t("Legt Hintergrund und Schriftfarbe der Werte und Namen im Schaubild fest."),
          this._beschriftungWahl(wert, (schluessel, neu) => {
            entwurf[schluessel] = neu;
            nachWahlStellen();
          }),
        ],
      ];
      const uebersicht = [
        [
          this._t("Meldungen und Verbindung"),
          this._t("Legt fest, wo die Plaketten für Zustand, Meldungen und Verbindung in der Übersicht stehen."),
          wahl(this._t("Meldungen und Verbindung"), "plaketten", "plaketten"),
        ],
        [
          this._t("Verbindung"),
          this._t("Legt fest, wann die Plakette der Verbindung in der Übersicht erscheint."),
          ...this._verbindungWahl(wahl),
        ],
      ];
      if (this._anlagen().length > 1) {
        uebersicht.push([this._t("Alle Anlagen"), this._t("Gilt für den Reiter „Alle“."), wahl(this._t("Alle Anlagen"), "alle", "alle")]);
      }
      const zeitprogramme = [
        [
          this._t("Schaltzeiten"),
          this._t("Legt fest, ob Zeiten und Werte als Tabelle unter dem Balken oder im Balken stehen."),
          wahl(this._t("Schaltzeiten"), "zeitprogramme", "zeitprogramme"),
        ],
        [
          this._t("Karten"),
          this._t("Legt fest, ob Heizen, Warmwasser und Zirkulation eines Anlagenteils eine Karte teilen."),
          wahl(this._t("Karten"), "zp_karten", "zp_karten"),
        ],
        [
          this._t("Farben"),
          this._t("Legt fest, wie die Balken die Temperatur färben."),
          ...this._farbskalaWahl(wahl, wert, nachWahl, (schluessel, neu) => {
            entwurf[schluessel] = neu;
            nachWahlStellen();
          }),
        ],
      ];
      const gruppen = [["Aussehen", aussehen], ["Schaubild", schaubild], ["Übersicht", uebersicht], ["Zeitprogramme", zeitprogramme]];
      for (const [titel, zeilen] of gruppen) {
        const kopf = document.createElement("h3");
        kopf.className = "darstellung-gruppe";
        kopf.textContent = this._t(titel);
        inhalt.appendChild(kopf);
        zeilen.forEach(([name, text, ...wahlen]) => inhalt.appendChild(this._darstellungZeile(name, text, wahlen)));
      }
      inhalt.appendChild(leiste);
      dialog.append(vorschau.streifen, inhalt, vorschau.spalte);

      schleier.appendChild(dialog);
      const verwerfen = () => this._vorschauZeigen(null);
      const weg = this._dialogOeffnen(schleier, { fokus: schliessen, beiAbbruch: verwerfen });
      schliessen.addEventListener("click", () => {
        weg();
        verwerfen();
      });
      uebernehmen.addEventListener("click", () => {
        const teil = Object.fromEntries(geaendert().map((schluessel) => [schluessel, entwurf[schluessel]]));
        weg();
        this._vorschau = null;
        this._darstellungSetzen(teil);
      });
    }

    /** Farbfelder für Hintergrund und Schrift, ein Regler für die Deckkraft; „Zurücksetzen“ stellt alle drei zurück. */
    _beschriftungWahl(wert, setzen) {
      const block = document.createElement("div");
      block.className = "beschriftung-wahl";
      const warnung = document.createElement("p");
      warnung.className = "beschriftung-warnung";
      warnung.setAttribute("role", "status");
      warnung.textContent = this._t("Schrift und Hintergrund sind kaum zu unterscheiden.");
      const pruefen = () => {
        warnung.hidden = beschriftungLesbar(
          wert("beschriftung_grund"),
          wert("beschriftung_schrift"),
          wert("beschriftung_deckkraft")
        );
      };
      const setzenUndPruefen = (schluessel, neu) => {
        setzen(schluessel, neu);
        pruefen();
      };
      const felder = [
        this._farbzeile("beschriftung_grund", this._t("Hintergrund"), BESCHRIFTUNG_FARBEN.beschriftung_grund, wert, setzenUndPruefen),
        this._beschriftungDeckkraft(wert, setzenUndPruefen),
        this._farbzeile("beschriftung_schrift", this._t("Schriftfarbe"), BESCHRIFTUNG_FARBEN.beschriftung_schrift, wert, setzenUndPruefen),
      ];
      felder.forEach(({ zeile }) => block.appendChild(zeile));
      block.appendChild(warnung);
      pruefen();
      block.appendChild(this._farbenZurueck(BESCHRIFTUNG, setzenUndPruefen, felder));
      return block;
    }

    /** „Zurücksetzen“ unter Farbfeldern: stellt jeden Wert auf den ausgelieferten Stand. */
    _farbenZurueck(standards, setzen, felder) {
      const taste = document.createElement("button");
      taste.type = "button";
      taste.className = "dialog-taste beschriftung-zurueck";
      taste.textContent = this._t("Zurücksetzen");
      taste.addEventListener("click", () => {
        Object.entries(standards).forEach(([schluessel, standard]) => setzen(schluessel, standard));
        felder.forEach(({ zeigen }) => zeigen());
      });
      return taste;
    }

    /** Die Farbskala der Zeitprogramme; unter „Eigene Farben“ stehen drei Farbfelder, ihre Kachel zeigt die Mischung. */
    _farbskalaWahl(wahl, wert, nachWahl, setzen) {
      const gruppe = wahl(this._t("Farben"), "zp_farbskala", "zp_farbskala");
      const bild = [...gruppe.children].find((kachel) => kachel.dataset.wert === "eigene").children[0];
      const block = document.createElement("div");
      block.className = "beschriftung-wahl eigene-skala";
      const hinweis = document.createElement("p");
      hinweis.className = "darstellung-erklaerung";
      hinweis.textContent = this._t("Kühl: Raum 16\u202f°C, Wasser 40\u202f°C. Warm: Raum 25\u202f°C, Wasser 65\u202f°C.");
      const namen = [this._t("Kühl"), this._t("Normal"), this._t("Warm")];
      const felder = Object.keys(ZP_EIGENE).map((schluessel, n) => this._farbzeile(schluessel, namen[n], ZP_EIGENE_FARBEN, wert, setzen));
      block.append(hinweis, ...felder.map(({ zeile }) => zeile), this._farbenZurueck(ZP_EIGENE, setzen, felder));
      const stellen = () => {
        block.hidden = wert("zp_farbskala") !== "eigene";
        this._skalaZeichnen(bild, "eigene", wert);
      };
      nachWahl.push(stellen);
      stellen();
      return [gruppe, block];
    }

    /** Die Stufen einer Farbskala als kurze Spur. */
    _skalaZeichnen(bild, farbskala, wert) {
      bild.replaceChildren(
        ...SKALA_VORSCHAU.map((grad) => {
          const stufe = document.createElement("i");
          stufe.style.background = farbe(grad, { ...this._zpFarbwahl(wert), art: "wasser", farbskala });
          return stufe;
        })
      );
    }

    _beschriftungDeckkraft(wert, setzen) {
      const zeile = document.createElement("label");
      zeile.className = "beschriftung-feld";
      const titel = document.createElement("span");
      titel.textContent = this._t("Deckkraft");
      const feld = document.createElement("input");
      Object.assign(feld, { type: "range", min: "0", max: "100", step: "5" });
      const anzeige = document.createElement("span");
      anzeige.className = "beschriftung-zahl";
      const zeigen = () => {
        feld.value = wert("beschriftung_deckkraft");
        anzeige.textContent = `${feld.value}\u202f%`;
      };
      // Erst beim Loslassen: Jede Vorschau baut die Oberfläche neu auf.
      feld.addEventListener("change", () => {
        setzen("beschriftung_deckkraft", String(feld.value));
        zeigen();
      });
      feld.addEventListener("input", () => {
        anzeige.textContent = `${feld.value}\u202f%`;
      });
      zeigen();
      zeile.append(titel, feld, anzeige);
      return { zeile, zeigen };
    }

    /** Vorgegebene Farbfelder und ein eigenes Feld mit dem Farbwähler des Browsers. */
    _farbzeile(schluessel, name, farben, wert, setzen) {
      const zeile = document.createElement("div");
      zeile.className = "beschriftung-farbzeile";
      const titel = document.createElement("span");
      titel.textContent = name;
      const leiste = document.createElement("div");
      leiste.className = "beschriftung-farben";
      leiste.setAttribute("role", "group");
      leiste.setAttribute("aria-label", name);
      const eigenes = document.createElement("label");
      eigenes.className = "beschriftung-eigene";
      eigenes.title = this._t("Eigene Farbe");
      const eingabe = document.createElement("input");
      eingabe.type = "color";
      eingabe.setAttribute("aria-label", this._t("Eigene Farbe"));
      eigenes.append(eingabe, this._symbolKnoten("mdi:eyedropper"));
      const zeigen = () => {
        const aktuell = wert(schluessel);
        tasten.forEach((taste) => taste.setAttribute("aria-pressed", String(taste.dataset.wert === aktuell)));
        eingabe.value = aktuell;
        eigenes.style.setProperty("--eigene-farbe", aktuell);
        eigenes.classList.toggle("gewaehlt", !tasten.some((taste) => taste.dataset.wert === aktuell));
      };
      const waehlen = (farbe) => {
        setzen(schluessel, farbe);
        zeigen();
      };
      const tasten = farben.map(({ farbe, titel: farbname }) => {
        const taste = document.createElement("button");
        taste.type = "button";
        taste.className = "beschriftung-farbe";
        taste.dataset.wert = farbe;
        taste.style.background = farbe;
        taste.title = this._t(farbname);
        taste.setAttribute("aria-label", `${name}: ${this._t(farbname)}`);
        taste.addEventListener("click", () => waehlen(farbe));
        leiste.appendChild(taste);
        return taste;
      });
      eingabe.addEventListener("change", () => waehlen(String(eingabe.value).toLowerCase()));
      leiste.appendChild(eigenes);
      zeigen();
      zeile.append(titel, leiste);
      return { zeile, zeigen };
    }

    /** Lage und Größe der Werte und die Zahl der Pufferwerte, je mit eigenem Namen. */
    _werteWahl(wahl) {
      return this._unterwahlen(wahl, [
        [this._t("Lage"), "werte_lage"],
        [this._t("Größe"), "werte_groesse"],
        [this._t("Puffer"), "puffer_werte"],
      ]);
    }

    /** Wann die Plakette der Verbindung steht und ob die Antwortzeit dahinter steht. */
    _verbindungWahl(wahl) {
      return this._unterwahlen(wahl, [
        [this._t("Plakette"), "verbindung"],
        [this._t("Antwortzeit"), "verbindung_ms"],
      ]);
    }

    /** Je Paar aus Name und Schlüssel ein Block mit eigener Wahl. */
    _unterwahlen(wahl, paare) {
      return paare.map(([name, schluessel]) => {
        const block = this._darstellungUnterwahl("", wahl(name, schluessel, schluessel));
        this._unterwahlStellen(block, true);
        return block;
      });
    }

    /** Hell, dunkel oder automatisch; blass bei „Home Assistant“, das dem eigenen Thema folgt. */
    _helligkeitWahl(wahl, wert, nachWahl) {
      const block = this._darstellungUnterwahl(
        this._t("Folgt dem Design von Home Assistant"),
        wahl(this._t("Helligkeit"), "helligkeit", "helligkeit")
      );
      const stellen = () => {
        const satz = FARBSAETZE.find((s) => s.schluessel === wert("farbsatz")) || FARBSAETZE[0];
        this._unterwahlStellen(block, satz.fassungen.length > 1);
      };
      nachWahl.push(stellen);
      stellen();
      return block;
    }

    /** Eine Zeile im Fenster: Name und Erklärung links, die Wahl rechts; schmal untereinander. */
    _darstellungZeile(name, text, inhalt) {
      const zeile = document.createElement("section");
      zeile.className = "darstellung-zeile";
      const kopf = document.createElement("div");
      const titel = document.createElement("h4");
      titel.className = "darstellung-name";
      titel.textContent = name;
      const erklaerung = document.createElement("p");
      erklaerung.className = "darstellung-erklaerung";
      erklaerung.textContent = text;
      kopf.append(titel, erklaerung);
      const rechts = document.createElement("div");
      rechts.className = "darstellung-inhalt";
      rechts.append(...inhalt);
      zeile.append(kopf, rechts);
      return zeile;
    }

    /** Eine Wahl, die nur bei einer anderen gilt: mit eigenem Namen und dem Hinweis, wann sie wirkt. */
    _darstellungUnterwahl(bedingung, wahl) {
      const block = document.createElement("div");
      block.className = "darstellung-unter";
      const kopf = document.createElement("div");
      kopf.className = "unter-name";
      const name = document.createElement("span");
      name.textContent = wahl.getAttribute("aria-label");
      const hinweis = document.createElement("span");
      hinweis.className = "unter-bedingung";
      hinweis.textContent = bedingung;
      kopf.append(name, hinweis);
      block.append(kopf, wahl);
      return block;
    }

    /** Gilt die Wahl gerade nicht, wird sie blass und nimmt keinen Klick an; der Hinweis sagt warum. */
    _unterwahlStellen(block, gilt) {
      block.classList.toggle("gesperrt", !gilt);
      block.querySelector(".unter-bedingung").hidden = gilt;
      block.querySelectorAll("button").forEach((taste) => {
        taste.disabled = !gilt;
      });
    }

    /** Vorschaukacheln für eine Einstellung; die gewählte ist markiert. */
    _darstellungGruppe(name, art, eintraege, gewaehlt, setzen) {
      const wahl = document.createElement("div");
      wahl.className = `darstellung-wahl ${art}${KOMPAKT.has(art) ? " kompakt" : ""}`;
      wahl.setAttribute("role", "group");
      wahl.setAttribute("aria-label", name);
      const markieren = () => {
        [...wahl.children].forEach((kachel) => kachel.setAttribute("aria-pressed", String(kachel.dataset.wert === gewaehlt())));
      };
      eintraege.forEach((eintrag) => {
        const kachel = document.createElement("button");
        kachel.type = "button";
        kachel.className = "darstellung-muster";
        kachel.dataset.wert = eintrag.schluessel;
        kachel.title = this._t(eintrag.hinweis);
        const beschriftung = document.createElement("span");
        beschriftung.className = "muster-name";
        beschriftung.textContent = this._t(eintrag.titel);
        if (!KOMPAKT.has(art)) kachel.appendChild(this._darstellungVorschau(art, eintrag.schluessel));
        kachel.appendChild(beschriftung);
        kachel.addEventListener("click", () => {
          setzen(eintrag.schluessel);
          markieren();
        });
        wahl.appendChild(kachel);
      });
      markieren();
      return wahl;
    }

    /** Zwei Anlagen in zwei Farben: je Anlage eine Reihe oder je Kartenart ein Paar. */
    _alleVorschau(bild, zusammen) {
      bild.className = zusammen ? "alle-vorschau zusammen" : "alle-vorschau";
      const gruppen = zusammen ? [["a", "b"], ["a", "b"], ["a", "b"]] : [["a", "a", "a"], ["b", "b", "b"]];
      gruppen.forEach((gruppe) => {
        const reihe = document.createElement("span");
        reihe.className = "gruppe";
        gruppe.forEach((anlage) => {
          const feld = document.createElement("i");
          feld.className = anlage;
          reihe.appendChild(feld);
        });
        bild.appendChild(reihe);
      });
      return bild;
    }

    /** Ein kleiner Strang aus Kärtchen an einer Leitung: zwei Reihen beim Umbrechen, eine kleinere beim Verkleinern. */
    _strangVorschau(bild, schluessel) {
      bild.className = `strang-vorschau ${schluessel}`;
      const strang = document.createElement("span");
      strang.className = "strang";
      (schluessel === "umbrechen" ? [3, 2] : [5]).forEach((anzahl) => {
        const reihe = document.createElement("span");
        reihe.className = "gruppe";
        for (let nr = 0; nr < anzahl; nr += 1) reihe.appendChild(document.createElement("i"));
        strang.appendChild(reihe);
      });
      bild.appendChild(strang);
      return bild;
    }

    /** Das kleine Bild auf einer Kachel: ein Ausschnitt der Oberfläche, wie ihn die Wahl zeigt. */
    _darstellungVorschau(art, schluessel) {
      const bild = document.createElement("div");
      bild.dataset.roh = "";
      if (art === "farben") {
        bild.className = "farb-vorschau";
        const { fassungen = [] } = FARBSAETZE.find((s) => s.schluessel === schluessel) || {};
        const satz = PALETTEN[`${schluessel}_${fassungen.includes("dunkel") ? "dunkel" : fassungen[0]}`];
        if (satz) {
          // Ein Satz mit beiden Fassungen zeigt sie diagonal geteilt.
          const hell = fassungen.length > 1 && PALETTEN[`${schluessel}_hell`]["--hn-grund"];
          bild.style.background = hell ? `linear-gradient(135deg, ${satz["--hn-grund"]} 50%, ${hell} 50%)` : satz["--hn-grund"];
          for (const [klasse, farbe] of [["balken", satz["--hn-akzent"]], ["flaeche", satz["--hn-karte"]]]) {
            const teil = document.createElement("i");
            teil.className = klasse;
            teil.style.background = farbe;
            bild.appendChild(teil);
          }
        } else {
          const dunkel = PALETTEN.heatnexus_dunkel["--hn-grund"];
          const hell = PALETTEN.heatnexus_hell["--hn-grund"];
          bild.style.background = `linear-gradient(135deg, ${dunkel} 50%, ${hell} 50%)`;
        }
        return bild;
      }
      if (art === "zp_farbskala") {
        bild.className = "skala-vorschau";
        this._skalaZeichnen(bild, schluessel, (name) => this._stilwahl(name));
        return bild;
      }
      if (art === "alle") return this._alleVorschau(bild, schluessel === "zusammen");
      if (art === "strang") return this._strangVorschau(bild, schluessel);
      bild.className = "kopf-vorschau";
      if (art === "menue" && schluessel === "taste") bild.appendChild(this._symbolKnoten("mdi:menu"));
      bild.appendChild(zeichenKnoten());
      if (art === "menue" && schluessel === "zeichen") bild.appendChild(this._symbolKnoten("mdi:cursor-default-click-outline"));
      if (art === "kopf") bild.appendChild(this._wortmarke(schluessel));
      if (art === "menue") bild.appendChild(document.createElement("i"));
      return bild;
    }
  };
