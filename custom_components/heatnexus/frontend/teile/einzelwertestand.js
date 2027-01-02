/**
 * Einzelne Fach- und Herstellerparameter: Liste holen, Adresse prüfen und den Entwurf gegen den Umfang rechnen.
 * Mixin von `heatnexus-panel.js`; gezeichnet wird in `einzelwerte.js`.
 */

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

export const EINZELWERTE = "einzelwerte";
const LISTE = "heatnexus/einstellungen/werte";
const PRUEFEN = "heatnexus/einstellungen/werte/pruefen";

const EBENEN = ["service", "oem"];

export const LAEUFT = "laeuft";
export const FEHLT = "fehlt";
const DA = "da";
const T_STUMM = t("Keine Antwort");
// Vorübergehend: Der Entwurf bleibt, ein neuer Versuch genügt.
const LAGEFEHLER = {
  liest_ein: t("Die Steuerung wird gerade eingelesen."),
  nicht_geladen: t("Die Steuerung ist gerade nicht verbunden."),
};

const schluesselVon = (...teile) => teile.join("|");
const enthaelt = ({ ebenen, aktiv }, ebene) => aktiv && ebenen.includes(ebene);

/** Ob ein Wert mit dem Umfang im Entwurf ohnehin da ist; von Hand Abgeschaltetes schaltet nur ein Haken ein. */
export function imUmfang(wert, { ist, soll }) {
  const an = wert.zustand === "an";
  if (an && wert.grundbestand) return true;
  return wert.vorhanden !== false && enthaelt(soll, wert.ebene) && (an || (!wert.von_hand_aus && !enthaelt(ist, wert.ebene)));
}

/** Ob ein Wert ohne eigenen Haken nach dem Speichern an ist. */
function vorgabe(wert, { ist, soll }) {
  if (wert.zustand !== "an") return wert.zustand === "wartet";
  if (ist.ebenen.includes(wert.ebene) && !soll.ebenen.includes(wert.ebene)) return wert.gemerkt || wert.grundbestand;
  return enthaelt(ist, wert.ebene) && !enthaelt(soll, wert.ebene) ? wert.bleibt : true;
}

export const angehakt = (wert, lage, wahl) => imUmfang(wert, lage) || (wahl[wert.oid] ?? vorgabe(wert, lage));

export const EinzelwerteStandMixin = (Basis) =>
  class extends Basis {
    // --- Liste -----------------------------------------------------------------

    /** Die geholte Liste einer Steuerung: `daten`, `jeOid`, `fehler`. */
    _ewStand(eintrag, adresse) {
      const { werte } = this._es;
      const schluessel = schluesselVon(eintrag, adresse);
      if (!werte.has(schluessel)) werte.set(schluessel, { daten: null, jeOid: new Map(), fehler: "", laedt: false, fuer: null });
      return werte.get(schluessel);
    }

    /** Die Liste holen, einmal je gelesenem Stand der Einstellungen; bis dahin bleibt die alte stehen. */
    async _ewLaden(eintrag, adresse) {
      const es = this._es;
      const stand = this._ewStand(eintrag, adresse);
      if (stand.laedt || stand.fuer === es.eintraege || this._ewGesperrt(eintrag, adresse)) return;
      const fuer = es.eintraege;
      stand.laedt = true;
      let daten = null;
      let fehler = "";
      try {
        daten = await this._hass.callWS({ type: LISTE, entry_id: eintrag, adresse });
      } catch (err) {
        console.warn("HeatNexus: Einzelne Werte konnten nicht geladen werden", err);
        fehler = LAGEFEHLER[err && err.code] || t("Die Werte konnten nicht geladen werden.");
      }
      if (this._es !== es) return;
      const gleich = !fehler && !stand.fehler && this._inhaltGleich(daten, stand.daten);
      Object.assign(stand, { laedt: false, fuer, fehler });
      if (daten && !gleich) {
        stand.daten = daten;
        stand.jeOid = new Map(daten.geraete.flatMap(({ werte }) => werte.map((wert) => [wert.oid, wert])));
        this._ewBereinigen(eintrag, adresse);
      }
      if (gleich || !es.ziel || !es.ziel.unterseite) this._esStellen();
      else this._esNeuZeichnen();
    }

    /** Beim Einlesen und Neuladen antwortet der Server nicht zu einzelnen Werten. */
    _ewGesperrt(eintrag, adresse) {
      const { steuerungen = [] } = (this._es.eintraege || []).find((e) => e.entry_id === eintrag) || {};
      return Boolean(this._es.wartetBis) || steuerungen.some((s) => s.adresse === adresse && s.zustand === "liest_ein");
    }

    // --- Entwurf ---------------------------------------------------------------

    /** Der gespeicherte Umfang (`ist`) und der im Entwurf (`soll`), je mit Ebenen und „sofort aktivieren“. */
    _ewLage(eintrag, adresse) {
      const felder = new Map(this._esFelder(eintrag, adresse).map((feld) => [feld.kennung, feld]));
      const zugriff = (kennung) => felder.has(kennung) && this._esZugriff(eintrag, adresse, felder.get(kennung));
      const gespeichert = (kennung) => (felder.get(kennung) || {}).wert;
      const entworfen = (kennung) => (zugriff(kennung) || { wert: () => undefined }).wert();
      const einzeln = (lesen) => ({ ebenen: EBENEN.filter((ebene) => (lesen("levels") || []).includes(ebene)), aktiv: Boolean(lesen("enable_advanced")) });
      const geaendert = ["levels", "enable_advanced"].some((kennung) => zugriff(kennung) && zugriff(kennung).geaendert());
      // „Individuell“ ist keine Stufe; dann gelten die Felder unter „Erweitert“.
      const { stufen = {} } = felder.get("umfang") || {};
      return {
        ist: stufen[gespeichert("umfang")] || einzeln(gespeichert),
        soll: (!geaendert && stufen[entworfen("umfang")]) || einzeln(entworfen),
      };
    }

    _ewWahl(eintrag, adresse) {
      const feld = this._esFelder(eintrag, adresse).find(({ art }) => art === EINZELWERTE);
      return feld ? this._esZugriff(eintrag, adresse, feld).wert() : {};
    }

    /** Die Haken, die nach dem Speichern etwas ändern; was der Umfang im Entwurf schon bewirkt, zählt nicht. */
    _ewWirksam({ eintrag, adresse, wert: wahl }) {
      const { jeOid } = this._ewStand(eintrag, adresse);
      const lage = this._ewLage(eintrag, adresse);
      return Object.fromEntries(
        Object.entries(wahl).filter(([oid, an]) => {
          const wert = jeOid.get(oid);
          return !wert || (!imUmfang(wert, lage) && an !== vorgabe(wert, lage));
        })
      );
    }

    /** Wirkungslose Haken streichen. Solange der Umfang geändert ist, bleiben sie: Er kann zurückgestellt werden. */
    _ewBereinigen(eintrag, adresse) {
      const { ist, soll } = this._ewLage(eintrag, adresse);
      if (!this._inhaltGleich(ist, soll)) return;
      const { entwurf } = this._es;
      [...entwurf].forEach(([schluessel, offen]) => {
        if (offen.feld.art !== EINZELWERTE || offen.eintrag !== eintrag || offen.adresse !== adresse) return;
        const wert = this._ewWirksam(offen);
        if (Object.keys(wert).length) entwurf.set(schluessel, { ...offen, wert });
        else entwurf.delete(schluessel);
      });
    }

    _ewSetzen(eintrag, adresse, oid, an) {
      const feld = this._esFelder(eintrag, adresse).find(({ art }) => art === EINZELWERTE);
      const wert = this._ewStand(eintrag, adresse).jeOid.get(oid);
      if (!feld) return;
      const zugriff = this._esZugriff(eintrag, adresse, feld);
      const wahl = { ...zugriff.wert() };
      // Nach einem Seitenwechsel kann das Ergebnis einer Prüfung vor der Liste da sein.
      if (wert && an === vorgabe(wert, this._ewLage(eintrag, adresse))) delete wahl[oid];
      else wahl[oid] = an;
      zugriff.setzen(wahl);
    }

    /** Ein Tipp auf den Haken. Einen Wert, den noch keine Erkennung gesehen hat, fragt HeatNexus zuerst an der Anlage ab. */
    _ewTippen(eintrag, adresse, wert, an) {
      const { geprueft } = this._es;
      const schluessel = schluesselVon(eintrag, adresse, wert.oid);
      if (geprueft.get(schluessel) === LAEUFT) this._esStellen();
      else if (an && wert.vorhanden === null && geprueft.get(schluessel) !== DA) this._ewPruefen(eintrag, adresse, wert.oid);
      else this._ewSetzen(eintrag, adresse, wert.oid, an);
    }

    async _ewPruefen(eintrag, adresse, oid) {
      const es = this._es;
      const schluessel = schluesselVon(eintrag, adresse, oid);
      es.geprueft.set(schluessel, LAEUFT);
      this._esStellen();
      let ergebnis = T_STUMM;
      try {
        const { vorhanden } = await this._hass.callWS({ type: PRUEFEN, entry_id: eintrag, adresse, oid });
        if (vorhanden !== null) ergebnis = vorhanden ? DA : FEHLT;
      } catch (err) {
        console.warn("HeatNexus: Wert konnte nicht geprüft werden", err);
        ergebnis = LAGEFEHLER[err && err.code] || T_STUMM;
      }
      // Nach „Verwerfen“ gehört die Antwort zu keinem Haken mehr.
      if (this._es !== es || es.geprueft.get(schluessel) !== LAEUFT) return;
      es.geprueft.set(schluessel, ergebnis);
      if (ergebnis === DA) this._ewSetzen(eintrag, adresse, oid, true);
      this._ewNachladen();
      this._esStellen();
    }

    /** Laufende Prüfungen vergessen; was schon feststeht, bleibt bekannt. */
    _ewPruefungenVerwerfen() {
      const { geprueft } = this._es;
      [...geprueft].forEach(([schluessel, stand]) => stand === LAEUFT && geprueft.delete(schluessel));
    }

    /** Nach einem Seitenwechsel die Prüfungen neu stellen, deren Antwort das alte Element nicht mehr bekam. */
    _ewFortsetzen() {
      [...this._es.geprueft].forEach(([schluessel, stand]) => {
        if (stand === LAEUFT) this._ewPruefen(...schluessel.split("|"));
      });
    }

    /** `LAEUFT`, `FEHLT`, ein Text zum Anzeigen oder leer. */
    _ewPruefstand(eintrag, adresse, oid) {
      const stand = this._es.geprueft.get(schluesselVon(eintrag, adresse, oid));
      return stand === DA ? "" : stand || "";
    }

    // --- Speichern -------------------------------------------------------------

    /** Was neu angehakte Werte im Entwurf am InfoWIN Touch kosten, in Abfragen je Durchlauf. */
    _ewKosten() {
      return [...this._es.entwurf.values()]
        .filter(({ feld }) => feld.art === EINZELWERTE)
        .flatMap((offen) => {
          const { daten, jeOid } = this._ewStand(offen.eintrag, offen.adresse);
          if (!daten || !daten.touch) return [];
          return Object.entries(this._ewWirksam(offen)).map(([oid, an]) => (an && (jeOid.get(oid) || {}).kosten) || 0);
        })
        .reduce((summe, kosten) => summe + kosten, 0);
    }

    /** Das Gespeicherte in die geholte Liste eintragen, damit bis zum Nachladen kein Haken zurückspringt. */
    _ewGespeichert(eintrag, adresse, gesendet) {
      const lage = this._ewLage(eintrag, adresse);
      this._ewStand(eintrag, adresse).jeOid.forEach((wert) => {
        const an = angehakt(wert, lage, gesendet);
        if (an === (wert.zustand === "an" || wert.zustand === "wartet")) return;
        const ohneEntitaet = wert.zustand === "ohne" || wert.zustand === "wartet";
        if (ohneEntitaet) wert.zustand = an ? "wartet" : "ohne";
        else wert.zustand = an ? "an" : "aus";
        Object.assign(wert, { gemerkt: an, bleibt: an, von_hand_aus: !ohneEntitaet && gesendet[wert.oid] === false });
      });
    }

    /** Fehler, die nur einzelne Werte betreffen; `true` heißt: gemeldet, das Speichern bleibt möglich. */
    _ewAblehnen({ code, message: stelle }) {
      if (LAGEFEHLER[code]) {
        this._melden(LAGEFEHLER[code]);
        return true;
      }
      const { entwurf } = this._es;
      const treffer = [...entwurf].find(([, { feld, wert }]) => feld.art === EINZELWERTE && stelle in wert);
      if (code !== "wert_unbekannt" || !treffer) return false;
      const [schluessel, offen] = treffer;
      const { [stelle]: _, ...wert } = offen.wert;
      if (Object.keys(wert).length) entwurf.set(schluessel, { ...offen, wert });
      else entwurf.delete(schluessel);
      const stand = this._ewStand(offen.eintrag, offen.adresse);
      this._melden(this._tRoh("„{name}“ ist nicht mehr wählbar.", { name: (stand.jeOid.get(stelle) || { name: stelle }).name }));
      stand.fuer = null;
      this._ewNachladen();
      this._esPruefenPlanen();
      return true;
    }

    /** Die offene Unterseite und jede Steuerung mit offenen Haken holen ihre Liste neu; die Speicherleiste rechnet damit. */
    _ewNachladen() {
      const { ziel, entwurf } = this._es;
      const steuerung = ziel && ziel.unterseite && this._ewSteuerung(ziel);
      if (steuerung) this._ewLaden(ziel.eintrag, steuerung.adresse);
      entwurf.forEach(({ feld, eintrag, adresse }) => feld.art === EINZELWERTE && this._ewLaden(eintrag, adresse));
    }

    _ewSteuerung({ eintrag, stelle }) {
      const { steuerungen = [] } = (this._es.eintraege || []).find((e) => e.entry_id === eintrag) || {};
      return steuerungen[stelle] || null;
    }
  };
