/**
 * Werte der Karte „Heizkreise und Warmwasser“ wählen: „+ Wert“, Kacheln und Zeilen entfernen und zurückholen.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; `kreiskacheln.js` bindet ihn ein. Marken, Liste „Entfernt“ und
 * Fenster kommen aus `statuswahl.js`, die Rechnung aus `statusplatz.js`.
 */

import { STATUS_WAHL_ANLAGEN, STATUS_WAHL_MAX, statusAuswahl, wahlLesen, wahlUmschalten, wertKennung } from "../statusplatz.js";
import { KEIN_WERT } from "./werte.js";

const HEIZEN = "heizkreise";
const WASSER = "warmwasser";

/** Kennung der Kachel eines Speichers; ohne Fühler steht die Ladetaste für ihn. */
export function speicherKennung(speicher) {
  return `speicher:${speicher.ist || speicher.taste.entity}`;
}

export const KreiswahlMixin = (Basis) =>
  class extends Basis {
    _kreisWahl(anlage) {
      return (this._einstellungen().kreis_wahl || {})[anlage.id];
    }

    _kreisEntfernt(anlage, kennung) {
      return wahlLesen(this._kreisWahl(anlage)).weg.has(kennung);
    }

    /** Ab Werk: je Heizkreis und Speicher eine Kachel, je Warmwasserwert, der sonst nirgends steht, eine Zeile. */
    _kreisStandardzeilen(anlage, imBild) {
      const speicher = this._warmwasserSpeicher(anlage);
      const kreise = (anlage.heizkreise || []).map((kreis) => ({
        kennung: `kreis:${kreis.entity}`, gruppe: "kachel", bereich: HEIZEN, entity: kreis.entity, titel: "", teil: kreis.titel,
        symbol: "mdi:radiator", standard: true, quelle: kreis,
      }));
      const wasser = speicher.map((eintrag) => ({
        kennung: speicherKennung(eintrag), gruppe: "kachel", bereich: WASSER, entity: eintrag.ist, titel: "Warmwasser", teil: eintrag.anlagenteil,
        symbol: "mdi:water-boiler", standard: true, quelle: eintrag,
      }));
      const orte = this._kreisOrte(anlage, imBild, speicher);
      // Von den Zirkulationsprogrammen steht nur das geltende da; ohne bekannte Steuerungsart beide.
      const gilt = (e) => !e.wirkung || !this._zustand(e.wirkung.entity) || this._gilt(e);
      const zeilen = (anlage.warmwasser || []).filter(gilt).map((eintrag) => ({
        kennung: `wasser:${eintrag.entity}`, gruppe: "wasser", bereich: WASSER, entity: eintrag.entity, titel: eintrag.titel, teil: eintrag.anlagenteil,
        symbol: "mdi:water-boiler", standard: !orte.has(eintrag.entity), ort: orte.get(eintrag.entity), quelle: eintrag,
      }));
      return [...kreise, ...wasser, ...zeilen];
    }

    /** Warmwasserwerte, die Schaubild oder Kachel schon zeigen, je mit ihrem Ort; das Programm steht als Ladezeit auf der Kachel. */
    _kreisOrte(anlage, imBild, speicher) {
      const orte = new Map([...imBild].map((entity) => [entity, this._t("im Schaubild")]));
      speicher.forEach((eintrag) => {
        const name = [this._t("Warmwasser"), eintrag.anlagenteil].filter(Boolean).join(" · ");
        const ort = this._kreisEntfernt(anlage, speicherKennung(eintrag)) ? "" : this._tMit("auf der Kachel „{name}“", { name });
        const gezeigt = [eintrag.ist, this._ladezeile(eintrag) && eintrag.programm].filter(Boolean);
        gezeigt.forEach((entity) => orte.set(entity, ort || orte.get(entity) || ""));
      });
      return orte;
    }

    /** Werte anderer Karten: `passt` steht im Fenster oben, das sind Vorlauf und Warmwasser-Sollwert. */
    _kreisFremdwerte(anlage, belegt) {
      const { heizkreise = [], warmwasser, warmwasser_weitere: weitere = [] } = anlage.steuerung || {};
      const eigene = [
        ...heizkreise.map((kreis) => ({ entity: kreis.vorlauf, titel: `${this._t("Vorlauf")} · ${kreis.titel}`, symbol: "mdi:thermometer-water" })),
        ...[warmwasser, ...weitere].filter(Boolean).map((speicher) => ({
          entity: speicher.soll, titel: [this._t("Warmwasser"), speicher.anlagenteil, this._t("Sollwert")].filter(Boolean).join(" · "), symbol: "mdi:water-boiler",
        })),
      ].map((wert) => ({ ...wert, passt: true }));
      const uebrige = this._imBlickWerte(anlage);
      const schon = new Set([...belegt, ...eigene.map((wert) => wert.entity), ...uebrige.map((wert) => wert.entity)]);
      // Eine Taste hat keinen Wert, den eine Zeile zeigen könnte.
      return [...eigene, ...uebrige, ...this._statusKennwerte(anlage, schon)]
        .filter((wert) => wert.entity && !wert.entity.startsWith("button.") && !belegt.has(wert.entity) && belegt.add(wert.entity))
        .map((wert) => ({ ...wert, gruppe: "wert", kennung: wertKennung(wert.entity), standard: false }));
    }

    /** Alle Kacheln, Zeilen und wählbaren Werte einer Anlage und was davon zu sehen ist. */
    _kreisAuswahl(anlage, imBild = this._statusImBild(anlage)) {
      const wahl = this._kreisWahl(anlage);
      const zeilen = this._kreisStandardzeilen(anlage, imBild);
      // Fremde Werte zählen nur mit, wenn einer gewählt ist oder das Fenster sie anbietet.
      if (this._anordnen || (wahl || []).some((kennung) => kennung.startsWith("wert:"))) {
        zeilen.push(...this._kreisFremdwerte(anlage, new Set(zeilen.map((zeile) => zeile.entity))));
      }
      return { zeilen, imBild, ...statusAuswahl(zeilen, wahl) };
    }

    _kreisUmschalten(anlage, kennung, imBild) {
      const { zeilen } = this._kreisAuswahl(anlage, imBild);
      const neu = wahlUmschalten(zeilen, this._kreisWahl(anlage), false, kennung);
      if (neu.length > STATUS_WAHL_MAX) {
        this._melden(this._tMit("Diese Karte merkt sich höchstens {max} Änderungen.", { max: STATUS_WAHL_MAX }));
        return;
      }
      this._kreisWahlSetzen(anlage, neu);
    }

    /** Die Abweichungen einer Anlage speichern; eine leere Liste ist der Standard. */
    _kreisWahlSetzen(anlage, liste) {
      const wahl = Object.entries(this._einstellungen().kreis_wahl || {}).filter(([id]) => id !== anlage.id);
      if (liste.length) wahl.push([anlage.id, liste]);
      this._einstellungSetzen({ kreis_wahl: Object.fromEntries(wahl.slice(-STATUS_WAHL_ANLAGEN)) }, "Die Auswahl für die Übersicht konnte nicht gespeichert werden.");
    }

    _kreisEigen(anlage) {
      return (this._kreisWahl(anlage) || []).length > 0;
    }

    /** In der Anordnung im Kopf der Karte: „Angepasst“ und „+ Wert“. */
    _kreisKopf(anlage, karte, titel, bereiche, imBild) {
      const plus = this._plusTaste("+ Wert", "Wert hinzufügen", () => this._kreisFenster(anlage, titel, bereiche, imBild));
      plus.dataset.plus = `kreis|${anlage.id}`;
      this._kopfMarken(karte, plus, this._kreisEigen(anlage));
    }

    /** Am Fuß der Karte, was der Nutzer aus ihr herausgenommen hat. */
    _kreisEntferntListe(anlage, zeilen, imBild) {
      return this._entferntListe(zeilen, `kreis|${anlage.id}|`, (kennung) => {
        // Eine Zeile kehrt unter „Weitere Werte“ zurück; zugeklappt wäre sie nicht zu sehen.
        if (kennung.startsWith("wasser:")) this._weitereWerteOffen.add(anlage.id);
        this._tastaturFokus = `[data-kreis="${anlage.id}|${kennung}"] .reiter-griff`;
        this._kreisUmschalten(anlage, kennung, imBild);
      });
    }

    /** In der Anordnung steht eine Kachel oder Zeile gesperrt im Rahmen mit „Entfernen“, sonst bleibt sie, wie sie ist. */
    _kreisRahmen(anlage, zeile, inhalt, auswahl) {
      if (!this._anordnen) return inhalt;
      const dazu = auswahl.hinzugefuegt.has(zeile.kennung);
      inhalt.setAttribute("inert", "");
      const rahmen = this._schieberahmen(inhalt, {
        entfernen: () => {
          this._tastaturFokus = dazu ? `[data-plus="kreis|${anlage.id}"]` : `[data-zurueck="kreis|${anlage.id}|${zeile.kennung}"]`;
          this._kreisUmschalten(anlage, zeile.kennung, auswahl.imBild);
        },
      });
      if (dazu) this._alsHinzugefuegt(rahmen, inhalt.querySelector(".titel"));
      rahmen.classList.add("kreis-eintrag");
      if (zeile.gruppe !== "kachel") rahmen.classList.add("status-eintrag");
      rahmen.dataset.kreis = `${anlage.id}|${zeile.kennung}`;
      rahmen.setAttribute("role", "group");
      rahmen.setAttribute("aria-label", this._kreisName(zeile));
      return rahmen;
    }

    _kreisName(zeile) {
      return [this._t(zeile.titel), zeile.teil].filter(Boolean).join(" · ");
    }

    _kreisWert(zeile) {
      if (!String(zeile.entity).startsWith("climate.")) return zeile.entity ? this._text(zeile.entity) : KEIN_WERT;
      const ist = ((this._zustand(zeile.entity) || {}).attributes || {}).current_temperature;
      return ist === undefined || ist === null ? KEIN_WERT : `${this._kachelgrad(ist)}\u202f${this._gradEinheit()}`;
    }

    _kreisFenster(anlage, titel, bereiche, imBild) {
      const { zeilen } = this._kreisAuswahl(anlage, imBild);
      const zeile = (z) => [this._wahlzeile(this._kreisName(z), z.ort, this._kreisWert(z)), z.kennung];
      const passt = (z) => (z.bereich ? bereiche.includes(z.bereich) : z.passt);
      this._wahlfenster({
        titel,
        ort: anlage.name,
        hinweis: "Antippen fügt hinzu oder nimmt heraus.",
        gruppen: this._wahlgruppen(zeilen.filter(passt).map(zeile), zeilen.filter((z) => z.gruppe === "wert" && !z.passt).map(zeile)),
        gewaehlt: (kennung) => this._kreisAuswahl(anlage, imBild).gezeigt.has(kennung),
        umschalten: (kennung) => this._kreisUmschalten(anlage, kennung, imBild),
        standard: { eigen: () => this._kreisEigen(anlage), tun: () => this._kreisWahlSetzen(anlage, []) },
      });
    }
  };
