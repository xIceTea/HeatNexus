/**
 * Seite „Einstellungen“, Unterseite „Einzelne Werte“: Fach- und Herstellerparameter suchen und anhaken.
 * Mixin von `heatnexus-panel.js`; Liste, Prüfung und Entwurf stehen in `einzelwertestand.js`.
 */

import { knoten, roh } from "./einstellungsfelder.js";
import { angehakt, EINZELWERTE, FEHLT, imUmfang, LAEUFT } from "./einzelwertestand.js";
import { filtern } from "./hilfe.js";

// Kennzeichnet Tabellentexte für das Wörterbuch; übersetzt wird erst bei der Anzeige.
const t = (text) => text;

const EBENEN = [
  ["service", t("Fachparameter")],
  ["oem", t("Herstellerparameter")],
];

/** Gruppe und Nummer aus der Adresse, wie sie in Anleitungen und Foren steht: „41/60“. */
const kurzadresse = (oid) => oid.split("/").slice(4, 6).join("/");

export const EinzelwerteMixin = (Basis) =>
  class extends Basis {
    /** Die Zeile unter „Umfang der Werte“ mit der Anzahl; beim Einlesen ist sie gesperrt. */
    _ewZeile(feld, zugriff, ziel) {
      const unterseite = { ...ziel, unterseite: EINZELWERTE };
      const zeile = knoten("button", "es-zeile es-weiter es-einzelwerte");
      const punkt = this._esPunkt();
      const name = knoten("span", "es-name");
      const anzahl = knoten("span", "es-kurz");
      zeile.type = "button";
      zeile.dataset.feld = this._esZielSchluessel(unterseite);
      name.append(punkt, roh("span", "", feld.name), ...this._neuWort(feld));
      zeile.append(name, anzahl, this._symbolKnoten("mdi:chevron-right"));
      zeile.addEventListener("click", () => {
        if (zeile.disabled) return;
        this._es.suche = "";
        this._esBlaettern(unterseite);
      });
      this._esBinden(() => {
        punkt.hidden = !zugriff.geaendert();
        zeile.disabled = feld.stand.anzahl === null || this._ewGesperrt(ziel.eintrag, zugriff.adresse);
        anzahl.textContent = feld.stand.anzahl === null ? "–" : String(this._ewAnzahl(feld, ziel.eintrag, zugriff.adresse));
      });
      return zeile;
    }

    /** Wie viele Werte nach dem Speichern über den Umfang hinaus an sind; ohne aktuelle Liste aus der Anzahl des Servers. */
    _ewAnzahl(feld, eintrag, adresse) {
      const { jeOid, fuer } = this._ewStand(eintrag, adresse);
      const wahl = this._ewWahl(eintrag, adresse);
      if (fuer === this._es.eintraege && jeOid.size) {
        const lage = this._ewLage(eintrag, adresse);
        return [...jeOid.values()].filter((wert) => !imUmfang(wert, lage) && angehakt(wert, lage, wahl)).length;
      }
      return Object.values(this._ewWirksam({ eintrag, adresse, wert: wahl })).reduce((summe, an) => summe + (an ? 1 : -1), feld.stand.anzahl);
    }

    /** Das Feld der offenen Unterseite; `null`, wenn es an dieser Steuerung gerade keines gibt. */
    _ewFeld(ziel) {
      const steuerung = this._ewSteuerung(ziel);
      return (steuerung && steuerung.felder.find(({ art }) => art === EINZELWERTE)) || null;
    }

    /** Der Inhalt der Unterseite: Suche, darunter Treffer oder „Ausgewählt“ und die Geräte. */
    _ewInhalt(ziel) {
      const es = this._es;
      const { eintrag } = ziel;
      const { adresse } = this._ewSteuerung(ziel);
      const stand = this._ewStand(eintrag, adresse);
      this._ewLaden(eintrag, adresse);
      if (!stand.daten) {
        if (!stand.fehler || stand.laedt) return [this._esLaeuft(this._t("Werte werden geladen …"))];
        const nochmal = () => {
          stand.fuer = null;
          this._esNeuZeichnen();
        };
        return [this._esFehlschlag(this._t(stand.fehler), nochmal)];
      }
      const { huelle, feld: suche } = this._suchfeld();
      const inhalt = knoten("div", "es-einzelliste");
      const leer = knoten("p", "hilfe-leer");
      const geraete = this._ewGeraete(stand.daten);
      let zeilen = [];
      const stellen = () => {
        const angaben = [this._ewLage(eintrag, adresse), this._ewWahl(eintrag, adresse), this._ewGesperrt(eintrag, adresse)];
        zeilen.forEach((zeile) => zeile(...angaben));
      };
      const bauen = (eintraege, art) =>
        eintraege.map((eintragZeile) => {
          const { zeile, stellen: zeileStellen } = this._ewHakenzeile(eintrag, adresse, eintragZeile, art);
          zeilen.push(zeileStellen);
          return zeile;
        });
      const zeichnen = () => {
        zeilen = [];
        const wort = (es.suche || "").trim();
        const karten = wort ? this._ewTreffer(geraete, wort, bauen) : this._ewUebersicht(eintrag, adresse, geraete, bauen, stellen);
        inhalt.replaceChildren(...karten);
        leer.textContent = karten.length ? "" : this._t("Keine Treffer");
        stellen();
      };
      leer.setAttribute("role", "status");
      suche.dataset.feld = "suche";
      suche.value = es.suche || "";
      const suchen = (text) => {
        es.suche = text;
        zeichnen();
      };
      suche.addEventListener("input", () => suchen(suche.value));
      suche.addEventListener("keydown", (ereignis) => {
        if (ereignis.key !== "Escape" || !suche.value) return;
        // Sonst führte dieselbe Taste zugleich zurück zu „Werte“.
        ereignis.preventDefault();
        suche.value = "";
        suchen("");
      });
      zeichnen();
      this._esBinden(stellen);
      return [huelle, inhalt, leer];
    }

    /** Je Gerät die Werte nach Ebene und Name, mit dem Text für die Suche. */
    _ewGeraete({ geraete }) {
      const sprache = (this._hass && this._hass.language) || undefined;
      const rang = ({ ebene }) => EBENEN.findIndex(([schluessel]) => schluessel === ebene);
      return geraete.map(({ name, werte }) => ({
        name,
        eintraege: [...werte]
          .sort((a, b) => rang(a) - rang(b) || a.name.localeCompare(b.name, sprache))
          .map((wert) => ({ wert, geraet: name, titel: [wert.name, kurzadresse(wert.oid), wert.bereich, name].filter(Boolean).join(" ") })),
      }));
    }

    _ewTreffer(geraete, wort, bauen) {
      return geraete.flatMap(({ name, eintraege }) => {
        const treffer = filtern(eintraege, wort);
        return treffer.length ? [this._ewKarte(roh("span", "", name), this._ewEbenen(treffer, bauen))] : [];
      });
    }

    /** Was über den Umfang hinaus gewählt ist, darunter die Geräte. Neue Haken rücken erst beim nächsten Zeichnen nach oben. */
    _ewUebersicht(eintrag, adresse, geraete, bauen, stellen) {
      const lage = this._ewLage(eintrag, adresse);
      const wahl = this._ewWahl(eintrag, adresse);
      const gewaehlt = geraete.flatMap(({ eintraege }) => eintraege).filter(({ wert }) => !imUmfang(wert, lage) && (wert.oid in wahl || angehakt(wert, lage, wahl)));
      const oben = gewaehlt.length ? [this._ewKarte(knoten("span", "", this._t("Ausgewählt")), bauen(gewaehlt, "oben"))] : [];
      const liste = this._esListenkarte(geraete.map((geraet, stelle) => this._ewGeraet(geraet, `${EINZELWERTE}|${eintrag}|${adresse}|${stelle}`, bauen, stellen)));
      return [...oben, liste];
    }

    _ewKarte(titel, zeilen) {
      const karte = knoten("section", "karte es-karte");
      const kopf = knoten("div", "es-kartenkopf");
      const h3 = knoten("h3");
      h3.appendChild(titel);
      kopf.appendChild(h3);
      karte.append(kopf, ...zeilen);
      return karte;
    }

    /** Ein Gerät zum Aufklappen; seine Zeilen entstehen erst dann, ein Kessel hat über 400. */
    _ewGeraet({ name, eintraege }, schluessel, bauen, stellen) {
      const geraet = knoten("details", "es-geraet");
      const kopf = knoten("summary", "es-listenzeile");
      kopf.dataset.feld = schluessel;
      kopf.append(roh("span", "es-name", name), knoten("span", "es-kurz", String(eintraege.length)), this._symbolKnoten("mdi:chevron-down", "pfeil"));
      const liste = knoten("div", "es-haken");
      const fuellen = () => {
        if (!geraet.open || liste.children.length) return;
        liste.append(...this._ewEbenen(eintraege, bauen));
        stellen();
      };
      geraet.append(kopf, liste);
      this._esAufklappen(geraet, schluessel);
      geraet.addEventListener("toggle", fuellen);
      fuellen();
      return geraet;
    }

    _ewEbenen(eintraege, bauen) {
      return EBENEN.flatMap(([ebene, titel]) => {
        const zeilen = bauen(eintraege.filter(({ wert }) => wert.ebene === ebene), "liste");
        return zeilen.length ? [knoten("div", "es-gruppe", this._t(titel)), ...zeilen] : [];
      });
    }

    /** Eine Zeile mit Haken, Name und Adresse; „oben“ nennt zusätzlich Gerät und Ebene. */
    _ewHakenzeile(eintrag, adresse, { wert, geraet }, art) {
      const { oid } = wert;
      const ebene = this._t(EBENEN.find(([schluessel]) => schluessel === wert.ebene)[1]);
      const zeile = knoten("label", "es-hakenzeile");
      const haken = document.createElement("input");
      const punkt = this._esPunkt();
      const name = knoten("span");
      const hinweis = knoten("div", "es-unter");
      const text = knoten("span", "es-text");
      haken.type = "checkbox";
      haken.dataset.feld = `${EINZELWERTE}|${art}|${oid}`;
      haken.setAttribute("aria-label", [wert.name, geraet, ebene, kurzadresse(oid)].join(", "));
      hinweis.id = `es-einzelwert-${art}-${oid}`;
      hinweis.setAttribute("aria-live", "polite");
      haken.setAttribute("aria-describedby", hinweis.id);
      haken.addEventListener("change", () => this._ewTippen(eintrag, adresse, wert, haken.checked));
      name.append(punkt, roh("span", "", wert.name));
      text.append(name, ...(art === "oben" ? [roh("div", "es-unter", `${geraet}, ${ebene}`)] : []), hinweis);
      zeile.append(haken, text, roh("span", "es-adresse", kurzadresse(oid)));
      const stellen = (lage, wahl, gesperrt) => {
        const enthalten = imUmfang(wert, lage);
        const an = angehakt(wert, lage, wahl);
        const stand = an ? "" : wert.vorhanden === false ? FEHLT : this._ewPruefstand(eintrag, adresse, oid);
        haken.checked = an;
        haken.disabled = enthalten || stand === FEHLT || gesperrt;
        haken.setAttribute("aria-busy", String(stand === LAEUFT));
        zeile.classList.toggle("leise", stand === FEHLT);
        punkt.hidden = enthalten || !(oid in wahl);
        if (enthalten) hinweis.textContent = this._t("Im Umfang");
        else hinweis.textContent = this._t({ [LAEUFT]: t("Wird geprüft …"), [FEHLT]: t("Nicht vorhanden") }[stand] || stand);
      };
      return { zeile, stellen };
    }
  };
