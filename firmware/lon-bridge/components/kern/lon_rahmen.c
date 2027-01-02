#include "lon_rahmen.h"

enum {
    KURZ_MIN = LON_HALB_TAKTE / 2,
    GRENZE = LON_HALB_TAKTE * 3 / 2,
    LANG_MAX = LON_HALB_TAKTE * 3,
    VORLAUF_MIN = 4,
    RAHMEN_MIN = 8,
};

uint16_t lon_crc(const uint8_t *daten, size_t n)
{
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < n; i++) {
        crc ^= (uint16_t)(daten[i] << 8);
        for (int b = 0; b < 8; b++) {
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0));
        }
    }
    return crc ^ 0xFFFF;
}

size_t lon_abschliessen(uint8_t *rahmen, size_t n)
{
    uint16_t crc = lon_crc(rahmen, n);
    rahmen[n] = (uint8_t)(crc >> 8);
    rahmen[n + 1] = (uint8_t)crc;
    return n + 2;
}

size_t lon_kodieren(const uint8_t *rahmen, size_t n, uint16_t *pulse, size_t max)
{
    size_t k = 0;
    size_t bits = LON_VORLAUF + 1 + n * 8;
    for (size_t i = 0; i < bits; i++) {
        bool eins = i < LON_VORLAUF;
        if (i > LON_VORLAUF) {
            size_t b = i - LON_VORLAUF - 1;
            eins = rahmen[b / 8] & (0x80 >> (b % 8));
        }
        if (k + 2 > max) {
            return 0;
        }
        if (eins) {
            pulse[k++] = 2 * LON_HALB_TAKTE;
        } else {
            pulse[k++] = LON_HALB_TAKTE;
            pulse[k++] = LON_HALB_TAKTE;
        }
    }
    /* Dem letzten Bit folgt keine Flanke; seine letzte Hälfte geht in die Ruhe über. */
    pulse[k - 1] += LON_HALTEN * LON_HALB_TAKTE;
    return k;
}

typedef struct {
    uint8_t *rahmen;
    size_t bits;
    unsigned einsen;
    bool halb, synchron, zu_lang;
} leser;

static void bit_lesen(leser *l, bool eins)
{
    if (!l->synchron) {
        l->synchron = !eins && l->einsen >= VORLAUF_MIN;
        l->einsen = eins ? l->einsen + 1 : 0;
        return;
    }
    if (l->bits >= LON_RAHMEN_MAX * 8) {
        l->zu_lang = true;
        return;
    }
    if (l->bits % 8 == 0) {
        l->rahmen[l->bits / 8] = 0;
    }
    if (eins) {
        l->rahmen[l->bits / 8] |= (uint8_t)(0x80 >> (l->bits % 8));
    }
    l->bits++;
}

/* Bei doppelter Bitrate ist jeder Puls ein Viertel oder ein halbes Bit lang, nie ein ganzes. */
static bool doppelte_rate(const uint16_t *pulse, size_t anzahl)
{
    size_t i = 0, kurze = 0;
    for (; i < anzahl && pulse[i] != 0 && pulse[i] < GRENZE; i++) {
        kurze += pulse[i] > LON_HALB_TAKTE / 3 && pulse[i] < LON_HALB_TAKTE * 3 / 4;
    }
    return i >= RAHMEN_MIN * 8 && kurze >= RAHMEN_MIN;
}

/* `faktor` streckt die Pulse eines schnelleren Busses auf die gewohnte Länge. */
static lon_befund rahmen_lesen(const uint16_t *pulse, size_t anzahl, unsigned faktor, uint8_t *rahmen, size_t *n)
{
    leser l = {.rahmen = rahmen};
    size_t i = 0;
    *n = 0;
    for (; i < anzahl && pulse[i] != 0 && faktor * pulse[i] <= LANG_MAX; i++) {
        unsigned puls = faktor * pulse[i];
        if (puls < KURZ_MIN) {
            return LON_KEIN_RAHMEN;
        }
        if (puls < GRENZE) {
            if (l.halb) {
                bit_lesen(&l, false);
            }
            l.halb = !l.halb;
        } else if (!l.halb) {
            bit_lesen(&l, true);
        } else if (l.synchron) {
            return LON_KEIN_RAHMEN;
        } else {
            /* Im Vorlauf um ein halbes Bit versetzt eingestiegen. */
            l.halb = false;
            l.einsen = 0;
        }
    }
    if (i == anzahl) {
        return LON_KEIN_RAHMEN;
    }
    if (l.synchron && l.bits % 8 == 7) {
        bit_lesen(&l, !l.halb);
    } else if (l.halb) {
        return LON_KEIN_RAHMEN;
    }
    if (!l.synchron || l.zu_lang || l.bits % 8 || l.bits < RAHMEN_MIN * 8) {
        return LON_KEIN_RAHMEN;
    }
    *n = l.bits / 8;
    uint16_t soll = (uint16_t)(rahmen[*n - 2] << 8 | rahmen[*n - 1]);
    return lon_crc(rahmen, *n - 2) == soll ? LON_GUT : LON_PRUEFSUMME;
}

lon_befund lon_dekodieren(const uint16_t *pulse, size_t anzahl, uint8_t *rahmen, size_t *n)
{
    lon_befund b = rahmen_lesen(pulse, anzahl, 1, rahmen, n);
    if (b != LON_KEIN_RAHMEN || !doppelte_rate(pulse, anzahl)) {
        return b;
    }
    if (rahmen_lesen(pulse, anzahl, 2, rahmen, n) != LON_GUT) {
        *n = 0;
    }
    return LON_ANDERE_RATE;
}
