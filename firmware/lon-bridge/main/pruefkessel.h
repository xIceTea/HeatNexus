/* Gegenstelle für den Tisch: ein Kessel als Knoten 60 und ein Heizkreis als Knoten 15, der nur `3/58` kennt. */
#pragma once

#include <stddef.h>
#include <stdint.h>

void pruefkessel_starten(void);

/* Seine Antwort auf einen Rahmen samt Prüfsumme; 0 heißt, er schweigt. */
size_t pruefkessel_antwort(const uint8_t *rahmen, size_t n, uint8_t *aus);

/* Der Rahmen, mit dem er sich von selbst meldet. */
size_t pruefkessel_meldung(uint8_t *aus);
