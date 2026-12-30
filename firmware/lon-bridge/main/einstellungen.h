/* Dauerhaft gespeicherte Angaben: WLAN, Passwort der Bridge und der Zustand des Senders. */
#pragma once
#include <stdbool.h>

typedef struct {
    bool ein, bewaehrt, belegt, stoerung;
} sender_stand;

/* Speicher öffnen; beim ersten Start entsteht das Passwort der Bridge. */
void einstellungen_starten(void);

const char *einstellungen_passwort(void);
bool einstellungen_wlan(char ssid[33], char passwort[65]);
bool einstellungen_wlan_setzen(const char *ssid, const char *passwort);
sender_stand einstellungen_sender(void);
bool einstellungen_sender_setzen(sender_stand s);
void einstellungen_loeschen(void);
