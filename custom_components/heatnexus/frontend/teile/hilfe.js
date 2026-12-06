/**
 * Reiter „Hilfe“.
 *
 * Alle Erklärungen dieser Anlage an einer Stelle, durchsuchbar. Verteilt hinter
 * den Fragezeichen der Karten sind sie schwer zu treffen, und wer nicht weiß,
 * wonach er sucht, findet den Text nicht, der seine Frage beantwortet.
 *
 * Welche Erklärungen überhaupt gelten, entscheidet die Integration; hier wird
 * nur gefiltert und gezeichnet.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin, damit die
 * Methoden unverändert an derselben Klasse hängen. Siehe dort.
 */

import { BREITE_MAX } from "../ordnung.js";

/**
 * Einträge auf eine Suche eingrenzen.
 *
 * Gesucht wird in Titel **und** Text: Wer einen Begriff sucht, kennt die
 * Überschrift meist nicht.
 */
export function filtern(eintraege, suche) {
  const wort = (suche || "").trim().toLowerCase();
  if (!wort) return eintraege || [];
  return (eintraege || []).filter(
    (e) =>
      (e.titel || "").toLowerCase().includes(wort) ||
      (e.text || "").toLowerCase().includes(wort)
  );
}

/**
 * Gleiche Erklärungen zu einem Eintrag zusammenfassen, die Titel nebeneinander.
 * Viele Datenpunkte tragen denselben Text; einzeln stünde er mehrfach in der Liste.
 */
export function zusammenfassen(eintraege) {
  const jeText = new Map();
  (eintraege || []).forEach((e) => {
    if (jeText.has(e.text)) jeText.get(e.text).push(e.titel);
    else jeText.set(e.text, [e.titel]);
  });
  return [...jeText].map(([text, titel]) => ({ titel: titel.join(", "), text }));
}

export const HilfeMixin = (Basis) =>
  class extends Basis {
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
        this._erklaeren("Dashboard-Vorlage", `Nicht abrufbar: ${err.message || err}`);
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
        "Das mitgelieferte Dashboard baut sich bei jedem Öffnen neu aus der Anlage auf und lässt sich deshalb nicht bearbeiten. Dieser Text ist sein heutiger Stand – eingefügt in ein neues Dashboard gehört er dir. Neue Werte erscheinen dort nicht von selbst, und die Karten hängen an den heutigen Entitäts-IDs. Links und Zurück-Pfeile führen in das mitgelieferte Dashboard unter /heatnexus/. Liegt die Kopie unter einer eigenen Adresse, ersetze /heatnexus/ im Text durch diese Adresse."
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
          kopieren.textContent = this._t("Markiert – bitte selbst kopieren");
        }
      });
      schliessen.addEventListener("click", weg);
    }

    /** Unter „Alle“ eine Liste je Sprache; gleiche Erklärungen stehen darin nur einmal. */
    _hilfeAlle() {
      const gruppen = new Map();
      this._anlagen().forEach((anlage) => {
        const sprache = anlage.sprache || "";
        if (!gruppen.has(sprache)) gruppen.set(sprache, { anlage, namen: [], liste: [], gesehen: new Set() });
        const gruppe = gruppen.get(sprache);
        gruppe.namen.push(anlage.name || "");
        (anlage.hilfe_liste || []).forEach((eintrag) => {
          const schluessel = `${eintrag.titel}\n${eintrag.text}`;
          if (gruppe.gesehen.has(schluessel)) return;
          gruppe.gesehen.add(schluessel);
          gruppe.liste.push(eintrag);
        });
      });
      const mehrere = gruppen.size > 1;
      const karten = [...gruppen.entries()].flatMap(([sprache, { anlage, namen, liste }]) => {
        const sammlung = { ...anlage, hilfe_liste: liste };
        return this._kartenInSprache(anlage, (sicht) => sicht._hilfeReiter(sammlung)).map((karte) => {
          if (mehrere) this._anlageMarkieren(karte.knoten, namen.filter(Boolean).join(", "));
          return { ...karte, id: mehrere ? `${karte.id}:${sprache}` : karte.id };
        });
      });
      return this._raster({ id: "alle" }, karten, "Keine Erklärungen gefunden.");
    }

    _hilfeReiter(anlage) {
      const eintraege = zusammenfassen(anlage.hilfe_liste);
      if (!eintraege.length) return [{ id: "hilfe", titel: "Hilfe", knoten: null }];

      const karte = this._karte("Hilfe");

      const suchfeld = document.createElement("input");
      suchfeld.type = "search";
      suchfeld.className = "hilfe-suche";
      suchfeld.placeholder = this._t("Suchen …");
      suchfeld.setAttribute("aria-label", this._t("Erklärungen durchsuchen"));
      karte.appendChild(suchfeld);

      const liste = document.createElement("div");
      liste.className = "hilfe-liste";
      karte.appendChild(liste);

      const zeichnen = () => {
        liste.textContent = "";
        const treffer = filtern(eintraege, suchfeld.value);
        if (!treffer.length) {
          const leer = document.createElement("p");
          leer.className = "hilfe-leer";
          leer.textContent = this._t("Kein Eintrag passt zu dieser Suche.");
          liste.appendChild(leer);
          return;
        }
        treffer.forEach((eintrag) => {
          const block = document.createElement("details");
          block.className = "hilfe-eintrag";
          const kopf = document.createElement("summary");
          kopf.textContent = eintrag.titel;
          block.appendChild(kopf);
          const text = document.createElement("p");
          // `textContent`, nicht `innerHTML`: Die Texte tragen Aufzählungen und
          // Absätze, aber kein Markup.
          text.textContent = eintrag.text;
          block.appendChild(text);
          liste.appendChild(block);
        });
      };

      suchfeld.addEventListener("input", zeichnen);
      zeichnen();

      // Fließtext über die volle Breite. Auf einer Spalte stünde die Karte
      // schmal neben leerer Fläche.
      return [{ id: "hilfe", titel: "Hilfe", knoten: karte, breite: BREITE_MAX }];
    }
  };
