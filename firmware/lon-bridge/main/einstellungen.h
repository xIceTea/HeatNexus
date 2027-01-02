/* Dauerhaft gespeicherte Angaben: WLAN, Passwort der Bridge, Board und der Zustand des Senders. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { PASSWORT_MIN = 12, PASSWORT_MAX = 63 };

typedef struct {
    bool ein, bewaehrt, belegt, stoerung;
    bool gekoppelt;              /* HeatNexus war schon einmal eine Minute bei freiem Sender angemeldet */
} sender_stand;

/* Speicher öffnen; beim ersten Start entsteht das Passwort der Bridge. */
void einstellungen_starten(void);

/* Wie oft die Bridge gestartet ist, seit sie eingerichtet wurde. */
uint32_t einstellungen_starts(void);

/* Ein neues Passwort gilt ab dem nächsten Start; 12 bis 63 druckbare ASCII-Zeichen. */
const char *einstellungen_passwort(void);
bool einstellungen_passwort_gueltig(const char *passwort);
bool einstellungen_passwort_setzen(const char *passwort);

bool einstellungen_wlan(char ssid[33], char passwort[65]);
bool einstellungen_wlan_setzen(const char *ssid, const char *passwort);

/* Passwort der Bridge und, mit `ssid`, das WLAN: Beide gelten zusammen ab dem nächsten Start. */
bool einstellungen_zugang_setzen(const char *ssid, const char *wlan_passwort, const char *passwort);

sender_stand einstellungen_sender(void);
bool einstellungen_sender_setzen(sender_stand s);

/* Kennung des Boards, leer solange keines feststeht. */
const char *einstellungen_board(void);
bool einstellungen_board_setzen(const char *kennung);

/* Das Passwort, das nach dem Löschen gilt. Ohne diesen Aufruf entsteht es erst beim nächsten Start. */
const char *einstellungen_naechstes_passwort(void);
void einstellungen_loeschen(void);
