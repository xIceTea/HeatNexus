/* Wann sich die Bridge im Heimnetz anmeldet und wann sie ihr eigenes Netz öffnet. Ohne Hardware. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { NETZ_OHNE_MS = 180000, NETZ_NEU_MS = 5000, NETZ_NEU_SELTEN_MS = 60000 };

typedef enum { NETZ_NICHTS, NETZ_ANMELDEN, NETZ_OEFFNEN, NETZ_SCHLIESSEN } netz_tat;

typedef struct {
    bool eingerichtet;           /* Name und Schlüssel des Heimnetzes sind gespeichert */
    bool verbunden;              /* angemeldet und mit Adresse */
    bool eigenes;                /* das eigene Netz ist offen */
    bool versucht;               /* eine Anmeldung läuft */
    uint32_t ohne_seit, versuch;
} netz;

void netz_beginnen(netz *n, uint32_t jetzt, bool eingerichtet);

/* Meldungen des WLANs: Adresse erhalten, Adresse verloren, Verbindung getrennt oder gescheitert. */
void netz_adresse(netz *n);
void netz_ohne_adresse(netz *n, uint32_t jetzt);
void netz_getrennt(netz *n, uint32_t jetzt);

/* Was jetzt zu tun ist; danach muss netz_getan folgen. Mindestens jede Sekunde aufrufen. */
netz_tat netz_faellig(const netz *n, uint32_t jetzt);
void netz_getan(netz *n, uint32_t jetzt, netz_tat tat, bool gelungen);
