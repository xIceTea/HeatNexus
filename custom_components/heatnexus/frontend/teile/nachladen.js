/**
 * Abrufe wiederholen: Bricht die Verbindung ab, folgt der nächste Versuch nach Sekunden statt erst mit dem Takt.
 *
 * Teil der Oberfläche `heatnexus-panel.js`; eingebunden als Mixin. Je Name läuft höchstens ein Versuch.
 */

// So lange wartet das Panel nach dem ersten, zweiten, … Fehlschlag; danach gilt die letzte Pause.
export const PAUSEN_S = [3, 6, 12, 30];
// Ohne Antwort bis hierher gilt ein Abruf als gescheitert; eine tote Verbindung meldet sich sonst nie.
export const FRIST_MS = 30 * 1000;

export const NachladenMixin = (Basis) =>
  class extends Basis {
    // Je Name: Zahl der Fehlschläge in Folge, der Zeitauftrag, was er aufruft und ob der Ausfall schon gemeldet ist.
    _versuche = new Map();

    /** Eine Anfrage an den Server, die nach der Frist scheitert, statt den Reiter festzuhalten. */
    _abrufen(type) {
      let uhr;
      const frist = new Promise((_, nein) => {
        uhr = setTimeout(() => nein(new Error("frist")), FRIST_MS);
      });
      return Promise.race([this._hass.callWS({ type }), frist]).finally(() => clearTimeout(uhr));
    }

    /** Nach einem Fehlschlag den nächsten Versuch ansetzen; liefert, der wievielte Fehlschlag in Folge es war. */
    _nochmalSpaeter(name, ruf) {
      this._versuchAbsagen(name);
      const { zahl: bisher = 0, gemeldet = false } = this._versuche.get(name) || {};
      const zahl = bisher + 1;
      const pause = PAUSEN_S[Math.min(zahl, PAUSEN_S.length) - 1] * 1000;
      this._versuche.set(name, { zahl, ruf, gemeldet, uhr: this._abgebaut ? null : this._zeitgeber(ruf, pause) });
      return zahl;
    }

    /**
     * Einen Ausfall einmal melden, sobald auch der zweite Versuch scheitert.
     *
     * Der erste trifft nach langer Pause des Fensters oft auf eine Verbindung, die Home Assistant gerade erst aufbaut.
     */
    _ausfallMelden(name, text) {
      const versuch = this._versuche.get(name);
      if (!versuch || versuch.gemeldet || versuch.zahl < 2 || this._abgebaut || this._hass.connected === false) return;
      versuch.gemeldet = true;
      this._melden(text);
    }

    /** Was beim Abbau der Oberfläche noch auf einen Versuch wartete, jetzt holen. */
    _versucheFortsetzen(namen) {
      namen.forEach((name) => {
        const versuch = this._versuche.get(name);
        if (versuch && !this._versuchWartet(name)) versuch.ruf();
      });
    }

    _abrufGelungen(name) {
      this._versuchAbsagen(name);
      this._versuche.delete(name);
    }

    _versuchAbsagen(name) {
      const { uhr } = this._versuche.get(name) || {};
      if (uhr) this._zeitgeberLoesen(uhr);
    }

    /** Ob schon ein Versuch angesetzt ist; der Aufbau der Seite fragt dann nicht selbst noch einmal. */
    _versuchWartet(name) {
      return this._zeitgeberListe.has((this._versuche.get(name) || {}).uhr);
    }

    /** Die Verbindung steht wieder: alles Wartende sofort holen. */
    _versucheVorziehen() {
      [...this._versuche].forEach(([name, { ruf }]) => {
        if (!this._versuchWartet(name)) return;
        this._versuchAbsagen(name);
        ruf();
      });
    }

    /** Was statt der Karten steht, solange noch nie ein Stand da war. */
    _ladetext(name, text) {
      return this._versuche.has(name) ? "Keine Antwort. Neuer Versuch läuft …" : text;
    }
  };
