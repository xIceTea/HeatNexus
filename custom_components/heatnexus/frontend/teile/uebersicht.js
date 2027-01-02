/**
 * Reiter „Übersicht“ – und was nur dort steht.
 *
 * Plaketten, Systemstatus mit den Leitwerten, Heizkreise, Warmwasser, Störungen
 * und der Schnellzugriff. Die Karten dieses Reiters lesen fast nur ab; bedient wird
 * im Reiter „Steuerung“.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import {
  ABBRUCH_PAUSE_MS,
  ABBRUCH_VERSUCHE,
  ANNAHME_MS,
  BETRIEBSARTEN,
  OHNE_WERT,
  RUECKMELDUNG_MS,
  SCHNELLZUGRIFF_WAHL_ANLAGEN,
  SCHNELLZUGRIFF_WAHL_MAX,
  SPERRE_MS,
  STATUS_ORDNUNG_ANLAGEN,
  STATUS_ORDNUNG_MAX,
  ablegen,
  ordnungAnwenden,
} from "../ordnung.js";
import { zeilenKennung } from "../statusplatz.js";
import { AUTOMATIK_SYMBOLE } from "./automatik.js";
import { kesselzustand, phasenfarbe } from "./kesselzustand.js";
import { KEIN_WERT, mitBindestrich, schmalVorGrad, wertZeigen } from "./werte.js";
import { uhrzeitText } from "./zeit.js";

const MODUL_STUMM = { text: "Modul antwortet nicht", symbol: "mdi:lan-disconnect", uebersetzen: true };

// Zustände der Automatik, in denen sie nichts regelt; sie stehen in Textfarbe.
const OHNE_FARBE = ["aus", "keine_daten", "pausiert"];

// Längster Abstand, in dem ein Heizkreis gelesen wird; steht eine Restzeit länger unverändert da, ist es eine neue Vorgabe.
const ABRUF_HOECHSTENS_MS = 60 * 60000;

// Großes Symbol und Abzeichen je Stufe, in den Farben der Meldungsarten von Windhager:
// Info blau, Fehler gelb, Alarm rot.
export const STUFEN = {
  ok: {
    symbol: "mdi:shield-check-outline", farbe: "gut", haupt: "Keine Störung", neben: "Alles läuft.",
    abzeichen: "Anlage in Ordnung", abzeichenSymbol: "mdi:check-circle-outline",
  },
  unbekannt: {
    symbol: "mdi:shield-off-outline", farbe: "", haupt: "Kein Meldungsstand", neben: "Die Steuerung liefert gerade keine Meldungen.",
    abzeichen: "Kein Meldungsstand", abzeichenSymbol: "mdi:shield-off-outline",
  },
  liest: {
    symbol: "mdi:progress-download", farbe: "info-farbe", haupt: "Wird eingelesen", neben: "Meldungen erscheinen, sobald alle Geräte gelesen sind.",
    abzeichen: "Wird eingelesen", abzeichenSymbol: "mdi:progress-download",
  },
  info: {
    symbol: "mdi:information-outline", farbe: "info-farbe", haupt: "Info-Meldung anliegend",
    neben: "Nur zur Information, du musst nichts tun.",
    abzeichen: "Info-Meldung anliegend", abzeichenSymbol: "mdi:information-outline",
  },
  fehler: {
    symbol: "mdi:alert-outline", farbe: "warnung", haupt: "Fehler-Meldung anliegend",
    neben: "Bitte prüfe den Fehler bald.",
    abzeichen: "Fehler-Meldung anliegend", abzeichenSymbol: "mdi:alert-outline",
  },
  alarm: {
    symbol: "mdi:shield-alert-outline", farbe: "schlecht", haupt: "Alarm-Meldung anliegend",
    neben: "Bitte sieh direkt an der Anlage nach.",
    abzeichen: "Alarm-Meldung anliegend", abzeichenSymbol: "mdi:alert-circle-outline",
  },
};

// Schweigt die Steuerung, ist das eine Störung der Verbindung, in der Farbe einer Fehler-Meldung.
const AUSFALL = { symbol: "mdi:lan-disconnect", farbe: "warnung", haupt: "Steuerung nicht erreichbar" };

// Plakette der Verbindung; „stabil“ und „sammelt“ nur, wenn „Darstellung“ sie immer zeigt (Standard).
const VERBINDUNG_IMMER = {
  stabil: { text: "Stabil", symbol: "mdi:lan-connect", stufe: "" },
  sammelt: { text: "Sammelt Daten", symbol: "mdi:lan-pending", stufe: "info" },
};
const VERBINDUNG = {
  traege: { text: "Träge", symbol: "mdi:speedometer-slow", stufe: "info" },
  ueberlastet: { text: "Überlastet", symbol: "mdi:timer-sand", stufe: "fehler" },
  gestoert: { text: "Gestört", symbol: "mdi:lan-disconnect", stufe: "fehler" },
};

// Was die Bestätigung im Schnellzugriff auslöst, steht auf der Taste.
const VERB = {
  warmwasser_laden: "Jetzt laden",
  reinigung: "Zähler zurücksetzen",
  hauptreinigung: "Zähler zurücksetzen",
  serviceausbrand: "Ausbrand starten",
};
const verbVon = (eintrag) => VERB[String(eintrag.kennung).split("|").pop()] || (eintrag.titel_abbrechen ? "Starten" : null);

export const UebersichtMixin = (Basis) =>
  class extends Basis {
  // Je Heizkreis die zuletzt gemeldete Restzeit der Vorgabe und wann sie gelesen wurde.
  _vorgaben = new Map();

  // -------------------------------------------------------------------
  // Reiter „Übersicht"
  // -------------------------------------------------------------------
  /**
   * Die Karten der Übersicht in ihrer Standardreihenfolge.
   *
   * Zurück kommen **Beschreibungen**, keine fertige Aufteilung: Kennung,
   * Titel, Knoten und die Standardbreite in Spalten. Erst `_raster` bringt
   * sie in die Reihenfolge, die der Nutzer gewählt hat. Die Kennungen sind
   * fest verdrahtet und nicht durchnummeriert – nur so findet eine gespeicherte
   * Anordnung ihre Karten wieder, wenn ein Anlagenteil dazukommt.
   */
  _uebersicht(anlage) {
    // Jeder Wert steht einmal: Was das sichtbare Schaubild zeigt, fehlt in Systemstatus und Warmwasser.
    const bild = this._schaubild(anlage);
    const imBild = bild && !this._uebersichtAusgeblendet(anlage, "schaubild");
    const gezeigt = this._statusImBild(anlage);
    const plaketten = this._plaketten(anlage);
    const mitStatus = !this._uebersichtAusgeblendet(anlage, "status");
    // Plaketten im Systemstatus, nach Wahl in „Darstellung“ oder ohne Systemstatus über dem Schaubild.
    const ueberBild = imBild && (this._stilwahl("plaketten") === "schaubild" || !mitStatus);
    if (ueberBild) bild.insertBefore(plaketten, bild.querySelector(".kartenkopf").nextSibling);
    const status = this._statuskarte(anlage, gezeigt, ueberBild ? null : plaketten);
    const fest = [
      { id: "schaubild", titel: "Anlagenübersicht", knoten: bild, breite: 2, dehnt: true },
      { id: "status", titel: "Systemstatus", knoten: status },
      { id: "imblick", titel: "Im Blick", knoten: this._imBlick(anlage) },
      ...this._kreiskarten(anlage),
      { id: "schnellzugriff", titel: "Schnellzugriff", knoten: this._schnellzugriff(anlage), breite: 2 },
      { id: "stoerungen", titel: "Meldungen", knoten: this._stoerungskarte(anlage) },
      {
        id: "verlauf24",
        titel: "Verlauf (24 Stunden)",
        knoten: this._klappbar(this._verlauf(anlage, 24)),
        breite: 2,
      },
    ];
    const karten = [...fest, ...this._markenkarten(anlage)];
    if (!ueberBild && !mitStatus) this._plakettenOben(anlage, karten, plaketten);
    return karten;
  }

  /** Schaubild und Systemstatus ausgeblendet: Die erste sichtbare Karte trägt die Plaketten unter ihrem Kopf. */
  _plakettenOben(anlage, karten, plaketten) {
    const vorwahl = this._kartenVorwahl(anlage);
    const sichtbar = karten.filter((karte) => karte.knoten && !this._uebersichtAusgeblendet(anlage, karte.id));
    const [erste] = ordnungAnwenden(sichtbar.map((karte) => vorwahl + karte.id), this._reiterAnordnung().ordnung || []);
    const karte = sichtbar.find((kandidat) => vorwahl + kandidat.id === erste);
    if (!karte) return;
    const kopf = karte.knoten.querySelector(".kartenkopf");
    karte.knoten.insertBefore(plaketten, kopf ? kopf.nextSibling : karte.knoten.firstChild);
  }

  _uebersichtAusgeblendet(anlage, id) {
    return this._karteAusgeblendet("uebersicht", anlage, id);
  }

  /** Ob der Nutzer eine Karte dieses Reiters ausgeblendet hat; unter „Alle“ zusammen zählt auch die gemeinsame. */
  _karteAusgeblendet(reiter, anlage, id) {
    const versteckt = ((this._anordnung || {})[reiter] || {}).versteckt || [];
    const gemeinsam = this._alleAnlagen() && this._alleStil() === "zusammen";
    return versteckt.includes(this._kartenVorwahl(anlage) + id)
      || (gemeinsam && versteckt.includes(this._kartenVorwahl({ id: "alle" }) + id));
  }

  /**
   * Karten aus den Labels dieser Anlage.
   *
   * Sie hängen hinten an und tragen die Kennung `marke:<id>`; damit greifen
   * Anordnen, Breite und Ausblenden wie bei jeder anderen Karte.
   */
  _markenkarten(anlage) {
    return (anlage?.marken || []).map((marke) => ({
      id: marke.id,
      titel: marke.titel,
      knoten: this._markenkarte(marke),
    }));
  }

  /** Eine Karte aus einem Label: Überschrift und Wertzeilen, sonst nichts. */
  _markenkarte(marke) {
    const karte = this._karte(marke.titel);
    (marke.zeilen || []).forEach((zeile) => {
      karte.appendChild(this._statuszeile(zeile.entity, zeile.titel, zeile.symbol));
    });
    return karte;
  }

  // -------------------------------------------------------------------
  // Plaketten: Zustand, Sonderbetrieb, Verbindung
  // -------------------------------------------------------------------
  /** Ein Abzeichen: Symbol und Text, gefüllt von einer Bindung. */
  _abzeichenKnoten(symbol) {
    const knoten = document.createElement("div");
    knoten.className = "abzeichen";
    knoten.append(this._symbolKnoten(symbol), document.createElement("span"));
    return knoten;
  }

  /** Die Plaketten der Anlage; sie stehen im Systemstatus oder, nach Wahl in „Darstellung“, über dem Schaubild. */
  _plaketten(anlage) {
    const leiste = document.createElement("div");
    leiste.className = "plaketten";
    const abzeichen = this._abzeichenKnoten("mdi:check-circle-outline");
    const sonder = this._abzeichenKnoten("mdi:information-outline");
    // Beide öffnen den Sensor „Anlagenzustand“ mit seinem Verlauf.
    this._klickbar(abzeichen, anlage.anlagenzustand);
    this._klickbar(sonder, anlage.anlagenzustand);
    leiste.append(abzeichen, sonder, this._verbindungAbzeichen(anlage));
    this._bindungen.push(() => {
      const stufe = this._stoerungsstufe(anlage);
      const stumm = this._stummeModule(anlage).length > 0;
      const zustand = stumm ? MODUL_STUMM : kesselzustand(anlage.kesselzustand, (kennung) => this._zustand(kennung));
      const farbe = { unbekannt: "fehler", liest: "info" }[stufe] || stufe;
      for (const name of ["info", "fehler", "alarm"]) abzeichen.classList.toggle(name, farbe === name);
      abzeichen.lastChild.textContent = this._t(STUFEN[stufe].abzeichen);
      abzeichen.firstChild.setAttribute("icon", STUFEN[stufe].abzeichenSymbol);
      // „Anlage in Ordnung“ nur, wenn auch der Kessel nichts Besonderes meldet.
      abzeichen.style.display = ["ok", "unbekannt"].includes(stufe) && zustand ? "none" : "";
      const ausfall = stumm || Boolean(this._ausfall(anlage));
      sonder.classList.toggle("fehler", ausfall);
      sonder.classList.toggle("sonderbetrieb", !ausfall);
      sonder.style.display = zustand ? "" : "none";
      if (zustand) {
        const wort = zustand.uebersetzen ? this._t(zustand.text) : zustand.text;
        sonder.lastChild.textContent = ausfall ? this._ausfallTitel(ausfall, zustand.text) : wort;
        sonder.firstChild.setAttribute("icon", zustand.symbol);
      }
    });
    return leiste;
  }

  /** Plakette der Verbindung bei Problemen oder, nach Wahl in „Darstellung“, immer; öffnet den Sensor. */
  _verbindungAbzeichen(anlage) {
    const knoten = this._abzeichenKnoten("mdi:lan-connect");
    knoten.classList.add("verbindung");
    knoten.style.display = "none";
    if (!anlage.verbindung) return knoten;
    this._klickbar(knoten, anlage.verbindung);
    this._bindungen.push(() => {
      const zustand = this._zustand(anlage.verbindung);
      const immer = this._stilwahl("verbindung") === "immer";
      const art = VERBINDUNG[zustand?.state] || (immer ? VERBINDUNG_IMMER[zustand?.state] : null);
      knoten.style.display = art ? "" : "none";
      if (!art) return;
      knoten.classList.toggle("info", art.stufe === "info");
      knoten.classList.toggle("fehler", art.stufe === "fehler");
      const ms = zustand.attributes?.abruf_ms;
      const mitZeit = this._stilwahl("verbindung_ms") !== "aus";
      const zusatz = mitZeit && ms != null ? ` · ${ms} ms` : "";
      knoten.lastChild.textContent = `${this._t("Verbindung")}: ${this._t(art.text)}${zusatz}`;
      knoten.firstChild.setAttribute("icon", art.symbol);
    });
    return knoten;
  }


  // -------------------------------------------------------------------
  // Heizkreise und Warmwasser
  // -------------------------------------------------------------------
  /** Der Zustand, der die Warmwasserladung gerade sperrt, etwa „Absenkbetrieb“; ohne Sperre leer. */
  _warmwasserSperre(sperre, taste) {
    // Eine Einmalladung läuft auch dort, wo die Betriebswahl das Laden nach Programm sperrt.
    if (taste && this._ladungLautAnlage(taste, false)) return "";
    // Ohne gemessene Temperatur hängt kein Speicher am Kreis.
    if (!sperre || !Number.isFinite(parseFloat((this._zustand(sperre.ist) || {}).state))) return "";
    const zustand = (entity) => (entity ? (this._zustand(entity) || {}).state : undefined);
    const art = zustand(sperre.art);
    if (sperre.art_offen.includes(art)) return "";
    if (sperre.art_gesperrt.includes(art)) return this._text(sperre.art);
    return sperre.wahl_gesperrt.includes(zustand(sperre.wahl)) ? this._text(sperre.wahl) : "";
  }

  /**
   * Was die Automatik am Kreis gerade anders macht, etwa Sonnentag oder Heizpause.
   * Im Programm bleibt das Abzeichen verborgen; ein Klick öffnet den Reiter Automatik.
   */
  _automatikAbzeichen(entity) {
    const abzeichen = document.createElement("button");
    abzeichen.type = "button";
    abzeichen.className = "automatik-abzeichen";
    abzeichen.hidden = true;
    const symbol = this._symbolKnoten("mdi:robot-outline");
    const text = document.createElement("span");
    abzeichen.append(symbol, text);
    abzeichen.title = this._t("Zur Automatik");
    abzeichen.addEventListener("click", (ereignis) => {
      ereignis.stopPropagation();
      this._reiter = "automatik";
      this._gebaut = false;
      this._zeichnen();
    });
    this._bindungen.push(() => {
      const zustand = this._zustand(entity);
      const kurz = zustand && !this._ausfallAmKreis(entity) && zustand.attributes.kurz;
      abzeichen.hidden = !kurz;
      if (!kurz) return;
      const { nicht_geschrieben: offen, gilt } = zustand.attributes;
      const art = offen ? gilt || "nicht_geschrieben" : zustand.state;
      text.textContent = schmalVorGrad(kurz);
      abzeichen.dataset.zustand = art;
      symbol.setAttribute("icon", AUTOMATIK_SYMBOLE[art] || "mdi:robot-outline");
    });
    return abzeichen;
  }

  _presetName(zustand) {
    // Die Betriebsarten heißen am Gerät "0".."7"; den Klartext liefert das
    // Wörterbuch, damit er der Sprache der übrigen Seite folgt.
    const wert = zustand.attributes.preset_mode;
    const name = BETRIEBSARTEN[wert];
    return name ? this._t(name) : wert;
  }

  /**
   * Text zur laufenden Sollwert-Vorgabe.
   *
   * Ein am Thermostat gesetzter Wert gilt befristet; die Anlage meldet die
   * Restzeit in Minuten (2/10). Ohne diese Anzeige sieht man dem Heizkreis
   * nicht an, dass gerade eine Vorgabe läuft.
   */
  _restzeit(zustand) {
    if (!zustand) return "";
    if (zustand.attributes.override_aktiv !== true) {
      this._vorgaben.delete(zustand.entity_id);
      return "";
    }
    const gemeldet = Number(zustand.attributes.override_restzeit_min) || 0;
    if (gemeldet <= 0) return "";
    const ende = this._vorgabeGelesen(zustand, gemeldet) + gemeldet * 60000;
    const minuten = Math.min(gemeldet, Math.ceil((ende - Date.now()) / 60000));
    if (minuten <= 0) return "";
    const uhrzeit = uhrzeitText(ende, this._hass, this._panelSprache());
    return minuten >= 60
      ? this._tMit("noch bis {zeit}", { zeit: uhrzeit })
      : this._tMit("noch {minuten}\u202fmin (bis {zeit})", { minuten, zeit: uhrzeit });
  }

  /**
   * Wann die Restzeit gelesen wurde. `last_updated` rückt auch mit anderen Attributen vor;
   * die Restzeit zählt minütlich herunter. Neu ist sie mit einem anderen Wert oder Sollwert.
   */
  _vorgabeGelesen({ entity_id: entity, last_updated: zeit, attributes: { temperature: soll } }, minuten) {
    const seit = Date.parse(zeit) || Date.now();
    const bekannt = this._vorgaben.get(entity);
    const dieselbe = bekannt && bekannt.minuten === minuten && bekannt.soll === soll;
    if (dieselbe && seit - bekannt.seit <= ABRUF_HOECHSTENS_MS) return bekannt.seit;
    if (entity) this._vorgaben.set(entity, { minuten, soll, seit });
    return seit;
  }

  // -------------------------------------------------------------------
  // Systemstatus und Störungen
  // -------------------------------------------------------------------
  /** Die Farbe eines Zustands: nur Betriebszustand des Kessels und Automatik tragen eine; alles andere ist Text. */
  _zustandsfarbe(entity) {
    if (!entity || !this._hatWert(entity)) return "";
    const { state } = this._zustand(entity);
    const anlagen = this._anlagen();
    // Ein gesperrter Kessel ist nicht „in Ordnung“: dieselbe Farbe wie seine Plakette.
    const phase = anlagen.map((a) => phasenfarbe(a.kesselzustand, entity, state)).find((farbe) => farbe !== null);
    if (phase !== undefined) return phase;
    const anlage = anlagen.find((a) => a.regelung && a.regelung.automatik === entity);
    if (!anlage || this._ausfall(anlage)) return "";
    if (state === "stoerung") return "schlecht";
    return OHNE_FARBE.includes(state) ? "" : "zustand";
  }

  /** Eine Zeile des Systemstatus; `text` setzt den Wert zusammen, `klick` öffnet die Detailansicht. */
  _statuszeile(entity, titel, symbol, { text = () => this._text(entity), klick = true } = {}) {
    const zeile = document.createElement("div");
    zeile.className = "status-zeile";
    if (symbol) zeile.appendChild(this._symbolKnoten(symbol));
    const links = document.createElement("div");
    links.className = "titel";
    links.textContent = titel;
    const wert = document.createElement("div");
    wert.className = "wert";
    zeile.append(links, wert);
    this._bindungen.push(() => {
      const inhalt = text();
      wert.className = ["wert", this._zustandsfarbe(entity)].filter(Boolean).join(" ");
      wertZeigen(wert, inhalt);
      wert.title = mitBindestrich(inhalt);
    });
    return klick ? this._klickbar(zeile, entity) : zeile;
  }

  /**
   * Der Systemstatus ohne die Störungskarte, damit beide getrennt aufrücken; oben die `plaketten`, außer über
   * dem Schaubild. Darunter die Einträge in der Reihenfolge des Nutzers, sonst wie `_statusTeile` sie liefert.
   */
  _statuskarte(anlage, imBild = new Set(), plaketten = null) {
    const karte = this._karte("Systemstatus");
    if (plaketten) karte.appendChild(plaketten);
    const auswahl = this._statusAuswahl(anlage, imBild);
    const teile = this._statusTeile(anlage, auswahl);
    const kennungen = ordnungAnwenden(teile.map((teil) => teil.kennung), this._statusOrdnung(anlage));
    const gezeigt = kennungen.map((kennung) => teile.find((teil) => teil.kennung === kennung)).filter((teil) => teil.knoten.length);
    if (this._anordnen) this._statusKopf(anlage, karte, imBild);
    this._statusStand = { ...this._statusStand, [anlage.id]: this._statusVerlegt(anlage) };
    if (!gezeigt.length && !this._anordnen) {
      // Stehen die Werte woanders, fehlt nichts; ohne Plaketten entfällt die Karte dann.
      if (plaketten) return karte;
      if (auswahl.zeilen.length || imBild.size) return null;
      karte.appendChild(this._hinweisKnoten("Keine Statuswerte gefunden."));
      return karte;
    }
    const sichtbar = gezeigt.map((teil) => teil.kennung);
    gezeigt.forEach((teil) => {
      if (this._anordnen) karte.appendChild(this._statusRahmen(anlage, teil, kennungen, sichtbar, auswahl));
      else karte.append(...teil.knoten);
    });
    if (this._anordnen && auswahl.entfernt.length) {
      const zeilen = auswahl.entfernt.map((kennung) => auswahl.zeilen.find((zeile) => zeile.kennung === kennung));
      karte.appendChild(this._entferntListe(zeilen, `status|${anlage.id}|`, (kennung) => {
        this._tastaturFokus = `[data-status="${this._kartenVorwahl(anlage)}${kennung}"]`;
        this._statusUmschalten(anlage, kennung, imBild);
      }));
    }
    return karte;
  }

  /**
   * Die Einträge des Systemstatus in ihrer Standardfolge: Statuszeilen, je Erzeuger ein Block, die Leitwerte,
   * die keine andere Karte zeigt, hinzugefügte Werte, zuletzt die Regelung. Ein Eintrag ohne Knoten steht woanders.
   */
  _statusTeile(anlage, auswahl) {
    const { zeilen, gezeigt, imBild } = auswahl;
    const teile = (gruppe, bauen) =>
      zeilen
        .filter((zeile) => zeile.gruppe === gruppe)
        .map((zeile) => ({ kennung: zeile.kennung, name: this._zeilenName(zeile), wert: true, knoten: gezeigt.has(zeile.kennung) ? [bauen(zeile)] : [] }));
    const einfach = (zeile) => this._statuszeile(zeile.entity, zeile.titel, zeile.symbol);
    return [
      ...teile("status", einfach),
      ...(anlage.erzeuger || []).map((block) => ({ kennung: `erzeuger:${block.id}`, name: block.name, knoten: [this._erzeugerblock(block, auswahl)] })),
      ...teile("leitwert", (zeile) => this._leitwertzeile(zeile.eintrag)),
      // Angebotene, nicht gewählte Werte gehören nicht in die gespeicherte Reihenfolge.
      ...teile("wert", einfach).filter((teil) => teil.knoten.length),
      { kennung: "regelung", name: this._t("Regelung"), knoten: anlage.regelung ? this._regelung(anlage, (eintrag) => !imBild.has(eintrag.entity)) : [] },
    ];
  }

  /** Die gespeicherte Reihenfolge des Systemstatus einer Anlage; ohne eigene Wahl leer. */
  _statusOrdnung(anlage) {
    const eigene = (this._einstellungen().status_ordnung || {})[anlage.id];
    return Array.isArray(eigene) ? eigene : [];
  }

  /** Die Reihenfolge einer Anlage speichern; die jüngste Anlage steht hinten, über der Grenze fallen die ältesten weg. */
  _statusOrdnungSetzen(anlage, kennungen) {
    const bisher = Object.entries(this._einstellungen().status_ordnung || {}).filter(([id]) => id !== anlage.id);
    const ordnung = Object.fromEntries([...bisher, [anlage.id, kennungen.slice(0, STATUS_ORDNUNG_MAX)]].slice(-STATUS_ORDNUNG_ANLAGEN));
    this._einstellungSetzen({ status_ordnung: ordnung }, this._t("Die Anordnung konnte nicht gespeichert werden."));
  }

  /**
   * In der Anordnung: ein Eintrag gesperrt im Rahmen mit Pfeilen, eine Wertzeile auch mit Entfernen. Ziehen und die
   * Pfeiltasten wirken nur am Rahmen; unter „Alle“ nimmt ein Eintrag nur Einträge seiner Anlage an.
   */
  _statusRahmen(anlage, teil, kennungen, sichtbar, auswahl) {
    // Mit der Anlage davor bleiben Kennung, Fokus und Ziehen unter „Alle“ bei ihrer Karte.
    const vorwahl = this._kartenVorwahl(anlage);
    const mit = (liste) => liste.map((k) => vorwahl + k);
    const [kennung, reihe, gezeigt] = [vorwahl + teil.kennung, mit(kennungen), mit(sichtbar)];
    const setzen = (neu) => this._statusOrdnungSetzen(anlage, neu.map((k) => k.slice(vorwahl.length)));
    const schieben = (richtung) => {
      const nachbarin = gezeigt[gezeigt.indexOf(kennung) + richtung];
      if (nachbarin) setzen(ablegen(reihe, kennung, nachbarin, richtung < 0));
    };
    const inhalt = teil.knoten.length === 1 ? teil.knoten[0] : document.createElement("div");
    if (inhalt !== teil.knoten[0]) inhalt.append(...teil.knoten);
    inhalt.setAttribute("inert", "");
    const entfernen = teil.wert
      ? () => {
          // Entferntes steht unter „Entfernt“; ein hinzugefügter Wert verschwindet, dann bleibt der Fokus an „+ Wert“.
          const stelle = `status|${anlage.id}`;
          this._tastaturFokus = auswahl.hinzugefuegt.has(teil.kennung) ? `[data-plus="${stelle}"]` : `[data-zurueck="${stelle}|${teil.kennung}"]`;
          this._statusUmschalten(anlage, teil.kennung, auswahl.imBild);
        }
      : undefined;
    const rahmen = this._schieberahmen(inhalt, { kennung, name: teil.name, sichtbar: gezeigt, schieben, entfernen, senkrecht: true });
    if (auswahl.hinzugefuegt.has(teil.kennung)) this._alsHinzugefuegt(rahmen, inhalt.querySelector(".titel"));
    rahmen.classList.add("status-eintrag");
    rahmen.dataset.status = kennung;
    rahmen.setAttribute("tabindex", "0");
    rahmen.setAttribute("aria-keyshortcuts", "ArrowUp ArrowDown");
    rahmen.addEventListener("keydown", (ereignis) => {
      const richtung = { ArrowUp: -1, ArrowDown: 1 }[ereignis.key];
      if (!richtung || ereignis.target !== rahmen) return;
      ereignis.preventDefault();
      if (!gezeigt[gezeigt.indexOf(kennung) + richtung]) return;
      this._tastaturFokus = `[data-status="${kennung}"]`;
      schieben(richtung);
    });
    this._ziehenInReihe(rahmen, kennung, reihe, setzen, { senkrecht: true });
    return rahmen;
  }

  /**
   * Der Leitwert eines Anlagenteils als Zeile, „Anlagenteil · Wert“.
   *
   * Die Anforderung des Pumpen-/Relaismoduls zählt erst über null; darunter steht ein Strich.
   */
  _leitwertzeile(kennwert) {
    const ersatz = kennwert.ersatz_unter_null;
    const text = () => {
      const zahl = ersatz ? this._zahl(kennwert.entity) : null;
      return ersatz && !(zahl !== null && zahl > 0) ? ersatz : this._text(kennwert.entity);
    };
    const titel = [kennwert.titel, kennwert.untertitel].filter(Boolean).join(" · ");
    return this._statuszeile(kennwert.entity, titel, kennwert.symbol, { text });
  }

  /** Ein Erzeuger im Systemstatus: Name, Kopfwerte und Pfeil; offen je Anlage, unter „Alle“ zu. */
  _erzeugerblock(block, auswahl) {
    const frei = (eintrag) => auswahl.gezeigt.has(zeilenKennung(eintrag));
    const schluessel = `${this._alleAnlagen() ? "alle" : "anlage"}:${block.id}`;
    const bereich = document.createElement("details");
    bereich.className = "status-erzeuger";
    bereich.open = this._erzeugerOffen(schluessel, !this._alleAnlagen());
    const kopf = document.createElement("summary");
    const name = document.createElement("span");
    name.className = "erzeuger-name";
    // Der Name kommt von der Anlage; im Wörterbuch stehende wie „Wärmepumpe“ bleiben, wie sie sind.
    name.dataset.roh = "";
    name.textContent = block.name;
    const werte = document.createElement("span");
    werte.className = "erzeuger-werte";
    kopf.append(name, werte, this._symbolKnoten("mdi:chevron-down", "pfeil"));
    bereich.appendChild(kopf);
    (block.zeilen || []).filter(frei).forEach((eintrag) => {
      const zeile = this._statuszeile(eintrag.entity, eintrag.titel, eintrag.symbol);
      if (this._anordnen && auswahl.hinzugefuegt.has(zeilenKennung(eintrag))) this._alsHinzugefuegt(zeile, zeile.querySelector(".titel"));
      bereich.appendChild(zeile);
    });
    this._bindungen.push(() => {
      werte.textContent = (block.kopf || [])
        .filter((eintrag) => frei(eintrag) && this._hatWert(eintrag.entity))
        .map((eintrag) => [eintrag.vorsatz, this._text(eintrag.entity)].filter(Boolean).join(" "))
        .join(" · ");
    });
    // Auch das Setzen beim Aufbau löst „toggle“ aus; gemerkt wird nur ein Klick.
    let stand = bereich.open;
    bereich.addEventListener("toggle", () => {
      if (bereich.open === stand) return;
      stand = bereich.open;
      this._erzeugerMerken(schluessel, stand);
    });
    return bereich;
  }

  /** Abschnitt „Regelung“: Kopf, Heizkreise, Hybridmanager, SG Ready, zuletzt die Automatik; ohne Zeilen leer. */
  _regelung(anlage, frei = () => true) {
    const { hybrid, zeilen = [], automatik } = anlage.regelung;
    const kreise = (anlage.heizkreise || []).filter((kreis) => kreis.automatik);
    const inhalt = [];
    if (automatik && kreise.length) {
      const zeile = this._statuszeile(null, "Heizkreise", "mdi:radiator", { text: () => (this._ausfall(anlage) ? KEIN_WERT : this._kreiseText(kreise)) });
      inhalt.push(this._zurAutomatik(zeile));
    }
    if (hybrid) {
      inhalt.push(this._statuszeile(hybrid.betriebsart, "Hybridmanager", "mdi:valve", { text: () => this._hybridText(hybrid) }));
    }
    zeilen.filter(frei).forEach((eintrag) => inhalt.push(this._statuszeile(eintrag.entity, eintrag.titel, eintrag.symbol)));
    if (automatik) {
      const wartet = () => this._ausfall(anlage) && (this._zustand(automatik) || {}).state !== "aus";
      const text = () => (wartet() ? this._t("Wartet auf die Steuerung") : this._text(automatik));
      inhalt.push(this._zurAutomatik(this._statuszeile(automatik, "Automatik", "mdi:robot-outline", { text, klick: false })));
    }
    if (!inhalt.length) return [];
    inhalt.forEach((zeile) => zeile.classList.add("umbruch"));
    const kopf = document.createElement("div");
    kopf.className = "status-abschnitt";
    kopf.textContent = "Regelung";
    return [kopf, ...inhalt];
  }

  /**
   * Nur die Kreise, an denen die Automatik vom Programm abweicht oder die die Steuerung abgeschaltet hat,
   * je Kreis eine Zeile; sonst „Heizen nach Programm“, ohne jeden Stand ein Strich.
   */
  _kreiseText(kreise) {
    const ruhig = ["programm", "aus", "keine_daten", "unknown", "unavailable"];
    const zustand = (kreis) => this._zustand(kreis.automatik) || {};
    if (!kreise.some((kreis) => this._hatWert(kreis.automatik))) return KEIN_WERT;
    const merkmale = (kreis) => zustand(kreis).attributes || {};
    const aus = (kreis) => ["programm", "aus"].includes(zustand(kreis).state) && !!merkmale(kreis).heizkreis_aus;
    const offen = (kreis) => !!merkmale(kreis).nicht_geschrieben;
    const stand = (kreis) => {
      const { gilt } = merkmale(kreis);
      if (offen(kreis)) return gilt ? this._eigenerZustand(kreis.automatik, gilt) || gilt : this._t("Nicht geschrieben");
      return aus(kreis) ? this._t("aus") : this._text(kreis.automatik);
    };
    const abweichend = kreise
      .filter((kreis) => offen(kreis) || aus(kreis) || !ruhig.includes(zustand(kreis).state || "unknown"))
      .map((kreis) => `${kreis.titel}: ${stand(kreis)}`);
    return abweichend.length ? abweichend.join("\n") : this._t("Heizen nach Programm");
  }

  /** Betriebsart und welcher Erzeuger gerade Leistung bringt. */
  _hybridText(hybrid) {
    const heizen = hybrid.lieferanten.filter((eintrag) => this._foerdert(eintrag.entity)).map((eintrag) => eintrag.name);
    const wer = heizen.length
      ? this._tMit(heizen.length > 1 ? "{erzeuger} heizen" : "{erzeuger} heizt", { erzeuger: heizen.join(" + ") })
      : this._t("Kein Erzeuger heizt");
    return hybrid.betriebsart && this._hatWert(hybrid.betriebsart) ? `${this._text(hybrid.betriebsart)} · ${wer}` : wer;
  }

  /** Ein Klick auf die Zeile öffnet den Reiter Automatik. */
  _zurAutomatik(zeile) {
    zeile.classList.add("klickbar");
    zeile.setAttribute("role", "button");
    zeile.setAttribute("tabindex", "0");
    zeile.title = this._t("Zur Automatik");
    const oeffnen = () => {
      this._reiter = "automatik";
      this._gebaut = false;
      this._zeichnen();
    };
    zeile.addEventListener("click", oeffnen);
    zeile.addEventListener("keydown", (ereignis) => {
      if (ereignis.key !== "Enter" && ereignis.key !== " ") return;
      ereignis.preventDefault();
      oeffnen();
    });
    return zeile;
  }

  _stoerungskarte(anlage) {
    const karte = this._karte("Meldungen");
    const eintraege = anlage.stoerungen || [];

    const mitte = document.createElement("div");
    mitte.className = "mitte";
    const symbol = this._symbolKnoten("mdi:shield-check-outline");
    const haupt = document.createElement("div");
    haupt.className = "haupt";
    const neben = document.createElement("div");
    neben.className = "neben";
    mitte.append(symbol, haupt, neben);
    const bridge = this._bridgeLink(anlage);
    if (bridge) mitte.appendChild(bridge);
    karte.appendChild(mitte);

    eintraege.forEach((eintrag) => {
      const zeile = document.createElement("div");
      zeile.className = "status-zeile";
      const links = document.createElement("div");
      links.className = "titel";
      const wert = document.createElement("div");
      wert.className = "wert";
      zeile.append(links, wert);
      karte.appendChild(this._klickbar(zeile, eintrag.entity));
      // Die Handlungsempfehlung des Herstellers, je Störung eine Zeile.
      const abhilfe = document.createElement("div");
      abhilfe.className = "abhilfe";
      karte.appendChild(abhilfe);
      let gezeigt = "";
      this._bindungen.push(() => {
        links.textContent = this._name(eintrag.entity).replace(` ${this._t("Meldung Klartext")}`, "");
        const aktiv = this._stoerungAktiv(eintrag);
        // Steht die Störung als Kachel im Störspeicher, zeigt die Kachel sie ausführlicher.
        const sichtbar = aktiv && !this._stoerungImSpeicher(eintrag, anlage);
        wert.textContent = this._text(eintrag.entity);
        wert.className = `wert ${aktiv ? "schlecht" : "gut"}`;
        // Ohne Störung sagt der Kasten oben schon alles; die Zeilen sind dann
        // nur Wiederholung.
        zeile.style.display = sichtbar ? "flex" : "none";
        const zustand = this._zustand(eintrag.entity);
        const hinweise = ((zustand && zustand.attributes.meldungen) || []).filter((m) => m.info || m.behebung);
        const stand = JSON.stringify(hinweise);
        if (stand !== gezeigt) abhilfe.replaceChildren(...hinweise.map((m) => this._abhilfezeile(m, eintrag.entity)));
        gezeigt = stand;
        abhilfe.style.display = sichtbar && hinweise.length ? "block" : "none";
      });
    });

    this._bindungen.push(() => {
      const ausfall = this._ausfall(anlage);
      const stufe = ausfall ? AUSFALL : STUFEN[this._stoerungsstufe(anlage)];
      symbol.setAttribute("icon", stufe.symbol);
      symbol.className = stufe.farbe;
      haupt.textContent = ausfall ? this._ausfallTitel(ausfall, stufe.haupt) : this._t(stufe.haupt);
      neben.textContent = ausfall ? this._ausfallAbhilfe(ausfall) : this._stoerspeicherHinweis(anlage.stoerspeicher) || this._t(stufe.neben);
    });
    this._stoerspeicherUebersicht(karte, anlage.stoerspeicher);
    return karte;
  }

  /** Der kurze Rat zu einer Störung; mit ausführlicher Abhilfe öffnet er dasselbe Fenster wie die Meldungsliste. */
  _abhilfezeile(meldung, entity) {
    const zeile = document.createElement("div");
    zeile.textContent = String(meldung.info || "").replace(/\s+/g, " ").trim() || this._t("Abhilfe");
    if (!meldung.behebung) return zeile;
    zeile.className = "abhilfe-mehr";
    zeile.appendChild(this._symbolKnoten("mdi:chevron-right"));
    this._stoerspeicherOeffnen(zeile, { ...meldung, art: meldung.kind }, entity);
    return zeile;
  }

  _ausfallAbhilfe(ausfall) {
    return this._ausfallSatz(
      ausfall,
      "Seit {zeit} Uhr keine Antwort. Prüfe, ob die Steuerung eingeschaltet und mit dem Netzwerk verbunden ist.",
      "Keine Antwort. Prüfe, ob die Steuerung eingeschaltet und mit dem Netzwerk verbunden ist."
    );
  }

  // -------------------------------------------------------------------
  // Schnellzugriff
  // -------------------------------------------------------------------
  /**
   * Die gewählten Tasten einer Anlage, ohne eigene Wahl die Vorgabe des Servers. In der Anordnung
   * stehen sie im Rahmen zum Umsortieren und lösen nichts aus; „+ Taste“ wählt aus allen Tasten der Anlage.
   */
  _schnellzugriff(anlage) {
    const alle = anlage.schnellzugriff || [];
    const hatEigene = Array.isArray((this._einstellungen().schnellzugriff || {})[anlage.id]);
    const kennungen = this._schnellzugriffKennungen(anlage);
    // Abgeschaltete Tasten der Wahl stehen nur in der Anordnung, ausgegraut zum Entfernen.
    const ruhend = this._anordnen ? anlage.schnellzugriff_ruhend || [] : [];
    const finden = (kennung) => alle.find((e) => e.kennung === kennung) || ruhend.find((e) => e.kennung === kennung);
    const eintraege = kennungen.map(finden).filter(Boolean);
    if ((!alle.length && !eintraege.length) || (!eintraege.length && !hatEigene && !this._anordnen)) return null;
    const karte = this._karte("Schnellzugriff");
    if (this._anordnen) {
      const plus = this._schnellzugriffPlus(anlage);
      // Ohne Taste steht das „+“ allein im Hinweis statt im Kopf.
      plus.hidden = !eintraege.length;
      this._kopfMarken(karte, plus, hatEigene);
    }
    // Die Marken gegenüber der Vorgabe stehen nur in der Anordnung.
    const vorgabe = this._anordnen && hatEigene ? this._schnellzugriffVorgabe(anlage) : null;
    const entfernt = vorgabe ? alle.filter((e) => vorgabe.includes(e.kennung) && !kennungen.includes(e.kennung)) : [];
    if (!eintraege.length) {
      karte.appendChild(this._schnellzugriffLeer(anlage));
      if (entfernt.length) karte.appendChild(this._schnellzugriffEntfernt(anlage, entfernt));
      return karte;
    }
    const huelle = document.createElement("div");
    huelle.className = "schnellzugriff-huelle";
    const gitter = document.createElement("div");
    gitter.className = "gitter";
    huelle.appendChild(gitter);

    // Eine Auswahl Nein/Ja mit bekannten Texten ist ein Auslöser und wird Taste.
    const istAuswahl = (eintrag) => Boolean(eintrag.entity) && eintrag.entity.split(".")[0] === "select" && !eintrag.ein_option;
    const sichtbar = eintraege.map((eintrag) => eintrag.kennung);

    eintraege.forEach((roh) => {
      const knoten = roh.entity ? this._schnellzugriffKnoten(roh, istAuswahl(roh)) : this._schnellzugriffRuhend(roh);
      knoten.dataset.schnellzugriff = roh.kennung;
      const platz = this._anordnen ? this._schnellzugriffRahmen(anlage, knoten, roh.kennung, kennungen, sichtbar) : knoten;
      if (vorgabe && !vorgabe.includes(roh.kennung)) this._alsHinzugefuegt(platz);
      gitter.appendChild(platz);
    });

    karte.appendChild(huelle);
    if (entfernt.length) karte.appendChild(this._schnellzugriffEntfernt(anlage, entfernt));
    // Die eigene Wahl ist Absicht; nur an der Vorgabe steht, dass Plätze fehlen.
    const weitere = alle.filter((eintrag) => !eintraege.includes(eintrag) && !this._anKachel(anlage, eintrag)).length;
    if (weitere > 0 && !hatEigene && !this._anordnen) {
      const satz = weitere === 1 ? "Eine weitere Taste lässt sich unter „Anordnung“ auswählen." : "{n} weitere Tasten lassen sich unter „Anordnung“ auswählen.";
      karte.appendChild(this._hinweisKnoten(this._tMit(satz, { n: weitere })));
    }
    return karte;
  }

  /** Eine Taste oder ein Auswahlfeld; gleichnamige Bedienungen verschiedener Anlagenteile tragen ihren Teil. */
  _schnellzugriffKnoten(roh, auswahl) {
    const titel = roh.anlagenteil ? `${roh.titel} · ${roh.anlagenteil}` : roh.titel;
    if (auswahl) {
      const huelle = this._auswahlFeld(roh.titel, roh.entity, roh.hilfe, undefined, titel, roh.frage);
      this._anlagenteilAnhaengen((huelle.querySelector(".beschriftung") || {}).firstChild, roh);
      return huelle;
    }
    const taste = this._bedientaste({ ...roh, titel }, false);
    const beschriftung = taste.querySelector(".beschriftung");
    if (roh.anlagenteil && beschriftung) beschriftung.textContent = roh.titel;
    this._anlagenteilAnhaengen(beschriftung, roh);
    return taste;
  }

  /** Eine gewählte Taste, deren Entität abgeschaltet ist: ausgegraut mit Hinweis und dem Namen ihres Anlagenteils. */
  _schnellzugriffRuhend(roh) {
    const taste = document.createElement("button");
    taste.type = "button";
    taste.className = "taste";
    taste.disabled = true;
    taste.appendChild(this._symbolKnoten(roh.symbol || "mdi:gesture-tap-button"));
    const beschriftung = document.createElement("div");
    beschriftung.className = "beschriftung";
    beschriftung.textContent = roh.titel;
    this._anlagenteilAnhaengen(beschriftung, { anlagenteil: roh.teilname });
    const hinweis = document.createElement("div");
    hinweis.className = "rueckmeldung";
    hinweis.textContent = this._t("Abgeschaltet");
    taste.append(beschriftung, hinweis);
    return taste;
  }

  /** Die Kennungen, die der Schnellzugriff einer Anlage zeigt: die eigene Wahl, sonst die Vorgabe. */
  _schnellzugriffKennungen(anlage) {
    const eigene = (this._einstellungen().schnellzugriff || {})[anlage.id];
    if (Array.isArray(eigene)) return eigene;
    return this._schnellzugriffVorgabe(anlage);
  }

  /** Kennungen, die die Wahl behält: angebotene Tasten und solche mit abgeschalteter Entität. */
  _schnellzugriffVorhanden(anlage) {
    return new Set([...(anlage.schnellzugriff || []), ...(anlage.schnellzugriff_ruhend || [])].map((eintrag) => eintrag.kennung));
  }

  /** Die Wahl einer Anlage speichern; Tasten, die es an der Anlage nicht mehr gibt, fallen dabei weg. */
  _schnellzugriffSetzen(anlage, kennungen) {
    const vorhanden = this._schnellzugriffVorhanden(anlage);
    // Die jüngste Anlage steht hinten; über der Grenze am Server fallen die ältesten weg.
    const bisher = Object.entries(this._einstellungen().schnellzugriff || {}).filter(([id]) => id !== anlage.id);
    const neu = [anlage.id, kennungen.filter((kennung) => vorhanden.has(kennung))];
    const wahl = Object.fromEntries([...bisher, neu].slice(-SCHNELLZUGRIFF_WAHL_ANLAGEN));
    this._einstellungSetzen({ schnellzugriff: wahl }, this._t("Die Auswahl für den Schnellzugriff konnte nicht gespeichert werden."));
  }

  /** Eine Taste hinzufügen oder herausnehmen; die erste eigene Wahl übernimmt die Vorgabe. */
  _schnellzugriffUmschalten(anlage, kennung) {
    const vorhanden = this._schnellzugriffVorhanden(anlage);
    const jetzt = this._schnellzugriffKennungen(anlage).filter((k) => vorhanden.has(k));
    if (jetzt.includes(kennung)) {
      this._schnellzugriffSetzen(anlage, jetzt.filter((k) => k !== kennung));
      return;
    }
    if (jetzt.length >= SCHNELLZUGRIFF_WAHL_MAX) {
      this._melden(this._tMit("Der Schnellzugriff zeigt höchstens {max} Tasten. Erst eine entfernen, dann hinzufügen.", { max: SCHNELLZUGRIFF_WAHL_MAX }));
      return;
    }
    this._schnellzugriffSetzen(anlage, [...jetzt, kennung]);
  }

  _schnellzugriffName(anlage, kennung) {
    const eintrag = [...(anlage.schnellzugriff || []), ...(anlage.schnellzugriff_ruhend || [])].find((e) => e.kennung === kennung);
    return eintrag ? this._zeilenName(eintrag) : "";
  }

  _schnellzugriffPlus(anlage) {
    const plus = this._plusTaste("+ Taste", "Taste hinzufügen", () => this._schnellzugriffAuswahl(anlage), "Schnellzugriff");
    plus.dataset.plus = `schnellzugriff|${anlage.id}`;
    return plus;
  }

  /** Tasten der Vorgabe, die der eigenen Wahl fehlen; ein Tipp holt sie zurück. */
  _schnellzugriffEntfernt(anlage, eintraege) {
    const zeilen = eintraege.map((e) => ({ ...e, teil: e.anlagenteil, symbol: e.symbol || "mdi:gesture-tap-button" }));
    return this._entferntListe(zeilen, `schnellzugriff|${anlage.id}|`, (kennung) => {
      this._tastaturFokus = `[data-wahl="${kennung}"]`;
      this._schnellzugriffUmschalten(anlage, kennung);
    });
  }

  /** Ohne Taste bleibt die Karte stehen und sagt, wie man welche hinzufügt. */
  _schnellzugriffLeer(anlage) {
    const leer = document.createElement("div");
    leer.className = "zp-ohne-fenster befund-ohne";
    const satz = document.createElement("span");
    if (this._anordnen) {
      satz.textContent = this._t("Tasten der Anlage hier hinzufügen.");
      leer.append(this._schnellzugriffPlus(anlage), satz);
    } else {
      satz.textContent = this._t("Noch keine Taste gewählt. Tasten fügst du unter „Anordnung“ hinzu.");
      leer.appendChild(satz);
    }
    return leer;
  }

  /**
   * In der Anordnung: die Taste gesperrt im Rahmen mit Pfeilen und Entfernen. Ziehen und die
   * Pfeiltasten wirken nur am Rahmen; so ändert kein Pfeil den Wert eines Auswahlfelds.
   */
  _schnellzugriffRahmen(anlage, knoten, kennung, kennungen, sichtbar) {
    knoten.setAttribute("inert", "");
    const schieben = (richtung) => {
      const nachbarin = sichtbar[sichtbar.indexOf(kennung) + richtung];
      if (nachbarin) this._schnellzugriffSetzen(anlage, ablegen(kennungen, kennung, nachbarin, richtung < 0));
    };
    const rahmen = this._schieberahmen(knoten, {
      kennung,
      name: this._schnellzugriffName(anlage, kennung),
      sichtbar,
      schieben,
      entfernen: () => {
        const stelle = `schnellzugriff|${anlage.id}`;
        this._tastaturFokus = this._schnellzugriffVorgabe(anlage).includes(kennung) ? `[data-zurueck="${stelle}|${kennung}"]` : `[data-plus="${stelle}"]`;
        this._schnellzugriffSetzen(anlage, kennungen.filter((k) => k !== kennung));
      },
    });
    rahmen.classList.add("schnellzugriff-eintrag");
    rahmen.dataset.wahl = kennung;
    rahmen.setAttribute("tabindex", "0");
    rahmen.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight");
    rahmen.addEventListener("keydown", (ereignis) => {
      const richtung = { ArrowLeft: -1, ArrowRight: 1 }[ereignis.key];
      // Die Pfeiltasten der Leiste bleiben bei ihrer eigenen Taste.
      if (!richtung || ereignis.target !== rahmen) return;
      ereignis.preventDefault();
      if (!sichtbar[sichtbar.indexOf(kennung) + richtung]) return;
      this._tastaturFokus = `[data-wahl="${kennung}"]`;
      schieben(richtung);
    });
    this._ziehenInReihe(rahmen, kennung, kennungen, (neu) => this._schnellzugriffSetzen(anlage, neu));
    return rahmen;
  }

  /** Alle Tasten der Anlage nach Anlagenteil, je mit Häkchen; Antippen fügt hinzu oder nimmt heraus. */
  _schnellzugriffAuswahl(anlage) {
    const gruppen = new Map();
    (anlage.schnellzugriff || []).forEach((eintrag) => {
      const teil = eintrag.kennung.split("|")[0];
      if (!gruppen.has(teil)) gruppen.set(teil, { titel: eintrag.teilname || "", zeilen: [] });
      gruppen.get(teil).zeilen.push([this._schnellzugriffZeile(eintrag), eintrag.kennung]);
    });
    this._wahlfenster({
      klasse: "schnellzugriff-auswahl",
      titel: "Schnellzugriff",
      ort: anlage.name,
      hinweis: "Antippen fügt hinzu oder nimmt heraus.",
      gruppen: [...gruppen.values()],
      gewaehlt: () => new Set(this._schnellzugriffKennungen(anlage)),
      umschalten: (kennung) => this._schnellzugriffUmschalten(anlage, kennung),
      standard: {
        eigen: () => Array.isArray((this._einstellungen().schnellzugriff || {})[anlage.id]),
        tun: () => this._schnellzugriffStandard(anlage),
      },
    });
  }

  /** Die eigene Wahl einer Anlage verwerfen; danach zeigt der Schnellzugriff wieder die Vorgabe. */
  _schnellzugriffStandard(anlage) {
    const bisher = Object.entries(this._einstellungen().schnellzugriff || {}).filter(([id]) => id !== anlage.id);
    this._einstellungSetzen({ schnellzugriff: Object.fromEntries(bisher) }, this._t("Die Auswahl für den Schnellzugriff konnte nicht gespeichert werden."));
  }

  /** Eine Zeile der Auswahl: Häkchen, Name der Taste und ihr Symbol. */
  _schnellzugriffZeile(eintrag) {
    const zeile = document.createElement("button");
    zeile.type = "button";
    zeile.className = "imblick-zeile";
    zeile.dataset.kennung = eintrag.kennung;
    const haken = document.createElement("span");
    haken.className = "imblick-haken";
    haken.appendChild(this._symbolKnoten("mdi:check"));
    const name = document.createElement("span");
    name.className = "imblick-name";
    name.textContent = eintrag.titel;
    zeile.append(haken, name, this._symbolKnoten(eintrag.symbol || "mdi:gesture-tap-button", "imblick-wert"));
    return zeile;
  }

  /** Der Name des Anlagenteils kommt von der Steuerung; er steht neben dem Titel und bleibt unübersetzt. */
  _anlagenteilAnhaengen(ziel, roh) {
    if (!ziel || !roh.anlagenteil) return;
    const teil = document.createElement("span");
    teil.dataset.roh = "";
    teil.textContent = roh.anlagenteil;
    const punkt = document.createElement("span");
    punkt.className = "teil-punkt";
    punkt.textContent = " · ";
    ziel.append(punkt, teil);
  }

  /** Eine Kachel, die einen Befehl auslöst – mit Rückfrage und Rückmeldung; mit Erklärung liegt das „?“ in einer Hülle über ihr. */
  _bedientaste(eintrag, breit) {
    const bereich = eintrag.entity.split(".")[0];
    // Manche Bedienungen melden ihren Zustand woanders: Die Warmwasserladung
    // steht in der Betriebsart oder in ihrer Freigabe.
    const lautAnlage = () => this._ladungLautAnlage(eintrag, true);
    // Zwischen Druck und Antwort der Anlage liegt ein Abrufabstand. Bis dahin
    // gilt, was gedrückt wurde – sonst sähe es aus, als sei nichts passiert.
    const laeuft = () => {
      const echt = lautAnlage();
      const angenommen = this._ladungAnnahme(eintrag.entity, echt);
      return angenommen === null ? echt : angenommen;
    };
    const taste = document.createElement("button");
    taste.className = "taste";
    taste.type = "button";
    taste.appendChild(this._symbolKnoten(eintrag.symbol || "mdi:gesture-tap-button"));
    const beschriftung = document.createElement("div");
    beschriftung.className = "beschriftung";
    beschriftung.textContent = eintrag.titel;
    const rueckmeldung = document.createElement("div");
    rueckmeldung.className = "rueckmeldung";
    taste.append(beschriftung, rueckmeldung);
    let knoten = taste;
    if (eintrag.hilfe) {
      const hinweis = this._fragezeichen(eintrag.titel, eintrag.hilfe);
      hinweis.classList.add("auf-taste");
      knoten = document.createElement("div");
      knoten.className = "taste-huelle";
      knoten.append(taste, hinweis);
    }
    if (breit) knoten.style.marginTop = "10px";

    taste.addEventListener("click", async () => {
      // In der Anordnung steht die Taste gesperrt im Rahmen und löst nichts aus.
      if (taste.disabled || taste.closest("[inert]")) return;
      // **Läuft die Ladung, bricht dieselbe Taste sie ab – und tut sonst
      // nichts.** Die Bedingung darf nicht zusätzlich an der Betriebswahl
      // hängen: Fehlt die, fällt der Druck durch bis zum Auslöser und startet
      // die Ladung **noch einmal**. Von außen sieht das aus, als passiere gar
      // nichts – „lädt gerade" steht sofort wieder da.
      if (laeuft()) {
        // Ein Eingriff, den das Beenden wirklich etwas kostet, fragt zurück.
        // Eine Warmwasserladung abzubrechen ist harmlos und bleibt ein Druck.
        if (
          eintrag.frage_abbrechen &&
          !(await this._bestaetigen(
            eintrag.titel_abbrechen || eintrag.titel,
            eintrag.frage_abbrechen,
            null,
            { ja: eintrag.titel_abbrechen || "Beenden", zurueck: "Zurück", art: "verwerfen" }
          ))
        ) {
          return;
        }
        await this._ladungAbbrechen(eintrag, taste, rueckmeldung);
        return;
      }

      // Zu warm für eine Ladung: Die Anlage nimmt den Auftrag gar nicht an,
      // und die Taste stünde minutenlang auf „wird ausgeführt …". Lieber
      // gleich sagen, warum nichts passiert.
      const zuWarm = (soll) => {
        const ist = eintrag.ist ? this._zahl(eintrag.ist) : null;
        const gemeldet = eintrag.abstand_entity ? this._zahl(eintrag.abstand_entity) : null;
        const kelvin = gemeldet !== null ? gemeldet : Number(eintrag.abstand) || 0;
        // Ist und Soll rechnet Home Assistant in °F um, die Hysterese in K nicht.
        const einheit = ((this._zustand(eintrag.ist) || {}).attributes || {}).unit_of_measurement === "°F" ? "°F" : "°C";
        const abstand = einheit === "°F" ? kelvin * 1.8 : kelvin;
        if (ist === null || soll === null || ist <= soll - abstand) return "";
        const ab = soll - abstand;
        // Ganze Grad; die Zehntel stehen nur da, wenn beide Zahlen sonst gleich wären.
        const zahl = Math.round(ist) === Math.round(ab) ? (wert) => this._zahlText(wert) : Math.round;
        return this._tMit("schon {ist}\u202f{grad}, lädt erst unter {ab}\u202f{grad}", { ist: zahl(ist), ab: zahl(ab), grad: einheit });
      };
      const grund = eintrag.soll ? zuWarm(this._zahl(eintrag.soll)) : "";
      if (grund) {
        this._abgelehnt(taste, rueckmeldung, grund);
        return;
      }

      // Werte, die zum Vorgang gehören, werden im selben Dialog abgefragt und
      // vor dem Auslösen geschrieben – die Messung gilt für genau diese Werte.
      const felder = [];
      if (eintrag.leistung) {
        felder.push(this._zahlenfeld(eintrag.leistung, "Leistung", "%"));
      }
      if (eintrag.laufzeit) {
        felder.push(this._zahlenfeld(eintrag.laufzeit, "Laufzeit", "min"));
      }
      if (eintrag.laden_temperatur) {
        felder.push({ ...this._zahlenfeld(eintrag.laden_temperatur, "Ladetemperatur", "°C"), pruefen: zuWarm });
      }
      let werte = null;
      if (felder.length) {
        werte = await this._bestaetigen(eintrag.titel, eintrag.frage || "", felder, { ja: verbVon(eintrag), art: eintrag.frage_art });
        if (werte === null) return;
      } else if (eintrag.frage && !(await this._bestaetigen(eintrag.titel, eintrag.frage, null, { ja: verbVon(eintrag), art: eintrag.frage_art }))) {
        return;
      }
      taste.disabled = true;
      // Ein neuer Start hat das letzte Wort; ein wartendes Nachsetzen beendete ihn sonst.
      this._abbruchMarke(eintrag.entity);
      try {
        await this._uebertragen(
          rueckmeldung,
          async () => {
            // Der Wert gehört in dieselbe Rückmeldung wie der Auslöser: Als
            // eigener Aufruf davor lief er stumm, und bis „wird übertragen …"
            // erschien, vergingen die Anfragen an die Anlage ohne Anzeige.
            for (const [i, { entity }] of felder.entries()) {
              await this._hass.callService("number", "set_value", {
                entity_id: entity,
                value: werte[i],
              });
            }
            // Auf Standby ist der Kreis abgeschaltet und nimmt den
            // Ladeauftrag nicht an. Nur dann wird vorher umgeschaltet – wer
            // im Heiz- oder Absenkbetrieb lädt, soll den nicht verlieren.
            let vorher = null;
            if (eintrag.betriebswahl && eintrag.betriebswahl_aus && eintrag.betriebswahl_ww) {
              const jetzt = this._zustand(eintrag.betriebswahl);
              // Was jetzt eingestellt ist, gilt als Rückkehrpunkt.
              const bekannt = jetzt && !OHNE_WERT.includes(String(jetzt.state).toLowerCase());
              const aus = new RegExp(eintrag.betriebswahl_aus, "i");
              // Eine Ladung kann von selbst enden; ihr Rückkehrpunkt gilt nur, solange die Betriebswahl noch auf WW steht.
              if (bekannt && !new RegExp(eintrag.betriebswahl_ww, "i").test(jetzt.state)) delete this._wahlVorLadung[eintrag.betriebswahl];
              if (bekannt && aus.test(jetzt.state)) {
                const ww = this._optionWie(eintrag.betriebswahl, eintrag.betriebswahl_ww);
                if (ww) {
                  await this._hass.callService("select", "select_option", {
                    entity_id: eintrag.betriebswahl,
                    option: ww,
                  });
                  // Nur was hier verstellt wurde, wird später zurückgestellt;
                  // sonst genügt zum Abbrechen die Freigabe auf Nein.
                  this._wahlVorLadung[eintrag.betriebswahl] = jetzt.state;
                  vorher = jetzt.state;
                }
              }
            }
            try {
              if (bereich === "button") {
                await this._hass.callService("button", "press", { entity_id: eintrag.entity });
              } else if (bereich === "select" && eintrag.ein_option) {
                await this._hass.callService("select", "select_option", { entity_id: eintrag.entity, option: eintrag.ein_option });
              } else {
                await this._hass.callService(
                  "homeassistant",
                  eintrag.zustand_an ? "turn_on" : "toggle",
                  { entity_id: eintrag.entity }
                );
              }
            } catch (err) {
              // Ohne Ladung bliebe ein abgeschalteter Kreis sonst im WW-Betrieb stehen.
              if (vorher !== null) {
                await this._hass.callService("select", "select_option", { entity_id: eintrag.betriebswahl, option: vorher });
                delete this._wahlVorLadung[eintrag.betriebswahl];
              }
              throw err;
            }
            // Erst hier, nach dem gelungenen Aufruf: Eine abgewiesene
            // Bedienung darf die Taste nicht sperren.
            if (eintrag.zustand_an || eintrag.zustand_wenn) this._ladungAnnehmen(eintrag.entity, true);
          },
          // Bestätigt ist der Auftrag, wenn die Anlage anfängt zu laden.
          // **Ohne die eigene Annahme** – die sagt sonst sofort ja, und die
          // Rückmeldung meldete Erfolg, bevor die Anlage etwas getan hat.
          bereich === "button" ? null : () => lautAnlage()
        );
        this._nachfassen(eintrag);
      } finally {
        zeichnen();
      }
    });

    const zeichnen = () => {
      this._rueckkehrVerwerfen(eintrag);
      const zustand = this._zustand(eintrag.entity);
      const an = laeuft();
      taste.classList.toggle("an", an);
      // Läuft die Ladung, sagt die Taste, was ein Druck jetzt bewirkt.
      const abbrechbar =
        an && !!eintrag.titel_abbrechen && !!(eintrag.betriebswahl || this._ausloeserAbschaltbar(eintrag));
      beschriftung.textContent = this._t(abbrechbar ? eintrag.titel_abbrechen : eintrag.titel);
      taste.classList.toggle("abbrechen", abbrechbar);
      // **Kein zweiter Druck, solange der erste noch unterwegs ist.** Er
      // träfe auf den alten Zustand und kehrte den ersten wieder um.
      // `.taste[disabled]` blendet ab und zeigt den Warte-Zeiger.
      const stumm = !!zustand && zustand.state === "unavailable";
      taste.disabled = stumm || this._ladungWartet(eintrag.entity);
      // Solange eine Übertragung läuft, gehört die Zeile der Rückmeldung.
      if (rueckmeldung.dataset.belegt === "1") return;
      rueckmeldung.className = "rueckmeldung";
      if (stumm) {
        rueckmeldung.textContent = this._t("nicht erreichbar");
        return;
      }
      rueckmeldung.textContent = eintrag.zustand_an || eintrag.zustand_wenn
        ? (!an && this._zuletztLautAnlage(eintrag.zuletzt)) || this._t(an ? "läuft" : "bereit")
        : this._tastenZustand(bereich, zustand, an);
    };
    taste._zeichnen = zeichnen;
    this._bindungen.push(zeichnen);
    return knoten;
  }

  /**
   * Ein Zahlenfeld für den Rückfragedialog, gefüllt aus der Entität.
   *
   * Grenzen, Schrittweite und Einheit stellt die Anlage; die Vorgaben hier
   * greifen nur, solange sie noch nichts gemeldet hat.
   */
  _zahlenfeld(entity, beschriftung, einheit) {
    const zustand = this._zustand(entity);
    const merkmale = (zustand && zustand.attributes) || {};
    return {
      entity,
      beschriftung,
      einheit: merkmale.unit_of_measurement || einheit,
      min: merkmale.min,
      max: merkmale.max,
      step: merkmale.step,
      wert: this._zahl(entity),
    };
  }

  /**
   * Was die Taste nach einem Druck annimmt, bis die Anlage antwortet.
   *
   * Die Anlage wird alle 30 s abgefragt. Ohne diese Annahme stand nach einem
   * „Warmwasser laden abbrechen" bis zum nächsten Abruf unverändert „läuft"
   * da – es sah aus, als sei der Druck ins Leere gegangen.
   */
  _ladungAnnehmen(entity, laeuft) {
    this._ladungAnnahmen = this._ladungAnnahmen || {};
    this._ladungAnnahmen[entity] = { laeuft, seit: Date.now() };
    // Ohne neuen Zustand zeichnet niemand die Taste; die Sperre bliebe über ihre Zeit hinaus.
    this._zeitgeber(() => this._aktualisieren(), SPERRE_MS + 100);
  }

  /**
   * Ist der letzte Druck noch unterwegs? Dann bleibt die Taste gesperrt.
   *
   * Nicht an die Annahme gekoppelt: Die hält bis zu 45 s und wird erst
   * verbraucht, wenn die Anlage dasselbe meldet. Übernimmt sie den Auftrag
   * nicht, bliebe die Taste die ganze Zeit gesperrt.
   */
  _ladungWartet(entity) {
    const merk = this._ladungAnnahmen && this._ladungAnnahmen[entity];
    return !!merk && Date.now() - merk.seit < SPERRE_MS;
  }

  /**
   * Die Annahme, solange sie gilt – sonst `null`.
   *
   * Verbraucht wird sie, sobald die Anlage dasselbe meldet oder die Zeit um
   * ist. Beides muss sein: Ohne das Erste bliebe die Taste nach einer
   * bestätigten Bedienung unnötig gesperrt, ohne das Zweite für immer, wenn
   * die Anlage den Auftrag gar nicht angenommen hat.
   */
  _ladungAnnahme(entity, echt) {
    const merk = this._ladungAnnahmen && this._ladungAnnahmen[entity];
    if (!merk) return null;
    if (echt === merk.laeuft || Date.now() - merk.seit >= ANNAHME_MS) {
      delete this._ladungAnnahmen[entity];
      return null;
    }
    return merk.laeuft;
  }

  /**
   * Ein Eingriff, den die Anlage gar nicht erst annimmt.
   *
   * Zweimal rot aufblitzen und kurz sagen, woran es liegt – danach steht
   * wieder der Zustand da. Ein Dialog wäre für „geht gerade nicht" zu viel,
   * ein stummes Nichts zu wenig.
   */
  /**
   * Eine laufende Warmwasserladung beenden.
   *
   * Beendet wird über **beides**: den Auslöser (`2/16`) zurücknehmen und, wenn
   * bekannt, die Betriebswahl auf den Stand von vor der Ladung stellen. Der
   * Auslöser hat die Ladung gestartet; ihn zurückzunehmen ist die
   * Gegenbewegung.
   *
   * Geht es nicht, sagt die Taste warum. Ein stummes Nichts ist hier das
   * Schlimmste – es sieht aus wie eine kaputte Oberfläche und war es bis
   * 1.5.0 auch: Der Druck landete beim Auslöser und lud erneut.
   */
  async _ladungAbbrechen(eintrag, taste, rueckmeldung) {
    // **Der Auslöser wird immer zurückgenommen.** Er hat die Ladung gestartet;
    // ihn auszuschalten ist die unmittelbare Gegenbewegung und kann nichts
    // verstellen.
    const ausloeser = this._ausloeserAbschaltbar(eintrag) ? eintrag.entity : null;
    const ziel = eintrag.betriebswahl ? this._rueckkehrWahl(eintrag) : null;
    const steht = eintrag.betriebswahl ? this._zustand(eintrag.betriebswahl) : null;
    // **Denselben Wert noch einmal zu schreiben ändert an der Anlage nichts.**
    // Ist der Zustand von vor der Ladung unbekannt – Seite neu geladen, oder
    // am Gerät gestartet –, fällt `_rueckkehrWahl` auf die *aktuelle*
    // Betriebswahl zurück. Als alleiniger Abbruch wäre das ein Schreibvorgang
    // ohne Wirkung: Die Ladung liefe weiter und „wird ausgeführt …" stünde
    // daneben, bis jemand ein zweites Mal drückt.
    const wahlWirkt = !!ziel && !(steht && steht.state === ziel);

    if (!ausloeser && !eintrag.betriebswahl) {
      this._abgelehnt(taste, rueckmeldung, this._t("keine Betriebswahl gefunden"));
      return;
    }
    if (!ausloeser && !wahlWirkt) {
      this._abgelehnt(taste, rueckmeldung, this._t("kein Programm in der Betriebswahl"));
      return;
    }
    taste.disabled = true;
    try {
      const angenommen = await this._uebertragen(
        rueckmeldung,
        async () => {
          // Endet die Ladung, obwohl ein Aufruf scheitert, bietet die Taste keinen zweiten Abbruch mehr an.
          const zweimal = (ruf) => ruf().catch(ruf);
          if (ausloeser) await zweimal(() => this._ausloeserAus(eintrag));
          if (wahlWirkt) {
            await zweimal(() =>
              this._hass.callService("select", "select_option", { entity_id: eintrag.betriebswahl, option: ziel })
            );
          }
          // Ab jetzt gilt „steht" – bis die Anlage widerspricht oder die
          // Annahme verfällt. Erst hier, damit ein abgewiesener Aufruf die
          // Taste nicht sperrt.
          this._ladungAnnehmen(eintrag.entity, false);
        },
        // **Ohne die Ladepumpe.** Die läuft nach (`5/5` „Modus
        // Ladepumpennachlauf"), und solange sie läuft, gälte die Ladung als
        // aktiv: Die Rückmeldung hinge auf „wird ausgeführt …", obwohl das
        // Umschalten längst durch ist.
        () => !this._ladungLautAnlage(eintrag, false)
      );
      // Scheitert der Abbruch, braucht der nächste Versuch denselben Rückkehrpunkt.
      if (angenommen) {
        delete this._wahlVorLadung[eintrag.betriebswahl];
        this._abbruchNachsetzen(eintrag, ausloeser);
      }
      this._nachfassen(eintrag);
    } finally {
      // Nicht blind freigeben: Ob die Taste jetzt gesperrt gehört, entscheidet
      // die Annahme, nicht dieser Ablauf.
      if (taste._zeichnen) taste._zeichnen();
      else taste.disabled = false;
    }
  }

  /** Jeder Druck auf die Taste setzt eine neue Marke; ein älteres Nachsetzen endet damit. */
  _abbruchMarke(ausloeser) {
    this._abbruchLauf = this._abbruchLauf || {};
    return (this._abbruchLauf[ausloeser] = (this._abbruchLauf[ausloeser] || 0) + 1);
  }

  /**
   * Einen Abbruch nachsetzen, den die Anlage überging.
   *
   * Erst lesen, dann schreiben: Meldet die Betriebsart weiter eine Ladung,
   * geht die Freigabe noch einmal auf Nein. Nur die Freigabe – sie ist ein
   * Zustand (`2/16`, Nein/Ja) und gefahrlos wiederholbar, ein zusätzlicher
   * Betriebswahl-Befehl macht den Abbruch dagegen unwirksam.
   *
   * Die Ladepumpe zählt nicht mit: Sie läuft nach und belegt keine Ladung.
   */
  async _abbruchNachsetzen(eintrag, ausloeser) {
    if (!ausloeser) return;
    const marke = this._abbruchMarke(ausloeser);

    for (let versuch = 0; versuch < ABBRUCH_VERSUCHE; versuch++) {
      await new Promise((weiter) => this._zeitgeber(weiter, ABBRUCH_PAUSE_MS));
      if (this._abbruchLauf[ausloeser] !== marke || !this._hass) return;
      if (!this._ladungLautAnlage(eintrag, false)) return;
      try {
        await this._ausloeserAus(eintrag);
      } catch (err) {
        console.warn("HeatNexus: Abbruch liess sich nicht wiederholen", err);
        return;
      }
      this._nachfassen(eintrag);
    }
  }

  /**
   * Der Eintrag der Betriebswahl, auf den nach einer Ladung zurückgestellt wird.
   *
   * Erste Wahl ist der Zustand **vor** der Ladung – blind auf ein Programm zu
   * stellen beendete sonst stillschweigend einen laufenden Heiz- oder
   * Absenkbetrieb. Ist er unbekannt (etwa nach einem Neuladen der Seite oder
   * wenn die Ladung am Gerät gestartet wurde), greift das Zeitprogramm.
   */
  _rueckkehrWahl(eintrag) {
    const gemerkt = this._wahlVorLadung[eintrag.betriebswahl];
    const jetzt = this._zustand(eintrag.betriebswahl);
    const bekannt = !!jetzt && !OHNE_WERT.includes(String(jetzt.state).toLowerCase());
    // Wer die Betriebswahl während der Ladung selbst umstellt, behält seine Wahl.
    const verstellt = bekannt && !!eintrag.betriebswahl_ww && !new RegExp(eintrag.betriebswahl_ww, "i").test(jetzt.state);
    if (gemerkt && !verstellt) return gemerkt;
    // **Nie ein Programm raten.** Den ersten Eintrag zu nehmen, der wie ein
    // Zeitprogramm aussieht, geht bis zum zweiten Druck gut: Dann ist der
    // gemerkte Zustand verbraucht, die Ladung aber noch als laufend gemeldet –
    // und die Taste stellte die Anlage kommentarlos auf ein Programm, das
    // niemand gewählt hat.
    //
    // Ist der Zustand von vor der Ladung unbekannt, wird stattdessen die
    // **aktuelle** Betriebswahl erneut geschrieben. Sie ist die dauerhafte
    // Wahl; die Ladung liegt nur vorübergehend darüber. Sie erneut zu setzen
    // beendet den vorübergehenden Zustand und kann nichts verstellen – sie
    // steht ja schon so.
    return bekannt ? jetzt.state : null;
  }

  /**
   * Den Rückkehrpunkt vergessen, sobald die Betriebswahl auf einer dritten Wahl steht.
   *
   * Dann hat der Nutzer selbst umgestellt. Der Stand von vor der Ladung zählt nicht:
   * Kurz nach dem Start kann ihn noch eine alte Lesung melden.
   */
  _rueckkehrVerwerfen(eintrag) {
    const gemerkt = this._wahlVorLadung[eintrag.betriebswahl];
    if (!gemerkt || !eintrag.betriebswahl_ww || !this._hatWert(eintrag.betriebswahl)) return;
    const { state } = this._zustand(eintrag.betriebswahl);
    if (state !== gemerkt && !new RegExp(eintrag.betriebswahl_ww, "i").test(state)) delete this._wahlVorLadung[eintrag.betriebswahl];
  }

  /**
   * Ob die Anlage eine Ladung meldet: Betriebsart oder Freigabe `2/16`.
   *
   * Eine Vorgabe auf Zeit („Eco / Comfort“) verdeckt die Ladung in der Betriebsart;
   * die Freigabe steht dann weiter auf Ja. Die Ladepumpe läuft auch bei einer Ladung
   * nach Programm; neben einem Schalter `2/16` zählt sie deshalb nicht.
   */
  _ladungLautAnlage(eintrag, mitPumpe) {
    if (this._laedtLautBetriebsart(eintrag)) return true;
    if (this._ausloeserAn(eintrag)) return true;
    if (eintrag.zustand_an) {
      const zustand = this._zustand(eintrag.zustand_an);
      if (zustand && !OHNE_WERT.includes(String(zustand.state).toLowerCase())) return false;
    }
    const schalter = (eintrag.entity || "").startsWith("switch.");
    if (mitPumpe && !schalter && eintrag.zustand_pumpe && this._istAn(eintrag.zustand_pumpe)) return true;
    return this._istAn(eintrag.entity);
  }

  /** Ein Schalter, eine Auswahl Nein/Ja oder eine Taste mit Gegentaste lässt sich zurücknehmen. */
  _ausloeserAbschaltbar(eintrag) {
    const bereich = (eintrag.entity || "").split(".")[0];
    if (bereich === "button") return !!eintrag.abbrechen;
    return bereich === "switch" || (bereich === "select" && !!eintrag.aus_option);
  }

  _ausloeserAn(eintrag) {
    const bereich = (eintrag.entity || "").split(".")[0];
    if (bereich === "switch") return this._istAn(eintrag.entity);
    if (bereich !== "select" || !eintrag.ein_option) return false;
    const zustand = this._zustand(eintrag.entity);
    return !!zustand && zustand.state === eintrag.ein_option;
  }

  async _ausloeserAus(eintrag) {
    if (eintrag.abbrechen) {
      await this._hass.callService("button", "press", { entity_id: eintrag.abbrechen });
    } else if (eintrag.entity.startsWith("select.")) {
      await this._hass.callService("select", "select_option", { entity_id: eintrag.entity, option: eintrag.aus_option });
    } else {
      await this._hass.callService("switch", "turn_off", { entity_id: eintrag.entity });
    }
  }

  /**
   * Lädt die Anlage laut Betriebsart – ohne die nachlaufende Ladepumpe.
   *
   * Für die Anzeige zählt die Pumpe nur ohne Schalter `2/16` mit. Für die
   * Bestätigung eines Abbruchs zählt sie nie.
   */
  _laedtLautBetriebsart(eintrag) {
    if (!eintrag.zustand_an) return false;
    const zustand = this._zustand(eintrag.zustand_an);
    if (!zustand || OHNE_WERT.includes(String(zustand.state).toLowerCase())) return false;
    return (eintrag.zustand_wenn || []).includes(zustand.state);
  }

  _abgelehnt(taste, anzeige, grund) {
    anzeige.dataset.belegt = "1";
    anzeige.className = "rueckmeldung fehler";
    anzeige.textContent = grund;
    taste.classList.remove("blinkt");
    // Neustart der Animation erzwingen: Ohne das Auslesen läuft sie beim
    // zweiten Druck nicht noch einmal.
    void taste.offsetWidth;
    taste.classList.add("blinkt");
    this._zeitgeber(() => taste.classList.remove("blinkt"), 1200);
    this._freigeben(anzeige, RUECKMELDUNG_MS);
  }
  };
