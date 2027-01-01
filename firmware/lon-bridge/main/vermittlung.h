/* Eine Aufgabe führt Bus und Zeilenprotokoll; alle anderen geben ihr nur Ereignisse. */
#pragma once
#include "lon_protokoll.h"

typedef struct {
    lon_sender sender;
    uint32_t wartet_s;           /* restliche Zeit des Mithörens */
    lon_zaehler zaehler;
    bool angemeldet;
    bool sucht;
    bool schnell;                /* der Bus läuft mit 78 kbit/s */
} vermittlung_stand;

void vermittlung_starten(void);
vermittlung_stand vermittlung_lesen(void);
void vermittlung_schalten(bool ein);

/* Knotensuche von der Webseite aus; ob sie läuft, zeigt vermittlung_lesen. */
void vermittlung_suchen(void);
size_t vermittlung_geraete(lon_geraet geraete[LON_GERAETE_MAX]);

/* Beendet, was am Bus läuft, und nimmt nichts mehr an; false, wenn er nicht still wurde. */
bool vermittlung_anhalten(bool halten);

/* Wartet das Senden ab und startet neu; `werk` löscht vorher alle Einstellungen. */
void vermittlung_neustart(bool werk);

/* Ereignisse des Servers; `daten` höchstens VERMITTLUNG_STUECK Zeichen. */
enum { VERMITTLUNG_STUECK = 128 };
void vermittlung_offen(int leitung);
void vermittlung_daten(int leitung, const char *daten, size_t n);
void vermittlung_zu(int leitung);

/* Alles Empfangene, ältestes zuerst: „<ms> <Befund> <hex>“, danach die Pulse der letzten unlesbaren
 * Empfänge. `schreiben` gibt false zurück, um abzubrechen. */
void vermittlung_mitschnitt(bool (*schreiben)(void *ctx, const char *zeile), void *ctx);
