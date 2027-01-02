/* Improv Serial, Fassung 1: WLAN-Daten über den USB-Anschluss. Pakete stehen dort zwischen den Meldungen.
 * https://www.improv-wifi.com/serial/ */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { IMPROV_DATEN_MAX = 255, IMPROV_PAKET_MAX = IMPROV_DATEN_MAX + 12 };

typedef enum { IMPROV_STAND = 1, IMPROV_FEHLER = 2, IMPROV_RUF = 3, IMPROV_ERGEBNIS = 4 } improv_art;
typedef enum { IMPROV_BEREIT = 2, IMPROV_VERBINDET = 3, IMPROV_EINGERICHTET = 4 } improv_stand;
typedef enum {
    IMPROV_KEIN_FEHLER, IMPROV_UNGUELTIG, IMPROV_UNBEKANNT, IMPROV_KEINE_VERBINDUNG, IMPROV_ANDERER = 255,
} improv_fehler;
typedef enum { IMPROV_WLAN = 1, IMPROV_FRAGE_STAND, IMPROV_GERAET, IMPROV_NETZE } improv_befehl;

typedef struct {
    uint8_t befehl;
    char ssid[33], passwort[65]; /* nur bei IMPROV_WLAN */
} improv_auftrag;

typedef struct {
    uint8_t puffer[IMPROV_PAKET_MAX];
    size_t n;
} improv;

typedef enum { IMPROV_NICHTS, IMPROV_AUFTRAG, IMPROV_KAPUTT } improv_befund;

/* Ein empfangenes Byte; bei IMPROV_AUFTRAG steht der Auftrag in `a`. */
improv_befund improv_lesen(improv *i, uint8_t byte, improv_auftrag *a);

/* Nach einer Pause aufrufen: Ein abgerissenes Paket darf das nächste nicht verschlucken. */
void improv_pause(improv *i);

/* Ein Paket mit Zeilenumbruch davor und danach; `aus` fasst IMPROV_PAKET_MAX. Zurück kommt die Länge. */
size_t improv_paket(uint8_t *aus, improv_art art, const uint8_t *daten, size_t n);

/* Die Antwort auf einen Befehl. Texte, die nicht mehr hineinpassen, fehlen. */
size_t improv_ergebnis(uint8_t *aus, uint8_t befehl, const char *const *texte, size_t anzahl);
