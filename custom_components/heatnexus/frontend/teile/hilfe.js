/**
 * Reiter „Hilfe“.
 *
 * Oben Themen, die zur passenden Karte führen (`hilfethemen.js`), darunter alle
 * Erklärungen dieser Anlage. Die Suche geht durch beides.
 *
 * Welche Erklärungen überhaupt gelten, entscheidet die Integration; hier wird
 * nur gefiltert und gezeichnet.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { BREITE_MAX } from "../ordnung.js";
import { knoten } from "./einstellungsfelder.js";

// Kürzere Suchwörter gelten nicht als Wortstamm; „as“ stünde sonst am Anfang vieler Wörter.
const STAMM_AB = 4;

/**
 * Einträge auf eine Suche eingrenzen.
 *
 * Gesucht wird in Titel, Suchwörtern und Text; jedes eingetippte Wort muss
 * vorkommen. Treffer in Titel und Suchwörtern stehen vorn.
 */
export function filtern(eintraege, suche) {
  const worte = (suche || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!worte.length) return eintraege || [];
  const vorn = [];
  const hinten = [];
  (eintraege || []).forEach((e) => {
    // „zu warm“ bleibt zusammen; „warm“ allein stünde sonst am Anfang von „Warmwasser“.
    const stichworte = (e.suchwoerter || "").toLowerCase().split(/\s*,\s*/);
    const kopf = `${e.titel || ""} ${e.suchwoerter || ""}`.toLowerCase();
    // Auch die gebeugte Form trifft: „Geräusche“ beginnt mit „Geräusch“.
    const imKopf = (wort) =>
      kopf.includes(wort) || stichworte.some((s) => s.length >= STAMM_AB && wort.startsWith(s));
    const text = (e.hilfe || "").toLowerCase();
    if (worte.every(imKopf)) vorn.push(e);
    else if (worte.every((wort) => imKopf(wort) || text.includes(wort))) hinten.push(e);
  });
  return [...vorn, ...hinten];
}

/**
 * Gleiche Erklärungen zu einem Eintrag zusammenfassen, die Titel nebeneinander.
 * Viele Datenpunkte tragen denselben Text; einzeln stünde er mehrfach in der Liste.
 */
export function zusammenfassen(eintraege, sprache) {
  const jeText = new Map();
  // Der Server ordnet nach dem deutschen Titel; gelesen wird der übersetzte.
  const geordnet = [...(eintraege || [])].sort((a, b) => (a.titel || "").localeCompare(b.titel || "", sprache || undefined));
  geordnet.forEach((e) => {
    if (!jeText.has(e.hilfe)) jeText.set(e.hilfe, { titel: [], worte: new Set() });
    const eintrag = jeText.get(e.hilfe);
    eintrag.titel.push(e.titel);
    if (e.suchwoerter) eintrag.worte.add(e.suchwoerter);
  });
  return [...jeText].map(([hilfe, { titel, worte }]) => ({
    titel: titel.join(", "),
    hilfe,
    suchwoerter: [...worte].join(", "),
  }));
}

export const HilfeMixin = (Basis) =>
  class extends Basis {
    /** Ein Suchfeld mit Lupe; `huelle` kommt auf die Seite, `feld` nimmt den Text auf. */
    _suchfeld() {
      const huelle = knoten("label", "hilfe-suchfeld");
      const feld = knoten("input", "hilfe-suche");
      feld.type = "search";
      feld.placeholder = this._t("Suchen");
      feld.setAttribute("aria-label", this._t("Suchen"));
      huelle.append(this._symbolKnoten("mdi:magnify"), feld);
      return { huelle, feld };
    }

    // -------------------------------------------------------------------
    // Reiter „Hilfe"
    // -------------------------------------------------------------------
    /**
     * Das mitgelieferte Dashboard als Text holen und zeigen.
     *
     * Es entsteht bei jedem Öffnen neu; Home Assistant sperrt dort Editor und
     * Rohkonfiguration. Wer es abwandeln will, legt mit diesem Text ein
     * eigenes Dashboard an.
     */
    async _dashboardVorlageOeffnen() {
      try {
        const antwort = await this._hass.callWS({ type: "heatnexus/dashboard_yaml" });
        this._yamlZeigen(antwort.yaml || "");
      } catch (err) {
        this._erklaeren("Dashboard-Vorlage", this._tMit("Nicht abrufbar: {grund}", { grund: err.message || err }));
      }
    }

    /** Der Text in einem Fenster, mit Knopf zum Kopieren. */
    _yamlZeigen(text) {
      const schleier = document.createElement("div");
      schleier.className = "schleier";
      const dialog = document.createElement("div");
      dialog.className = "dialog erklaerung";

      const ueberschrift = document.createElement("h3");
      ueberschrift.className = "dialog-titel";
      ueberschrift.textContent = this._t("Dashboard-Vorlage");

      const hinweis = document.createElement("p");
      hinweis.className = "dialog-text";
      hinweis.textContent = this._t(
        "Das ist der heutige Stand des mitgelieferten Dashboards. In ein neues Dashboard eingefügt, lässt er sich frei bearbeiten. Neue Werte erscheinen dort nicht von selbst. Hat die Kopie eine eigene Adresse, ersetze /heatnexus/ im Text durch diese Adresse."
      );

      // Ein Textfeld statt eines Absatzes: So lässt sich der Inhalt auch dort
      // markieren, wo die Zwischenablage gesperrt ist.
      const feld = document.createElement("textarea");
      feld.className = "yaml-feld";
      feld.readOnly = true;
      feld.value = text;

      const leiste = document.createElement("div");
      leiste.className = "dialog-leiste";
      const kopieren = document.createElement("button");
      kopieren.type = "button";
      kopieren.className = "dialog-taste";
      kopieren.textContent = this._t("Kopieren");
      const schliessen = document.createElement("button");
      schliessen.type = "button";
      schliessen.className = "dialog-taste";
      schliessen.textContent = this._t("Schließen");
      leiste.append(kopieren, schliessen);

      dialog.append(ueberschrift, hinweis, feld, leiste);
      schleier.appendChild(dialog);

      const weg = this._dialogOeffnen(schleier, { fokus: schliessen });
      kopieren.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(text);
          kopieren.textContent = this._t("Kopiert ✓");
        } catch {
          feld.select();
          kopieren.textContent = this._t("Text markiert, bitte kopieren");
        }
      });
      schliessen.addEventListener("click", weg);
    }

    /** Unter „Alle“ eine Liste je Sprache; gleiche Erklärungen stehen darin nur einmal. */
    _hilfeAlle() {
      const gruppen = new Map();
      this._anlagen().forEach((anlage) => {
        const sprache = anlage.sprache || "";
        if (!gruppen.has(sprache)) gruppen.set(sprache, { anlage, anlagen: [], liste: [], gesehen: new Set() });
        const gruppe = gruppen.get(sprache);
        gruppe.anlagen.push(anlage);
        (anlage.hilfe_liste || []).forEach((eintrag) => {
          const schluessel = `${eintrag.titel}\n${eintrag.hilfe}`;
          if (gruppe.gesehen.has(schluessel)) return;
          gruppe.gesehen.add(schluessel);
          gruppe.liste.push(eintrag);
        });
      });
      const mehrere = gruppen.size > 1;
      const karten = [...gruppen.entries()].flatMap(([sprache, { anlage, anlagen, liste }]) => {
        const sammlung = { ...anlage, hilfe_liste: liste };
        return this._kartenInSprache(anlage, (sicht) => sicht._hilfeReiter(sammlung, anlagen)).map((karte) => {
          if (mehrere) this._anlageMarkieren(karte.knoten, anlagen.map(({ name }) => name).filter(Boolean).join(", "));
          return { ...karte, id: mehrere ? `${karte.id}:${sprache}` : karte.id };
        });
      });
      return this._raster({ id: "alle" }, karten, "Keine Erklärungen gefunden.");
    }

    /**
     * Suchfeld, Kacheln der Themen und darunter „Begriffe“ mit allen Erklärungen.
     * Eine Suche ersetzt die Kacheln durch passende Einträge und Begriffe.
     */
    _hilfeReiter(anlage, anlagen = [anlage]) {
      const begriffe = zusammenfassen(anlage.hilfe_liste, anlage.sprache);
      this._befundBrauchen();
      if (anlagen.some(({ heizkreise }) => (heizkreise || []).some((kreis) => kreis.automatik))) this._automatikHolen();
      if (!begriffe.length && !this._hilfeThemen(anlagen).length) return [{ id: "hilfe", titel: "Hilfe", knoten: null }];

      const seite = knoten("div", "hilfe-seite");
      const { huelle: suche, feld: suchfeld } = this._suchfeld();
      // Der Suchtext übersteht einen Neuaufbau, etwa am Ende des Einlesens; ein Reiterwechsel leert ihn.
      const suchtexte = this._hilfeSuchtexte || (this._hilfeSuchtexte = {});
      suchfeld.value = suchtexte[anlage.sprache] || "";
      const gitter = knoten("div", "hilfe-gitter");
      const treffer = knoten("div", "karte hilfe-karte");
      const klappe = knoten("details", "karte hilfe-karte hilfe-begriffe");
      const kopf = knoten("summary");
      kopf.append(knoten("b", null, this._t("Begriffe")), this._symbolKnoten("mdi:chevron-down", "pfeil"));
      const liste = knoten("div", "hilfe-liste");
      klappe.append(kopf, liste);
      const leer = knoten("p", "hilfe-leer", this._t("Kein Eintrag passt zu dieser Suche."));
      seite.append(suche, gitter, treffer, klappe, leer);

      let gezeichnet = null;
      // Auch wenn Auswertung oder Automatik nachladen; ein gleicher Stand bleibt stehen, damit nichts zuklappt.
      const zeichnen = () => {
        const themen = this._hilfeThemen(anlagen);
        const wort = (suchfeld.value || "").trim();
        const stand = JSON.stringify([wort, themen.map(({ titel, eintraege }) => [titel, eintraege.map((e) => [e.titel, (e.ziele || []).map((z) => [z.karte, z.stelle])])])]);
        if (stand === gezeichnet) return;
        gezeichnet = stand;
        const eintraege = wort ? filtern(themen.flatMap((thema) => thema.eintraege), wort) : [];
        const passende = filtern(begriffe, wort);
        gitter.hidden = Boolean(wort);
        gitter.replaceChildren(...themen.map((thema) => this._hilfeKachel(thema, anlagen)));
        treffer.hidden = !eintraege.length;
        treffer.replaceChildren(...eintraege.map((eintrag) => this._hilfeZeile(knoten("b", null, eintrag.titel), eintrag.thema, () => this._hilfeOeffnen(eintrag))));
        klappe.hidden = !passende.length;
        // Passt kein Eintrag, stehen die gefundenen Begriffe gleich offen da.
        klappe.open = Boolean(wort) && !eintraege.length;
        liste.replaceChildren(...passende.map((begriff) => this._hilfeBegriff(begriff)));
        leer.hidden = !wort || Boolean(eintraege.length || passende.length);
      };
      suchfeld.addEventListener("input", () => {
        suchtexte[anlage.sprache] = suchfeld.value;
        zeichnen();
      });
      zeichnen();
      this._bindungen.push(zeichnen);

      // Fließtext über die volle Breite. Auf einer Spalte stünde die Karte
      // schmal neben leerer Fläche.
      return [{ id: "hilfe", titel: "Hilfe", knoten: seite, breite: BREITE_MAX }];
    }

    _hilfeBegriff(eintrag) {
      const block = knoten("details", "hilfe-eintrag");
      const kopf = knoten("summary");
      kopf.append(knoten("span", null, eintrag.titel), this._symbolKnoten("mdi:chevron-down", "pfeil"));
      // `textContent`, nicht `innerHTML`: Die Texte tragen Aufzählungen und Absätze, aber kein Markup.
      block.append(kopf, knoten("p", null, eintrag.hilfe));
      return block;
    }
  };
