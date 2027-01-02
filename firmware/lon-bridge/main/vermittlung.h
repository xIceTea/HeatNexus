/* Eine Aufgabe führt Bus und Zeilenprotokoll; alle anderen geben ihr nur Ereignisse. */
#pragma once
#include "lon_protokoll.h"

typedef struct {
    lon_sender sender;
    uint32_t wartet_s;           /* restliche Zeit des Mithörens */
    uint32_t still_s;            /* so lange kam vom Bus kein gültiger Rahmen */
    lon_zaehler zaehler;
    bool angemeldet, gekoppelt;  /* HeatNexus: jetzt, und schon einmal eine Minute bei freiem Sender */
    bool sucht;
} vermittlung_stand;

void vermittlung_starten(void);
vermittlung_stand vermittlung_lesen(void);
void vermittlung_schalten(bool ein);

/* Den Schalter aus einer Sicherung übernehmen; eine Sperre bleibt bestehen. */
void vermittlung_uebernehmen(bool ein);

/* Knotensuche von der Webseite aus; ob sie läuft, zeigt vermittlung_lesen. */
void vermittlung_suchen(void);
size_t vermittlung_geraete(lon_geraet geraete[LON_GERAETE_MAX]);

/* Beendet, was am Bus läuft, und nimmt nichts mehr an, bis ebenso oft vermittlung_weiter kam; false, wenn
 * er nicht still wurde. Nötig vor jedem Schreiben in den Flash, denn es hält die Aufgaben am Bus an. */
bool vermittlung_anhalten(void);
void vermittlung_weiter(void);

/* Hält an. Wird der Bus nicht still oder sein Zustand nicht gespeichert, bleibt der Sender nach dem Start gesperrt. */
void vermittlung_vor_neustart(void);

/* Wartet das Senden ab und startet neu; `werk` löscht vorher alle Einstellungen. */
void vermittlung_neustart(bool werk);

/* Ereignisse des Servers; `daten` höchstens VERMITTLUNG_STUECK Zeichen. */
enum { VERMITTLUNG_STUECK = 128 };
void vermittlung_offen(int leitung);
void vermittlung_daten(int leitung, const char *daten, size_t n);
void vermittlung_zu(int leitung);

/* Alles Empfangene ohne Seriennummern, ältestes zuerst: „<ms> <Befund> <hex>“, danach der Anfang der
 * letzten unlesbaren Empfänge als Pulse. `schreiben` gibt false zurück, um abzubrechen. */
void vermittlung_mitschnitt(bool (*schreiben)(void *ctx, const char *zeile), void *ctx);
