/**
 * Karte „Heizkreise und Warmwasser“ der Übersicht: je Heizkreis und je Speicher eine Kachel.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Kachel zeigt groß den
 * Istwert; am Fuß steht der Sollwert mit − und + oder die Taste der Warmwasserladung.
 */

import { ANNAHME_MS, SCHNELLZUGRIFF_WAHL_MAX } from "../ordnung.js";
import { farbe, naechsterWechsel, tagText, uhrzeit, wertJetzt } from "../zeitprogramm.js";
import { KEIN_WERT, wertZeigen } from "./werte.js";
import { tageszeitText } from "./zeit.js";

// So lange nach dem letzten Druck auf − oder + geht der Sollwert an die Anlage.
export const SOLL_PAUSE_MS = 900;

const TAG_MINUTEN = 24 * 60;
const LADEN = "warmwasser_laden";
// Tasten des Schnellzugriffs, die auch am Fuß einer Kachel in „Im Blick“ stehen können.
const PFLEGE = { reinigung: "pflege_reinigung", hauptreinigung: "pflege_hauptreinigung" };

/**
 * Ob das Warmwasserprogramm gerade lädt und wann das wechselt. Laden heißt: über dem niedrigsten
 * Wert der Woche. `null` ohne Programm oder ohne Wechsel.
 */
export function ladephase(bloecke, zeit) {
  const werte = (bloecke || []).flatMap((block) => block.punkte.map((punkt) => punkt.wert));
  const tiefster = Math.min(...werte);
  const stufen = (bloecke || []).map((block) => ({
    ...block,
    punkte: block.punkte.map((punkt) => ({ ...punkt, wert: punkt.wert > tiefster ? 1 : 0 })),
  }));
  const wechsel = naechsterWechsel(stufen, zeit);
  return wechsel ? { laedt: wertJetzt(stufen, zeit) === 1, tage: wechsel.tage, tag: wechsel.tag, minute: wechsel.minute } : null;
}

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined) el.textContent = text;
  return el;
}

/**
 * Wie viele von höchstens `platz` Spalten `anzahl` Kacheln füllen, ohne dass eine allein in der letzten Reihe steht.
 * Geht das nicht auf, bleibt es bei allen Spalten, und die letzte Kachel nimmt ihre Reihe ein (`rest`).
 */
export function kachelspalten(anzahl, platz) {
  const hoechstens = Math.max(1, Math.min(anzahl, platz));
  for (let spalten = hoechstens; spalten > 1; spalten -= 1) {
    if (anzahl % spalten !== 1) return { spalten, rest: false };
  }
  return { spalten: hoechstens, rest: anzahl > 1 };
}

export const KreiskachelnMixin = (Basis) =>
  class extends Basis {
    // Je Thermostat der Sollwert, der noch nicht bestätigt ist; er überlebt jeden Neuaufbau.
    _sollEntwuerfe = new Map();

    // Anlagen, deren „Weitere Werte“ offen stehen; auch das überlebt jeden Neuaufbau.
    _weitereWerteOffen = new Set();

    /**
     * Die Karten für Heizkreise und Warmwasser. Ist nur eine der beiden ausgeblendet, stehen sie getrennt
     * unter ihren gewohnten Kennungen; so gilt eine gespeicherte Anordnung weiter.
     */
    _kreiskarten(anlage, imBild) {
      const speicher = this._warmwasserSpeicher(anlage);
      // Die Sperre steht an der Kachel des Speichers; am Heizkreis nur, wenn dort keine zu sehen ist.
      const amSpeicher = new Set(this._uebersichtAusgeblendet(anlage, "warmwasser") ? [] : speicher.map((s) => s.sperre && s.sperre.ist));
      const kreise = (anlage.heizkreise || []).map((kreis) => {
        const doppelt = kreis.warmwasser_sperre && amSpeicher.has(kreis.warmwasser_sperre.ist);
        return this._heizkreiskachel(doppelt ? { ...kreis, warmwasser_sperre: null } : kreis);
      });
      const wasser = speicher.map((eintrag) => this._warmwasserkachel(eintrag));
      const zeilen = this._warmwasserzeilen(anlage, imBild, speicher);
      const mitWasser = wasser.length > 0 || zeilen.length > 0;
      const getrennt = this._uebersichtAusgeblendet(anlage, "heizkreise") !== this._uebersichtAusgeblendet(anlage, "warmwasser");
      if (kreise.length && mitWasser && !getrennt) {
        const karte = this._kreiskarte(anlage, "heizkreise", "Heizkreise und Warmwasser", ["Heizkreise", "Warmwasser"], [...kreise, ...wasser], zeilen);
        return [{ ...karte, umfasst: ["warmwasser"] }];
      }
      return [
        ...(kreise.length ? [this._kreiskarte(anlage, "heizkreise", "Heizkreise", ["Heizkreise"], kreise, [])] : []),
        ...(mitWasser ? [this._kreiskarte(anlage, "warmwasser", "Warmwasser", ["Warmwasser"], wasser, zeilen)] : []),
      ];
    }

    _kreiskarte(anlage, id, titel, hilfen, kacheln, zeilen) {
      const texte = hilfen.map((name) => (this._hilfe || {})[name]).filter(Boolean);
      const hilfe = texte.map((text) => this._t(text)).join("\n\n") || undefined;
      const karte = this._karte(titel, hilfe);
      if (kacheln.length) {
        const huelle = knoten("div", "kreiskacheln-huelle");
        const gitter = knoten("div", "kreiskacheln");
        // In der Anordnung verstellt kein Klick etwas an der Anlage.
        if (this._anordnen) gitter.setAttribute("inert", "");
        gitter.append(...kacheln);
        // Wie viele Spalten Platz haben, weiß erst der Stil; er nimmt daraus die passende Zahl.
        [2, 3, 4, 5].forEach((platz) => {
          const { spalten, rest } = kachelspalten(kacheln.length, platz);
          gitter.style.setProperty(`--spalten-${platz}`, String(spalten));
          gitter.style.setProperty(`--rest-${platz}`, rest ? "1 / -1" : "auto");
        });
        huelle.appendChild(gitter);
        karte.appendChild(huelle);
      }
      // Unter Kacheln stehen die übrigen Werte eingeklappt; ohne Kachel sind sie der Inhalt der Karte.
      if (kacheln.length && zeilen.length) karte.appendChild(this._weitereWerte(anlage, zeilen));
      else zeilen.forEach((zeile) => karte.appendChild(zeile));
      return { id, titel, knoten: karte, hilfe, breite: kacheln.length > 2 ? 2 : 1 };
    }

    /** Die Klappzeile „Weitere Werte“, ab Werk zu. */
    _weitereWerte(anlage, zeilen) {
      const liste = knoten("details", "es-klappliste kreiskachel-weitere");
      liste.open = this._weitereWerteOffen.has(anlage.id);
      liste.addEventListener("toggle", () => this._weitereWerteOffen[liste.open ? "add" : "delete"](anlage.id));
      const kopf = knoten("summary");
      kopf.append(knoten("span", null, this._t("Weitere Werte")), this._symbolKnoten("mdi:chevron-down", "pfeil"));
      liste.append(kopf, ...zeilen);
      return liste;
    }

    /** Rahmen, Name, Unterzeile und Istwert; ein Klick öffnet die Detailansicht von `entity`. */
    _kreiskachel(name, entity) {
      const rahmen = knoten("div", "kachel-rahmen kreiskachel");
      rahmen.setAttribute("role", "group");
      const flaeche = knoten("div", "befund-kachel");
      const titel = knoten("div", "kreiskachel-name", name);
      titel.dataset.roh = "";
      const unter = knoten("div", "kreiskachel-unter");
      const wert = knoten("div", "befund-kachelzahl kreiskachel-wert");
      const zahl = knoten("span", "zahl");
      const einheit = knoten("small");
      wert.append(zahl, einheit);
      flaeche.append(titel, unter, wert);
      rahmen.setAttribute("aria-label", name);
      rahmen.appendChild(this._klickbar(flaeche, entity));
      return { rahmen, unter, zahl, einheit };
    }

    /** Eine Temperatur ohne Einheit: in °C immer mit einer Nachkommastelle, in °F meldet Home Assistant ganze Grad. */
    _kachelgrad(wert, grad = this._gradEinheit()) {
      return this._festeZahl(wert, grad === "°F" ? 0 : 1, 1);
    }

    /** Den Istwert eintragen und die Kachel nach Wunsch färben; ohne Messwert steht ein Strich ohne Einheit. */
    _kreiskachelWert({ rahmen, zahl, einheit }, ist, art, grad = this._gradEinheit()) {
      const vorhanden = Number.isFinite(ist);
      wertZeigen(zahl, vorhanden ? this._kachelgrad(ist, grad) : KEIN_WERT);
      einheit.textContent = vorhanden ? grad : "";
      const bunt = vorhanden && this._stilwahl("kreisfarbe") === "temperatur";
      rahmen.classList.toggle("bunt", bunt);
      if (!bunt) return;
      const celsius = grad === "°F" ? (ist - 32) / 1.8 : ist;
      const skala = { art, ...this._zpFarbwahl((schluessel) => this._stilwahl(schluessel)) };
      rahmen.style.setProperty("--kachel-ton", farbe(celsius, skala));
    }

    // -----------------------------------------------------------------
    // Heizkreis
    // -----------------------------------------------------------------
    _heizkreiskachel(kreis) {
      const kachel = this._kreiskachel(kreis.titel, kreis.entity);
      const { rahmen, unter } = kachel;
      if (kreis.automatik) rahmen.appendChild(this._automatikAbzeichen(kreis.automatik));
      const stell = knoten("div", "kachel-stell");
      const taste = (zeichen, name, richtung) => {
        const knopf = knoten("button", null, zeichen);
        knopf.type = "button";
        knopf.setAttribute("aria-label", this._t(name));
        knopf.addEventListener("click", () => this._sollStellen(kreis, richtung));
        return knopf;
      };
      const runter = taste("−", "Sollwert senken", -1);
      const hoch = taste("+", "Sollwert anheben", 1);
      const mitte = knoten("span", "kreiskachel-soll");
      mitte.setAttribute("aria-live", "polite");
      const soll = knoten("span", "soll-zahl");
      mitte.append(knoten("small", null, this._t("Soll")), soll);
      stell.append(runter, mitte, hoch);
      rahmen.appendChild(stell);
      this._bindungen.push(() => {
        const zustand = this._zustand(kreis.entity);
        const attribute = (zustand && zustand.attributes) || {};
        const ist = attribute.current_temperature;
        this._kreiskachelWert(kachel, ist === undefined || ist === null ? NaN : Number(ist), "raum");
        unter.textContent = [
          attribute.preset_mode ? this._presetName(zustand) : "",
          this._restzeit(zustand),
          this._warmwasserSperre(kreis.warmwasser_sperre) ? this._t("Warmwasser gesperrt") : "",
        ].filter(Boolean).join(" · ");
        const wert = this._sollGezeigt(kreis.entity);
        wertZeigen(soll, wert === null ? KEIN_WERT : `${this._kachelgrad(wert)}\u202f${this._gradEinheit()}`);
        const frei = wert !== null && this._sollBedienbar(kreis);
        const { min_temp: min, max_temp: max } = attribute;
        runter.disabled = !frei || (Number.isFinite(min) && wert <= min);
        hoch.disabled = !frei || (Number.isFinite(max) && wert >= max);
      });
      return rahmen;
    }

    _sollBedienbar(kreis) {
      const zustand = this._zustand(kreis.entity);
      return !kreis.gesperrt && !!zustand && !["unavailable", "unknown"].includes(zustand.state);
    }

    /** Der Sollwert der Kachel: der eigene, bis die Anlage ihn meldet, sonst der gemeldete. */
    _sollGezeigt(entity) {
      const gemeldet = ((this._zustand(entity) || {}).attributes || {}).temperature;
      const entwurf = this._sollEntwuerfe.get(entity);
      if (entwurf && entwurf.bis && (gemeldet === entwurf.wert || Date.now() >= entwurf.bis)) this._sollEntwuerfe.delete(entity);
      else if (entwurf) return entwurf.wert;
      return gemeldet === undefined || gemeldet === null || !Number.isFinite(Number(gemeldet)) ? null : Number(gemeldet);
    }

    /** Ein Druck auf − oder +: Die Anzeige folgt sofort, geschrieben wird einmal nach der letzten Pause. */
    _sollStellen(kreis, richtung) {
      const { entity } = kreis;
      const von = this._sollGezeigt(entity);
      if (von === null || this._anordnen || !this._sollBedienbar(kreis)) return;
      const { attributes } = this._zustand(entity);
      const schritt = Number(attributes.target_temp_step) || 0.5;
      const grenze = (wert, sonst) => (Number.isFinite(wert) ? wert : sonst);
      const roh = Math.round((von + richtung * schritt) * 10) / 10;
      const neu = Math.min(Math.max(roh, grenze(attributes.min_temp, -Infinity)), grenze(attributes.max_temp, Infinity));
      if (neu === von) return;
      const entwurf = this._sollEntwuerfe.get(entity) || {};
      if (entwurf.warten) this._zeitgeberLoesen(entwurf.warten);
      Object.assign(entwurf, { wert: neu, warten: null, bis: null });
      this._sollEntwuerfe.set(entity, entwurf);
      if (neu === Number(attributes.temperature) && !entwurf.laeuft && !entwurf.gesendet) {
        // Zurück auf dem gemeldeten Wert, ohne dass etwas hinausging: Es gibt nichts zu schreiben.
        this._sollEntwuerfe.delete(entity);
      } else {
        // `nachholen`: Wer die Seite vorher verlässt, dessen Wert geht sofort hinaus.
        entwurf.warten = this._zeitgeber(() => {
          entwurf.warten = null;
          this._sollSenden(entity, entwurf);
        }, SOLL_PAUSE_MS, true);
      }
      this._aktualisieren();
    }

    /** Den letzten Sollwert schreiben. Während eines Aufrufs wartet ein neuerer Wert, bis dieser fertig ist. */
    async _sollSenden(entity, entwurf) {
      if (entwurf.laeuft) return;
      entwurf.laeuft = true;
      entwurf.gesendet = true;
      const { wert } = entwurf;
      let fehler = null;
      try {
        await this._hass.callService("climate", "set_temperature", { entity_id: entity, temperature: wert }, undefined, false);
      } catch (err) {
        fehler = err;
      }
      entwurf.laeuft = false;
      if (entwurf.warten) return;
      if (entwurf.wert !== wert) {
        await this._sollSenden(entity, entwurf);
        return;
      }
      if (fehler) {
        console.warn("HeatNexus: Sollwert abgelehnt", fehler);
        this._sollEntwuerfe.delete(entity);
      } else {
        entwurf.bis = Date.now() + ANNAHME_MS;
      }
      if (this._abgebaut) return;
      if (fehler) this._melden(this._t("Der Sollwert konnte nicht übertragen werden."));
      else this._zeitgeber(() => this._aktualisieren(), ANNAHME_MS + 100);
      this._aktualisieren();
    }

    // -----------------------------------------------------------------
    // Warmwasser
    // -----------------------------------------------------------------
    /** Die Speicher der Anlage, wie der Reiter Steuerung sie führt; ohne Fühler und Taste bleibt keiner übrig. */
    _warmwasserSpeicher(anlage) {
      const { warmwasser, warmwasser_weitere: weitere } = anlage.steuerung || {};
      return [warmwasser, ...(weitere || [])].filter((eintrag) => eintrag && (eintrag.ist || eintrag.taste));
    }

    _warmwasserkachel(wasser) {
      const name = [this._t("Warmwasser"), wasser.anlagenteil].filter(Boolean).join(" · ");
      const kachel = this._kreiskachel(name, wasser.ist);
      const { rahmen, unter } = kachel;
      if (wasser.taste) rahmen.appendChild(this._ladetaste(wasser.taste));
      this._bindungen.push(() => {
        const zustand = wasser.ist && this._zustand(wasser.ist);
        const grad = zustand && (zustand.attributes || {}).unit_of_measurement;
        this._kreiskachelWert(kachel, zustand ? parseFloat(zustand.state) : NaN, "wasser", grad || undefined);
        unter.textContent = this._ladezeile(wasser);
      });
      return rahmen;
    }

    /** Die Taste des Schnellzugriffs mit derselben Rückfrage, Sperre und Rückmeldung, hier ohne Symbol. */
    _ladetaste(eintrag) {
      const taste = this._bedientaste({ ...eintrag, titel: "Jetzt laden", titel_abbrechen: "Laden beenden", hilfe: "" }, false);
      taste.className = "kachel-fuss kreiskachel-laden";
      if (taste.firstChild && !taste.firstChild.classList.contains("beschriftung")) taste.firstChild.remove();
      if (eintrag.gesperrt) {
        taste.disabled = true;
        this._bindungen.push(() => { taste.disabled = true; });
      }
      return taste;
    }

    /** Was die Ladung gerade bestimmt: Sperre, laufende Einmalladung, eigene Betriebswahl oder das Programm. */
    _ladezeile(wasser) {
      if (this._warmwasserSperre(wasser.sperre)) return this._t("Warmwasser gesperrt");
      if (wasser.taste && this._ladungLautAnlage(wasser.taste, false)) return this._t("Lädt jetzt");
      const wahl = wasser.betriebswahl && this._zustand(wasser.betriebswahl);
      if (wahl && /^standby$/i.test(wahl.state)) return this._text(wasser.betriebswahl);
      const bloecke = wasser.programm && this._bloecke(wasser.programm);
      const jetzt = this._ortszeit();
      const phase = bloecke ? ladephase(bloecke, jetzt) : null;
      if (!phase) return "";
      const zeit = this._ladezeit(phase.minute);
      const tag = tagText(phase.tag, (wort) => this._t(wort));
      const bald = phase.tage === 0 || (phase.tage === 1 && phase.minute < jetzt.minute);
      if (phase.laedt) return bald ? this._tMit("Lädt bis {zeit} Uhr", { zeit }) : this._tMit("Lädt bis {tag}, {zeit} Uhr", { tag, zeit });
      if (phase.tage === 0) return this._tMit("Lädt ab {zeit} Uhr", { zeit });
      return phase.tage === 1 ? this._tMit("Lädt morgen ab {zeit} Uhr", { zeit }) : this._tMit("Lädt {tag} ab {zeit} Uhr", { tag, zeit });
    }

    /** Eine Schaltzeit im Satz: auf Deutsch vor „Uhr“ in 24 Stunden, volle Stunden kurz, sonst wie Home Assistant Uhrzeiten zeigt. */
    _ladezeit(minute) {
      const zeit = uhrzeit(minute % TAG_MINUTEN);
      if (!String(this._panelSprache()).startsWith("de")) return tageszeitText(zeit, this._hass, this._panelSprache());
      return zeit.endsWith(":00") ? String(Number(zeit.slice(0, 2))) : zeit;
    }

    /**
     * Werte, die sonst nirgends in der Übersicht stehen, etwa Sollwert, Ladepumpe und Zirkulation.
     * Von den Zirkulationsprogrammen steht nur das geltende da; ohne bekannte Steuerungsart beide.
     */
    _warmwasserzeilen(anlage, imBild, speicher) {
      const gezeigt = new Set([...imBild, ...speicher.map((eintrag) => eintrag.ist)]);
      // Das Programm steht schon als Ladezeit auf der Kachel.
      speicher.forEach((eintrag) => this._ladezeile(eintrag) && gezeigt.add(eintrag.programm));
      return (anlage.warmwasser || [])
        .filter((eintrag) => !gezeigt.has(eintrag.entity) && (!eintrag.wirkung || !this._zustand(eintrag.wirkung.entity) || this._gilt(eintrag)))
        .map((eintrag) => {
          const zeile = this._statuszeile(eintrag.entity, eintrag.titel);
          // Der Heizkreis unterscheidet gleiche Titel; er bricht um, statt abgeschnitten zu werden.
          zeile.classList.toggle("mit-teil", !!eintrag.anlagenteil);
          this._anlagenteilAnhaengen(zeile.querySelector(".titel"), eintrag);
          return zeile;
        });
    }

    // -----------------------------------------------------------------
    // Schnellzugriff: Was an einer sichtbaren Kachel steht, fehlt in der Vorgabe
    // -----------------------------------------------------------------
    _anKachel(anlage, eintrag) {
      const art = String(eintrag.kennung).split("|").pop();
      if (art === LADEN) {
        const speicher = this._warmwasserSpeicher(anlage);
        return !this._uebersichtAusgeblendet(anlage, "warmwasser") && speicher.some((s) => s.taste && s.taste.entity === eintrag.entity);
      }
      if (!PFLEGE[art] || !this._befund || this._uebersichtAusgeblendet(anlage, "imblick")) return false;
      const stellen = this._imBlickStellen(anlage);
      const gezeigt = this._imBlickKennungen(anlage.id, stellen);
      // „Erledigt“ am Fuß der Kachel drückt dieselbe Taste wie der Schnellzugriff.
      const drueckt = (b) => Boolean(this._befundAktion(b)) && [b.eingabe.erledigt, b.eingabe.zuruecksetzen].includes(eintrag.entity);
      return stellen.some((s) => s.b.art === PFLEGE[art] && drueckt(s.b) && gezeigt.includes(this._befundKennung(s)));
    }

    /** Die Vorgabe ohne Tasten, die an einer Kachel stehen; für sie rücken die nächsten nach. */
    _schnellzugriffVorgabe(anlage) {
      const frei = (anlage.schnellzugriff || []).filter((eintrag) => !this._anKachel(anlage, eintrag));
      const vorgabe = frei.filter((eintrag) => eintrag.vorgabe);
      const platz = (anlage.schnellzugriff || []).filter((eintrag) => eintrag.vorgabe).length - vorgabe.length;
      const nachgerueckt = frei.filter((eintrag) => !eintrag.vorgabe).slice(0, platz);
      return frei
        .filter((eintrag) => vorgabe.includes(eintrag) || nachgerueckt.includes(eintrag))
        .slice(0, SCHNELLZUGRIFF_WAHL_MAX)
        .map((eintrag) => eintrag.kennung);
    }

    /** Erst die geladene Auswertung zeigt, welche Kacheln eine Taste tragen; ändert das die Vorgabe, baut die Übersicht neu. */
    _imBlickAlle() {
      super._imBlickAlle();
      if (!this._gebaut || this._reiter !== "uebersicht") return;
      const anders = this._anlagen().some((anlage) => {
        const gezeigt = this._schnellzugriffStand.get(anlage.id);
        return gezeigt !== undefined && gezeigt !== this._schnellzugriffKennungen(anlage).join();
      });
      if (!anders) return;
      this._gebaut = false;
      this._zeichnenAnOrt();
    }

    // Je Anlage die Tasten, mit denen der Schnellzugriff zuletzt gebaut wurde.
    _schnellzugriffStand = new Map();

    _schnellzugriff(anlage) {
      this._schnellzugriffStand.set(anlage.id, this._schnellzugriffKennungen(anlage).join());
      return super._schnellzugriff(anlage);
    }
  };
