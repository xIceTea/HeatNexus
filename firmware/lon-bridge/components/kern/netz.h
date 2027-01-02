/* Wann sich die Bridge im Heimnetz anmeldet und wann sie ihr eigenes Netz öffnet. Ohne Hardware.
 * Neue WLAN-Daten werden erst probiert und nur gespeichert, wenn sie funktionieren. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

enum {
    NETZ_OHNE_MS = 180000,
    NETZ_NEU_MS = 5000,
    NETZ_NEU_SELTEN_MS = 60000,
    NETZ_WARTEN_MS = 60000,      /* so lange darf eine Anmeldung oder die Adresse ausbleiben */
    NETZ_PROBE_AB_MS = 1000,     /* so lange hat die Webseite Zeit, noch zu antworten */
    NETZ_PROBE_NEU_MS = 1000,
    NETZ_PROBE_MS = 30000,
    NETZ_PROBEN = 2,
    NETZ_NOCH_MS = 300000,       /* so lange bleibt das eigene Netz nach einer geglückten Probe offen */
};

typedef enum {
    NETZ_NICHTS, NETZ_ANMELDEN, NETZ_OEFFNEN, NETZ_SCHLIESSEN,
    NETZ_TRENNEN,                /* die Anmeldung hängt; trennen und von vorn */
    NETZ_WECHSELN,               /* trennen und die neuen Daten einstellen */
    NETZ_SICHERN,                /* die neuen Daten speichern */
    NETZ_ZURUECK,                /* trennen und wieder die gespeicherten Daten einstellen */
} netz_tat;

typedef enum {
    NETZ_OHNE_GRUND,
    NETZ_SELBST,                 /* die Bridge hat selbst getrennt */
    NETZ_NICHT_GEFUNDEN, NETZ_PASSWORT, NETZ_KEINE_ADRESSE, NETZ_ABGELEHNT, NETZ_SPEICHER,
} netz_grund;

typedef enum { NETZ_KEINE_PROBE, NETZ_PROBIERT, NETZ_GELUNGEN, NETZ_GESCHEITERT } netz_probe;

typedef struct {
    bool eingerichtet;           /* Name und Schlüssel des Heimnetzes sind gespeichert */
    bool verbunden;              /* angemeldet und mit Adresse */
    bool angemeldet;             /* angemeldet, aber noch ohne Adresse */
    bool eigenes;                /* das eigene Netz ist offen */
    bool versucht;               /* eine Anmeldung läuft */
    bool noch_offen;
    uint32_t ohne_seit, versuch, offen_seit;
    uint32_t abbrueche;          /* verlorene Verbindungen seit dem Start */
    netz_grund grund;            /* warum die letzte Anmeldung scheiterte */
    enum { PROBE_RUHT, PROBE_WECHSELT, PROBE_LAEUFT, PROBE_SICHERT, PROBE_ZURUECK } schritt;
    uint8_t gescheitert;
    uint32_t probe_seit;
    netz_grund probe_grund;
    netz_probe probe;            /* Ergebnis der letzten Probe */
} netz;

/* Ein leeres Passwort steht für ein offenes WLAN. */
bool netz_daten_gueltig(const char *ssid, const char *passwort);

void netz_beginnen(netz *n, uint32_t jetzt, bool eingerichtet);

/* Neue WLAN-Daten probieren; false, wenn schon eine Probe läuft. */
bool netz_probieren(netz *n, uint32_t jetzt);

/* Meldungen des WLANs: angemeldet, Adresse erhalten, Adresse verloren, getrennt oder gescheitert. */
void netz_angemeldet(netz *n);
void netz_adresse(netz *n);
void netz_ohne_adresse(netz *n, uint32_t jetzt);
void netz_getrennt(netz *n, uint32_t jetzt, netz_grund grund);

/* Warum gerade keine Verbindung besteht. */
netz_grund netz_warum(const netz *n);

/* Was jetzt zu tun ist; danach muss netz_getan folgen. Mindestens jede Sekunde aufrufen. */
netz_tat netz_faellig(netz *n, uint32_t jetzt);
void netz_getan(netz *n, uint32_t jetzt, netz_tat tat, bool gelungen);
