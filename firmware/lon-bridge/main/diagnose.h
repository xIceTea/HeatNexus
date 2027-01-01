/* Eine Textdatei für die Fehlersuche, ohne Passwörter, WLAN-Namen und Seriennummern. */
#pragma once
#include <stdbool.h>

/* Warum die Bridge zuletzt neu gestartet hat. */
const char *diagnose_neustart(void);

/* `schreiben` gibt false zurück, um abzubrechen. */
void diagnose_schreiben(bool (*schreiben)(void *ctx, const char *text), void *ctx);
