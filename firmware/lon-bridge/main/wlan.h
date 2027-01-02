/* WLAN: im Heimnetz anmelden, sonst ein eigenes Netz zum Einrichten öffnen. */
#pragma once
#include <stddef.h>

#include "netz.h"

typedef struct {
    bool eingerichtet, verbunden, eigenes_netz;
    char name[24];               /* Gerätename, auch Name des eigenen Netzes */
    char ssid[33], adresse[16];
    int signal, kanal;
    uint32_t abbrueche;
    netz_grund grund;            /* warum gerade keine Verbindung besteht */
    /* Die letzte Probe neuer WLAN-Daten */
    netz_probe probe;
    netz_grund probe_grund;
    char probe_ssid[33];
} wlan_stand;

enum { WLAN_NETZE_MAX = 20 };

typedef struct {
    char ssid[33];
    int signal;
    bool offen;                  /* ohne Passwort */
} wlan_netz;

void wlan_starten(void);
wlan_stand wlan_lesen(void);

/* Neue WLAN-Daten probieren; gespeichert werden sie nur, wenn die Verbindung gelingt. Das Ergebnis
 * steht in wlan_lesen. false, wenn schon eine Probe läuft. */
bool wlan_probieren(const char *ssid, const char *passwort);

/* Adresse der Bridge in ihrem eigenen Netz. */
const char *wlan_eigene_adresse(void);

/* Netze in Reichweite, stärkstes zuerst, ohne Doppelte; zurück kommt die Anzahl. */
size_t wlan_suchen(wlan_netz netze[WLAN_NETZE_MAX]);
