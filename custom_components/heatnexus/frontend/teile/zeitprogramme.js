/**
 * Reiter „Zeitprogramme“: eine Karte je Anlagenteil, darin je Gruppe der geltende Wert und der Balken für heute.
 *
 * Gerechnet wird in ../zeitprogramm.js und ../zeitprogrammseite.js; eingebunden als Mixin in heatnexus-panel.js.
 */

import {
  BEZEICHNUNG_MAX,
  blockraster,
  bloeckeLesen,
  gleich,
  istFensterprogramm,
  mitBezeichnung,
  nachDienst,
  naechsterWechsel,
  ortszeit,
  pruefen,
  TAG_MINUTEN,
  TAGE,
  schaltetNie,
  skala,
  tagesbereich,
  tagText,
  uebersichtKnoten,
  uhrzeit,
  wertebereich,
  wertJetzt,
  zeilenvortag,
} from "../zeitprogramm.js";
import { editorKnoten, zeileneditorKnoten } from "../zeileneditor.js";
import {
  achseKnoten,
  aktiveZuerst,
  blockEinsetzen,
  herausloesen,
  nachbarnZusammenfassen,
  nurLesen,
  tageGleich,
  wahlNamen,
  nachTeilen,
  zeilenStelle,
  tagesspur,
  wertAnzeige,
  zeitliste,
} from "../zeitprogrammseite.js";
import { tageszeitText } from "./zeit.js";

// Ein offener Zeileneditor speichert nicht über einen neueren Stand der Anlage hinweg.
const GEAENDERT = "Das Programm hat sich inzwischen geändert. Nichts wurde gespeichert, die Ansicht zeigt den aktuellen Stand.";

// Bis die Anlage antwortet, kennt die Ansicht den geschriebenen Stand nicht; ein zweites Speichern schriebe über ihn hinweg.
const UNTERWEGS = "Die vorige Änderung wird noch übertragen. Bitte speichere gleich noch einmal.";

const ABGELEHNT = "Die Steuerung hat die Eingabe nicht angenommen.";
const OHNE_ANTWORT = "Die Steuerung hat nicht geantwortet. Ob die Änderung gilt, zeigt der nächste Abruf.";
const STUMM = ["schreiben_nicht_erreichbar", "schreiben_ohne_antwort"];
// Bricht die Verbindung zu Home Assistant ab, kommt statt eines Fehlers eine Zahl.
const schreibhinweis = (fehler) =>
  typeof fehler === "number" || STUMM.includes(fehler && fehler.translation_key) ? OHNE_ANTWORT : ABGELEHNT;

// Zeit- und Impulssteuerung folgen den Schaltzeiten; ohne ein Ein steht die Pumpe.
const OHNE_EIN = "Alle Schaltzeiten der Zeitsteuerung stehen auf Aus. Die Zirkulationspumpe läuft damit nicht.";

// Laut Anleitung steuern Ein- und Ausschaltzeit die Pumpe innerhalb der Freigabezeit.
const LAUFZEIT =
  "In den eingeschalteten Zeiten läuft die Pumpe für die Einschaltzeit und pausiert danach für die Ausschaltzeit. Bei 0 Minuten Ausschaltzeit läuft sie durch. Bei Impulssteuerung startet ein Taster oder Strömungsschalter die Pumpe; nach der Ausschaltzeit ist der nächste Start möglich.";
const PAUSE_TEMPERATUR =
  "Nach der Ausschaltzeit startet die Pumpe auch dann, wenn die Zirkulation noch warm genug ist. Bei 0 Minuten zählt nur die Temperatur.";

const LAUFZEIT_KURZ = { Einschaltzeit: "{dauer} ein", Ausschaltzeit: "{dauer} aus" };

/** Ein Programm ohne Schaltzeit braucht nur eine Zeile. */
const istLeer = (bloecke) => bloecke.every((block) => !block.punkte.length);

// Jetzt-Linie und „ab HH:MM“ rücken auch dann vor, wenn sich an der Anlage nichts ändert.
const UHR_TAKT_MS = 60 * 1000;
// Mindestbreite einer Spalte in Pixeln; eine Karte mit zwei Gruppen belegt zwei Spalten.
const ZP_SPALTE = 340;

// Gelesene Blöcke je Attribut: Home Assistant ersetzt das Attribut bei jeder Änderung;
// solange es dasselbe ist, gilt auch das Gelesene. Die Nummer kennzeichnet den Stand.
const GELESEN = new WeakMap();
let lesestand = 0;

// Titel einer Gruppe, wenn Heizen, Warmwasser und Zirkulation je eine eigene Karte haben.
const GRUPPENNAMEN = { heizen: "Heizen", warmwasser: "Warmwasser", zirkulation: "Zirkulation", puffer: "Puffer" };

// Die Folge, in der das Raster die Karten gebaut hat; laufende rücken davor, die übrigen behalten sie.
const RASTERFOLGE = new WeakMap();

/** Kennung einer aufklappbaren Tageszeile: Programm und Wochentage. */
const zeilenSchluessel = (programm, reihe) => `${programm.entity}#${reihe.tage.join()}`;

export const ZeitprogrammeMixin = (Basis) =>
  class extends Basis {
  /**
   * Eine Karte je Anlagenteil, unter „Darstellung“ wahlweise eine je Gruppe.
   */
  _zeitprogrammeReiter(anlage) {
    this._zeitprogrammUhrStellen();
    const getrennt = this._stilwahl("zp_karten") === "getrennt";
    const teile = nachTeilen(anlage.zeitprogramme).flatMap((teil) => (getrennt ? this._teilGetrennt(teil) : [teil]));
    const karten = teile.map((stueck) => ({
      id: `zeitprogramme:${stueck.kennung || stueck.teil}`,
      titel: stueck.titel || this._teilTitel(stueck),
      knoten: this._teilKarte({ ...stueck, sprache: anlage.sprache }),
      // Die Gruppen stehen nebeneinander, sobald die Karte breit genug ist; eine einzige mit dreien nimmt die ganze Zeile.
      breite: Math.min(2, Math.max(1, stueck.gruppen.length)),
      voll: teile.length === 1 && stueck.gruppen.length > 2,
      spalte: ZP_SPALTE,
    }));
    // Läuft nach den Bindungen der Karten, damit deren Markierung schon steht.
    const knoten = karten.map((karte) => karte.knoten).filter(Boolean);
    this._bindungen.push(() => this._aktiveVorn(knoten));
    this._aufSchaltzeitenWarten(teile.filter((_, stelle) => !karten[stelle].knoten));
    return karten;
  }

  /** Den Reiter einmal neu bauen, sobald ein Teil ohne Karte seine ersten Schaltzeiten bekommt. */
  _aufSchaltzeitenWarten(teile) {
    let offen = teile;
    this._bindungen.push(() => {
      if (!offen.some((teil) => this._hatSchaltzeiten(teil))) return;
      offen = [];
      this._zeitgeber(() => {
        this._gebaut = false;
        this._zeichnenAnOrt();
      }, 0);
    });
  }

  /** Ohne Attribut blocks ist es kein Zeitprogramm, oder es ist noch nicht gelesen. */
  _hatSchaltzeiten(teil) {
    return teil.programme.some((programm) => this._bloecke(programm.entity) !== null);
  }

  /** Die Anlage führt Zeitprogramme, von denen noch keines Schaltzeiten geliefert hat. */
  _programmeUngelesen(anlage) {
    const programme = anlage.zeitprogramme || [];
    return programme.length > 0 && !this._hatSchaltzeiten({ programme });
  }

  /** Die Programme, die an einem Anlagenteil gerade laufen: deren Auswahl bekannt ist und darauf steht. */
  _laufende(teil) {
    return teil.programme.filter(
      (programm) => programm.wirkung && this._bloecke(programm.entity) !== null && this._gilt(programm)
    );
  }

  /**
   * Karten mit laufendem Programm rücken im Raster nach vorn; sonst gilt die Folge, in der das Raster sie gebaut hat.
   * Beim Anordnen gilt dieselbe Folge, damit die Ansicht nicht springt; nur während des Ziehens bleibt sie stehen.
   */
  _aktiveVorn(knoten) {
    const raster = knoten.length && knoten[0].closest ? knoten[0].closest(".raster") : null;
    if (!raster || this._gezogen) return;
    if (!RASTERFOLGE.has(raster)) RASTERFOLGE.set(raster, [...raster.children]);
    const laeuft = (kind) => [kind, ...kind.querySelectorAll(".zp-karte")].some((k) => k.classList.contains("aktiv"));
    const soll = aktiveZuerst(RASTERFOLGE.get(raster), laeuft);
    if (!soll.some((kind, stelle) => raster.children[stelle] !== kind)) return;
    // Umgehängte Knoten verlieren den Fokus; wer per Tastatur in einer Karte stand, bleibt dort.
    const fokus = this.shadowRoot.activeElement;
    raster.append(...soll);
    if (fokus && fokus !== this.shadowRoot.activeElement && raster.contains(fokus)) fokus.focus({ preventScroll: true });
  }

  /** Je Gruppe ein eigener Anlagenteil mit Titel „Anlagenteil · Gruppe“; mit nur einer Gruppe bleibt er ganz. */
  _teilGetrennt(teil) {
    if (teil.gruppen.length < 2) return [teil];
    return teil.gruppen.map((gruppe) => {
      const programme = gruppe.eintraege.flatMap(({ programm, vorlauf }) => [programm, vorlauf].filter(Boolean));
      const name = this._gruppenName(gruppe);
      const titel = this._teilTitel(teil);
      return {
        ...teil,
        programme,
        gruppen: [gruppe],
        kennung: `${teil.teil}:${gruppe.schluessel}`,
        // Nennt der Anlagenteil die Gruppe schon („Warmwasser“), steht sie nicht zweimal.
        titel: titel.toLowerCase().includes(name.toLowerCase()) ? titel : `${titel} · ${name}`,
      };
    });
  }

  /** Gleich benannte Anlagenteile tragen ihr Modell als Titel. */
  _teilTitel(teil) {
    return teil.geraet ? this._t(teil.geraet) : teil.anlagenteil;
  }

  /** Solange der Reiter offen ist, einmal je Minute die Bindungen laufen lassen. */
  _zeitprogrammUhrStellen() {
    if (this._zeitprogrammUhr && this._zeitgeberListe.has(this._zeitprogrammUhr)) return;
    this._zeitprogrammUhr = this._takt(() => {
      if (!this.isConnected || this._reiter !== "zeitprogramme") {
        this._zeitgeberLoesen(this._zeitprogrammUhr);
        this._zeitprogrammUhr = null;
        return;
      }
      this._aktualisieren();
    }, UHR_TAKT_MS);
  }

  /** Die Blöcke eines Programms mit einer Nummer für ihren Stand; 'null', wenn die Entität keine führt. */
  _blockstand(entity) {
    const zustand = this._zustand(entity);
    const roh = zustand && zustand.attributes && zustand.attributes.blocks;
    if (!Array.isArray(roh)) return null;
    if (!GELESEN.has(roh)) GELESEN.set(roh, { bloecke: bloeckeLesen(roh), nummer: (lesestand += 1) });
    return GELESEN.get(roh);
  }

  _bloecke(entity) {
    const stand = this._blockstand(entity);
    return stand ? stand.bloecke : null;
  }

  _ortszeit() {
    const zone = this._hass && this._hass.config && this._hass.config.time_zone;
    return ortszeit(this._jetzt(), zone);
  }

  /** Ob ein Programm gilt: das Heizprogramm bei einer Betriebswahl, das WW-Programm bei allen außer einer. */
  _gilt(programm) {
    const wirkung = programm.wirkung;
    if (!wirkung) return true;
    const zustand = this._zustand(wirkung.entity);
    const text = zustand ? String(zustand.state).toLowerCase() : "";
    if (wirkung.muster_nicht) return !wirkung.muster_nicht.some((muster) => text.includes(muster));
    return text.includes(wirkung.muster) || (!!wirkung.muster_auch && text.includes(wirkung.muster_auch));
  }

  /** Das Zirkulationsprogramm, nach dem die Pumpe nie läuft. Das Temperaturprogramm schaltet nicht. */
  _laeuftNie(programm) {
    return (
      programm.gruppe === "zirkulation" &&
      programm.art !== "wasser" &&
      schaltetNie(this._bloecke(programm.entity))
    );
  }

  /**
   * Ob ein Programm in seiner Gruppe gilt. Ohne bekannte Auswahl gilt ein einzelnes Programm immer;
   * von mehreren lässt sich dann keines als geltend zeigen.
   */
  _giltInGruppe(gruppe, programm) {
    return programm.wirkung ? this._gilt(programm) : gruppe.eintraege.length === 1;
  }

  /** Sichtbare Programme der Gruppe und das geltende. */
  _gruppenStand(gruppe) {
    // Auch das Programm, das gerade nicht gilt, bleibt sichtbar: klein, mit „Aktivieren“.
    const sichtbar = gruppe.eintraege.filter(({ programm }) => this._bloecke(programm.entity) !== null);
    const aktiv = sichtbar.find(({ programm }) => this._giltInGruppe(gruppe, programm)) || null;
    return { sichtbar, aktiv };
  }

  /** Der Stand der Auswahl, an der die Gruppe hängt: „Betriebswahl: Heizbetrieb“. */
  _wahlText(gruppe) {
    const mit = gruppe.eintraege.find(({ programm }) => programm.wirkung);
    const zustand = mit && this._zustand(mit.programm.wirkung.entity);
    if (!zustand) return "";
    const { entity, wahl_name: wahlName } = mit.programm.wirkung;
    const option = this._optionBeschriftung(entity, zustand.state);
    return wahlName ? `${wahlName}: ${option}` : option;
  }

  /** Was eine Gruppe neu aufbaut: Wochentag, Auswahl, Blöcke, geltendes Programm. Die Minute nicht. */
  _gruppenKennung(gruppe, tag) {
    const programme = gruppe.eintraege.flatMap(({ programm, vorlauf }) => [programm, vorlauf].filter(Boolean));
    const teile = programme.map((programm) => {
      const stand = this._blockstand(programm.entity);
      return [programm.entity, stand ? stand.nummer : "-", this._giltInGruppe(gruppe, programm)].join("~");
    });
    const wahl = this._zpWahl ? this._zpWahl.get(this._gruppenSchluessel(gruppe)) : "";
    const offen = this._zpOffen && programme.some((p) => p.entity === this._zpOffen.entity);
    const editor = offen ? `${this._zpOffen.entity}#${this._zpOffen.tage.join()}#${this._zpOffen.hinweis}` : "";
    const benennen = programme.some((p) => p.entity === this._zpBenennen) ? this._zpBenennen : "";
    const auf = [...(this._zpAuf || [])].filter((schluessel) => programme.some((p) => schluessel.startsWith(`${p.entity}#`)));
    const form = `${this._stilwahl("zeitprogramme")}/${this._stilwahl("zp_karten")}`;
    return [tag, this._wahlText(gruppe), wahl, editor, benennen, auf.join(), form, ...teile].join("|");
  }

  /** Die Jetzt-Linien eines Knotens auf die aktuelle Minute setzen, ohne ihn neu zu bauen. */
  _jetztLinienSetzen(knoten, minute) {
    const links = `${(minute / TAG_MINUTEN) * 100}%`;
    knoten.querySelectorAll(".jetzt-linie").forEach((linie) => {
      linie.style.left = links;
    });
  }

  /** Geltender Wert und Zeile der laufenden Minute; der Editor darunter bleibt dabei stehen. */
  _geltendesSetzen(knoten, zeit) {
    knoten.querySelectorAll(".zp-geltend").forEach((zeile) => zeile._stellen && zeile._stellen(zeit));
    knoten.querySelectorAll("[data-von]").forEach((zeile) => {
      const nun = Number(zeile.dataset.von) <= zeit.minute && zeit.minute < Number(zeile.dataset.bis);
      zeile.classList.toggle("nun", nun);
      if (nun) zeile.setAttribute("aria-current", "time");
      else zeile.removeAttribute("aria-current");
    });
  }

  // -------------------------------------------------------------------
  // Karte je Anlagenteil
  // -------------------------------------------------------------------
  /** Ein Anlagenteil ohne echtes Programm bekommt keine Karte. */
  _teilKarte(teil) {
    if (!this._hatSchaltzeiten(teil)) return null;
    const hilfe = (teil.programme.find((programm) => programm.hilfe) || {}).hilfe;
    const karte = this._karte(teil.titel || this._teilTitel(teil), hilfe);
    karte.classList.add("zp-karte");
    const ueberschrift = karte.querySelector("h2");
    if (ueberschrift) ueberschrift.dataset.roh = "";
    // Karten mit laufendem Programm rücken nach vorn; sichtbar sagt es der geltende Wert.
    this._bindungen.push(() => karte.classList.toggle("aktiv", this._laufende(teil).length > 0));
    const gruppen = document.createElement("div");
    gruppen.className = "zp-gruppen";
    const titel = (teil.titel || this._teilTitel(teil)).toLowerCase();
    teil.gruppen.forEach((gruppe) => {
      const name = this._gruppenName(gruppe);
      // Nennt die Karte die Gruppe schon, steht ihr Name nicht zweimal.
      const doppelt = teil.gruppen.length === 1 && titel.includes(name.toLowerCase());
      gruppen.appendChild(this._gruppeKnoten({ ...gruppe, name, doppelt, sprache: teil.sprache }));
    });
    karte.appendChild(gruppen);
    return karte;
  }

  /** „Heizen“, „Warmwasser“ …; ein Programm ohne Gruppe trägt seinen eigenen Namen. */
  _gruppenName(gruppe) {
    const name = GRUPPENNAMEN[gruppe.gruppe];
    return name ? this._t(name) : this._programmTitel(gruppe.eintraege[0].programm);
  }

  _gruppeKnoten(gruppe) {
    const knoten = document.createElement("div");
    knoten.className = "zp-gruppe";
    knoten.dataset.gruppe = gruppe.gruppe || "";
    // Tasten und Rückmeldung überdauern das Neuzeichnen; sonst verlöre ein laufendes Umstellen seine Anzeige.
    const teile = new Map(gruppe.eintraege.map((eintrag) => [eintrag.programm.entity, this._programmTeile(eintrag)]));
    let stand = null;
    this._bindungen.push(() => {
      const zeit = this._ortszeit();
      const kennung = this._gruppenKennung(gruppe, zeit.tag);
      if (kennung !== stand) {
        stand = kennung;
        this._gruppeZeichnen(knoten, gruppe, teile);
      }
      this._jetztLinienSetzen(knoten, zeit.minute);
      this._geltendesSetzen(knoten, zeit);
      this._tastenSetzen(gruppe, teile);
    });
    return knoten;
  }

  _rueckmeldung(programm) {
    const rueckmeldung = document.createElement("div");
    rueckmeldung.className = "rueckmeldung";
    rueckmeldung.dataset.programm = programm.entity;
    return rueckmeldung;
  }

  /** Bedienelemente eines Programms; sie überdauern das Neuzeichnen der Gruppe samt Fokus. */
  _programmTeile({ programm, vorlauf }) {
    const rueckmeldung = this._rueckmeldung(programm);
    const vorlaufRueckmeldung = vorlauf ? this._rueckmeldung(vorlauf) : null;
    const stift = this._zpTaste("", "zp-taste zp-stift", (ereignis) => {
      this._zpBenennen = this._zpBenennen === programm.entity ? null : programm.entity;
      this._zpNamensentwurf = null;
      // Geöffnet steht der Fokus im Namensfeld, geschlossen bleibt er am Stift.
      this._zpNeuMitFokus(this._zpBenennen ? ".zp-bezeichnung" : ".zp-stift", ereignis);
    });
    const beschriftung = document.createElement("span");
    beschriftung.textContent = this._t("Umbenennen");
    stift.append(this._symbolKnoten("mdi:pencil-outline"), beschriftung);
    stift.setAttribute("aria-label", `${this._t("Umbenennen")}: ${this._programmTitel(programm)}`);
    return {
      rueckmeldung,
      vorlaufRueckmeldung,
      stift,
      aktivieren: this._aktivierenTaste(programm, rueckmeldung),
      laufzeiten: this._laufzeiten(programm),
    };
  }

  _zpTaste(text, klasse, aktion) {
    const taste = document.createElement("button");
    taste.type = "button";
    taste.className = klasse;
    taste.textContent = this._t(text);
    taste.addEventListener("click", aktion);
    return taste;
  }

  _tastenSetzen(gruppe, teile) {
    gruppe.eintraege.forEach(({ programm }) => {
      const { aktivieren } = teile.get(programm.entity);
      if (!aktivieren) return;
      const { entity, ziel } = programm.wirkung;
      const laufend = this._wartend.some((vorgang) => vorgang.kennung === entity);
      const leer = istLeer(this._bloecke(programm.entity) || []);
      aktivieren.hidden = this._gilt(programm) || laufend || !this._bietet(entity, ziel) || leer;
    });
  }

  /** Das gewählte Programm der Gruppe, sonst das geltende, sonst das erste. */
  _gezeigt(gruppe, sichtbar, aktiv) {
    const wahl = this._zpWahl && this._zpWahl.get(this._gruppenSchluessel(gruppe));
    return sichtbar.find(({ programm }) => programm.entity === wahl) || aktiv || sichtbar[0] || null;
  }

  /** Gruppen gleichen Namens gibt es in jedem Anlagenteil; das erste Programm macht sie eindeutig. */
  _gruppenSchluessel(gruppe) {
    return gruppe.eintraege.length ? gruppe.eintraege[0].programm.entity : gruppe.schluessel;
  }

  /** Die Ansicht des gezeigten Programms, davor die Warnung einer Pumpe, die nie läuft. */
  _gruppeZeichnen(knoten, gruppe, teile) {
    // Umgehängte Knöpfe verlieren den Fokus; wer per Tastatur dort stand, bleibt dort.
    const fokus = this.shadowRoot.activeElement;
    const { sichtbar, aktiv } = this._gruppenStand(gruppe);
    const gezeigt = this._gezeigt(gruppe, sichtbar, aktiv);
    const inhalt = [];
    // Nur das geltende Programm warnt; eine nicht gewählte Zeitsteuerung ohne Ein stört nicht.
    if (aktiv && this._laeuftNie(aktiv.programm)) {
      const warnung = document.createElement("div");
      warnung.className = "zp-warnung";
      warnung.textContent = this._t(OHNE_EIN);
      inhalt.push(warnung);
    }
    if (gezeigt) inhalt.push(this._programmAnsicht(gruppe, { sichtbar, aktiv, gezeigt }, teile));
    knoten.replaceChildren(...inhalt);
    knoten.hidden = !inhalt.length;
    // Eine Zeile oder die Programmwahl entsteht neu; der Fokus geht an den neuen Knoten derselben Stelle.
    const ziel = this._zpFokus ? knoten.querySelector(this._zpFokus) : null;
    const bleibt = fokus && fokus !== this.shadowRoot.activeElement && knoten.contains(fokus) ? fokus : null;
    if (ziel || bleibt) (ziel || bleibt).focus({ preventScroll: true });
    if (ziel && this._zpMaus) this._ohneRahmen(ziel);
  }

  /** Neu zeichnen und danach das Element mit dieser Auswahl fokussieren, sofern es entsteht. */
  _zpNeuMitFokus(wahl, ereignis = null) {
    this._zpFokus = wahl;
    this._zpMaus = !!ereignis && ereignis.detail > 0;
    this._aktualisieren();
    this._zpFokus = null;
    this._zpMaus = false;
  }

  /** Nach einem Mausklick setzt das Neuzeichnen den Fokus per Skript; den Rahmen zeigt erst die nächste Taste. */
  _ohneRahmen(knoten) {
    knoten.classList.add("ohne-rahmen");
    ["keydown", "blur"].forEach((art) => knoten.addEventListener(art, () => knoten.classList.remove("ohne-rahmen"), { once: true }));
  }

  _zeilenWahl(programm, reihe) {
    return `[data-zeile="${zeilenSchluessel(programm, reihe)}"]`;
  }

  _programmAnsicht(gruppe, stand, teile) {
    const { programm, vorlauf } = stand.gezeigt;
    const eigene = teile.get(programm.entity);
    const knoten = document.createElement("div");
    knoten.className = "zp-programm";
    const kopf = this._programmKopf(gruppe, stand);
    if (kopf) knoten.appendChild(kopf);
    const zeit = this._ortszeit();
    knoten.append(
      this._jetztZeile(gruppe, stand, programm, eigene.aktivieren),
      this._zpLeiste([eigene.rueckmeldung]),
      this._tageszeilen(programm, zeit, eigene, gruppe.sprache, this._wirkt(stand))
    );
    const vorlaufBloecke = vorlauf ? this._bloecke(vorlauf.entity) : null;
    if (vorlaufBloecke && !istLeer(vorlaufBloecke)) {
      const titel = document.createElement("div");
      titel.className = "zp-abschnitt";
      titel.textContent = this._t("Vorlaufwerte");
      knoten.appendChild(titel);
      if (this._wirkt(stand)) knoten.appendChild(this._jetztZeile(gruppe, stand, vorlauf));
      const teileVorlauf = { rueckmeldung: eigene.vorlaufRueckmeldung };
      knoten.append(
        this._tageszeilen(vorlauf, zeit, teileVorlauf, gruppe.sprache, this._wirkt(stand)),
        this._zpLeiste([eigene.vorlaufRueckmeldung])
      );
    }
    this._tipphinweis(knoten);
    if (eigene.laufzeiten) knoten.appendChild(eigene.laufzeiten);
    return knoten;
  }

  /** Lauf und Pause der Zirkulationspumpe, zugeklappt mit beiden Zeiten; ohne Freigabe nur zum Ansehen. */
  _laufzeiten(programm) {
    if (!programm.laufzeiten) return null;
    const schluessel = `laufzeit:${programm.entity}`;
    const stand = document.createElement("span");
    stand.className = "zp-tagname";
    this._bindungen.push(() => {
      stand.textContent = programm.laufzeiten
        .map(({ entity, titel }) => this._tMit(LAUFZEIT_KURZ[titel], { dauer: this._text(entity).replace(/[.,]0(?=\D|$)/, "") }))
        .join(", ");
    });
    const erklaerung = document.createElement("p");
    erklaerung.className = "zp-vortag";
    erklaerung.textContent = this._t(programm.art === "wasser" ? PAUSE_TEMPERATUR : LAUFZEIT);
    const inhalt = document.createElement("div");
    inhalt.append(...programm.laufzeiten.map((zeit) => this._laufzeitZeile(zeit)), erklaerung);
    const zeigen = () => {
      const offen = this._istAuf(schluessel);
      inhalt.hidden = !offen;
      zeile.setAttribute("aria-expanded", String(offen));
      zeile.classList.toggle("offen", offen);
    };
    const zeile = this._klappzeile("Pumpenlaufzeit", stand, () => {
      this._klappen(schluessel);
      zeigen();
    });
    zeigen();
    const knoten = document.createElement("div");
    knoten.className = "zp-laufzeiten";
    knoten.append(zeile, inhalt);
    return knoten;
  }

  _laufzeitZeile({ entity, titel }) {
    if (entity.startsWith("number.")) return this._zahlFeld(titel, entity);
    const zeile = document.createElement("div");
    zeile.className = "status-zeile";
    const name = document.createElement("div");
    name.className = "titel";
    name.textContent = this._t(titel);
    const wert = document.createElement("div");
    wert.className = "wert";
    zeile.append(name, wert);
    this._bindungen.push(() => {
      wert.textContent = this._text(entity);
    });
    return this._klickbar(zeile, entity);
  }

  /** Ob das gezeigte Programm gerade gilt. */
  _wirkt({ aktiv, gezeigt }) {
    return !!aktiv && aktiv === gezeigt;
  }

  /** Name der Gruppe und rechts die Wahl des Programms; bei nur einem Programm dessen eigene Bezeichnung. */
  _programmKopf(gruppe, stand) {
    const { programm } = stand.gezeigt;
    const mehrere = stand.sichtbar.length > 1;
    const zusatz = !mehrere && gruppe.gruppe ? programm.bezeichnung : "";
    if (gruppe.doppelt && !mehrere && !zusatz) return null;
    const kopf = document.createElement("div");
    kopf.className = "zp-kopfzeile";
    if (!gruppe.doppelt) {
      const name = document.createElement("h3");
      name.className = "zp-gruppenname";
      name.textContent = gruppe.name;
      name.dataset.roh = "";
      kopf.appendChild(name);
    }
    if (mehrere) kopf.appendChild(this._programmWahl(gruppe, stand));
    else if (zusatz) kopf.appendChild(this._programmName(zusatz));
    return kopf;
  }

  /**
   * Groß, was gerade gilt, und bis wann; gilt das Programm nicht, steht dort die Auswahl der Anlage mit „Aktivieren“.
   * Mit der Minute ändert sich nur der Text.
   */
  _jetztZeile(gruppe, stand, programm, aktivieren = null) {
    const zeile = document.createElement("div");
    zeile.className = "zp-geltend";
    const wert = document.createElement("b");
    const dazu = document.createElement("span");
    zeile.append(...[wert, dazu, aktivieren].filter(Boolean));
    if (!this._wirkt(stand)) {
      const allein = stand.sichtbar.length === 1 && programm.wirkung;
      zeile.classList.add("ruht");
      wert.textContent = this._t(stand.aktiv || allein ? "Nicht aktiv" : "Kein Programm aktiv");
      dazu.textContent = this._wahlText(gruppe);
      dazu.dataset.roh = "";
      return zeile;
    }
    zeile.dataset.programm = programm.entity;
    zeile._stellen = (zeit) => {
      const text = this._geltendes(programm, zeit, gruppe.sprache);
      if (wert.textContent !== text.wert) wert.textContent = text.wert;
      if (dazu.textContent !== text.dazu) dazu.textContent = text.dazu;
    };
    zeile._stellen(this._ortszeit());
    return zeile;
  }

  /** Als Wert einer Zeile steht bei einem Zeitprogramm, was gerade gilt; die ganze Woche hat dort keinen Platz. */
  _zustandstext(entity) {
    if (!this._hatWert(entity) || !this._bloecke(entity)) return super._zustandstext(entity);
    const anlage = this._anlagen().find((a) => (a.zeitprogramme || []).some((p) => p.entity === entity));
    const programm = anlage ? anlage.zeitprogramme.find((p) => p.entity === entity) : { entity };
    if (!this._gilt(programm)) return this._t("Nicht aktiv");
    const bloecke = this._bloecke(entity);
    const zeit = this._ortszeit();
    const wert = wertJetzt(bloecke, zeit);
    if (wert === null) return this._t("Kein Zeitprogramm");
    const sprache = this._sprachcode(anlage && anlage.sprache);
    const text = wertAnzeige(wert, this._zpGrenzen(bloecke, programm), { t: this._t.bind(this), sprache }).replace("\u00a0", "\u202f");
    const wechsel = naechsterWechsel(bloecke, zeit);
    return wechsel ? `${text} ${this._tMit("bis {zeit} Uhr", this._wechselzeit(wechsel))}` : text;
  }

  /** „23:30“, über Mitternacht „morgen 06:00“ oder mit dem Tag; vor dem deutschen „Uhr“ immer in 24 Stunden. */
  _wechselzeit(wechsel) {
    const t = this._t.bind(this);
    const tag = wechsel.tage ? `${wechsel.tage === 1 ? t("morgen") : tagText(wechsel.tag, t)} ` : "";
    const sprache = this._panelSprache();
    const zeit = uhrzeit(wechsel.minute);
    return { zeit: `${tag}${String(sprache).startsWith("de") ? zeit : tageszeitText(zeit, this._hass, sprache)}` };
  }

  /** Der Wert dieser Minute und sein Ende: Temperatur und „Soll bis 23:30 Uhr“; über Mitternacht mit „morgen“ oder dem Tag. */
  _geltendes(programm, zeit, sprache) {
    const t = this._t.bind(this);
    const bloecke = this._bloecke(programm.entity) || [];
    const wert = wertJetzt(bloecke, zeit);
    if (wert === null) return { wert: t("Kein Zeitprogramm"), dazu: "" };
    const grenzen = this._zpGrenzen(bloecke, programm);
    const grad = !grenzen.schalt && !grenzen.tarif;
    const text = wertAnzeige(wert, grenzen, { t, sprache: this._sprachcode(sprache) });
    const wechsel = naechsterWechsel(bloecke, zeit);
    if (!wechsel) return { wert: text, dazu: t(grad ? "Soll, durchgehend" : "durchgehend") };
    return { wert: text, dazu: this._tMit(grad ? "Soll bis {zeit} Uhr" : "bis {zeit} Uhr", this._wechselzeit(wechsel)) };
  }

  _zpLeiste(knoepfe) {
    const leiste = document.createElement("div");
    leiste.className = "zp-karteleiste";
    leiste.append(...knoepfe.filter(Boolean));
    return leiste;
  }

  /** Stehen die Werte im Balken, zeigt erst Antippen Zeit und Wert eines Abschnitts; ein Satz darunter sagt es. */
  _tipphinweis(knoten) {
    if (this._stilwahl("zeitprogramme") !== "spur" || !knoten.querySelector(".zp-stueck")) return;
    const hinweis = document.createElement("div");
    hinweis.className = "zp-tipphinweis";
    hinweis.textContent = this._t("Antippen zeigt Zeit und Wert.");
    knoten.appendChild(hinweis);
  }

  /** Die Programme einer Gruppe als Aufklappfeld; sie blättert nur, umgestellt wird mit „Aktivieren“. */
  _programmWahl(gruppe, { sichtbar, aktiv, gezeigt }) {
    const wahl = document.createElement("select");
    wahl.className = "zp-wahl";
    wahl.setAttribute("aria-label", `${gruppe.name}: ${this._t("Programm")}`);
    wahl.dataset.zpwahl = this._gruppenSchluessel(gruppe);
    wahl.dataset.roh = "";
    const namen = wahlNamen(sichtbar.map(({ programm }) => this._programmTitel(programm)));
    sichtbar.forEach((eintrag, stelle) => {
      const { entity } = eintrag.programm;
      const option = document.createElement("option");
      option.value = entity;
      option.selected = eintrag === gezeigt;
      // Steht ein anderes Programm im Feld, nennt die Liste das geltende.
      const zusatz = istLeer(this._bloecke(entity) || []) ? "leer" : eintrag === aktiv && aktiv !== gezeigt ? "aktiv" : "";
      option.textContent = zusatz ? `${namen[stelle]} · ${this._t(zusatz)}` : namen[stelle];
      wahl.appendChild(option);
    });
    wahl.value = gezeigt.programm.entity;
    wahl.addEventListener("change", () => {
      if (!this._zpWahl) this._zpWahl = new Map();
      this._zpWahl.set(this._gruppenSchluessel(gruppe), wahl.value);
      this._zpNeuMitFokus(".zp-wahl");
    });
    return wahl;
  }

  /** Zahlen im Klartext folgen dem Zahlenformat des Panels, bei eigener Sprache der Anlage deren. */
  _sprachcode(sprache) {
    return this._zahlSprache(sprache);
  }

  /**
   * Der Balken für heute, darunter je Block eine Zeile zum Aufklappen, die heutige zuerst.
   * Bearbeitet wird in der aufgeklappten Zeile; ein Programm, das sich nur ansehen lässt, hat dort keine Taste.
   */
  _tageszeilen(programm, zeit, eigene, sprache, gilt) {
    const t = this._t.bind(this);
    const bloecke = this._bloecke(programm.entity) || [];
    const liste = document.createElement("div");
    liste.className = "zp-zeilen";
    if (istLeer(bloecke)) {
      const leer = document.createElement("div");
      leer.className = "zp-leer";
      leer.textContent = t("Dieses Programm hat keine Schaltzeiten.");
      liste.append(leer, ...this._detailTasten(programm, eigene, null));
      return liste;
    }
    const grenzen = this._zpGrenzen(bloecke, programm);
    const lesen = nurLesen(programm) || istFensterprogramm(bloecke);
    const reihen = nachbarnZusammenfassen(blockraster(bloecke, t), t);
    if (!lesen) this._zeileAbgleichen(programm, bloecke, reihen);
    const istHeute = (reihe) => reihe.tage.includes(zeit.tag);
    aktiveZuerst(reihen, istHeute).forEach((reihe) => {
      const heute = istHeute(reihe);
      if (heute && reihe.abschnitte.length) liste.appendChild(this._heuteBalken(reihe, grenzen, gilt ? zeit.minute : null, sprache));
      const editor = !lesen && this._zeileOffen(programm, reihe);
      const offen = editor || this._zeileAuf(programm, reihe);
      const zeile = this._tageszeile(reihe, grenzen, { heute, sprache }, (ereignis) => this._zeileUmschalten(programm, reihe, ereignis));
      zeile.dataset.zeile = zeilenSchluessel(programm, reihe);
      zeile.setAttribute("aria-expanded", String(offen));
      zeile.classList.toggle("offen", offen);
      liste.appendChild(zeile);
      if (editor) liste.appendChild(this._zeileneditor(programm, bloecke, grenzen, eigene.rueckmeldung, sprache));
      else if (offen) {
        const bearbeiten = lesen ? null : (ereignis) => this._zeileBearbeiten(programm, reihe, ereignis);
        const detail = this._tagesdetail(reihe, grenzen, { nun: heute && gilt, sprache });
        // Der Name gilt für das ganze Programm; „Umbenennen“ steht deshalb nur bei heute.
        detail.append(...this._detailTasten(programm, heute ? eigene : {}, bearbeiten));
        liste.appendChild(detail);
      }
    });
    liste.addEventListener("keydown", (ereignis) => this._zeilenPfeil(liste, ereignis));
    return liste;
  }

  /** Der Balken für heute mit Achse; unter „Darstellung“ wählbar mit den Werten darin. */
  _heuteBalken(reihe, grenzen, jetzt, sprache) {
    const inSpur = this._stilwahl("zeitprogramme") === "spur";
    const art = { t: this._t.bind(this), sprache: this._sprachcode(sprache), beschriften: inSpur, tippen: inSpur, schmal: !inSpur };
    const heute = document.createElement("div");
    heute.className = "zp-heute";
    heute.append(tagesspur(reihe.abschnitte, grenzen, { ...art, jetzt }), achseKnoten());
    return heute;
  }

  /** „Bearbeiten“ und „Umbenennen“ einer aufgeklappten Zeile, darunter das Namensfeld. */
  _detailTasten(programm, { stift }, bearbeiten) {
    const tasten = [bearbeiten && this._zpTaste("Bearbeiten", "zp-taste zp-bearbeiten", bearbeiten), stift].filter(Boolean);
    if (!tasten.length) return [];
    const leiste = this._zpLeiste(tasten);
    leiste.classList.add("zp-detailtasten");
    const benennt = !!stift && this._zpBenennen === programm.entity;
    if (stift) stift.setAttribute("aria-expanded", String(benennt));
    return benennt ? [leiste, this._benennenKnoten(programm)] : [leiste];
  }

  /** Pfeil auf und ab, Pos1 und Ende wandern zwischen den Tageszeilen einer Liste. */
  _zeilenPfeil(liste, ereignis) {
    const zeilen = [...liste.children].filter((kind) => kind.classList.contains("zp-zeile"));
    const stelle = zeilen.indexOf(ereignis.target);
    const ziel = stelle < 0 ? null : this._pfeilZiel(zeilen, stelle, ereignis.key, false);
    if (!ziel) return;
    ereignis.preventDefault();
    ziel.focus();
  }

  /** Eine Zeile zum Aufklappen: heute „Schaltzeiten“ mit den Tagen, sonst die Tage mit einem schmalen Balken. */
  _tageszeile(reihe, grenzen, { heute, sprache }, umschalten) {
    const t = this._t.bind(this);
    const tag = document.createElement("span");
    tag.className = "zp-tagname";
    tag.textContent = reihe.text;
    if (heute) return this._klappzeile("Schaltzeiten", tag, umschalten);
    return this._aufklappbar("zp-zeile", [tag, this._zeilenBalken(reihe, grenzen, this._sprachcode(sprache))], umschalten);
  }

  /** Eine Klappzeile mit einem Wort vorn und dem kurzen Stand dahinter. */
  _klappzeile(titel, stand, umschalten) {
    const wort = document.createElement("span");
    wort.className = "zp-zeilenwort";
    wort.textContent = this._t(titel);
    return this._aufklappbar("zp-zeile heute", [wort, stand], umschalten);
  }

  _aufklappbar(klasse, inhalt, umschalten) {
    const zeile = document.createElement("div");
    zeile.className = klasse;
    zeile.setAttribute("role", "button");
    zeile.tabIndex = 0;
    zeile.append(...inhalt, this._symbolKnoten("mdi:chevron-down", "zp-pfeil"));
    zeile.addEventListener("click", umschalten);
    zeile.addEventListener("keydown", (ereignis) => {
      if (ereignis.key !== "Enter" && ereignis.key !== " ") return;
      ereignis.preventDefault();
      umschalten();
    });
    return zeile;
  }

  /** Der schmale Balken eines anderen Tags; ein Tag mit nur einem Wert nennt ihn, statt eine Fläche zu zeigen. */
  _zeilenBalken(reihe, grenzen, sprache) {
    const t = this._t.bind(this);
    const zeilen = zeitliste(reihe.abschnitte, grenzen, { t, sprache });
    if (zeilen.length > 1) return tagesspur(reihe.abschnitte, grenzen, { t, sprache, schmal: true });
    const text = document.createElement("span");
    text.className = "zp-zeilenwert";
    text.textContent = zeilen.length ? `${t("ganztags")} ${zeilen[0].wert}` : t("Kein Zeitprogramm");
    return text;
  }

  /** Was aufgeklappt unter einer Zeile steht: der Wert vom Vortag, der sie abtrennt, und ihre Schaltzeiten. */
  _tagesdetail(reihe, grenzen, { nun, sprache }) {
    const t = this._t.bind(this);
    const code = this._sprachcode(sprache);
    const detail = document.createElement("div");
    detail.className = "zp-detail";
    if (reihe.vortag !== undefined && reihe.vortag !== null) {
      const vortag = document.createElement("span");
      vortag.className = "zp-vortag";
      const wert = wertAnzeige(reihe.vortag, grenzen, { t, sprache: code });
      vortag.textContent = this._tMit("beginnt mit {wert} vom Vortag", { wert });
      detail.appendChild(vortag);
    }
    const zeilen = zeitliste(reihe.abschnitte, grenzen, { t, sprache: code });
    if (zeilen.length) detail.appendChild(this._schaltzeitenListe(zeilen, nun));
    else {
      const leer = document.createElement("div");
      leer.className = "zp-leer";
      leer.textContent = t("Kein Zeitprogramm");
      detail.appendChild(leer);
    }
    return detail;
  }

  /** Je Abschnitt Farbfeld, Zeit und Wert in der Folge des Tages; mit `nun` ist der laufende hervorgehoben. */
  _schaltzeitenListe(zeilen, nun = false) {
    const liste = document.createElement("div");
    liste.className = "zp-liste";
    zeilen.forEach(({ von, bis, farbe, zeit, wert }) => {
      const zeile = document.createElement("div");
      zeile.className = "zp-listenzeile";
      if (nun) {
        zeile.dataset.von = String(von);
        zeile.dataset.bis = String(bis);
      }
      const feld = document.createElement("i");
      feld.className = farbe ? "zp-feld" : "zp-feld leer";
      if (farbe) feld.style.background = farbe;
      const wann = document.createElement("span");
      wann.className = "zp-tzeit";
      wann.textContent = zeit;
      const was = document.createElement("b");
      was.className = "zp-twert";
      was.textContent = wert;
      zeile.append(feld, wann, was);
      liste.appendChild(zeile);
    });
    return liste;
  }

  _programmName(beschriftung) {
    const name = document.createElement("span");
    name.className = "zp-programmname";
    name.textContent = beschriftung;
    name.dataset.roh = "";
    return name;
  }

  _programmTitel(programm) {
    return mitBezeichnung(programm.titel, programm.bezeichnung);
  }

  /** Eine Option mit der Bezeichnung des Programms, auf das sie schaltet. */
  _optionBeschriftung(entity, option) {
    const programm = ((this._daten && this._daten.anlagen) || [])
      .flatMap((anlage) => anlage.zeitprogramme || [])
      .find((p) => p.wirkung && p.wirkung.entity === entity && p.wirkung.ziel === option);
    return mitBezeichnung(option, programm && programm.bezeichnung);
  }

  /** Ob die Auswahl diese Option gerade anbietet. */
  _bietet(entity, option) {
    const zustand = this._zustand(entity);
    // Eine nicht verfügbare Auswahl behält ihre Optionen, nimmt aber nichts an.
    if (!zustand || ["unavailable", "unknown"].includes(zustand.state)) return false;
    const optionen = (zustand && zustand.attributes && zustand.attributes.options) || [];
    return optionen.includes(option);
  }

  _aktivierenTaste(programm, rueckmeldung) {
    if (!programm.wirkung || !programm.wirkung.ziel) return null;
    const taste = document.createElement("button");
    taste.type = "button";
    taste.className = "zp-taste zp-aktivieren";
    taste.textContent = this._t("Aktivieren");
    taste.setAttribute("aria-label", `${this._t("Aktivieren")}: ${this._programmTitel(programm)}`);
    taste.hidden = true;
    taste.addEventListener("click", () => this._zeitprogrammAktivieren(programm, rueckmeldung));
    return taste;
  }

  /** Rückfrage, dann die Auswahl auf dieses Programm stellen. */
  async _zeitprogrammAktivieren(programm, rueckmeldung) {
    const { entity, ziel, wahl_name: wahlName } = programm.wirkung;
    const zustand = this._zustand(entity);
    const frage = this._tMit("{wahl} von „{von}“ auf „{nach}“ umstellen?", {
      wahl: wahlName,
      von: zustand ? this._optionBeschriftung(entity, zustand.state) : "–",
      nach: this._optionBeschriftung(entity, ziel),
    });
    const warnung = this._laeuftNie(programm) ? ` ${this._t(OHNE_EIN)}` : "";
    const ja = await this._bestaetigen(this._programmTitel(programm), frage + warnung, null, {
      ja: this._t("Aktivieren"),
      zurueck: this._t("Abbrechen"),
    });
    if (!ja) return;
    const angenommen = await this._uebertragen(
      rueckmeldung,
      () => this._hass.callService("select", "select_option", { entity_id: entity, option: ziel }),
      () => {
        const jetzt = this._zustand(entity);
        return !!jetzt && jetzt.state === ziel;
      },
      entity
    );
    // Endet, sobald die Auswahl den neuen Stand meldet.
    if (angenommen) this._nachfassen({ betriebswahl: entity });
  }

  /** Das Feld für die eigene Bezeichnung; der Name der Anlage bleibt davor stehen. */
  _bezeichnungFeld(programm) {
    const feld = document.createElement("input");
    feld.type = "text";
    feld.className = "zp-bezeichnung";
    feld.maxLength = BEZEICHNUNG_MAX;
    feld.placeholder = this._t("z. B. Übergangszeit");
    feld.value = programm.bezeichnung || "";
    const zeile = document.createElement("label");
    zeile.className = "zp-bezeichnung-zeile";
    zeile.append(this._t("Bezeichnung (optional)"), feld);
    return { zeile, feld };
  }

  /** Die aktuelle Zeit; eine eigene Methode, damit der Durchlauf sie festlegen kann. */
  _jetzt() {
    return new Date();
  }

  /** Skala, Wertebereich und gewählte Farbskala eines Programms. */
  _zpGrenzen(bloecke, programm) {
    const farben = this._zpFarbwahl((schluessel) => this._stilwahl(schluessel));
    return { ...skala(bloecke, programm.art), bereich: wertebereich(programm), ...farben };
  }

  /**
   * Das Programm als Dialog – dieselbe Form wie Rückfrage und Erklärung.
   *
   * **Zwei Zustände.** Zuerst nur lesen: die Zeiten als „von – bis", so wie
   * das Bediengerät sie zeigt. Erst ein Druck auf *Bearbeiten* holt den
   * Editor, und der arbeitet mit Startpunkten – ein Punkt gilt, bis der
   * nächste kommt. Beides in einer Ansicht zu mischen war die Ursache dafür,
   * dass man beim Verstellen einer Zeit die falsche erwischte.
   *
   * Geschrieben wird erst beim Übernehmen, und dann das **ganze** Programm:
   * Die Anlage kennt keinen Weg, einen einzelnen Schaltpunkt zu ändern.
   * `heatnexus.set_time_program` liest das Objekt vorher und tauscht nur den
   * Wert aus, damit der Umschlag des Geräts erhalten bleibt.
   *
   * Ein `entwurf` (`basis`, `neu`, `hinweis`) öffnet gleich den Editor mit nicht übernommenen Eingaben.
   */
  _zeitprogrammBearbeiten(programm, rueckmeldung, entwurf = null) {
    const zustand = this._zustand(programm.entity);
    let bloecke = entwurf ? entwurf.basis : bloeckeLesen(zustand && zustand.attributes && zustand.attributes.blocks);
    if (!bloecke.length) return;
    let gewarnt = "";
    const grenzen = this._zpGrenzen(bloecke, programm);

    const schleier = document.createElement("div");
    schleier.className = "schleier";
    const dialog = document.createElement("div");
    dialog.className = "dialog zp-dialog";

    const ueberschrift = document.createElement("h3");
    ueberschrift.className = "dialog-titel";
    ueberschrift.textContent = this._programmTitel(programm);

    const platz = document.createElement("div");
    const zone = this._hass && this._hass.config && this._hass.config.time_zone;
    const jetzt = ortszeit(this._jetzt(), zone);
    platz.appendChild(uebersichtKnoten(bloecke, { grenzen, jetzt, t: this._t.bind(this) }));

    const meldung = document.createElement("div");
    meldung.className = "zp-meldung";
    meldung.setAttribute("role", "status");

    const leiste = document.createElement("div");
    leiste.className = "dialog-leiste";
    const abbrechen = document.createElement("button");
    abbrechen.type = "button";
    abbrechen.className = "dialog-taste";
    abbrechen.textContent = this._t("Schließen");
    const speichern = document.createElement("button");
    speichern.type = "button";
    speichern.className = "dialog-taste akzent";
    speichern.textContent = this._t("Bearbeiten");
    // Ein Programm aus Zeitfenstern lässt sich nur ansehen.
    speichern.hidden = istFensterprogramm(bloecke);
    leiste.append(abbrechen, speichern);

    dialog.append(ueberschrift, platz, meldung, leiste);
    schleier.appendChild(dialog);

    const weg = this._dialogOeffnen(schleier, { fokus: speichern });
    abbrechen.addEventListener("click", weg);

    // Im Lesezustand liegt hier nichts; erst *Bearbeiten* legt den Editor an.
    let editor = null;
    let bezeichnungFeld = null;
    dialog._bearbeiten = (inhalt = bloecke) => {
      editor = editorKnoten(inhalt, { grenzen, t: this._t.bind(this) });
      bezeichnungFeld = this._bezeichnungFeld(programm);
      platz.replaceChildren(bezeichnungFeld.zeile, editor.knoten);
      meldung.textContent = "";
      abbrechen.textContent = this._t("Verwerfen");
      speichern.textContent = this._t("Übernehmen");
      speichern.focus();
    };

    speichern.addEventListener("click", async () => {
      if (!editor) {
        dialog._bearbeiten();
        return;
      }
      if (this._zpUnterwegs(programm.entity)) {
        meldung.className = "zp-meldung fehler";
        meldung.textContent = this._t(UNTERWEGS);
        return;
      }
      // Wie der Zeileneditor: Über einen neueren Stand der Anlage wird nicht geschrieben.
      const aktuell = this._bloecke(programm.entity) || [];
      if (!gleich(aktuell, bloecke)) {
        bloecke = aktuell;
        editor = editorKnoten(bloecke, { grenzen, t: this._t.bind(this) });
        platz.replaceChildren(bezeichnungFeld.zeile, editor.knoten);
        meldung.className = "zp-meldung fehler";
        meldung.textContent = this._t(GEAENDERT);
        return;
      }
      const neu = editor.lesen();
      const fehler = pruefen(neu, this._t.bind(this));
      if (fehler.length) {
        meldung.className = "zp-meldung fehler";
        meldung.textContent = fehler.join(" ");
        return;
      }
      const fuehrt = (liste, tag) => liste.some((block) => block.tage.includes(tag));
      const verloren = TAGE.filter((tag) => fuehrt(bloecke, tag) && !fuehrt(neu, tag));
      // Der erste Druck warnt, der zweite übernimmt.
      if (verloren.length && verloren.join() !== gewarnt) {
        gewarnt = verloren.join();
        meldung.className = "zp-meldung fehler";
        meldung.textContent = this._tMit("Ohne Schaltzeiten: {tage}. Zum Bestätigen noch einmal „Übernehmen“ drücken.", {
          tage: tagesbereich(verloren, this._t.bind(this)),
        });
        return;
      }
      const bezeichnung = bezeichnungFeld.feld.value.trim();
      const neueBezeichnung = bezeichnung !== (programm.bezeichnung || "");
      // Ein zweiter Druck während des Speicherns schriebe alles doppelt.
      speichern.disabled = true;
      if (neueBezeichnung) {
        try {
          await this._hass.callWS({
            type: "heatnexus/bezeichnung",
            entity_id: programm.entity,
            bezeichnung,
          });
        } catch (err) {
          console.warn("HeatNexus: Bezeichnung nicht gespeichert", err);
          meldung.className = "zp-meldung fehler";
          meldung.textContent = this._t("Die Bezeichnung konnte nicht gespeichert werden.");
          speichern.disabled = false;
          return;
        }
      }
      meldung.textContent = "";
      weg();
      // Titel, Rückfrage und Betriebswahl lesen die Bezeichnung aus den Paneldaten.
      // Der Neuaufbau ersetzt die Karte; die Rückmeldung gehört an die neue.
      if (neueBezeichnung) await this._datenHolen();
      if (gleich(neu, bloecke)) return;
      const hinweis = await this._programmSchreiben(programm, neu, rueckmeldung);
      if (!hinweis || this._abgebaut || this._zpOffen || this.shadowRoot.querySelector(".schleier")) return;
      this._zeitprogrammBearbeiten({ ...programm, bezeichnung }, rueckmeldung, { basis: bloecke, neu, hinweis });
    });

    if (!entwurf) return;
    dialog._bearbeiten(entwurf.neu);
    meldung.className = "zp-meldung fehler";
    meldung.textContent = entwurf.hinweis;
  }

  /** Ob ein Schreiben dieses Programms noch auf die Antwort oder die Bestätigung der Anlage wartet. */
  _zpUnterwegs(entity) {
    return [...this._unterwegs, ...this._wartend].some((auftrag) => auftrag.kennung === entity);
  }

  /**
   * Das ganze Programm schreiben; übernommen ist es erst, wenn die Anlage dasselbe zurückmeldet.
   * Zurück kommt der Hinweis, warum es nicht gelang, sonst nichts.
   */
  async _programmSchreiben(programm, neu, rueckmeldung) {
    const anzeige =
      [...this.shadowRoot.querySelectorAll(".rueckmeldung")].find(
        (knoten) => knoten.dataset.programm === programm.entity
      ) || rueckmeldung;
    let hinweis = "";
    await this._uebertragen(
      anzeige,
      async () => {
        try {
          await this._hass.callService("heatnexus", "set_time_program", {
            entity_id: programm.entity,
            blocks: nachDienst(neu),
          });
        } catch (fehler) {
          hinweis = this._t(schreibhinweis(fehler));
          throw fehler;
        }
      },
      () => {
        const jetzt = this._zustand(programm.entity);
        const gemeldet = bloeckeLesen(jetzt && jetzt.attributes && jetzt.attributes.blocks);
        return gleich(gemeldet, neu);
      },
      programm.entity
    );
    this._nachfassen({ entity: programm.entity });
    return hinweis;
  }

  /** Die eigene Bezeichnung unter den Schaltzeiten ändern; Titel und Betriebswahl lesen sie aus den Paneldaten. */
  _benennenKnoten(programm) {
    const { zeile, feld } = this._bezeichnungFeld(programm);
    // Der getippte Name übersteht einen Neuaufbau, etwa nach einem Reiterwechsel.
    const entwurf = this._zpNamensentwurf;
    if (entwurf && entwurf.entity === programm.entity) feld.value = entwurf.name;
    feld.addEventListener("input", () => { this._zpNamensentwurf = { entity: programm.entity, name: feld.value }; });
    const meldung = document.createElement("div");
    meldung.className = "zp-meldung";
    const schliessen = () => {
      this._zpBenennen = this._zpNamensentwurf = null;
      this._zpNeuMitFokus(".zp-stift");
    };
    const speichern = this._zpTaste("Speichern", "zp-taste betont zp-speichern", async () => {
      const bezeichnung = feld.value.trim();
      if (bezeichnung === (programm.bezeichnung || "")) {
        schliessen();
        return;
      }
      speichern.disabled = true;
      try {
        await this._hass.callWS({ type: "heatnexus/bezeichnung", entity_id: programm.entity, bezeichnung });
      } catch (err) {
        console.warn("HeatNexus: Bezeichnung nicht gespeichert", err);
        meldung.className = "zp-meldung fehler";
        meldung.textContent = this._t("Die Bezeichnung konnte nicht gespeichert werden.");
        speichern.disabled = false;
        return;
      }
      schliessen();
      await this._datenHolen();
    });
    const aktionen = document.createElement("div");
    aktionen.className = "zp-ze-aktionen";
    aktionen.append(this._zpTaste("Abbrechen", "zp-taste zp-abbrechen", schliessen), speichern);
    const knoten = document.createElement("div");
    knoten.className = "zp-benennen";
    knoten.append(zeile, meldung, aktionen);
    return knoten;
  }

  // -------------------------------------------------------------------
  // Editor unter der Zeile
  // -------------------------------------------------------------------
  _zeileOffen(programm, reihe) {
    const offen = this._zpOffen;
    return !!offen && offen.entity === programm.entity && offen.tage.join() === reihe.tage.join();
  }

  _zeileAuf(programm, reihe) {
    return this._istAuf(zeilenSchluessel(programm, reihe));
  }

  _istAuf(schluessel) {
    return !!this._zpAuf && this._zpAuf.has(schluessel);
  }

  _klappen(schluessel) {
    if (!this._zpAuf) this._zpAuf = new Set();
    if (!this._zpAuf.delete(schluessel)) this._zpAuf.add(schluessel);
  }

  /** Eine Zeile auf- oder zuklappen; mit ihr schließt auch ihr Editor. */
  _zeileUmschalten(programm, reihe, ereignis = null) {
    const schluessel = zeilenSchluessel(programm, reihe);
    const editor = this._zeileOffen(programm, reihe);
    if (editor) this._zpOffen = null;
    if (this._zpBenennen === programm.entity) this._zpBenennen = null;
    if (!editor || this._istAuf(schluessel)) this._klappen(schluessel);
    this._zpNeuMitFokus(this._zeilenWahl(programm, reihe), ereignis);
  }

  /** Den Editor einer Zeile öffnen; ein anderer offener schließt sich. */
  _zeileBearbeiten(programm, reihe, ereignis = null) {
    this._zpBenennen = null;
    this._zpOffen = this._zeileBinden(programm, reihe, this._bloecke(programm.entity));
    this._zpNeuMitFokus(this._zeilenWahl(programm, reihe), ereignis);
  }

  /** Der Editor hält die Tage seiner Zeile und den Stand des Programms beim Öffnen. */
  _zeileBinden(programm, reihe, bloecke, hinweis = "") {
    return {
      entity: programm.entity,
      stelle: reihe.stelle,
      tage: [...reihe.tage],
      basis: bloecke || [],
      modell: { tage: [...reihe.tage], punkte: reihe.punkte.map((punkt) => ({ ...punkt })) },
      hinweis,
    };
  }

  /**
   * Hat sich das Programm seit dem Öffnen geändert, zeigt der Editor den neuen Stand seiner Tage mit Hinweis.
   * Blieben seine Tage gleich, behält er die Eingaben.
   * Steht keiner seiner Tage mehr in einem Block, schließt er, und der Hinweis erscheint als Meldung.
   */
  _zeileAbgleichen(programm, bloecke, reihen) {
    const offen = this._zpOffen;
    if (!offen || offen.entity !== programm.entity || gleich(bloecke, offen.basis)) return;
    const selbe = reihen.find((zeile) => zeile.tage.join() === offen.tage.join());
    const vorher = offen.basis[zeilenStelle(offen.basis, offen.tage)];
    const jetzt = bloecke[zeilenStelle(bloecke, offen.tage)];
    if (selbe && vorher && jetzt && gleich([vorher], [jetzt])) {
      Object.assign(offen, { basis: bloecke, stelle: selbe.stelle });
      return;
    }
    const hinweis = this._t(GEAENDERT);
    const reihe =
      selbe ||
      reihen.find((zeile) => zeile.stelle >= 0 && zeile.tage.some((tag) => offen.tage.includes(tag)));
    this._zpOffen = reihe ? this._zeileBinden(programm, reihe, bloecke, hinweis) : null;
    if (!reihe) this._melden(hinweis);
  }

  /** Gelingt das Schreiben nicht, öffnet der Editor wieder mit den Eingaben, sofern keiner offen ist. */
  async _zeileSchreiben(programm, neu, rueckmeldung, offen) {
    const hinweis = await this._programmSchreiben(programm, neu, rueckmeldung);
    if (!hinweis || this._zpOffen) return;
    this._zpOffen = { ...offen, hinweis };
    this._zpNeuMitFokus(this._zeilenWahl(programm, offen));
  }

  _zeileneditor(programm, bloecke, grenzen, rueckmeldung, sprache) {
    const t = this._t.bind(this);
    const offen = this._zpOffen;
    const { modell } = offen;
    const schliessen = () => {
      this._zpOffen = null;
      this._zpNeuMitFokus(this._zeilenWahl(programm, offen));
    };
    // Der Block wird über die Tage der Zeile gesucht; seine Stelle kann sich mit jedem Abruf ändern.
    const blockStelle = (liste) => zeilenStelle(liste, offen.tage);
    return zeileneditorKnoten(modell, {
      grenzen,
      t,
      sprache: this._sprachcode(sprache),
      hinweis: offen.hinweis,
      loesen: (tage) => {
        const block = herausloesen(bloecke, offen.tage, tage);
        if (!block) return "";
        const geloest = tage.filter((tag) => block.includes(tag));
        const werte = { tage: tagesbereich(geloest, t), block: tagesbereich(block, t) };
        return this._tMit("Speichern löst {tage} aus dem Block {block} heraus.", werte);
      },
      abbrechen: schliessen,
      vortag: (block) => zeilenvortag(blockEinsetzen(bloecke, blockStelle(bloecke), block), block.tage),
      speichern: (block) => {
        if (!block.tage.length) return [t("Bitte mindestens einen Wochentag wählen.")];
        if (this._zpUnterwegs(programm.entity)) return [t(UNTERWEGS)];
        const aktuell = this._bloecke(programm.entity) || [];
        if (!gleich(aktuell, offen.basis)) {
          this._zeileAbgleichen(programm, aktuell, nachbarnZusammenfassen(blockraster(aktuell, t), t));
          this._zpNeuMitFokus(this._zeilenWahl(programm, this._zpOffen || offen));
          return [t(GEAENDERT)];
        }
        const neu = blockEinsetzen(aktuell, blockStelle(aktuell), block);
        const fehler = pruefen(neu, t);
        if (fehler.length) return fehler;
        schliessen();
        if (!tageGleich(neu, aktuell)) this._zeileSchreiben(programm, neu, rueckmeldung, offen);
        return [];
      },
    });
  }
  };
