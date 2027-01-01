#include "improv.h"

#include <string.h>

enum { KOPF = 9, ART = 7, LAENGE = 8 };
static const uint8_t ANFANG[] = {'I', 'M', 'P', 'R', 'O', 'V', 1};

static uint8_t summe(const uint8_t *p, size_t n)
{
    uint8_t s = 0;
    while (n--) {
        s += *p++;
    }
    return s;
}

/* Ein Text mit seiner Länge davor; false, wenn er nicht passt oder ein Nullzeichen enthält. */
static bool text(const uint8_t **p, const uint8_t *ende, char *aus, size_t platz)
{
    if (*p >= ende || (size_t)(ende - *p) < 1U + **p || **p >= platz || memchr(*p + 1, 0, **p)) {
        return false;
    }
    memcpy(aus, *p + 1, **p);
    aus[**p] = 0;
    *p += 1 + **p;
    return true;
}

static bool auftrag(const uint8_t *daten, size_t n, improv_auftrag *a)
{
    *a = (improv_auftrag){0};
    if (n < 2 || daten[1] != n - 2) {
        return false;
    }
    a->befehl = daten[0];
    const uint8_t *p = daten + 2, *ende = daten + n;
    return a->befehl != IMPROV_WLAN ||
           (text(&p, ende, a->ssid, sizeof a->ssid) && text(&p, ende, a->passwort, sizeof a->passwort) && p == ende);
}

improv_befund improv_lesen(improv *i, uint8_t byte, improv_auftrag *a)
{
    if (i->n < sizeof ANFANG && byte != ANFANG[i->n]) {
        i->n = 0;
        if (byte != ANFANG[0]) {
            return IMPROV_NICHTS;
        }
    }
    i->puffer[i->n++] = byte;
    if (i->n < KOPF || i->n < (size_t)KOPF + i->puffer[LAENGE] + 1) {
        return IMPROV_NICHTS;
    }
    size_t n = i->n - 1;
    i->n = 0;
    return summe(i->puffer, n) == byte && i->puffer[ART] == IMPROV_RUF && auftrag(i->puffer + KOPF, n - KOPF, a)
               ? IMPROV_AUFTRAG
               : IMPROV_KAPUTT;
}

void improv_pause(improv *i) { i->n = 0; }

size_t improv_paket(uint8_t *aus, improv_art art, const uint8_t *daten, size_t n)
{
    uint8_t *p = aus + 1;
    aus[0] = '\n';
    memcpy(p, ANFANG, sizeof ANFANG);
    p[ART] = art;
    p[LAENGE] = (uint8_t)n;
    memcpy(p + KOPF, daten, n);
    p[KOPF + n] = summe(p, KOPF + n);
    p[KOPF + n + 1] = '\n';
    return KOPF + n + 3;
}

size_t improv_ergebnis(uint8_t *aus, uint8_t befehl, const char *const *texte, size_t anzahl)
{
    uint8_t daten[IMPROV_DATEN_MAX] = {befehl};
    size_t n = 2;
    for (size_t i = 0; i < anzahl; i++) {
        size_t k = strlen(texte[i]);
        if (n + 1 + k > sizeof daten) {
            break;
        }
        daten[n] = (uint8_t)k;
        memcpy(daten + n + 1, texte[i], k);
        n += 1 + k;
    }
    daten[1] = (uint8_t)(n - 2);
    return improv_paket(aus, IMPROV_ERGEBNIS, daten, n);
}
