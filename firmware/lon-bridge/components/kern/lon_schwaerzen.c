#include "lon_schwaerzen.h"

#include <string.h>

enum {
    EBUS = 0x0E, EBUS_ART = 0x06, BESCHREIBUNG = 0x21, WERT = 0x22,
    KENNUNG = 0x21, KENNUNG_UNGEFRAGT = 0x7F, SUCHE_MAX = 2,
    VERWALTUNG_AB = 0x20, VERWALTUNG_BIS = 0x7F,
    FORM_SITZUNG = 1, FORM_ANWENDUNG = 3, ART_ANTWORT = 2,
    GRUPPE_GERAET = 39, MAC = 112, SERIENNUMMER = 115, SERIENNUMMER_GERAET = 116,
};

/* Ohne Prüfsumme; 0 überschreibt alles ab `von`, höchstens `n` Bytes. */
static void leeren(uint8_t *a, size_t laenge, size_t von, size_t n)
{
    if (von < laenge) {
        memset(a + von, 0, n < laenge - von ? n : laenge - von);
    }
}

static bool geheime_adresse(unsigned gruppe, unsigned mitglied)
{
    return gruppe == GRUPPE_GERAET && (mitglied == MAC || mitglied == SERIENNUMMER || mitglied == SERIENNUMMER_GERAET);
}

static void frage_merken(lon_schwaerzung *s, uint8_t knoten, uint8_t frager, const uint8_t *a, size_t n)
{
    if (n >= 7 && (a[3] == BESCHREIBUNG || a[3] == WERT)) {
        size_t i = s->n++ % SCHWAERZEN_FRAGEN;
        s->frage[i].knoten = knoten;
        s->frage[i].frager = frager;
        s->frage[i].lauf = a[1];
        s->frage[i].belegt = true;
        s->frage[i].geheim = geheime_adresse(a[5], a[6] & 0x7F);
    }
}

static bool frage_geheim(const lon_schwaerzung *s, uint8_t knoten, uint8_t frager, uint8_t lauf)
{
    for (size_t k = 1; k <= SCHWAERZEN_FRAGEN && k <= s->n; k++) {
        size_t i = (s->n - k) % SCHWAERZEN_FRAGEN;
        if (s->frage[i].belegt && s->frage[i].knoten == knoten && s->frage[i].frager == frager &&
            s->frage[i].lauf == lauf) {
            return s->frage[i].geheim;
        }
    }
    return true;
}

static void ebus_antwort(const lon_schwaerzung *s, uint8_t knoten, uint8_t frager, uint8_t *a, size_t n)
{
    if (n < 5 || a[2] != EBUS_ART) {
        return;
    }
    if (a[3] == WERT && frage_geheim(s, knoten, frager, a[1])) {
        leeren(a, n, 5, n);
    } else if (a[3] == BESCHREIBUNG && n >= 7 && geheime_adresse((a[5] >> 7) | (a[6] & 0x1Fu) << 1, a[5] & 0x7Fu)) {
        leeren(a, n, 7, n);
    }
}

void lon_schwaerzen(lon_schwaerzung *s, uint8_t *r, size_t n)
{
    static const uint8_t ZIEL[] = {1, 1, 2, 7}, DOMAIN[] = {0, 1, 3, 6};
    if (n < 8) {
        return;
    }
    n -= 2; /* Prüfsumme */
    unsigned form = r[1] >> 4 & 3, adresse = r[1] >> 2 & 3;
    uint8_t von = r[3] & 0x7F, an = r[5] & 0x7F;
    size_t ort = 4 + ZIEL[adresse];
    if (adresse == 2 && !(r[3] & 0x80)) {
        ort += 2; /* Bestätigung eines Gruppenmitglieds */
    }
    if (adresse == 3) {
        leeren(r, n, 5, 6);
    }
    size_t domain = DOMAIN[r[1] & 3];
    if (domain == 6) {
        leeren(r, n, ort, 6);
    }
    ort += domain;
    bool antwort = false;
    if (form != FORM_ANWENDUNG) {
        antwort = form == FORM_SITZUNG && ort < n && (r[ort] >> 4 & 7) == ART_ANTWORT;
        ort++;
    }
    if (ort >= n) {
        return;
    }
    uint8_t *a = r + ort;
    n -= ort;
    if (a[0] == EBUS) {
        if (antwort) {
            ebus_antwort(s, von, an, a, n);
        } else {
            frage_merken(s, an, von, a, n);
        }
    } else if (a[0] == KENNUNG || a[0] == KENNUNG_UNGEFRAGT) {
        leeren(a, n, 1, 6);
    } else if (a[0] >= VERWALTUNG_AB && a[0] <= VERWALTUNG_BIS && n > SUCHE_MAX) {
        /* Andere Verwaltungsrahmen können Speicherinhalte mit der Seriennummer tragen. */
        leeren(a, n, 1, n);
    }
}
