/**
 * Werte des Systemstatus wählen: „+ Wert“, die Marken „Angepasst“ und „Hinzugefügt“ und die Liste „Entfernt“.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; `befundblick.js` bindet ihn ein, weil „Im Blick“ dieselben Werte
 * anbietet. Welche Zeile ab Werk wo steht, entscheidet `statusplatz.js`.
 */

import {
  STATUS_WAHL_ANLAGEN,
  STATUS_WAHL_MAX,
  andererPlatz,
  bestandWahl,
  hatWert,
  statusAuswahl,
  wahlUmschalten,
  wertKennung,
  zeilenKennung,
} from "../statusplatz.js";

const NICHT_GESPEICHERT = "Die Auswahl für den Systemstatus konnte nicht gespeichert werden.";
const IN_DER_WARTUNG = ["pflege", "brennstoff"];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const StatuswahlMixin = (Basis) =>
  class extends Basis {
    /** Alle Zeilen, die die Anlage für den Systemstatus liefern, noch ohne ihren Platz. */
    _statusRohzeilen(anlage) {
      const erzeuger = anlage.erzeuger || [];
      const bloecke = erzeuger.flatMap((block) =>
        [...(block.kopf || []), ...(block.zeilen || [])].map((e) => ({ ...e, gruppe: "block", kennung: zeilenKennung(e), teil: block.name }))
      );
      const status = (anlage.status || []).map((e) => ({ ...e, gruppe: "status", kennung: zeilenKennung(e) }));
      const belegt = new Set([...this._statusWarmwasser(anlage), ...[...status, ...bloecke].map((e) => e.entity)]);
      const leitwerte = (anlage.kennwerte || [])
        .filter((e) => !belegt.has(e.entity))
        .map((e) => ({
          entity: e.entity, symbol: e.symbol, rolle: e.rolle, eintrag: e, gruppe: "leitwert", kennung: `leitwert:${e.entity}`,
          titel: [e.titel, e.untertitel].filter(Boolean).join(" · "),
        }));
      return [...status, ...bloecke, ...leitwerte];
    }

    /** Was die sichtbare Warmwasserkarte zeigt: ihre Zeilen und den Istwert jeder Speicherkachel, ohne Entferntes. */
    _statusWarmwasser(anlage) {
      if (this._uebersichtAusgeblendet(anlage, "warmwasser")) return [];
      const zeilen = this._kreisStandardzeilen(anlage, new Set());
      const { gezeigt } = statusAuswahl(zeilen, this._kreisWahl(anlage));
      return zeilen.filter((zeile) => gezeigt.has(zeile.kennung)).map((zeile) => zeile.entity);
    }

    /** Ob dieser Nutzer seinen Systemstatus schon vor den Plätzen ab Werk geordnet hat und deshalb alle Zeilen behält. */
    _statusBestand(anlage) {
      return this._einstellungen().status_bestand === true && !Array.isArray(this._statusWahl(anlage));
    }

    _statusWahl(anlage) {
      return (this._einstellungen().status_wahl || {})[anlage.id];
    }

    /** Die Zeilen der Wartung je Entität; sie nennen Gerät und Adresse einer Restlaufzeit und des Lagerraums. */
    _statusQuellen(anlage) {
      const wartung = anlage.wartung || {};
      return new Map([...(wartung.restlaufzeiten || []), ...(wartung.brennstoff || [])].map((zeile) => [zeile.entity, zeile]));
    }

    /** Ein Kennwert, wie `statusplatz.js` ihn vergleicht. */
    _statusKennwert(stelle) {
      return {
        kennung: this._befundKennung(stelle),
        geraet: stelle.abschnitt.kennung,
        art: stelle.b.art,
        leer: this._befundLeer(stelle.b),
        verborgen: this._imBlickVerborgen(stelle),
      };
    }

    /** Was dieser Nutzer außerhalb des Systemstatus sieht. Solange die Auswertung lädt, zeigt „Im Blick“ nichts. */
    _statusLage(anlage, zeilen) {
      const inKachel = zeilen.some((zeile) => ["pflege", "vorrat"].includes(zeile.rolle));
      const stellen = inKachel ? this._imBlickStellen(anlage) : [];
      const blick = stellen.length && !this._uebersichtAusgeblendet(anlage, "imblick") ? this._imBlickKennungen(anlage.id, stellen) : [];
      const erste = this._alleAnlagen() ? this._anlagen()[0] || {} : anlage;
      return {
        aussen: (this._alleAnlagen() && (this._daten || {}).aussentemperatur) || erste.aussentemperatur,
        quellen: this._statusQuellen(anlage),
        kennwerte: stellen.map((stelle) => this._statusKennwert(stelle)),
        blick: new Set(blick),
        stellen,
      };
    }

    /** Wo ein verlegter Wert steht, als Satzteil unter seinem Namen. */
    _statusOrtText(platz, stellen) {
      if (platz.ort === "fenster") {
        const stelle = stellen.find((s) => this._befundKennung(s) === platz.kachel);
        return this._tMit("im Fenster der Kachel „{name}“", { name: this._befundTitel(stelle.b) });
      }
      return this._t({ kopf: "in der Kopfzeile", bild: "im Schaubild" }[platz.ort]);
    }

    /** Werte aus Wartung und Kopfzeile, die keine Zeile des Systemstatus sind. */
    _statusFremdwerte(anlage, belegt) {
      const wartung = anlage.wartung || {};
      const mehrere = (anlage.erzeuger || []).length > 1;
      const listen = [wartung.zaehler, wartung.restlaufzeiten, wartung.brennstoff, wartung.weitere].flatMap((liste) => liste || []);
      const werte = listen.map((zeile) => ({
        entity: zeile.entity, titel: mehrere && zeile.teil ? `${zeile.titel} · ${zeile.teil}` : zeile.titel, symbol: "mdi:gauge", ort: this._t("im Reiter Wartung"),
      }));
      if (anlage.aussentemperatur) {
        werte.push({ entity: anlage.aussentemperatur, titel: "Außentemperatur", symbol: "mdi:thermometer", ort: this._t("in der Kopfzeile") });
      }
      const schon = new Set(belegt);
      return werte.filter((wert) => hatWert(wert.entity) && !schon.has(wert.entity) && schon.add(wert.entity));
    }

    /** Kennwerte mit eigener Entität und Ergebnis; auch sie lassen sich in den Systemstatus holen. */
    _statusKennwerte(anlage, belegt) {
      const stellen = this._befund === undefined ? [] : this._imBlickStellen(anlage);
      return stellen
        .filter((stelle) => stelle.b.entity && !belegt.has(stelle.b.entity) && !this._befundLeer(stelle.b))
        .map((stelle) => ({
          entity: stelle.b.entity,
          titel: this._imBlickName(stelle, stellen) || this._befundTitel(stelle.b),
          symbol: "mdi:chart-line",
          ort: this._imBlickOrt(stelle),
        }));
    }

    /**
     * Zeilen und Wahl des Systemstatus einer Anlage. Was das sichtbare Schaubild (`imBild`) oder ein anderer
     * Platz zeigt, steht ab Werk nicht hier; hinzugefügt erscheint es trotzdem.
     */
    _statusAuswahl(anlage, imBild = new Set()) {
      const roh = this._statusRohzeilen(anlage);
      const lage = this._statusLage(anlage, roh);
      const zeilen = roh.map((zeile) => {
        const platz = imBild.has(zeile.entity) ? { ort: "bild" } : andererPlatz(zeile, lage);
        const ort = platz ? this._statusOrtText(platz, lage.stellen) : "";
        return { ...zeile, standard: !platz, verlegt: Boolean(platz) && platz.ort !== "bild", ort };
      });
      const belegt = new Set(zeilen.map((zeile) => zeile.entity));
      const gewaehlt = this._statusWahl(anlage) || [];
      // Fremde Werte zählen nur mit, wenn einer gewählt ist oder das Fenster sie anbietet.
      if (this._anordnen || gewaehlt.some((kennung) => kennung.startsWith("wert:"))) {
        const fremde = this._statusFremdwerte(anlage, belegt);
        fremde.forEach((wert) => belegt.add(wert.entity));
        [...fremde, ...this._statusKennwerte(anlage, belegt)].forEach((wert) =>
          zeilen.push({ ...wert, gruppe: "wert", kennung: wertKennung(wert.entity), standard: false, verlegt: false })
        );
      }
      return { zeilen, imBild, ...statusAuswahl(zeilen, this._statusWahl(anlage), this._statusBestand(anlage)) };
    }

    /** Die verlegten Zeilen als Text; ändert er sich mit der Auswertung, baut `_imBlickAlle` die Seite neu. */
    _statusVerlegt(anlage) {
      const roh = this._statusRohzeilen(anlage);
      const lage = this._statusLage(anlage, roh);
      return roh.filter((zeile) => andererPlatz(zeile, lage)).map((zeile) => zeile.kennung).join(" ");
    }

    _statusUmschalten(anlage, kennung, imBild) {
      const { zeilen } = this._statusAuswahl(anlage, imBild);
      const neu = wahlUmschalten(zeilen, this._statusWahl(anlage), this._statusBestand(anlage), kennung);
      if (neu.length > STATUS_WAHL_MAX) {
        this._melden(this._tMit("Der Systemstatus merkt sich höchstens {max} Änderungen.", { max: STATUS_WAHL_MAX }));
        return;
      }
      this._statusWahlSetzen(anlage, neu.length || this._einstellungen().status_bestand === true ? neu : null);
    }

    /** Die Wahl einer Anlage speichern, mit `null` verwerfen. */
    _statusWahlSetzen(anlage, liste) {
      this._wahlSpeichern("status_wahl", anlage, liste, NICHT_GESPEICHERT);
    }

    /** Eine Wahl je Anlage unter `schluessel` ablegen; `null` verwirft sie, eine leere Liste bleibt eine Wahl. */
    _wahlSpeichern(schluessel, anlage, liste, fehltext) {
      const bisher = Object.entries(this._einstellungen()[schluessel] || {}).filter(([id]) => id !== anlage.id);
      const wahl = liste ? [...bisher, [anlage.id, liste]] : bisher;
      this._einstellungSetzen({ [schluessel]: Object.fromEntries(wahl.slice(-STATUS_WAHL_ANLAGEN)) }, fehltext);
    }

    _statusEigen(anlage) {
      return Boolean((this._statusWahl(anlage) || []).length) || this._statusOrdnung(anlage).length > 0 || this._statusBestand(anlage);
    }

    /**
     * Zurück zum Standard dieser Karte. Der Bestand gilt für alle Anlagen und endet damit; die übrigen
     * behalten ihre Zeilen als eigene Wahl.
     */
    _statusStandard(anlage) {
      const ohne = (liste) => Object.entries(liste || {}).filter(([id]) => id !== anlage.id);
      const einstellungen = this._einstellungen();
      const wahl = ohne(einstellungen.status_wahl);
      const neu = { status_ordnung: Object.fromEntries(ohne(einstellungen.status_ordnung)) };
      if (einstellungen.status_bestand === true) {
        neu.status_bestand = false;
        const uebrige = this._anlagen().filter((andere) => andere.id !== anlage.id && this._statusBestand(andere));
        uebrige.forEach((andere) => wahl.push([andere.id, bestandWahl(this._statusAuswahl(andere, this._statusImBild(andere)).zeilen).slice(0, STATUS_WAHL_MAX)]));
      }
      neu.status_wahl = Object.fromEntries(wahl.slice(-STATUS_WAHL_ANLAGEN));
      this._einstellungSetzen(neu, NICHT_GESPEICHERT);
    }

    /** Was das sichtbare Schaubild einer Anlage zeigt. */
    _statusImBild(anlage) {
      const sichtbar = anlage.schema_svg && !this._uebersichtAusgeblendet(anlage, "schaubild");
      return new Set(sichtbar ? this._zahlwerte(anlage).map((eintrag) => eintrag.entity) : []);
    }

    /** In der Anordnung im Kopf der Karte: „Angepasst“ und „+ Wert“. */
    _statusKopf(anlage, karte, imBild) {
      const plus = this._plusTaste("+ Wert", "Wert hinzufügen", () => this._statusFenster(anlage, imBild), "Systemstatus");
      plus.dataset.plus = `status|${anlage.id}`;
      this._kopfMarken(karte, plus, this._statusEigen(anlage));
    }

    _kopfMarken(karte, plus, eigen) {
      const kopf = karte.querySelector(".kartenkopf");
      if (eigen) kopf.appendChild(knoten("span", "karte-angepasst", this._t("Angepasst")));
      kopf.appendChild(plus);
    }

    /** Einen hinzugefügten Eintrag tönen und neben `titel` beschriften. */
    _alsHinzugefuegt(eintrag, titel) {
      eintrag.classList.add("hinzugefuegt");
      const marke = knoten("span", "marke-dazu", this._t("Hinzugefügt"));
      if (titel) titel.parentNode.insertBefore(marke, titel.nextSibling);
      else eintrag.insertBefore(marke, eintrag.firstChild);
    }

    /** Die Liste „Entfernt“ am Fuß einer Karte; ein Tipp holt den Eintrag zurück. `vorsatz` trennt gleiche Kennungen je Karte. */
    _entferntListe(zeilen, vorsatz, zurueckholen) {
      const liste = knoten("div", "entfernt-liste");
      liste.appendChild(knoten("div", "entfernt-kopf", this._t("Entfernt")));
      zeilen.forEach((zeile) => {
        const name = this._zeilenName(zeile);
        const taste = knoten("button", "entfernt-zeile");
        taste.type = "button";
        taste.dataset.zurueck = `${vorsatz}${zeile.kennung}`;
        taste.setAttribute("aria-label", this._tMit("Wieder anzeigen: {name}", { name }));
        const text = knoten("span", "entfernt-name", name);
        text.dataset.roh = "";
        taste.append(this._symbolKnoten(zeile.symbol || "mdi:circle-small"), text, this._symbolKnoten("mdi:plus"));
        taste.addEventListener("click", () => zurueckholen(zeile.kennung));
        liste.appendChild(taste);
      });
      return liste;
    }

    /** „Titel · Anlagenteil“; ohne Anlagenteil nur der Titel. */
    _zeilenName({ titel, teil, anlagenteil }) {
      return [this._t(titel), teil || anlagenteil].filter(Boolean).join(" · ");
    }

    /** Eine Zeile im Wahlfenster: Häkchen, Name, darunter der Ort, rechts der Wert. */
    _wahlzeile(name, ort, wert, leise = false) {
      const zeile = knoten("button", "imblick-zeile");
      zeile.type = "button";
      const haken = knoten("span", "imblick-haken");
      haken.appendChild(this._symbolKnoten("mdi:check"));
      const titel = knoten("span", "imblick-name");
      titel.appendChild(knoten("span", null, name));
      if (ort) titel.appendChild(knoten("span", "imblick-ort", ort));
      zeile.append(haken, titel, knoten("span", `imblick-wert${leise ? " befund-leise" : ""}`, wert));
      return zeile;
    }

    /** Oben, was zur Karte passt, darunter eingeklappt der Rest mit seinem Ort. */
    _wahlgruppen(passt, weitere) {
      return [
        { titel: this._t("Passt zu dieser Karte"), zeilen: passt },
        { titel: this._t("Weitere Werte"), zeilen: weitere, zu: true },
      ];
    }

    _statusFenster(anlage, imBild) {
      const { zeilen } = this._statusAuswahl(anlage, imBild);
      const zeile = (z) => {
        return [this._wahlzeile(this._zeilenName(z), z.ort, this._text(z.entity)), z.kennung];
      };
      const fremd = (z) => z.verlegt || z.gruppe === "wert";
      this._wahlfenster({
        titel: "Systemstatus",
        ort: anlage.name,
        hinweis: "Antippen fügt hinzu oder nimmt heraus.",
        gruppen: this._wahlgruppen(zeilen.filter((z) => !fremd(z)).map(zeile), zeilen.filter(fremd).map(zeile)),
        gewaehlt: (kennung) => this._statusAuswahl(anlage, imBild).gezeigt.has(kennung),
        umschalten: (kennung) => this._statusUmschalten(anlage, kennung, imBild),
        standard: { eigen: () => this._statusEigen(anlage), tun: () => this._statusStandard(anlage) },
      });
    }

    /** Wo ein Kennwert sonst steht: Pflege und Brennstoff in der Wartung, alles andere in der Auswertung. */
    _imBlickOrt(stelle) {
      const art = String(stelle.gruppe || "").split("|")[1];
      return this._t(IN_DER_WARTUNG.includes(art) ? "im Reiter Wartung" : "im Reiter Auswertung");
    }

    /** Name mit Ort, wenn mehrere Anlagenteile denselben Kennwert tragen, sonst `null`. */
    _imBlickName(stelle, stellen) {
      return stellen.filter((s) => s.b.art === stelle.b.art).length > 1 ? `${this._befundTitel(stelle.b)} · ${stelle.ort}` : null;
    }

    /** Werte der Steuerung für „Im Blick“: die Zeilen des Systemstatus und die Werte der übrigen Karten. */
    _imBlickWerte(anlage) {
      const { zeilen, gezeigt } = this._statusAuswahl(anlage, this._statusImBild(anlage));
      const status = zeilen.filter((zeile) => zeile.gruppe !== "wert").map((zeile) => ({
        ...zeile,
        titel: this._zeilenName(zeile),
        ort: gezeigt.has(zeile.kennung) ? this._t("im Systemstatus") : zeile.ort,
      }));
      const fremde = this._statusFremdwerte(anlage, new Set(status.map((wert) => wert.entity)));
      return [...status, ...fremde].map(({ entity, titel, symbol, ort }) => ({ entity, titel: this._t(titel), symbol, ort, kennung: wertKennung(entity) }));
    }
  };
