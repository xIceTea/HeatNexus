/* WLAN: im Heimnetz anmelden, sonst ein eigenes Netz zum Einrichten öffnen. */
#pragma once
#include <stdbool.h>
#include <stddef.h>

typedef struct {
    bool verbunden, eigenes_netz;
    char name[24];               /* Gerätename, auch Name des eigenen Netzes */
    char ssid[33], adresse[16];
    int signal;
} wlan_stand;

void wlan_starten(void);
wlan_stand wlan_lesen(void);

/* Netze in Reichweite, stärkstes zuerst, ohne Doppelte; zurück kommt die Anzahl. */
size_t wlan_suchen(char (*ssid)[33], size_t max);
