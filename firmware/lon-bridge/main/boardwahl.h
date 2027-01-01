/* Auf welchem Board die Firmware läuft: erkannt oder einmal gewählt und gespeichert. */
#pragma once
#include "board.h"

/* Nach `einstellungen_starten`: liest am internen I2C eines Core2, schreibt dort aber nichts. */
void boardwahl_starten(void);

board_nr boardwahl_lesen(void);
bool boardwahl_moeglich(board_nr nr);

/* Was am internen I2C antwortete, für die Diagnose. */
const char *boardwahl_befund(void);

typedef enum { BOARD_GESETZT, BOARD_NEUSTART, BOARD_FALSCH, BOARD_NICHT_JETZT } boardwahl_ergebnis;

/* Das erste Board gilt sofort. Ein anderes danach erst nach einem Neustart, denn die
 * Anschlüsse sind belegt; der Sender ist danach aus. */
boardwahl_ergebnis boardwahl_setzen(board_nr nr);
