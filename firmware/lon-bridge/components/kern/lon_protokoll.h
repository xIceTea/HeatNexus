/* Zeilenprotokoll zwischen Bridge und HeatNexus, Fassung 1. Ohne Sockets. */
#pragma once
#include "lon_bus.h"

enum { LON_LEITUNGEN = 4, LON_ZEILE_MAX = 128, LON_AUSWEIS = 32, LON_ZUFALL = 16 };

typedef struct {
    void *ctx;
    /* Eine Zeile samt Zeilenende senden. */
    void (*schreiben)(void *ctx, int leitung, const char *zeile);
    void (*trennen)(void *ctx, int leitung);
    /* HMAC-SHA256 über den Zufallswert mit dem Passwort der Bridge. */
    void (*ausweis)(void *ctx, const uint8_t zufall[LON_ZUFALL], uint8_t aus[LON_AUSWEIS]);
} lon_umgebung;

typedef struct {
    lon_bus bus;
    lon_umgebung u;
    const char *fassung;
    struct {
        bool offen, mitlesen;
        uint32_t seit;
        uint8_t zufall[LON_ZUFALL];
        char zeile[LON_ZEILE_MAX];
        size_t n;
    } leitung[LON_LEITUNGEN];
    int angemeldet;              /* -1: niemand */
    int fragt;                   /* Leitung der laufenden Anfrage, -1: keine */
    char nummer[12];
    unsigned fehlversuche;
    bool pause;
    uint32_t pause_seit;
} lon_protokoll;

void protokoll_beginnen(lon_protokoll *p, const lon_umgebung *u, const char *fassung);
void protokoll_offen(lon_protokoll *p, int leitung, uint32_t jetzt, const uint8_t zufall[LON_ZUFALL]);
void protokoll_zu(lon_protokoll *p, int leitung);
void protokoll_daten(lon_protokoll *p, int leitung, uint32_t jetzt, const char *daten, size_t n);
/* Trennt Leitungen, die sich nicht anmelden. */
void protokoll_takt(lon_protokoll *p, uint32_t jetzt);
void protokoll_ergebnis(lon_protokoll *p, uint32_t jetzt, lon_ergebnis e);
void protokoll_mitlesen(lon_protokoll *p, uint32_t jetzt, const uint8_t *rahmen, size_t n);
