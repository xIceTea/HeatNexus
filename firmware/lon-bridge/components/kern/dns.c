#include "dns.h"

#include <string.h>

enum { KOPF = 12, EINTRAG = 16, NAME_MAX_BYTES = 255, GUELTIG_S = 10 };

size_t dns_antwort(const uint8_t *f, size_t n, const uint8_t adresse[4], uint8_t aus[DNS_MAX])
{
    /* Nur gewöhnliche Anfragen mit genau einer Frage. */
    if (n < KOPF + 5 || (f[2] & 0xF8) || f[4] || f[5] != 1) {
        return 0;
    }
    size_t ort = KOPF;
    while (ort < n && f[ort]) {
        if (f[ort] > 63) {
            return 0;
        }
        ort += f[ort] + 1u;
    }
    size_t ende = ort + 5;
    if (ende > n || ort - KOPF > NAME_MAX_BYTES || ende + EINTRAG > DNS_MAX) {
        return 0;
    }
    memcpy(aus, f, ende);
    aus[2] = 0x84 | (f[2] & 1);
    aus[3] = 0x80;
    memset(aus + 6, 0, 6);
    bool ipv4 = !f[ort + 1] && f[ort + 2] == 1 && !f[ort + 3] && f[ort + 4] == 1;
    if (!ipv4) {
        /* „Gibt es, aber nicht in dieser Art“; damit fragt das Handy gleich nach IPv4. */
        return ende;
    }
    aus[7] = 1;
    const uint8_t eintrag[EINTRAG] = {0xC0, KOPF, 0, 1, 0, 1, 0, 0, 0, GUELTIG_S, 0, 4,
                                      adresse[0], adresse[1], adresse[2], adresse[3]};
    memcpy(aus + ende, eintrag, EINTRAG);
    return ende + EINTRAG;
}
