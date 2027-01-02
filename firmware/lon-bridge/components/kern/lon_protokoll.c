#include "lon_protokoll.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { ANMELDEN_MS = 10000 };

static void hexen(char *aus, const uint8_t *daten, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        sprintf(aus + 2 * i, "%02X", daten[i]);
    }
    aus[2 * n] = 0;
}

static int ziffer(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

/* Hexzeichen in Bytes; 0 bei falschem Zeichen, ungerader Länge oder zu wenig Platz. */
static size_t enthexen(const char *text, uint8_t *aus, size_t max)
{
    size_t n = strlen(text);
    if (n % 2 || n / 2 > max) {
        return 0;
    }
    for (size_t i = 0; i < n; i += 2) {
        int h = ziffer(text[i]), l = ziffer(text[i + 1]);
        if (h < 0 || l < 0) {
            return 0;
        }
        aus[i / 2] = (uint8_t)(h << 4 | l);
    }
    return n / 2;
}

static void sagen(lon_protokoll *p, int leitung, const char *text) { p->u.schreiben(p->u.ctx, leitung, text); }

static void auflegen(lon_protokoll *p, int leitung)
{
    protokoll_zu(p, leitung);
    p->u.trennen(p->u.ctx, leitung);
}

void protokoll_beginnen(lon_protokoll *p, const lon_umgebung *u, const char *fassung)
{
    memset(p, 0, sizeof *p);
    p->u = *u;
    p->fassung = fassung;
    p->angemeldet = p->fragt = -1;
}

/* Sind alle Leitungen offen, macht die älteste ohne Anmeldung Platz; sonst hielten stumme HeatNexus fern. */
static void platz_schaffen(lon_protokoll *p, int neue, uint32_t jetzt)
{
    int aelteste = -1;
    for (int i = 0; i < LON_LEITUNGEN; i++) {
        if (!p->leitung[i].offen) {
            return;
        }
        if (i != neue && i != p->angemeldet &&
            (aelteste < 0 || jetzt - p->leitung[i].seit > jetzt - p->leitung[aelteste].seit)) {
            aelteste = i;
        }
    }
    auflegen(p, aelteste);
}

void protokoll_offen(lon_protokoll *p, int leitung, uint32_t jetzt, const uint8_t zufall[LON_ZUFALL])
{
    char hex[2 * LON_ZUFALL + 1], zeile[96];
    memset(&p->leitung[leitung], 0, sizeof p->leitung[leitung]);
    p->leitung[leitung].offen = true;
    p->leitung[leitung].seit = jetzt;
    memcpy(p->leitung[leitung].zufall, zufall, LON_ZUFALL);
    hexen(hex, zufall, LON_ZUFALL);
    snprintf(zeile, sizeof zeile, "HNLON 1 %.32s %s\r\n", p->fassung, hex);
    sagen(p, leitung, zeile);
    platz_schaffen(p, leitung, jetzt);
}

void protokoll_zu(lon_protokoll *p, int leitung)
{
    p->leitung[leitung].offen = false;
    if (p->angemeldet == leitung) {
        p->angemeldet = -1;
    }
    if (p->fragt == leitung) {
        p->fragt = -1; /* Die Anfrage am Bus läuft aus, ihre Antwort will niemand mehr. */
    }
}

/* Falsche Versuche sperren nichts: Das Passwort ist nicht zu erraten, und die Sperre träfe auch HeatNexus. */
static void anmelden(lon_protokoll *p, int leitung, const char *text)
{
    uint8_t soll[LON_AUSWEIS], ist[LON_AUSWEIS];
    p->u.ausweis(p->u.ctx, p->leitung[leitung].zufall, soll);
    uint8_t anders = enthexen(text, ist, sizeof ist) != sizeof ist;
    for (size_t i = 0; !anders && i < sizeof ist; i++) {
        soll[i] ^= ist[i];
    }
    for (size_t i = 0; i < sizeof soll; i++) {
        anders |= soll[i];
    }
    if (anders) {
        sagen(p, leitung, "ERR AUTH\r\n");
        auflegen(p, leitung);
        return;
    }
    if (p->angemeldet >= 0) {
        auflegen(p, p->angemeldet);
    }
    p->angemeldet = leitung;
    sagen(p, leitung, "OK\r\n");
}

static void absagen(lon_protokoll *p, int leitung, const char *nummer, const char *grund)
{
    char zeile[40];
    if (nummer[0]) {
        snprintf(zeile, sizeof zeile, "E %s %s\r\n", nummer, grund);
    } else {
        snprintf(zeile, sizeof zeile, "ERR %s\r\n", grund);
    }
    sagen(p, leitung, zeile);
}

/* Warum die Bridge gerade nicht sendet. */
static const char *sperrgrund(lon_protokoll *p, uint32_t jetzt)
{
    switch (bus_sender(&p->bus, jetzt)) {
    case LON_HOERT: return "WAIT";
    case LON_STILL: return "SILENT";
    case LON_SCHNELL: return "RATE";
    case LON_BELEGT: return "TAKEN";
    case LON_STOERUNG: return "FAULT";
    default: return "TXOFF";
    }
}

static void annehmen(lon_protokoll *p, int leitung, uint32_t jetzt, const char *nummer, lon_ergebnis e)
{
    if (e != LON_KEINS) {
        absagen(p, leitung, nummer, e == LON_BESETZT ? "BUSY" : sperrgrund(p, jetzt));
        return;
    }
    p->fragt = leitung;
    strcpy(p->nummer, nummer);
}

/* „Q <Nr> <Knoten> <APDU>“; verändert den Text. */
static void fragen(lon_protokoll *p, int leitung, uint32_t jetzt, char *text)
{
    uint8_t apdu[LON_APDU_MAX];
    char *rest, *nummer = strtok_r(text, " ", &rest);
    char *knoten = strtok_r(NULL, " ", &rest), *hex = strtok_r(NULL, " ", &rest);
    if (!nummer || strlen(nummer) >= sizeof p->nummer || strspn(nummer, "0123456789") != strlen(nummer)) {
        absagen(p, leitung, "", "DENIED");
        return;
    }
    size_t n = hex ? enthexen(hex, apdu, sizeof apdu) : 0;
    bool zahl = knoten && strlen(knoten) <= 3 && strspn(knoten, "0123456789") == strlen(knoten);
    int k = zahl ? atoi(knoten) : 0;
    if (k <= 0 || k >= LON_KNOTEN || !(lon_nur_lesend(apdu, n) || lon_schreibt(apdu, n))) {
        absagen(p, leitung, nummer, "DENIED");
        return;
    }
    annehmen(p, leitung, jetzt, nummer, bus_fragen(&p->bus, jetzt, (uint8_t)k, apdu, n));
}

static void zaehler_nennen(lon_protokoll *p, int leitung, uint32_t jetzt)
{
    static const char *const SENDER[] = {"off", "listening", "silent", "rate", "taken", "fault", "on"};
    const lon_zaehler *z = &p->bus.zaehler;
    char zeile[240];
    snprintf(zeile, sizeof zeile, "S sender=%s frames=%lu crc=%lu garbled=%lu sent=%lu timeouts=%lu "
             "rate=%lu noecho=%lu busy=%lu\r\n",
             SENDER[bus_sender(&p->bus, jetzt)], (unsigned long)z->rahmen, (unsigned long)z->pruefsumme,
             (unsigned long)z->gestoert, (unsigned long)z->gesendet, (unsigned long)z->fristen,
             (unsigned long)z->andere_rate, (unsigned long)z->ohne_echo, (unsigned long)z->belegt_ms);
    sagen(p, leitung, zeile);
}

static void zeile_lesen(lon_protokoll *p, int leitung, uint32_t jetzt, char *z)
{
    if (strncmp(z, "AUTH ", 5) == 0 && p->angemeldet != leitung) {
        anmelden(p, leitung, z + 5);
    } else if (p->angemeldet != leitung) {
        sagen(p, leitung, "ERR AUTH\r\n");
        auflegen(p, leitung);
    } else if (strncmp(z, "Q ", 2) == 0) {
        fragen(p, leitung, jetzt, z + 2);
    } else if (strcmp(z, "SCAN") == 0) {
        annehmen(p, leitung, jetzt, "", bus_suchen(&p->bus, jetzt));
    } else if (strcmp(z, "LISTEN 0") == 0 || strcmp(z, "LISTEN 1") == 0) {
        p->leitung[leitung].mitlesen = z[7] == '1';
        sagen(p, leitung, "OK\r\n");
    } else if (strcmp(z, "PING") == 0) {
        sagen(p, leitung, "OK\r\n");
    } else if (strcmp(z, "STAT") == 0) {
        zaehler_nennen(p, leitung, jetzt);
    } else {
        absagen(p, leitung, "", "DENIED");
    }
}

void protokoll_daten(lon_protokoll *p, int leitung, uint32_t jetzt, const char *daten, size_t n)
{
    for (size_t i = 0; i < n && p->leitung[leitung].offen; i++) {
        char *z = p->leitung[leitung].zeile;
        size_t *k = &p->leitung[leitung].n;
        if (daten[i] == '\n') {
            z[*k] = 0;
            *k = 0;
            zeile_lesen(p, leitung, jetzt, z);
        } else if (*k + 1 >= LON_ZEILE_MAX) {
            auflegen(p, leitung);
        } else if (daten[i] != '\r') {
            z[(*k)++] = daten[i];
        }
    }
}

void protokoll_takt(lon_protokoll *p, uint32_t jetzt)
{
    for (int i = 0; i < LON_LEITUNGEN; i++) {
        if (p->leitung[i].offen && p->angemeldet != i && jetzt - p->leitung[i].seit >= ANMELDEN_MS) {
            auflegen(p, i);
        }
    }
}

enum { GERAET_ZEILE = 48 };

static void geraete_nennen(lon_protokoll *p, int leitung)
{
    /* Einzelne Zeilen überfüllten bei vielen Geräten die Sendewarteschlange. */
    char neuron[13], programm[17], block[600];
    size_t k = 0;
    for (size_t i = 0; i < p->bus.geraete_n; i++) {
        const lon_geraet *g = &p->bus.geraete[i];
        hexen(neuron, g->neuron, sizeof g->neuron);
        hexen(programm, g->programm, sizeof g->programm);
        k += (size_t)snprintf(block + k, sizeof block - k, "N %u %s %s\r\n", g->knoten, neuron, programm);
        if (sizeof block - k < GERAET_ZEILE) {
            sagen(p, leitung, block);
            k = 0;
        }
    }
    snprintf(block + k, sizeof block - k, "OK\r\n");
    sagen(p, leitung, block);
}

void protokoll_ergebnis(lon_protokoll *p, uint32_t jetzt, lon_ergebnis e)
{
    int leitung = p->fragt;
    if (e == LON_KEINS || leitung < 0) {
        return;
    }
    p->fragt = -1;
    if (e == LON_SUCHE_FERTIG) {
        geraete_nennen(p, leitung);
    } else if (e == LON_ANTWORT) {
        char hex[2 * LON_ANTWORT_MAX + 1], zeile[2 * LON_ANTWORT_MAX + 20];
        hexen(hex, p->bus.antwort, p->bus.antwort_n);
        if (p->bus.antwort_n) {
            snprintf(zeile, sizeof zeile, "A %s %s\r\n", p->nummer, hex);
        } else {
            /* Eine Quittung trägt keine Daten. */
            snprintf(zeile, sizeof zeile, "A %s\r\n", p->nummer);
        }
        sagen(p, leitung, zeile);
    } else {
        const char *grund = e == LON_ZEIT_UM ? "TIMEOUT" : e == LON_BESETZT ? "BUSY" : sperrgrund(p, jetzt);
        absagen(p, leitung, p->nummer, grund);
    }
}

void protokoll_mitlesen(lon_protokoll *p, uint32_t jetzt, const uint8_t *rahmen, size_t n)
{
    int leitung = p->angemeldet;
    if (leitung >= 0 && p->leitung[leitung].mitlesen) {
        char hex[2 * LON_RAHMEN_MAX + 1], zeile[2 * LON_RAHMEN_MAX + 20];
        hexen(hex, rahmen, n);
        snprintf(zeile, sizeof zeile, "F %lu %s\r\n", (unsigned long)jetzt, hex);
        sagen(p, leitung, zeile);
    }
}
