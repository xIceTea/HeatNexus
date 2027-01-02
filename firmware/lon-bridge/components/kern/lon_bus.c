#include "lon_bus.h"

#include <string.h>

enum {
    DAP = 0x0B, DAP_LESEN = 0x02, DAP_ANTWORT = 0x01, DAP_FEHLT = 0x04,
    EBUS = 0x0E, EBUS_ART = 0x06, EBENEN = 0x20, BESCHREIBUNG = 0x21, WERT = 0x22, SCHREIBBEFEHL = 0x23,
    KORREKTUR_GN = 3, KORREKTUR_MN = 58, KORREKTUR_MAX = 30,
    SUCHZUSTAND = 0x62, SERIENNUMMER = 0x61, SERIENNUMMER_ANTWORT = 0x21, SUCHZUSTAND_ANTWORT = 0x22,
    /* Adressformen: Rundruf, Subnetz und Knoten, Seriennummer; je eine Domain zu einem Byte */
    RUNDRUF = 0x11, AN_KNOTEN = 0x19, AN_SERIENNUMMER = 0x1D, AN_KNOTEN_BESTAETIGT = 0x09,
    ANTWORT = 0x20,
    SUCHE_ABSTAND_MS = 100, SUCHE_SAMMELN_MS = 500, SUCHE_FRIST_MS = 300, SUCHE_ENDE_MS = 25000,
    SUCHE_LEERE_RUNDEN = 3,
    ECHO_MS = 50,
    ANTWORTEN_RUNDRUF = 15,
    OHNE_ECHO_MAX = 3,
    KAPUTTE_MAX = 10,
    AUS_VERSUCHE = 3,
    SCHNELLE_MIN = 3,
};

static uint32_t seit(uint32_t jetzt, uint32_t beginn) { return jetzt - beginn; }
static void suche_beenden(lon_bus *b);

/* --- Sendeerlaubnis --- */

void bus_beginnen(lon_bus *b, uint32_t jetzt, bool ein, bool bewaehrt, bool belegt, bool stoerung)
{
    memset(b, 0, sizeof *b);
    memset(b->lauf_je_ziel, 0xFF, sizeof b->lauf_je_ziel);
    /* Nur so löscht erneutes Einschalten auch eine Sperre, die beim Start feststand. */
    b->ein = ein && !belegt && !stoerung;
    b->bewaehrt = bewaehrt;
    b->belegt = belegt;
    b->stoerung = stoerung;
    b->hoeren_seit = jetzt;
}

bool bus_schnell(const lon_bus *b) { return !b->gehoert && b->verdacht >= SCHNELLE_MIN; }
bool bus_ruht(const lon_bus *b) { return b->stand == RUHT; }
static bool einzeln(const lon_bus *b) { return b->auftrag == FRAGE || b->auftrag == SCHREIBEN; }
bool bus_sucht(const lon_bus *b) { return b->stand != RUHT && !einzeln(b); }

void bus_halten(lon_bus *b, bool halten)
{
    b->haelt = halten;
    if (halten) {
        suche_beenden(b);
    }
}

bool lon_zu_oft(lon_drossel *d, uint64_t jetzt)
{
    size_t i = d->n % LON_JE_SEKUNDE;
    bool ja = d->n >= LON_JE_SEKUNDE && jetzt - d->zeit[i] < 1000;
    d->zeit[i] = jetzt;
    d->n++;
    return ja;
}

void bus_schalten(lon_bus *b, uint32_t jetzt, bool ein)
{
    b->danach_aus = !ein && b->frei && bus_sucht(b);
    if (b->danach_aus) {
        suche_beenden(b);
        return;
    }
    if (ein && !b->ein) {
        /* Nach einer Sperre gilt wieder die lange Wartezeit. */
        b->bewaehrt = b->bewaehrt && !b->belegt && !b->stoerung;
        b->belegt = b->stoerung = b->frei = b->gehoert = false;
        b->schnelle = b->verdacht = 0;
        b->ohne_echo = b->kaputte = 0;
        b->echo = true; /* Das letzte Senden vor der Sperre ist schon gezählt. */
        b->echo_kaputt = false;
        b->hoeren_seit = jetzt;
    }
    b->ein = ein;
    if (!ein) {
        b->frei = false;
    }
}

void bus_uebernehmen(lon_bus *b, uint32_t jetzt, bool ein)
{
    if (!b->belegt && !b->stoerung && ein != b->ein) {
        bus_schalten(b, jetzt, ein);
    }
}

lon_sender bus_sender(lon_bus *b, uint32_t jetzt)
{
    if (b->belegt) {
        return LON_BELEGT;
    }
    if (b->stoerung) {
        return LON_STOERUNG;
    }
    if (!b->ein) {
        return LON_AUS;
    }
    if (!b->frei) {
        if (seit(jetzt, b->hoeren_seit) < (b->bewaehrt ? LON_HOEREN_MS : LON_HOEREN_ERST_MS)) {
            return bus_schnell(b) ? LON_SCHNELL : LON_HOERT;
        }
        if (!b->gehoert) {
            /* Die Wartezeit läuft weiter, damit die umlaufende Uhr sie nicht zurücksetzt. */
            b->hoeren_seit = jetzt - LON_HOEREN_ERST_MS;
            return bus_schnell(b) ? LON_SCHNELL : LON_STILL;
        }
        b->frei = b->bewaehrt = true;
    }
    return LON_FREI;
}

/* --- Anfragen --- */

bool lon_nur_lesend(const uint8_t *a, size_t n)
{
    if (n == 3 && a[0] == DAP) {
        return a[1] == DAP_LESEN;
    }
    if (n < 7 || a[0] != EBUS || a[2] != EBUS_ART || n != 5u + a[4]) {
        return false;
    }
    return (a[3] == EBENEN && a[4] == 2) || ((a[3] == BESCHREIBUNG || a[3] == WERT) && a[4] == 4);
}

bool lon_schreibt(const uint8_t *a, size_t n)
{
    if (n != 11 || a[0] != EBUS || a[2] != EBUS_ART || a[3] != SCHREIBBEFEHL || a[4] != 6) {
        return false;
    }
    /* Block 0, Index 0, Art 1 (Adresse); die Funktionsnummer bleibt frei. Wert mit Vorzeichen in Zehntel. */
    int wert = (int16_t)(a[9] | a[10] << 8);
    return a[5] == KORREKTUR_GN && a[6] == (0x80 | KORREKTUR_MN) && a[7] == 0 && (a[8] & 0xC1) == 0x40 &&
           wert >= -KORREKTUR_MAX && wert <= KORREKTUR_MAX;
}

static bool passt_ebus(const uint8_t *f, const uint8_t *a, size_t n)
{
    if (n < 6 || a[1] != f[1] || a[2] != f[2] || a[3] != f[3] || n != 5u + a[4]) {
        return false;
    }
    if (f[3] != BESCHREIBUNG || (f[8] >> 6) != 1) {
        return true;
    }
    if (n < 7) {
        return false;
    }
    /* Eine direkte Frage nennt die Adresse, die Antwort auch; 63/127 heißt „gibt es nicht“. */
    unsigned gruppe = (a[5] >> 7) | (a[6] & 0x1Fu) << 1, mitglied = a[5] & 0x7Fu;
    return (gruppe == 63 && mitglied == 127) || (gruppe == f[5] && mitglied == (f[6] & 0x7Fu));
}

static bool passt(const uint8_t *f, const uint8_t *a, size_t n)
{
    if (f[0] == EBUS) {
        return n > 0 && a[0] == EBUS && passt_ebus(f, a, n);
    }
    if (n < 3 || a[0] != DAP || a[2] != f[2]) {
        return false;
    }
    return a[1] == DAP_FEHLT || ((a[1] == DAP_ANTWORT || a[1] == DAP_LESEN) && n > 3);
}

/* 0 gehört der ersten Anfrage nach dem Start. Ein Gerät hielte dieselbe Nummer für eine Wiederholung. */
static uint8_t naechste_nummer(lon_bus *b, uint8_t ziel)
{
    if (!b->lauf_begonnen) {
        b->lauf_begonnen = true;
        b->lauf = 0;
    } else {
        do {
            b->lauf = b->lauf >= 15 ? 1 : b->lauf + 1;
        } while (b->lauf == b->lauf_je_ziel[ziel] || b->lauf == b->lauf_je_ziel[0]);
    }
    b->lauf_je_ziel[ziel] = b->lauf;
    return b->lauf;
}

static void bauen(lon_bus *b, uint8_t form, uint8_t ziel, const uint8_t *neuron)
{
    uint8_t *r = b->rahmen;
    size_t n = 0;
    /* So viele Antworten sind zu erwarten; die Geräte verteilen sie danach auf mehr Zeitschlitze. */
    r[n++] = form == RUNDRUF ? ANTWORTEN_RUNDRUF : 1;
    r[n++] = form;
    r[n++] = LON_SUBNETZ;
    r[n++] = 0x80 | LON_KNOTEN;
    if (form == RUNDRUF) {
        r[n++] = 0;
    } else {
        r[n++] = LON_SUBNETZ;
        if (form == AN_KNOTEN || form == AN_KNOTEN_BESTAETIGT) {
            r[n++] = 0x80 | ziel;
        } else {
            memcpy(r + n, neuron, 6);
            n += 6;
        }
    }
    r[n++] = LON_DOMAIN;
    r[n++] = naechste_nummer(b, ziel);
    memcpy(r + n, b->apdu, b->apdu_n);
    b->laenge = lon_abschliessen(r, n + b->apdu_n);
    b->ziel = ziel;
    b->versuch = 0;
    b->stand = SENDEN;
}

static lon_ergebnis frei_fuer_auftrag(lon_bus *b, uint32_t jetzt)
{
    if (bus_sender(b, jetzt) != LON_FREI) {
        return LON_GESPERRT;
    }
    return b->stand == RUHT && !b->haelt ? LON_KEINS : LON_BESETZT;
}

lon_ergebnis bus_fragen(lon_bus *b, uint32_t jetzt, uint8_t knoten, const uint8_t *apdu, size_t n)
{
    bool schreibt = lon_schreibt(apdu, n);
    if (knoten == 0 || knoten >= LON_KNOTEN || !(schreibt || lon_nur_lesend(apdu, n))) {
        return LON_GESPERRT;
    }
    lon_ergebnis e = frei_fuer_auftrag(b, jetzt);
    if (e == LON_KEINS) {
        b->auftrag = schreibt ? SCHREIBEN : FRAGE;
        memcpy(b->apdu, apdu, n);
        b->apdu_n = n;
        bauen(b, schreibt ? AN_KNOTEN_BESTAETIGT : AN_KNOTEN, knoten, NULL);
    }
    return e;
}

/* --- Knotensuche --- */

static void suche_senden(lon_bus *b, int auftrag, uint8_t befehl, uint8_t wert)
{
    b->auftrag = auftrag;
    b->apdu[0] = befehl;
    b->apdu[1] = wert;
    b->apdu_n = 2;
    if (auftrag == SUCHE_STUMM) {
        const lon_geraet *g = &b->geraete[b->geraet];
        bauen(b, AN_SERIENNUMMER, g->knoten, g->neuron);
    } else {
        bauen(b, RUNDRUF, 0, NULL);
    }
}

static void suche_beenden(lon_bus *b)
{
    if (bus_sucht(b) && b->auftrag != SUCHE_AUS) {
        suche_senden(b, SUCHE_AUS, SUCHZUSTAND, 0);
    }
}

lon_ergebnis bus_suchen(lon_bus *b, uint32_t jetzt)
{
    lon_ergebnis e = frei_fuer_auftrag(b, jetzt);
    if (e == LON_KEINS) {
        b->geraete_n = 0;
        b->leere_runden = 0;
        b->neues = false;
        b->suche_seit = jetzt;
        suche_senden(b, SUCHE_AN, SUCHZUSTAND, 1);
    }
    return e;
}

static void suche_naechste_frage(lon_bus *b, uint32_t jetzt)
{
    if (seit(jetzt, b->suche_seit) > SUCHE_ENDE_MS) {
        suche_senden(b, SUCHE_AUS, SUCHZUSTAND, 0);
        return;
    }
    for (b->geraet = 0; b->geraet < b->geraete_n; b->geraet++) {
        if (!b->geraete[b->geraet].stumm) {
            suche_senden(b, SUCHE_STUMM, SUCHZUSTAND, 0);
            return;
        }
    }
    b->leere_runden = b->neues ? 0 : b->leere_runden + 1;
    b->neues = false;
    if (b->leere_runden > SUCHE_LEERE_RUNDEN || b->geraete_n == LON_GERAETE_MAX) {
        suche_senden(b, SUCHE_AUS, SUCHZUSTAND, 0);
    } else {
        suche_senden(b, SUCHE_FRAGE, SERIENNUMMER, 1);
    }
}

static void geraet_merken(lon_bus *b, uint8_t knoten, const uint8_t *daten)
{
    size_t i = 0;
    while (i < b->geraete_n && memcmp(b->geraete[i].neuron, daten, 6) != 0) {
        i++;
    }
    if (i == b->geraete_n) {
        if (i == LON_GERAETE_MAX) {
            return;
        }
        b->geraete_n++;
        b->neues = true;
        memcpy(b->geraete[i].neuron, daten, 6);
        memcpy(b->geraete[i].programm, daten + 6, 8);
        b->geraete[i].knoten = knoten;
    }
    b->geraete[i].stumm = false;
}

/* --- Senden und Fristen --- */

static uint32_t frist(const lon_bus *b)
{
    switch (b->auftrag) {
    case FRAGE:
    case SCHREIBEN: return LON_FRIST_MS;
    case SUCHE_FRAGE: return SUCHE_SAMMELN_MS;
    default: return SUCHE_FRIST_MS;
    }
}

/* Bleibt das eigene Senden aus, ist der Baustein oder die Verdrahtung defekt, außer er kann es nicht hören.
 * Ein einzelnes beschädigtes Echo ist ein Zusammenstoß; viele in Folge stören nur noch den Bus. */
static void echo_pruefen(lon_bus *b)
{
    if (!b->je_gesendet || b->hoert_sich_nicht) {
        return;
    }
    if (b->echo) {
        b->ohne_echo = 0;
        b->kaputte += b->echo_kaputt;
    } else {
        b->ohne_echo++;
        b->zaehler.ohne_echo++;
    }
    if (b->ohne_echo >= OHNE_ECHO_MAX || b->kaputte >= KAPUTTE_MAX) {
        b->stoerung = true;
        b->ein = b->frei = false;
    }
}

size_t bus_faellig(lon_bus *b, uint32_t jetzt, uint8_t *rahmen)
{
    uint32_t abstand = einzeln(b) ? LON_ABSTAND_MS : SUCHE_ABSTAND_MS;
    if (b->stand != SENDEN || bus_sender(b, jetzt) != LON_FREI ||
        (b->je_gesendet && seit(jetzt, b->zuletzt) < abstand)) {
        return 0;
    }
    echo_pruefen(b);
    if (b->stoerung) {
        return 0;
    }
    b->echo = b->echo_kaputt = false;
    memcpy(rahmen, b->rahmen, b->laenge);
    b->stand = UNTERWEGS;
    return b->laenge;
}

static lon_ergebnis abbrechen(lon_bus *b, lon_ergebnis grund)
{
    if (b->stand == RUHT) {
        return LON_KEINS;
    }
    b->stand = RUHT;
    if (b->danach_aus) {
        /* Auch eine vorzeitig beendete Suche vergisst das Ausschalten nicht. */
        b->danach_aus = b->ein = b->frei = false;
        return LON_GESPERRT;
    }
    return grund;
}

lon_ergebnis bus_gesendet(lon_bus *b, uint32_t jetzt, lon_ausgang ausgang)
{
    if (ausgang == LON_SENDEFEHLER) {
        b->stoerung = true;
        b->ein = b->frei = false;
        return abbrechen(b, LON_GESPERRT);
    }
    if (b->stand != UNTERWEGS) {
        return LON_KEINS;
    }
    b->zuletzt = jetzt;
    b->je_gesendet = true;
    b->stand = WARTEN;
    if (ausgang == LON_GESENDET) {
        b->zaehler.gesendet++;
        return LON_KEINS;
    }
    b->echo = true; /* Nicht gesendet, also fehlt auch keines. */
    if (b->auftrag == SUCHE_AUS && ++b->versuch < AUS_VERSUCHE) {
        /* Ohne diesen Rundruf blieben Geräte im Suchzustand. */
        b->stand = SENDEN;
        return LON_KEINS;
    }
    /* In der Suche zählt eine belegte Leitung wie eine Runde ohne Antwort. */
    return einzeln(b) ? abbrechen(b, LON_BESETZT) : LON_KEINS;
}

lon_ergebnis bus_takt(lon_bus *b, uint32_t jetzt)
{
    if (b->stand == RUHT || b->stand == UNTERWEGS) {
        return LON_KEINS;
    }
    if (bus_sender(b, jetzt) != LON_FREI) {
        return abbrechen(b, LON_GESPERRT);
    }
    if (b->stand != WARTEN || seit(jetzt, b->zuletzt) < frist(b)) {
        return LON_KEINS;
    }
    if (einzeln(b)) {
        if (++b->versuch < LON_VERSUCHE) {
            b->stand = SENDEN;
            return LON_KEINS;
        }
        b->zaehler.fristen++;
        return abbrechen(b, LON_ZEIT_UM);
    }
    if (b->auftrag == SUCHE_AUS) {
        return abbrechen(b, b->haelt ? LON_BESETZT : LON_SUCHE_FERTIG);
    }
    if (b->auftrag != SUCHE_FRAGE && ++b->versuch < LON_VERSUCHE) {
        b->stand = SENDEN;
        return LON_KEINS;
    }
    if (b->auftrag == SUCHE_STUMM) {
        b->geraete[b->geraet].stumm = true;
    }
    suche_naechste_frage(b, jetzt);
    return LON_KEINS;
}

/* --- Empfang --- */

void bus_unlesbar(lon_bus *b, uint32_t jetzt, lon_befund befund, size_t n, bool eigen)
{
    b->zaehler.pruefsumme += befund == LON_PRUEFSUMME;
    b->zaehler.gestoert += befund == LON_KEIN_RAHMEN;
    b->zaehler.andere_rate += befund == LON_ANDERE_RATE;
    b->echo |= eigen;
    b->echo_kaputt |= eigen;
    if (befund != LON_ANDERE_RATE) {
        return;
    }
    b->verdacht += b->verdacht < SCHNELLE_MIN;
    if (n && ++b->schnelle >= SCHNELLE_MIN) {
        /* Jemand hat die Bitrate der Anlage umgestellt; auch nach dem Zurückstellen hört sie erst mit. */
        b->schnelle = 0;
        b->verdacht = SCHNELLE_MIN;
        b->gehoert = b->frei = false;
        b->hoeren_seit = jetzt;
    }
}

lon_ergebnis bus_empfangen(lon_bus *b, uint32_t jetzt, const uint8_t *r, size_t n, bool eigen)
{
    bool gleich = n == b->laenge && memcmp(r, b->rahmen, n) == 0;
    if (eigen || (gleich && b->stand == WARTEN && seit(jetzt, b->zuletzt) < ECHO_MS)) {
        /* Ein verändertes Echo ist ein Zusammenstoß; die Frist führt zur Wiederholung. */
        b->zaehler.gestoert += !gleich;
        b->echo = true;
        b->echo_kaputt = !gleich;
        b->kaputte = gleich ? 0 : b->kaputte;
        return LON_KEINS;
    }
    b->zaehler.rahmen++;
    if (!b->gehoert) {
        /* Stille zählt nicht als Mithören: Ein zweites Gerät mit dieser Adresse meldet sich erst mit der Anlage. */
        b->hoeren_seit = jetzt;
    }
    b->gehoert = true;
    b->schnelle = b->verdacht = 0;
    if (r[2] == LON_SUBNETZ && (r[3] & 0x7F) == LON_KNOTEN) {
        b->belegt = true;
        b->ein = b->frei = false;
        return b->stand == UNTERWEGS ? LON_KEINS : abbrechen(b, LON_GESPERRT);
    }
    uint8_t form = b->auftrag == SCHREIBEN ? AN_KNOTEN_BESTAETIGT : AN_KNOTEN;
    if (b->stand != WARTEN || n < 10 || r[1] != form || r[2] != LON_SUBNETZ || r[4] != LON_SUBNETZ ||
        r[5] != (0x80 | LON_KNOTEN) || r[6] != LON_DOMAIN || r[7] != (ANTWORT | b->lauf)) {
        return LON_KEINS;
    }
    /* Wer antwortet, hat die Frage verstanden: Der Sender ist in Ordnung. */
    b->kaputte = 0;
    b->echo_kaputt = false;
    uint8_t knoten = r[3] & 0x7F;
    const uint8_t *a = r + 8;
    size_t an = n - 10;
    if (b->auftrag == SCHREIBEN) {
        if (knoten != b->ziel || an != 0) {
            return LON_KEINS;
        }
        b->antwort_n = 0;
        return abbrechen(b, LON_ANTWORT);
    }
    if (an == 0) {
        return LON_KEINS;
    }
    if (b->auftrag == FRAGE) {
        if (knoten != b->ziel || !passt(b->apdu, a, an)) {
            return LON_KEINS;
        }
        memcpy(b->antwort, a, an);
        b->antwort_n = an;
        return abbrechen(b, LON_ANTWORT);
    }
    if (b->auftrag == SUCHE_FRAGE && a[0] == SERIENNUMMER_ANTWORT && an >= 15 && knoten) {
        geraet_merken(b, knoten, a + 1);
    } else if (b->auftrag == SUCHE_STUMM && a[0] == SUCHZUSTAND_ANTWORT && knoten == b->geraete[b->geraet].knoten) {
        b->geraete[b->geraet].stumm = true;
        suche_naechste_frage(b, jetzt);
    }
    return LON_KEINS;
}
