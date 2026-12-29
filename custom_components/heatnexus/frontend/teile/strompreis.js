/**
 * Karte „Strom und Heizkosten“ der Auswertung; hier der Preis: jetzt, je Stunde, Vergleich mit den Pellets.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Einstufung und Gleichstand rechnet
 * der Server; dasselbe Bild steht im Fenster der Kachel, die „Im Blick“ anheftet.
 */

import { strichAnbringen } from "./befundstrich.js";
import { knoten } from "./einstellungsfelder.js";
import { tageszeitText, wochentagText } from "./zeit.js";

const TITEL = "Strompreis";
const TITEL_BEIDE = "Strom und Heizkosten";
const HILFE_HYBRID =
  "Die gestrichelte Linie zeigt den Strompreis, bei dem Wärmepumpe und Pellets gleich viel kosten. Darunter heizt die Wärmepumpe günstiger, darüber der Kessel. Gerechnet wird mit dem mittleren COP des Tages; wird es kälter, liegt die Linie tiefer. Die Steuerung rechnet mit ihrem eigenen Tarif, die Karte ändert daran nichts.";
const HILFE_WAERMEPUMPE =
  "Günstig ist das billigste Drittel des Tages, teuer das teuerste. Gezeigt wird der Endpreis nach deinen Einstellungen. Die Karte ändert nichts an der Anlage.";

// Je Einstufung Klasse und Wort; am Hybridmanager vergleicht sie die beiden Erzeuger.
const STUFEN = [["guenstig", "günstig"], ["mittel", "mittel"], ["teuer", "teuer"]];
const WAERMEPUMPE = ["wp", "Wärmepumpe günstiger"];
const PELLETS = ["pellets", "Pellets günstiger"];
const TON = {
  guenstig: "var(--bk-gut)",
  mittel: "var(--hn-gedaempft)",
  teuer: "var(--bk-warm)",
  wp: "var(--bk-kalt)",
  pellets: "var(--bk-warm)",
};
const FEHLT = {
  kosten: "Kosten Pellets",
  heizwert: "Wärmemenge Pellets",
  wirkungsgrad: "Wirkungsgrad Pelletskessel",
  cop: "COP Heizen",
};
const UEBERGABE = {
  betriebsart: "wartet auf den Eco-Betrieb",
  zeitprogramm: "Zeitprogramm nutzt mehrere Tarife",
  preis: "Tagespreise fehlen",
  nicht_lesbar: "Steuerung nicht lesbar",
  fehler: "nicht übernommen",
};
const TAGE = [["heute", "Heute"], ["morgen", "Morgen"]];

const uhr = (zeit) => zeit.slice(11, 16);

export const StrompreisMixin = (Basis) =>
  class extends Basis {
    _spBefund(anlage, art) {
      const stand = (this._befund || {})[anlage.id];
      const abschnitt = ((stand && stand.abschnitte) || []).find((a) => a.art === "strom");
      return abschnitt && abschnitt.befunde.find((befund) => befund.art === art);
    }

    /** Eine Karte je Anlage mit Strompreis und Heizkosten nebeneinander; ohne eingetragenen Strompreis nichts. */
    _spKarten(anlage) {
      const anlagen = (anlage ? [anlage] : this._anlagen())
        .map((eine) => {
          const [preis, kosten] = ["strompreis", "heizkosten"].map((art) => this._spBefund(eine, art));
          const teile = [preis && [TITEL, this._spInhalt(preis), this._spHilfe(preis)], kosten && ["Heizkosten", this._hkInhalt(kosten), this._hkHilfe()]];
          return [eine, teile.filter(Boolean)];
        })
        .filter(([, teile]) => teile.length);
      return anlagen.map(([eine, teile]) => {
        const titel = teile.length > 1 ? TITEL_BEIDE : teile[0][0];
        const mehrere = anlagen.length > 1;
        return { id: mehrere ? `kosten-${eine.id}` : "kosten", titel, knoten: this._spKarte(titel, teile, mehrere ? eine.name || "" : ""), breite: 2, voll: true };
      });
    }

    _spKarte(titel, teile, anlagenname) {
      const karte = this._karte(this._t(titel), teile.map(([, , hilfe]) => hilfe).join(" "));
      karte.classList.add("befund-karte", "kosten-karte");
      if (anlagenname) {
        const name = knoten("span", "karten-anlage", anlagenname);
        name.dataset.roh = "";
        karte.querySelector(".kartenkopf").insertBefore(name, karte.querySelector(".fragezeichen"));
      }
      const reihe = knoten("div", "kosten-teile");
      teile.forEach(([name, inhalt]) => {
        const teil = knoten("section", "kosten-teil");
        if (teile.length > 1) teil.appendChild(knoten("h3", "befund-gruppenname", this._t(name)));
        teil.appendChild(inhalt);
        reihe.appendChild(teil);
      });
      karte.appendChild(reihe);
      return karte;
    }

    _spHilfe(b) {
      return this._t((b.angaben || {}).hybrid ? HILFE_HYBRID : HILFE_WAERMEPUMPE);
    }

    _spCent(preis) {
      return this._mitWaehrung(`${this._festeZahl(preis, 1)}\u202fct`);
    }

    /** Eine Uhrzeit; das Ende eines Fensters um Mitternacht heißt 24:00, wo die Uhr 24 Stunden zählt. */
    _spZeit(zeit, ende = false) {
      const text = tageszeitText(uhr(zeit), this._hass, this._panelSprache());
      return ende && text === "00:00" ? "24:00" : text;
    }

    _spSpanne([von, bis]) {
      return `${this._spZeit(von)}\u2060–\u2060${this._spZeit(bis, true)}`;
    }

    /** Klasse und Wort zu einem Preis; ohne Vergleich `null`. */
    _spStufe(a, preis, stufe) {
      if (!a.hybrid) return STUFEN[stufe] || null;
      if (a.gleichstand === null || a.gleichstand === undefined || preis === null) return null;
      return preis < a.gleichstand ? WAERMEPUMPE : PELLETS;
    }

    _spJetzt(a) {
      const stunde = (a.heute || []).find(([, , , jetzt]) => jetzt);
      return this._spStufe(a, a.jetzt, stunde ? stunde[2] : null);
    }

    /** Alles unter dem Titel: Preis, Stunden, Legende, Hinweise und Zeilen. */
    _spInhalt(b) {
      const a = b.angaben || {};
      const inhalt = knoten("div", "sp-inhalt");
      if (a.jetzt === null || a.jetzt === undefined) {
        const leer = knoten("div", "zp-ohne-fenster befund-ohne");
        leer.appendChild(knoten("span", null, this._t("Die Preis-Entität meldet gerade keinen Preis.")));
        inhalt.appendChild(leer);
        return inhalt;
      }
      const kopf = knoten("div", "sp-kopf");
      kopf.append(knoten("b", null, this._festeZahl(a.jetzt, 1)), knoten("span", "sp-einheit", this._mitWaehrung("ct/kWh")));
      const stufe = this._spJetzt(a);
      if (stufe) kopf.appendChild(knoten("span", `sp-marke ${stufe[0]}`, this._t(stufe[1])));
      inhalt.appendChild(kopf);
      const bild = this._spBild(a, kopf);
      if (bild) inhalt.append(bild, this._spLegende(a));
      if (a.morgen_prognose && (a.morgen || []).length) inhalt.appendChild(knoten("div", "befund-leise", this._t("Die Preise für morgen sind noch eine Prognose.")));
      [this._spFehlt(a), this._spTarifhinweis(a)].filter(Boolean).forEach((teil) => inhalt.appendChild(teil));
      this._spZeilen(a).forEach(([text, wert]) => {
        const zeile = knoten("div", "sp-zeile");
        zeile.append(knoten("span", null, text), knoten("b", null, wert));
        inhalt.appendChild(zeile);
      });
      return inhalt;
    }

    /** Heute und morgen nebeneinander; auf schmaler Fläche ein Tag mit Umschalter. */
    _spBild(a, kopf) {
      const tage = TAGE.filter(([tag]) => (a[tag] || []).length);
      if (!tage.length) return null;
      const preise = tage.flatMap(([tag]) => a[tag].map(([, preis]) => preis));
      const skala = { oben: Math.max(...preise, a.gleichstand || 0, 1) * 1.12, unten: Math.min(0, ...preise) };
      const bild = knoten("div", `sp-tage${tage.length > 1 ? " zwei" : ""}`);
      const felder = tage.map(([tag, name]) => {
        const feld = knoten("div", "sp-tag");
        if (tage.length > 1) feld.appendChild(knoten("div", "sp-tagname", this._t(name)));
        feld.append(...this._spBalken(a, tag, skala, name));
        bild.appendChild(feld);
        return [tag, feld];
      });
      if (tage.length > 1) {
        const zeigen = (gewaehlt) => {
          this._spTag = gewaehlt;
          felder.forEach(([tag, feld]) => feld.classList.toggle("abgewaehlt", tag !== gewaehlt));
        };
        kopf.appendChild(this._spUmschalter("sp-umschalter", tage, this._spTag === "morgen" ? "morgen" : "heute", zeigen));
      }
      return bild;
    }

    /** Leiste mit einer Taste je Eintrag `[Kennung, Name]`; `zeigen` läuft beim Bau und bei jeder Wahl. */
    _spUmschalter(klasse, eintraege, anfang, zeigen) {
      const leiste = knoten("div", `befund-umschalter ${klasse}`);
      const waehlen = (gewaehlt) => {
        tasten.forEach(([kennung, taste]) => {
          taste.classList.toggle("aktiv", kennung === gewaehlt);
          taste.setAttribute("aria-pressed", String(kennung === gewaehlt));
        });
        zeigen(gewaehlt);
      };
      const tasten = eintraege.map(([kennung, name]) => {
        const taste = knoten("button", "befund-umschalt", this._t(name));
        taste.type = "button";
        taste.addEventListener("click", () => waehlen(kennung));
        leiste.appendChild(taste);
        return [kennung, taste];
      });
      waehlen(anfang);
      return leiste;
    }

    /** Die Balken eines Tages mit Achse; vergangene Stunden blass, die laufende mit Pfeil. */
    _spBalken(a, tag, { oben, unten }, name) {
      const lage = (preis) => ((preis - unten) / (oben - unten)) * 100;
      const stunden = a[tag];
      const laufend = stunden.findIndex(([, , , jetzt]) => jetzt);
      const flaeche = knoten("div", "sp-flaeche");
      const achse = knoten("div", "sp-achse");
      const ziele = stunden.map(([zeit, preis, kategorie], i) => {
        // Für morgen gibt es keinen COP, also keinen Vergleich mit den Pellets.
        const stufe = a.hybrid && tag === "morgen" ? null : this._spStufe(a, preis, kategorie);
        const spalte = knoten("span", `sp-stunde${i < laufend ? " vorbei" : ""}${i === laufend ? " jetzt" : ""}`);
        const balken = knoten("i", stufe ? stufe[0] : "");
        balken.style.bottom = `${Math.min(lage(0), lage(preis))}%`;
        balken.style.height = `${Math.max(Math.abs(lage(preis) - lage(0)), 1)}%`;
        spalte.appendChild(balken);
        if (i === laufend) {
          const pfeil = knoten("i", "sp-pfeil");
          pfeil.style.bottom = `${Math.max(lage(0), lage(preis))}%`;
          spalte.appendChild(pfeil);
        }
        flaeche.appendChild(spalte);
        const volle = uhr(zeit).endsWith(":00") && Number(uhr(zeit).slice(0, 2)) % 6 === 0;
        achse.appendChild(knoten("span", null, volle ? this._spZeit(zeit) : ""));
        return [spalte, [this._spZeit(zeit), this._spCent(preis), stufe && this._t(stufe[1])].filter(Boolean).join(" · ")];
      });
      if (a.gleichstand && tag === "heute") {
        const linie = knoten("i", "sp-gleichstand");
        linie.style.bottom = `${lage(a.gleichstand)}%`;
        flaeche.appendChild(linie);
      }
      strichAnbringen(flaeche, ziele, { beschriftung: `${this._t(TITEL)} ${this._t(name)}` });
      return [flaeche, achse];
    }

    _spLegende(a) {
      const legende = knoten("div", "sp-legende");
      const mitGleichstand = a.hybrid && a.gleichstand;
      const arten = a.hybrid ? (mitGleichstand ? [WAERMEPUMPE, PELLETS] : []) : STUFEN;
      arten.forEach(([klasse, text]) => {
        const teil = knoten("span");
        teil.append(knoten("i", klasse), knoten("span", null, this._t(text)));
        legende.appendChild(teil);
      });
      if (mitGleichstand) {
        const teil = knoten("span");
        teil.append(knoten("i", "sp-linie"), knoten("span", null, this._tMit("Gleichstand {preis}", { preis: this._spCent(a.gleichstand) })));
        legende.appendChild(teil);
      }
      return legende;
    }

    /** Was für den Vergleich fehlt; ohne diese Angaben gibt es weder Linie noch Farben. */
    _spFehlt(a) {
      const fehlt = (a.fehlt || []).map((art) => this._t(FEHLT[art] || art));
      return fehlt.length ? knoten("div", "befund-leise", this._tMit("Für den Vergleich mit den Pellets fehlt: {werte}.", { werte: fehlt.join(", ") })) : null;
    }

    /** Der Tarif an der Steuerung weicht deutlich ab; die Taste führt zu seinem Feld. */
    _spTarifhinweis(a) {
      if (!a.abstand) return null;
      const unter = a.abstand < 0;
      const text = a.fest
        ? unter
          ? "Der Tarif an der Steuerung liegt {preis} unter dem eingetragenen Strompreis. Die Steuerung rechnet den Strom damit zu günstig."
          : "Der Tarif an der Steuerung liegt {preis} über dem eingetragenen Strompreis. Die Steuerung rechnet den Strom damit zu teuer."
        : unter
          ? "Der Tarif an der Steuerung liegt {preis} unter dem Mittel von heute. Die Steuerung rechnet den Strom damit zu günstig."
          : "Der Tarif an der Steuerung liegt {preis} über dem Mittel von heute. Die Steuerung rechnet den Strom damit zu teuer.";
      const hinweis = knoten("div", "sp-hinweis");
      hinweis.append(knoten("span", null, this._tMit(text, { preis: this._spCent(Math.abs(a.abstand)) })));
      // Ein ausgeblendeter Reiter lässt sich nicht öffnen.
      if (this._reiterVersteckt().has("steuerung")) return hinweis;
      const taste = knoten("button", "zp-taste", this._t("Zum Tarif"));
      taste.type = "button";
      taste.addEventListener("click", () => {
        this._befundFensterSchliessen();
        this._reiter = "steuerung";
        this._gebaut = false;
        this._zeichnen();
      });
      hinweis.append(taste);
      return hinweis;
    }

    _spZeilen(a) {
      const zeilen = a.hybrid ? this._spZeilenHybrid(a) : this._spZeilenWaermepumpe(a);
      if (a.mittel !== null && a.mittel !== undefined) zeilen.push([this._t("Mittel heute"), this._spCent(a.mittel)]);
      return [...zeilen, ...this._spPrognose(a)];
    }

    /** Je Tag nach morgen eine Zeile; so weit reicht nur eine Quelle mit Vorhersage. */
    _spPrognose(a) {
      return (a.prognose || []).map(([tag, mittel, zeit]) => [
        this._tMit("Prognose {tag}", { tag: wochentagText(tag, this._hass, this._panelSprache()) }),
        this._tMit("Ø {mittel}, Tief um {zeit}", { mittel: this._spCent(mittel), zeit: this._spZeit(zeit) }),
      ]);
    }

    _spZeilenHybrid(a) {
      const zeilen = [];
      if (a.fest && a.gleichstand) zeilen.push([this._t("Gleichstand"), this._spCent(a.gleichstand)]);
      if (!a.fest && a.guenstig && (a.heute || []).length) {
        const spannen = a.guenstig.map((spanne) => this._spSpanne(spanne)).join(", ");
        zeilen.push([this._t("Wärmepumpe heute noch günstiger"), spannen || this._t("nicht mehr")]);
      }
      if (a.tarif) zeilen.push([this._tMit("Tarif {n} an der Steuerung", { n: a.tarif.nummer }), this._spCent(a.tarif.preis)]);
      const u = a.uebergabe;
      if (u) zeilen.push([this._t("Übergabe an den Hybridmanager"), u.grund || !u.preis ? this._t(UEBERGABE[u.grund] || "steht noch aus") : this._spCent(u.preis)]);
      return zeilen;
    }

    _spZeilenWaermepumpe(a) {
      if (!(a.heute || []).length) return [];
      const beste = `${this._spZeit(a.beste.zeit)}, ${this._spCent(a.beste.preis)}`;
      return [[this._t("Nächste günstige Stunden"), this._spGuenstig(a)], [this._t("Günstigste Stunde heute"), beste]];
    }

    /** „heute 23:00 bis morgen 06:00“; läuft das Fenster schon, nur sein Ende. */
    _spGuenstig(a) {
      const [fenster] = a.guenstig || [];
      if (!fenster) return this._t((a.morgen || []).length ? "keine" : "Preise für morgen fehlen noch");
      const [von, bis] = fenster;
      const heute = a.heute[0][0].slice(0, 10);
      const tag = (zeit) => this._t(zeit.slice(0, 10) === heute ? "heute" : "morgen");
      // Mitternacht beendet noch den Tag davor.
      const amTagesende = uhr(bis) === "00:00";
      const laufend = a.heute.find(([, , , jetzt]) => jetzt);
      const gleicherTag = von.slice(0, 10) === bis.slice(0, 10) || amTagesende;
      if (laufend && von <= laufend[0]) {
        const ende = gleicherTag ? this._spZeit(bis, true) : `${tag(bis)} ${this._spZeit(bis)}`;
        return this._tMit("jetzt bis {ende}", { ende });
      }
      if (gleicherTag) return `${tag(von)} ${this._spSpanne(fenster)}`;
      return this._tMit("{von} bis {bis}", { von: `${tag(von)} ${this._spZeit(von)}`, bis: `${tag(bis)} ${this._spZeit(bis)}` });
    }

    /** Die kleine Spur der Kachel: gleiche Stunden hintereinander als ein Stück, dazu die Marke für jetzt. */
    _spSpur(a) {
      const stunden = a.heute || [];
      if (!stunden.length) return null;
      const stuecke = [];
      stunden.forEach(([zeit, preis, kategorie]) => {
        const eingestuft = this._spStufe(a, preis, kategorie);
        const stufe = eingestuft || STUFEN[1];
        const letztes = stuecke[stuecke.length - 1];
        if (letztes && letztes.stufe === stufe) letztes.gewicht += 1;
        else stuecke.push({ stufe, gewicht: 1, ton: TON[stufe[0]], tipp: `${this._t("ab")} ${this._spZeit(zeit)}${eingestuft ? ` · ${this._t(stufe[1])}` : ""}` });
      });
      const laufend = stunden.findIndex(([, , , jetzt]) => jetzt);
      return { stuecke, marke: laufend < 0 ? null : ((laufend + 0.5) / stunden.length) * 100, achse: [] };
    }
  };
