/* Die Leitung: Rahmen über RMT und den RS-485-Baustein senden und empfangen. */
#pragma once
#include "board.h"
#include "lon_bus.h"

typedef struct {
    uint32_t zeit;               /* Millisekunden seit dem Start */
    lon_befund befund;
    bool eigen;                  /* während des eigenen Sendens empfangen */
    uint8_t n;
    uint16_t dauer;              /* Millisekunden, aufgerundet */
    uint8_t rahmen[LON_RAHMEN_MAX];
} leitung_rahmen;

uint32_t leitung_uhr(void);

/* Brach das letzte Senden ab, auch durch einen Neustart? Gilt, bis die Sperre gespeichert ist. */
bool leitung_abgestuerzt(void);
void leitung_absturz_vermerkt(void);
/* Nach dem nächsten Neustart gilt das Senden als abgebrochen. */
void leitung_absturz_annehmen(void);

/* Pulslängen der letzten unlesbaren Empfänge in 0,1 us, jüngster zuerst; 0, wenn es keinen mehr gibt. */
enum { LEITUNG_UNLESBARE = 4, LEITUNG_PULSE = 900 };
size_t leitung_unlesbar(size_t nr, uint32_t *zeit, uint16_t pulse[LEITUNG_PULSE]);

/* Richtet die Anschlüsse des Boards ein; bis dahin bleiben alle unbenutzt. `empfangen` läuft in einer
 * eigenen Aufgabe und darf nur kurz dauern. */
void leitung_starten(const board_profil *board, void (*empfangen)(const leitung_rahmen *));

/* Wartet auf eine freie Leitung, sendet und kehrt nach dem Abschalten des Senders zurück. */
lon_ausgang leitung_senden(const uint8_t *rahmen, size_t n);
