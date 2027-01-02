/**
 * Karte „Im Blick“ der Übersicht: Kennwerte aus Auswertung und Wartung, die der Nutzer dort sehen will.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Die Wahl gilt je Nutzer und
 * je Anlage und liegt bei den Einstellungen der Oberfläche; ohne eigene Wahl gilt eine Vorgabe.
 * In der Anordnung wählt „+“ aus allen Kennwerten; Kacheln lassen sich entfernen, ziehen und mit
 * den Pfeiltasten verschieben.
 */

import { IM_BLICK_ANLAGEN, IM_BLICK_MAX, ablegen } from "../ordnung.js";
import { pflegeDerZeilen } from "../statusplatz.js";
import { StatuswahlMixin } from "./statuswahl.js";

// Kennwerte, die im Wahlfenster unter „Passt zu dieser Karte“ stehen, auch ohne Platz in der Vorgabe.
const PASST = ["pflege", "brennstoff"];
// Grenzwerte der Wärmepumpe; mit einem Wert stehen sie auch ohne Hinweis in der Vorgabe.
const GRENZWERTE = ["wp_starts", "wp_eheizung", "wp_volumenstrom"];
const ALLE_GRUPPEN = ["heizkreis", "kessel", "waermepumpe", "pflege", "brennstoff", "strom"];

function knoten(tag, klasse, text) {
  const el = document.createElement(tag);
  if (klasse) el.className = klasse;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

export const BefundBlickMixin = (Basis) =>
  class extends StatuswahlMixin(Basis) {
    /** Alle Kennwerte einer Anlage, wie Auswertung und Wartung sie zeigen. */
    _imBlickStellen(anlage) {
      return this._befundGruppenVon(anlage, ALLE_GRUPPEN).flatMap((gruppe) => gruppe.stellen);
    }

    /**
     * Ohne eigene Wahl: der eingetragene Vorrat, die nächste Pflege, die jemand erledigen muss, die Pflege zu jeder Restlaufzeit,
     * die deshalb im Systemstatus fehlt, jeder Hinweis und die Grenzwerte der Wärmepumpe; Ausgeblendetes fehlt.
     */
    _imBlickVorgabe(alle) {
      const stellen = alle.filter((stelle) => !this._imBlickVerborgen(stelle));
      const mitFrist = stellen.filter((s) => s.b.art.startsWith("pflege_") && s.b.art !== "pflege_ascheaustragung" && s.b.wert !== null && s.b.wert !== undefined);
      const naechste = [...mitFrist].sort((a, b) => a.b.wert - b.b.wert)[0];
      const anlage = alle.length ? this._imBlickAnlage(alle[0].anlageId) : {};
      const statt = this._statusBestand(anlage)
        ? []
        : pflegeDerZeilen(this._statusRohzeilen(anlage), this._statusQuellen(anlage), alle.map((s) => this._statusKennwert(s)));
      const gewaehlt = [
        stellen.find((s) => s.b.art === "brennstoff" && s.b.grund !== "vorrat"),
        naechste,
        ...stellen.filter((s) => statt.includes(this._befundKennung(s))),
        ...stellen.filter((s) => this._befundZaehltAlsHinweis(s)),
        ...stellen.filter((s) => GRENZWERTE.includes(s.b.art) && !this._befundLeer(s.b)),
      ].filter(Boolean);
      return [...new Set(gewaehlt.map((s) => this._befundKennung(s)))].slice(0, IM_BLICK_MAX);
    }

    /** Ausgeblendet ist eine Gruppe der Auswertung oder in der Wartung die Karte Pflege oder Brennstoff. */
    _imBlickVerborgen(stelle) {
      if (this._befundGruppenVersteckt().has(stelle.gruppe)) return true;
      const art = String(stelle.gruppe || "").split("|")[1];
      if (art !== "pflege" && art !== "brennstoff") return false;
      const karten = ((this._anordnung || {}).wartung || {}).versteckt || [];
      return karten.includes(`${stelle.anlageId}|${art}`);
    }

    /** Die Kennungen, die die Übersicht für eine Anlage zeigt: die eigene Wahl, sonst die Vorgabe. */
    _imBlickKennungen(anlageId, stellen) {
      const eigene = (this._einstellungen().im_blick || {})[anlageId];
      return Array.isArray(eigene) ? eigene : this._imBlickVorgabe(stellen);
    }

    _imBlickGewaehlt(stelle) {
      const anlage = this._imBlickAnlage(stelle.anlageId);
      return this._imBlickKennungen(anlage.id, this._imBlickStellen(anlage)).includes(this._befundKennung(stelle));
    }

    _imBlickAnlage(anlageId) {
      return this._anlagen().find((anlage) => anlage.id === anlageId) || { id: anlageId, name: "" };
    }

    /**
     * Einen Kennwert in die Übersicht legen oder herausnehmen. Der erste Klick übernimmt die
     * Vorgabe als eigene Wahl; so lässt sich auch ein vorgegebener Eintrag abwählen.
     */
    _imBlickUmschalten(stelle, { melden = true } = {}) {
      this._imBlickKennungUmschalten(this._imBlickAnlage(stelle.anlageId), this._befundKennung(stelle), { melden });
    }

    _imBlickKennungUmschalten(anlage, kennung, { melden = false } = {}) {
      const jetzt = this._imBlickKennungen(anlage.id, this._imBlickStellen(anlage));
      const drin = jetzt.includes(kennung);
      // Bei voller Liste bleibt die Wahl, wie sie ist; das „+“ bleibt offen, weil die Auswahl auch abheftet.
      if (!drin && jetzt.length >= IM_BLICK_MAX) {
        this._melden(this._tMit("„Im Blick“ zeigt höchstens {max} Kennwerte. Erst einen entfernen, dann anheften.", { max: IM_BLICK_MAX }));
        return;
      }
      this._imBlickSetzen(anlage.id, drin ? jetzt.filter((k) => k !== kennung) : [...jetzt, kennung]);
      this._befundFensterNeu();
      if (melden) this._melden(this._t(drin ? "Aus der Übersicht entfernt." : "Steht jetzt in der Übersicht unter „Im Blick“."));
    }

    /** Die Wahl einer Anlage speichern. */
    _imBlickSetzen(anlageId, kennungen) {
      // Die jüngste Anlage steht hinten; über der Grenze am Server fallen die ältesten weg.
      const bisher = Object.entries(this._einstellungen().im_blick || {}).filter(([id]) => id !== anlageId);
      const imBlick = Object.fromEntries([...bisher, [anlageId, kennungen]].slice(-IM_BLICK_ANLAGEN));
      this._einstellungSetzen({ im_blick: imBlick }, "Die Auswahl für die Übersicht konnte nicht gespeichert werden.");
    }

    /** Der Schalter im Fenster eines Kennwerts; die ganze Zeile schaltet. */
    _imBlickTaste(stelle) {
      const drin = this._imBlickGewaehlt(stelle);
      const taste = knoten("button", "bf-zeile befund-nadel");
      taste.type = "button";
      taste.setAttribute("role", "switch");
      taste.setAttribute("aria-checked", String(drin));
      const spur = knoten("span", `automatik-schalter${drin ? " an" : ""}`);
      spur.appendChild(knoten("i"));
      taste.append(knoten("span", null, this._t("In Übersicht zeigen")), spur);
      taste.addEventListener("click", () => this._imBlickUmschalten(stelle));
      return taste;
    }

    /**
     * Die Karte der Übersicht. Sie steht sofort da und füllt sich, sobald die Auswertung
     * geladen ist; ohne Auswertung für die Anlage verschwindet sie.
     */
    _imBlick(anlage) {
      const karte = this._karte("Im Blick");
      karte.classList.add("befund-karte");
      const inhalt = knoten("div", "befund-imblick");
      karte.appendChild(inhalt);
      const plus = this._anordnen ? this._imBlickPlus(anlage) : null;
      if (plus) this._kopfMarken(karte, plus, this._imBlickEigen(anlage));
      const eintrag = { anlage, karte, inhalt, plus, sicht: this, bindungen: [] };
      this._imBlickKarten = [...(this._imBlickKarten || []), eintrag];
      this._bindungen.push(() => eintrag.bindungen.forEach((binden) => binden()));
      this._imBlickFuellen(eintrag);
      return karte;
    }

    /** Nach dem Laden der Auswertung jede sichtbare Karte „Im Blick“ neu füllen. */
    _imBlickAlle() {
      const karten = this._imBlickKarten || [];
      karten.forEach((eintrag) => eintrag.sicht._imBlickFuellen(eintrag));
      // Mit der Auswertung steht fest, welche Zeilen des Systemstatus schon in einer Kachel stehen.
      const veraltet = ({ sicht, anlage }) => sicht._statusStand && anlage.id in sicht._statusStand && sicht._statusStand[anlage.id] !== sicht._statusVerlegt(anlage);
      if (!karten.some(veraltet)) return;
      this._gebaut = false;
      this._zeichnenAnOrt();
    }

    _imBlickFuellen(ziel) {
      const { anlage, karte, inhalt, plus } = ziel;
      ziel.bindungen = [];
      while (inhalt.firstChild) inhalt.firstChild.remove();
      const stellen = this._imBlickStellen(anlage);
      if (this._befund === undefined) {
        // Der erste Tipp übernimmt die Vorgabe als eigene Wahl; vor dem Laden ist sie leer.
        if (plus) plus.hidden = !this._imBlickEigen(anlage);
        inhalt.appendChild(knoten("div", "befund-leise", this._t(this._ladetext("befund", "Die Auswertung lädt …"))));
        return;
      }
      const kennungen = this._imBlickKennungen(anlage.id, stellen);
      const werte = kennungen.some((kennung) => kennung.startsWith("wert:")) ? this._imBlickWerte(anlage) : [];
      const eintrag = (kennung) => {
        const stelle = stellen.find((s) => this._befundKennung(s) === kennung);
        const wert = stelle ? null : werte.find((w) => w.kennung === kennung);
        return stelle || wert ? { kennung, stelle, wert } : null;
      };
      const gewaehlt = kennungen.map(eintrag).filter(Boolean);
      // Nach einer Wahl fragt die Karte nur, wenn jemand alles entfernt hat; ohne Werte oder Vorgabe wartet sie.
      const abgewaehlt = this._imBlickEigen(anlage) && !kennungen.length;
      karte.hidden = !gewaehlt.length && (!stellen.length || (!abgewaehlt && !plus));
      if (karte.hidden) return;
      const vorgabe = plus && this._imBlickEigen(anlage) ? this._imBlickVorgabe(stellen) : null;
      const entfernt = vorgabe ? vorgabe.filter((kennung) => !kennungen.includes(kennung)) : [];
      // Ohne Kachel steht das „+“ allein im Hinweis statt im Kopf.
      if (plus) plus.hidden = !gewaehlt.length;
      if (!gewaehlt.length) {
        const leer = knoten("div", "zp-ohne-fenster befund-ohne");
        if (plus) leer.append(this._imBlickPlus(anlage), knoten("span", null, this._t("Kennwerte aus Auswertung und Wartung hier anheften.")));
        else leer.appendChild(knoten("span", null, this._t("Noch nichts gewählt. Im Fenster eines Kennwerts steht „In Übersicht zeigen“.")));
        inhalt.appendChild(leer);
        if (entfernt.length) inhalt.appendChild(this._imBlickEntfernt(anlage, stellen, entfernt));
        return;
      }
      const kacheln = knoten("div", "befund-kacheln");
      // Derselbe Kennwert mehrerer Heizkreise oder Kessel trägt seinen Ort im Namen.
      const gezeigt = gewaehlt.map((e) => e.stelle).filter(Boolean);
      const sichtbar = gewaehlt.map((e) => e.kennung);
      const vorher = this._bindungen.length;
      gewaehlt.forEach(({ kennung, stelle, wert }) => {
        // Unter „Bearbeiten“ verschieben die Pfeile die Kachel; die Spur bleibt dann still.
        const kachel = stelle ? this._befundKachel(stelle, this._imBlickName(stelle, gezeigt), { spurTasten: !plus }) : this._wartungWertkachel(wert);
        // Am Element mit dem Fokus: Nach einem Neuaufbau findet `_tastaturFokus` die Kachel darüber wieder.
        if (wert) (kachel.querySelector(".befund-kachel") || kachel).dataset.kennwert = kennung;
        const rahmen = plus ? this._imBlickEintrag(anlage, kennung, kachel, kennungen, sichtbar, wert) : kachel;
        if (vorgabe && !vorgabe.includes(kennung)) this._alsHinzugefuegt(rahmen);
        kacheln.appendChild(rahmen);
      });
      // Die Bindungen gehören der Karte: Füllt sie sich neu, bleiben keine alten Kacheln zurück.
      ziel.bindungen = this._bindungen.splice(vorher);
      ziel.bindungen.forEach((binden) => binden());
      if (plus) kacheln.appendChild(this._imBlickNeueKachel(anlage));
      inhalt.appendChild(kacheln);
      if (entfernt.length) inhalt.appendChild(this._imBlickEntfernt(anlage, stellen, entfernt));
    }

    _imBlickEigen(anlage) {
      return Array.isArray((this._einstellungen().im_blick || {})[anlage.id]);
    }

    /** Kennwerte der Vorgabe, die der eigenen Wahl fehlen. */
    _imBlickEntfernt(anlage, stellen, kennungen) {
      const zeilen = kennungen.map((kennung) => {
        const stelle = stellen.find((s) => this._befundKennung(s) === kennung);
        const pflege = stelle.b.art.startsWith("pflege_");
        return { kennung, titel: this._imBlickName(stelle, stellen) || this._befundTitel(stelle.b), symbol: pflege ? "mdi:broom" : "mdi:chart-line" };
      });
      return this._entferntListe(zeilen, `imblick|${anlage.id}|`, (kennung) => {
        this._tastaturFokus = `.befund-imblick-eintrag [data-kennwert="${kennung}"]`;
        this._imBlickKennungUmschalten(anlage, kennung);
      });
    }

    /** Am Ende der Reihe in der Anordnung: eine leere Kachel, die die Auswahl öffnet. */
    _imBlickNeueKachel(anlage) {
      const kachel = knoten("button", "befund-kachel plus");
      kachel.type = "button";
      const kreis = knoten("span", "plus-kreis");
      kreis.appendChild(this._symbolKnoten("mdi:plus"));
      kachel.append(kreis, knoten("span", "plus-text", this._t("Wert hinzufügen")));
      kachel.addEventListener("click", () => this._imBlickAuswahl(anlage));
      return kachel;
    }

    /** Die Taste „+ Wert“; beschriftet, weil die Leiste darüber ein „+“ für die Breite trägt. */
    _imBlickPlus(anlage) {
      const plus = this._plusTaste("+ Wert", "Wert hinzufügen", () => this._imBlickAuswahl(anlage), "Im Blick");
      plus.dataset.plus = `imblick|${anlage.id}`;
      return plus;
    }

    /**
     * Eine angeheftete Kachel in der Anordnung: im Rahmen mit Pfeilen und Entfernen wie ein Reiter,
     * zum Ziehen wie die Karten. Am Handy gibt es kein Ziehen; dort schieben die Pfeile.
     */
    _imBlickEintrag(anlage, kennung, kachel, kennungen, sichtbar, wert = null) {
      // Die Taste am Fuß ruht beim Anordnen; die Pfeiltasten nimmt die Kachel selbst an.
      const fuss = kachel.querySelector(".kachel-fuss");
      if (fuss) fuss.setAttribute("inert", "");
      const flaeche = kachel.querySelector(".befund-kachel") || kachel;
      const stellen = this._imBlickStellen(anlage);
      const stelle = stellen.find((s) => this._befundKennung(s) === kennung);
      const eintrag = this._schieberahmen(kachel, {
        kennung,
        name: stelle ? this._imBlickName(stelle, stellen) || this._befundTitel(stelle.b) : (wert && wert.titel) || "",
        sichtbar,
        schieben: (richtung) => this._imBlickSchieben(anlage, kennung, kennungen, sichtbar, richtung),
        entfernen: () => {
          const vorgegeben = this._imBlickVorgabe(this._imBlickStellen(anlage)).includes(kennung);
          this._tastaturFokus = vorgegeben ? `[data-zurueck="imblick|${anlage.id}|${kennung}"]` : `[data-plus="imblick|${anlage.id}"]`;
          this._imBlickSetzen(anlage.id, kennungen.filter((k) => k !== kennung));
        },
      });
      eintrag.classList.add("befund-imblick-eintrag");
      this._ziehenInReihe(eintrag, kennung, kennungen, (neu) => this._imBlickSetzen(anlage.id, neu));
      this._imBlickPfeile(flaeche, anlage, kennung, kennungen, sichtbar);
      return eintrag;
    }

    /** Tauscht die Kachel mit ihrer sichtbaren Nachbarin; am Rand bleibt alles, wie es ist. */
    _imBlickSchieben(anlage, kennung, kennungen, sichtbar, richtung) {
      const nachbarin = sichtbar[sichtbar.indexOf(kennung) + richtung];
      if (!nachbarin) return false;
      this._imBlickSetzen(anlage.id, ablegen(kennungen, kennung, nachbarin, richtung < 0));
      return true;
    }

    /**
     * Ohne Maus: Pfeil links und rechts tauschen die Kachel mit ihrer sichtbaren Nachbarin; der Fokus
     * bleibt an ihr. Gespeicherte Kennwerte ohne Kachel behalten ihren Platz in der Liste.
     */
    _imBlickPfeile(kachel, anlage, kennung, kennungen, sichtbar) {
      kachel.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight");
      kachel.addEventListener("keydown", (ereignis) => {
        const richtung = { ArrowLeft: -1, ArrowRight: 1 }[ereignis.key];
        if (!richtung) return;
        ereignis.preventDefault();
        if (!sichtbar[sichtbar.indexOf(kennung) + richtung]) return;
        this._tastaturFokus = `.befund-imblick-eintrag [data-kennwert="${kennung}"]`;
        this._imBlickSchieben(anlage, kennung, kennungen, sichtbar, richtung);
      });
    }

    /** Oben Pflege, Brennstoff und die Vorgabe, darunter alle übrigen Kennwerte und die Werte der Steuerung. */
    _imBlickAuswahl(anlage) {
      const stellen = this._imBlickStellen(anlage);
      const vorgabe = this._imBlickVorgabe(stellen);
      const passend = (s) => vorgabe.includes(this._befundKennung(s)) || PASST.includes(String(s.gruppe).split("|")[1]);
      const kennwert = (ort) => (s) => [this._imBlickZeile(s, stellen, ort ? this._imBlickOrt(s) : ""), this._befundKennung(s)];
      const wert = (w) => [this._wahlzeile(w.titel, w.ort, this._text(w.entity)), w.kennung];
      this._wahlfenster({
        titel: "Im Blick",
        ort: anlage.name,
        hinweis: "Antippen heftet an oder ab.",
        gruppen: this._wahlgruppen(stellen.filter(passend).map(kennwert(false)), [
          ...stellen.filter((s) => !passend(s)).map(kennwert(true)),
          ...this._imBlickWerte(anlage).map(wert),
        ]),
        gewaehlt: () => new Set(this._imBlickKennungen(anlage.id, this._imBlickStellen(anlage))),
        umschalten: (kennung) => this._imBlickKennungUmschalten(anlage, kennung),
        standard: { eigen: () => this._imBlickEigen(anlage), tun: () => this._imBlickStandard(anlage.id) },
      });
    }

    /** Die eigene Wahl einer Anlage verwerfen; danach zeigt „Im Blick“ wieder die Vorgabe. */
    _imBlickStandard(anlageId) {
      const bisher = Object.entries(this._einstellungen().im_blick || {}).filter(([id]) => id !== anlageId);
      this._einstellungSetzen({ im_blick: Object.fromEntries(bisher) }, "Die Auswahl für die Übersicht konnte nicht gespeichert werden.");
    }

    /** Eine Zeile der Auswahl mit dem Wert wie auf der Kachel. */
    _imBlickZeile(stelle, stellen, ort) {
      const leer = this._befundLeer(stelle.b);
      const wert = leer ? this._befundGrundKurz(stelle.b) : this._befundKachelwert(stelle.b);
      return this._wahlzeile(this._imBlickName(stelle, stellen) || this._befundTitel(stelle.b), ort, wert, leer);
    }
  };
