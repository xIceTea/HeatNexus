/* Was die Leuchte zeigt: blinkt beim Einrichten, leuchtet kurz nach dem Verbinden, blinkt schnell bei
 * einer Störung am Bus und bleibt sonst aus. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { LEUCHTE_LANGSAM_MS = 1000, LEUCHTE_SCHNELL_MS = 200, LEUCHTE_KURZ_MS = 5000 };

typedef struct {
    bool verbunden, kurz;
    uint32_t seit;
} leuchte;

/* Mindestens alle 100 ms aufrufen; zurück kommt, ob sie leuchten soll. */
bool leuchte_takt(leuchte *l, uint32_t jetzt, bool verbunden, bool einrichten, bool stoerung);
