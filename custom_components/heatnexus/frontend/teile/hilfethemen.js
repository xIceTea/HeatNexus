/**
 * Themen des Reiters „Hilfe“: Kacheln, ihre Einträge und der Sprung zur passenden Karte.
 *
 * Ein Eintrag steht nur da, wo die Anlage die Karte hat und der Nutzer sie nicht ausgeblendet hat.
 * Er öffnet die Karte und bedient nichts. Mixin von `heatnexus-panel.js`.
 */

import { nachTeilen } from "../zeitprogrammseite.js";
import { knoten, roh } from "./einstellungsfelder.js";

// Kennzeichnet Texte für das Wörterbuch; übersetzt wird beim Zeichnen.
const t = (text) => text;

// So lange wartet ein Sprung auf Karten, deren Daten noch laden, in Millisekunden.
const ZIEL_MS = 10 * 1000;

/** Je Thema Symbol, Titel und Einträge; `ziele` nennt die Methode, die die Ziele an einer Anlage sucht.
    `stellt` heißt, dass dort etwas an der Heizung verstellt wird; eine nur lesbare Anlage hat den Eintrag nicht. */
const THEMEN = [
  {
    symbol: "mdi:thermometer",
    titel: t("Raumtemperatur"),
    worte: t("wärmer, kälter, zu warm, zu kalt, heiß, Raum, Heizkörper, Fußbodenheizung"),
    eintraege: [
      { titel: t("Vorübergehend ändern"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeKreise(anlage, "voruebergehend", (kreis) => kreis.entity) },
      { titel: t("Dauerhaft anpassen"), stellt: true, korrektur: true, ziele: (sicht, anlage) => sicht._hilfeKreise(anlage, "dauerhaft", (kreis) => kreis.dauerhaft) },
      { titel: t("Zeitprogramm bearbeiten"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeProgramme(anlage, "heizen") },
    ],
  },
  {
    symbol: "mdi:water-boiler",
    titel: t("Warmwasser"),
    worte: t("duschen, Dusche, baden, Boiler, Speicher, heißes Wasser"),
    eintraege: [
      { titel: t("Jetzt laden"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeWasser(anlage, "laden", (wasser) => wasser.taste) },
      { titel: t("Temperatur ändern"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeWassertemperatur(anlage) },
      { titel: t("Zeitprogramm bearbeiten"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeProgramme(anlage, "warmwasser") },
    ],
  },
  {
    symbol: "mdi:clock-outline",
    titel: t("Zeitprogramme"),
    worte: t("Uhrzeit, Schaltzeiten, Nacht, Wochenende, früher, später"),
    eintraege: [
      { titel: t("Schaltzeiten ändern"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeProgramme(anlage) },
      { titel: t("Programm wählen"), stellt: true, ziele: (sicht, anlage) => sicht._hilfeProgrammwahl(anlage) },
    ],
  },
  {
    symbol: "mdi:leaf",
    titel: t("Automatik"),
    worte: t("sparen, Sonne, Solar, Sommer, Frühling"),
    eintraege: [
      { titel: t("Modus wählen"), ziele: (sicht, anlage) => sicht._hilfeAutomatik(anlage, "modus") },
      { titel: t("Einrichtung ändern"), ziele: (sicht, anlage) => sicht._hilfeAutomatik(anlage, "einrichtung") },
    ],
  },
  {
    symbol: "mdi:fire",
    titel: t("Kessel"),
    eintraege: [
      { titel: t("Ein- und ausschalten"), stellt: true, worte: t("ausschalten, einschalten"), ziele: (sicht, anlage) => sicht._hilfeKesselwahl(anlage) },
      { titel: t("Betriebsphasen"), worte: t("Brenner, Flamme, Zündung, startet"), erklaert: t("Betriebsphase") },
    ],
  },
  {
    symbol: "mdi:silo",
    titel: t("Brennstoff"),
    worte: t("Pellets, Hackgut, Holz, nachfüllen, bestellen, Lieferung, leer, Verbrauch, Kosten"),
    eintraege: [
      { titel: t("Lieferung eintragen"), ziele: (sicht, anlage) => sicht._hilfeKennwerte(anlage, "brennstoff", (b) => b.eingabe) },
      { titel: t("Lagerraum befüllen"), ziele: (sicht, anlage) => sicht._hilfeLagerraum(anlage) },
    ],
  },
  {
    symbol: "mdi:wrench-outline",
    titel: t("Wartung"),
    worte: t("putzen, reinigen, sauber, Asche, entleeren, Service"),
    eintraege: [
      { titel: t("Asche entleeren"), ziele: (sicht, anlage) => sicht._hilfeKennwerte(anlage, "pflege_asche") },
      { titel: t("Hauptreinigung"), ziele: (sicht, anlage) => sicht._hilfePflege(anlage, "hauptreinigung") },
      { titel: t("Kaminkehrer"), worte: t("Schornsteinfeger, Rauchfangkehrer, Abgasmessung"), ziele: (sicht, anlage) => sicht._hilfeKaminkehrer(anlage) },
    ],
  },
  {
    symbol: "mdi:alert-circle-outline",
    titel: t("Meldungen"),
    worte: t("Fehler, Störung, Alarm, Code, quittieren"),
    eintraege: [
      { titel: t("Meldungen ansehen"), ziele: (sicht, anlage) => sicht._hilfeMeldungen(anlage) },
      { titel: t("Meldung zurücksetzen"), ziele: (sicht, anlage) => (anlage.stoerspeicher ? sicht._hilfeMeldungen(anlage) : []) },
    ],
  },
];

export const HilfethemenMixin = (Basis) =>
  class extends Basis {
    /** Die Themen dieser Anlagen; ein Eintrag ohne Ziel und ein Thema ohne Eintrag fehlen. */
    _hilfeThemen(anlagen) {
      return THEMEN.map((thema) => ({
        symbol: thema.symbol,
        titel: this._t(thema.titel),
        eintraege: thema.eintraege.map((eintrag) => this._hilfeEintrag(thema, eintrag, anlagen)).filter(Boolean),
      })).filter((thema) => thema.eintraege.length);
    }

    _hilfeEintrag(thema, eintrag, anlagen) {
      const worte = [thema.worte, eintrag.worte].filter(Boolean).map((text) => this._t(text));
      const fertig = { titel: this._t(eintrag.titel), thema: this._t(thema.titel), suchwoerter: [this._t(thema.titel), ...worte].join(", ") };
      if (eintrag.erklaert) {
        const titel = this._t(eintrag.erklaert);
        const text = anlagen.flatMap((anlage) => anlage.hilfe_liste || []).find((erklaerung) => erklaerung.titel === titel);
        return text ? { ...fertig, erklaerung: text } : null;
      }
      const moeglich = eintrag.stellt ? anlagen.filter((anlage) => !anlage.nur_lesend || (eintrag.korrektur && anlage.korrektur_stellbar)) : anlagen;
      const ziele = moeglich.flatMap((anlage) => this._hilfeAusSicht(anlage, () => eintrag.ziele(this, anlage)).map((ziel) => ({ ...ziel, anlage })));
      return ziele.length ? { ...fertig, ziele } : null;
    }

    // -------------------------------------------------------------------
    // Ziele: `{ ort, reiter, karte, stelle }`; `stelle` ist ein Selektor in der Karte
    // -------------------------------------------------------------------
    /** Ziele suchen, als wäre die Anlage schon gewählt; unter „Alle“ können andere Karten ausgeblendet sein. */
    _hilfeAusSicht(anlage, suchen) {
      const vorher = this._anlageIndex;
      const anlagen = this._anlagen();
      if (anlagen.length > 1) this._anlageIndex = anlagen.findIndex(({ id }) => id === anlage.id);
      try {
        return suchen();
      } finally {
        this._anlageIndex = vorher;
      }
    }

    /** Ob der Reiter und die Karte zu sehen sind, sobald diese Anlage gewählt ist. */
    _hilfeGezeigt(anlage, reiter, karte) {
      const versteckt = ((this._anordnung || {})[reiter] || {}).versteckt || [];
      return !this._reiterVersteckt().has(reiter) && !versteckt.includes(this._kartenVorwahl(anlage) + karte);
    }

    /** Das erste sichtbare von mehreren möglichen Zielen, als Liste. */
    _hilfeErstes(anlage, ziele) {
      return ziele.filter((ziel) => ziel && this._hilfeGezeigt(anlage, ziel.reiter, ziel.karte)).slice(0, 1);
    }

    _hilfeKreise(anlage, stelle, hat) {
      return ((anlage.steuerung || {}).heizkreise || []).filter(hat).flatMap((kreis) =>
        this._hilfeErstes(anlage, [
          { ort: kreis.titel, reiter: "steuerung", karte: `heizkreis:${kreis.id || kreis.entity}`, stelle: `[data-stelle="${stelle}"]` },
        ])
      );
    }

    /** Je Speicher ein Ziel; das Laden steht auch in der Übersicht, an der Kachel oder im Schnellzugriff. */
    _hilfeWasser(anlage, stelle, hat) {
      const { warmwasser, warmwasser_weitere: weitere } = anlage.steuerung || {};
      return [warmwasser, ...(weitere || [])].filter(Boolean).flatMap((wasser, nummer) =>
        hat(wasser)
          ? this._hilfeErstes(anlage, [
              { ort: wasser.anlagenteil, reiter: "steuerung", karte: nummer ? `warmwasser:${wasser.id}` : "warmwasser", stelle: `[data-stelle="${stelle}"]` },
              stelle === "laden" && this._ladekachelZiel(anlage, wasser),
              stelle === "laden" && this._hilfeTaste(anlage, (taste) => taste.entity === wasser.taste.entity),
            ])
          : []
      );
    }

    /** Die Temperatur im Alltag steht im Zeitprogramm; ohne eines bleibt die Ladetemperatur. */
    _hilfeWassertemperatur(anlage) {
      const programme = this._hilfeProgramme(anlage, "warmwasser", (programm) => programm.art === "wasser");
      return programme.length ? programme : this._hilfeWasser(anlage, "ladetemperatur", (wasser) => wasser.taste && wasser.laden_temperatur);
    }

    /** Die Karten der Zeitprogramme, wie ihr Reiter sie schneidet; mit `gruppe` nur deren Abschnitt. */
    _hilfeProgramme(anlage, gruppe = null, passt = () => true) {
      const getrennt = this._stilwahl("zp_karten") === "getrennt";
      const gelesen = (programm) => this._bloecke(programm.entity) !== null && (!gruppe || programm.gruppe === gruppe) && passt(programm);
      return nachTeilen(anlage.zeitprogramme)
        .flatMap((teil) => (getrennt ? this._teilGetrennt(teil) : [teil]))
        .filter((stueck) => stueck.programme.some(gelesen))
        .flatMap((stueck) =>
          this._hilfeErstes(anlage, [
            {
              ort: stueck.titel || this._teilTitel(stueck),
              reiter: "zeitprogramme",
              karte: `zeitprogramme:${stueck.kennung || stueck.teil}`,
              stelle: gruppe && `[data-gruppe="${gruppe}"]`,
            },
          ])
        );
    }

    /** Wählen lässt sich nur, wo ein Heizkreis mehrere Programme hat. */
    _hilfeProgrammwahl(anlage) {
      const mehrere = (programm) =>
        programm.wirkung && anlage.zeitprogramme.some((p) => p.teil === programm.teil && p.gruppe === "heizen" && p.wirkung && p.nummer !== programm.nummer);
      return this._hilfeProgramme(anlage, "heizen", mehrere);
    }

    /** Die eingerichteten Heizkreise der Automatik; solange ihr Stand lädt, gilt der erste, der erscheint. */
    _hilfeAutomatik(anlage, stelle) {
      const ziel = { reiter: "automatik", karte: "automatik:", stelle: `[data-stelle="${stelle}"]` };
      if (this._reiterVersteckt().has("automatik")) return [];
      if (!this._automatik) return (anlage.heizkreise || []).some((kreis) => kreis.automatik) ? [ziel] : [];
      return (this._automatik.heizkreise || [])
        .filter((kreis) => kreis.eingerichtet && (this._anlagen().length < 2 || kreis.anlage_id === anlage.id))
        .flatMap((kreis) =>
          this._hilfeErstes(anlage, [{ ...ziel, ort: this._t(kreis.name), karte: `automatik:${kreis.heizkreis}`, heizkreis: kreis.heizkreis }])
        );
    }

    /** Eine Taste im Schnellzugriff, sofern er sie zeigt. */
    _hilfeTaste(anlage, passt) {
      const gezeigt = this._schnellzugriffKennungen(anlage);
      const taste = (anlage.schnellzugriff || []).find((eintrag) => gezeigt.includes(eintrag.kennung) && passt(eintrag));
      return taste ? { ort: taste.teilname, reiter: "uebersicht", karte: "schnellzugriff", stelle: `[data-schnellzugriff="${taste.kennung}"]` } : null;
    }

    _hilfeKesselwahl(anlage) {
      return (anlage.schnellzugriff || [])
        .filter((eintrag) => eintrag.kesselwahl)
        .flatMap((eintrag) => this._hilfeErstes(anlage, [this._hilfeTaste(anlage, (taste) => taste === eintrag)]));
    }

    /** Die Kachel eines Kennwerts in der Wartung, je Kessel. */
    _hilfeKennwerte(anlage, art, passt = () => true) {
      const karte = art === "brennstoff" ? "brennstoff" : "pflege";
      const stand = this._befundStand(anlage);
      return ((stand && stand.abschnitte) || [])
        .filter((abschnitt) => abschnitt.art === karte)
        .flatMap((abschnitt) => abschnitt.befunde.filter((b) => b.art === art && passt(b)).map((b) => ({ abschnitt, b })))
        .flatMap((fund) =>
          this._hilfeErstes(anlage, [
            { ort: fund.abschnitt.titel, reiter: "wartung", karte, stelle: `[data-kennwert="${this._befundKennung(fund)}"]` },
          ])
        );
    }

    /** Eine Taste des Kessels in der Karte „Kessel“, sonst im Schnellzugriff. */
    _hilfeKesseltaste(anlage, art) {
      const taste = (anlage.schnellzugriff || []).find((eintrag) => eintrag.kennung.endsWith(`|${art}`));
      if (!taste) return [];
      const inKarte = ((anlage.steuerung || {}).kessel || []).some((eintrag) => eintrag.entity === taste.entity);
      return this._hilfeErstes(anlage, [
        inKarte && { ort: taste.teilname, reiter: "steuerung", karte: "kessel" },
        this._hilfeTaste(anlage, (eintrag) => eintrag === taste),
      ]);
    }

    _hilfePflege(anlage, art) {
      const kacheln = this._hilfeKennwerte(anlage, `pflege_${art}`);
      return kacheln.length ? kacheln : this._hilfeKesseltaste(anlage, art);
    }

    /** Die Messung startet am Kessel; ohne diese Taste bleiben die Tage in der Wartung. */
    _hilfeKaminkehrer(anlage) {
      const tasten = this._hilfeKesseltaste(anlage, "kaminkehrer");
      return tasten.length ? tasten : this._hilfeKennwerte(anlage, "pflege_kaminkehrer");
    }

    _hilfeLagerraum(anlage) {
      const { lagerraum, lagerraum_weitere: weitere } = anlage.steuerung || {};
      return [lagerraum, ...(weitere || [])].filter(Boolean).flatMap((raum, nummer) =>
        this._hilfeErstes(anlage, [{ ort: raum.anlagenteil, reiter: "steuerung", karte: nummer ? `lagerraum:${raum.id}` : "lagerraum" }])
      );
    }

    _hilfeMeldungen(anlage) {
      const inWartung = this._meldungszahl(anlage) || anlage.stoerspeicher;
      return this._hilfeErstes(anlage, [
        { reiter: "uebersicht", karte: "stoerungen" },
        inWartung && { reiter: "wartung", karte: "meldungsliste" },
      ]);
    }

    // -------------------------------------------------------------------
    // Kacheln und Fenster
    // -------------------------------------------------------------------
    _hilfeKachel(thema, anlagen) {
      const kachel = knoten("button", "hilfe-kachel");
      kachel.type = "button";
      kachel.append(this._symbolKnoten(thema.symbol), knoten("b", null, thema.titel));
      // Erst beim Öffnen gesucht: Bis dahin kann ein Stand geladen oder eine Karte ausgeblendet sein.
      kachel.addEventListener("click", () => {
        const jetzt = this._hilfeThemen(anlagen).find(({ titel }) => titel === thema.titel);
        if (!jetzt) return;
        this._hilfeFenster(jetzt.titel, jetzt.eintraege.map((eintrag) => ({ titel: knoten("b", null, eintrag.titel), waehlen: () => this._hilfeOeffnen(eintrag) })));
      });
      return kachel;
    }

    _hilfeZeile(titel, unterzeile, beiKlick) {
      const zeile = knoten("button", "hilfe-zeile");
      zeile.type = "button";
      const text = knoten("span");
      text.append(titel, ...(unterzeile ? [knoten("small", null, unterzeile)] : []));
      zeile.append(text, this._symbolKnoten("mdi:chevron-right"));
      zeile.addEventListener("click", beiKlick);
      return zeile;
    }

    /** Ein Fenster mit einer Zeile je Wahl; am Handy steht es unten. */
    _hilfeFenster(titel, wahl) {
      const schleier = knoten("div", "schleier hilfe-schleier");
      const dialog = knoten("div", "dialog hilfe-fenster");
      const kopf = knoten("div", "hilfe-fensterkopf");
      const schliessen = knoten("button", "hilfe-zu");
      schliessen.type = "button";
      schliessen.setAttribute("aria-label", this._t("Schließen"));
      schliessen.appendChild(this._symbolKnoten("mdi:close"));
      kopf.append(knoten("h3", "dialog-titel", titel), schliessen);
      let zu = () => {};
      const zeilen = wahl.map(({ titel: name, waehlen }) =>
        this._hilfeZeile(name, "", () => {
          zu();
          waehlen();
        })
      );
      dialog.append(kopf, ...zeilen);
      schleier.appendChild(dialog);
      zu = this._dialogOeffnen(schleier, { fokus: schliessen });
      schliessen.addEventListener("click", zu);
    }

    /** Erklärung zeigen oder zur Karte springen; bei mehreren Heizkreisen, Kesseln oder Anlagen erst fragen, welche. */
    _hilfeOeffnen({ titel, ziele, erklaerung }) {
      if (erklaerung) {
        this._erklaeren(erklaerung.titel, erklaerung.hilfe);
        return;
      }
      if (ziele.length === 1) {
        this._hilfeSpringen(ziele[0]);
        return;
      }
      const mehrere = new Set(ziele.map(({ anlage }) => anlage)).size > 1;
      const name = ({ anlage, ort }) => roh("b", null, [mehrere && anlage.name, ort].filter(Boolean).join(" · ") || anlage.name || titel);
      this._hilfeFenster(titel, ziele.map((ziel) => ({ titel: name(ziel), waehlen: () => this._hilfeSpringen(ziel) })));
    }

    // -------------------------------------------------------------------
    // Sprung
    // -------------------------------------------------------------------
    _hilfeSpringen(ziel) {
      const anlagen = this._anlagen();
      const index = anlagen.findIndex(({ id }) => id === ziel.anlage.id);
      if (index >= 0 && anlagen.length > 1) this._anlageIndex = index;
      // Nur für diese Ansicht; die gespeicherte Wahl des Heizkreises bleibt.
      this._automatikKreisJetzt = ziel.heizkreis || null;
      this._reiter = ziel.reiter;
      this._tastaturFokus = `[data-reiter="${ziel.reiter}"]`;
      this._hilfeZiel = { ...ziel, bis: Date.now() + ZIEL_MS };
      this._gebaut = false;
      this._zeichnen();
    }

    /** Nach dem Aufbau: Die gesuchte Karte leuchtet auf. Fehlt sie, weil Daten laden, bleibt das Ziel für den nächsten Aufbau. */
    _hilfeZielZeigen() {
      const ziel = this._hilfeZiel;
      if (!ziel) return;
      if (ziel.reiter !== this._reiter || Date.now() > ziel.bis || this.shadowRoot.querySelector(".schleier")) {
        this._hilfeZiel = null;
        return;
      }
      // Ein alter Stand lädt gerade neu und ersetzt die Karte gleich wieder; nach einem Fehlschlag bleibt sie stehen.
      if (ziel.reiter === "automatik" && !this._automatikFrisch() && !this._versuchWartet("automatik")) return;
      if (ziel.reiter === "wartung" && this._befundLaeuft) return;
      const kennung = this._kartenVorwahl(ziel.anlage) + ziel.karte;
      const passt = (wert) => (ziel.karte.endsWith(":") ? wert.startsWith(kennung) : wert === kennung);
      const karte = [...this.shadowRoot.querySelectorAll("[data-kartenkennung]")].find((element) => passt(element.dataset.kartenkennung));
      if (!karte) return;
      const stelle = ziel.stelle ? karte.querySelector(ziel.stelle) : null;
      this._hilfeZiel = null;
      this._wiederfinden = null;
      this._anspringen(stelle || karte);
    }
  };
