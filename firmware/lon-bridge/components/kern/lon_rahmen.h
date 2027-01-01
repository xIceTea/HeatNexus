/* Rahmen am LON-Bus: Prüfsumme und differenzielles Manchester. Ohne Hardware. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum {
    LON_RAHMEN_MAX = 64,
    LON_VORLAUF = 20,        /* Einsen vor dem Rahmen */
    LON_HALTEN = 6,          /* halbe Bits Ruhepegel am Ende */
    LON_PULSE_MAX = LON_VORLAUF + 2 + LON_RAHMEN_MAX * 16,
    LON_HALB_TAKTE = 128,    /* 12,8 us bei 10 MHz */
};

uint16_t lon_crc(const uint8_t *daten, size_t n);

/* Hängt die Prüfsumme an; zurück kommt die neue Länge. */
size_t lon_abschliessen(uint8_t *rahmen, size_t n);

/* Pulslängen in Takten, der Pegel wechselt mit jedem Puls. 0, wenn der Platz nicht reicht. */
size_t lon_kodieren(const uint8_t *rahmen, size_t n, uint16_t *pulse, size_t max);

/* LON_ANDERE_RATE: Der Bus läuft mit 78 kbit/s. Die Länge ist 0, wenn die Prüfsumme nicht stimmt. */
typedef enum { LON_GUT, LON_KEIN_RAHMEN, LON_PRUEFSUMME, LON_ANDERE_RATE } lon_befund;

/* Pulslängen in Takten; 0 oder eine Länge über 1,5 Bit ist die Ruhe am Ende. */
lon_befund lon_dekodieren(const uint16_t *pulse, size_t anzahl, uint8_t *rahmen, size_t *n);
