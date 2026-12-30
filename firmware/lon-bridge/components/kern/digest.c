#include "digest.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { FELD_MAX = 128, TEXT_MAX = 420 };

/* Ein Feld „name=wert“ oder „name="wert"“ lesen; false, wenn es fehlt oder zu lang ist. */
static bool feld(const char *kopf, const char *name, char *aus, size_t max)
{
    size_t n = strlen(name);
    bool im_wert = false;
    for (const char *p = kopf; *p; p++) {
        if (*p == '"') {
            im_wert = !im_wert;
        }
        bool anfang = p == kopf || p[-1] == ' ' || p[-1] == ',';
        if (im_wert || !anfang || strncmp(p, name, n) != 0 || p[n] != '=') {
            continue;
        }
        p += n + 1;
        const char *ende = *p == '"' ? "\"" : ", ";
        p += *p == '"';
        size_t laenge = strcspn(p, ende);
        if (laenge >= max) {
            return false;
        }
        memcpy(aus, p, laenge);
        aus[laenge] = 0;
        return true;
    }
    return false;
}

static bool gleich(const char *a, const char *b, size_t n)
{
    uint8_t anders = 0;
    for (size_t i = 0; i < n; i++) {
        anders |= (uint8_t)(a[i] ^ b[i]);
    }
    return !anders;
}

void digest_ausgeben(digest_merker *m, const char *zufall)
{
    snprintf(m->ausgegeben[m->naechster].zufall, DIGEST_ZUFALL, "%s", zufall);
    m->ausgegeben[m->naechster].benutzt = 0;
    m->naechster = (m->naechster + 1) % DIGEST_MERKEN;
}

static bool einloesen(digest_merker *m, const char *zufall, const char *zaehler)
{
    uint32_t nc = (uint32_t)strtoul(zaehler, NULL, 16);
    for (size_t i = 0; i < DIGEST_MERKEN; i++) {
        if (m->ausgegeben[i].zufall[0] && strcmp(m->ausgegeben[i].zufall, zufall) == 0) {
            if (nc <= m->ausgegeben[i].benutzt) {
                return false;
            }
            m->ausgegeben[i].benutzt = nc;
            return true;
        }
    }
    return false;
}

digest_befund digest_pruefen(digest_merker *m, digest_md5 md5, const char *kopf, const char *methode,
                             const char *uri, const char *name, const char *bereich, const char *passwort)
{
    char nutzer[32], zufall[FELD_MAX], ziel[FELD_MAX], nc[9], cnonce[FELD_MAX], qop[8], antwort[33];
    char text[TEXT_MAX], ha1[33], ha2[33], soll[33];
    if (strncmp(kopf, "Digest ", 7) != 0 || !feld(kopf + 7, "username", nutzer, sizeof nutzer) ||
        !feld(kopf + 7, "nonce", zufall, sizeof zufall) || !feld(kopf + 7, "uri", ziel, sizeof ziel) ||
        !feld(kopf + 7, "nc", nc, sizeof nc) || !feld(kopf + 7, "cnonce", cnonce, sizeof cnonce) ||
        !feld(kopf + 7, "qop", qop, sizeof qop) || !feld(kopf + 7, "response", antwort, sizeof antwort) ||
        strlen(antwort) != 32 || strcmp(qop, "auth") != 0 || strcmp(nutzer, name) != 0 || strcmp(ziel, uri) != 0) {
        return DIGEST_FALSCH;
    }
    snprintf(text, sizeof text, "%s:%s:%s", name, bereich, passwort);
    md5(text, ha1);
    snprintf(text, sizeof text, "%s:%s", methode, uri);
    md5(text, ha2);
    snprintf(text, sizeof text, "%s:%s:%s:%s:auth:%s", ha1, zufall, nc, cnonce, ha2);
    md5(text, soll);
    if (!gleich(soll, antwort, 32)) {
        return DIGEST_FALSCH;
    }
    return einloesen(m, zufall, nc) ? DIGEST_GUT : DIGEST_ALT;
}
