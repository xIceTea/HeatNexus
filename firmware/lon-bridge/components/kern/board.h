/* Die Boards, auf denen diese eine Firmware läuft, und was sich von selbst erkennen lässt. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef enum {
    BOARD_UNBEKANNT,
#define BOARD(nr, ...) BOARD_##nr,
#include "boards.def"
#undef BOARD
    BOARD_ENDE,
} board_nr;

typedef struct {
    const char *kennung, *name;
    uint8_t empfang, senden, sender_ein;
    uint8_t pegel_an;            /* so steht `sender_ein`, während der Sender läuft */
    bool pullup;                 /* der Empfang braucht einen, sonst entstehen beim Senden Störpulse */
    bool hoert_sich;             /* empfängt das eigene Senden */
    bool bedienung;              /* Taste an GPIO 0 und Leuchte an GPIO 2 */
} board_profil;

/* NULL für ein unbekanntes Board. */
const board_profil *board_profil_von(board_nr nr);
board_nr board_suchen(const char *kennung);

/* `strombaustein` ist die gelesene Kennung oder -1. Ein Core2 zeigt sich erst mit Strombaustein und
 * Touch; ein DevKitC hat kein Merkmal, deshalb bleibt es unbekannt, bis jemand wählt. */
board_nr board_erkennen(int strombaustein, bool touch);

/* Passt das Board zu dem, was gelesen wurde? Mit Strombaustein ist es sicher kein DevKitC. */
bool board_moeglich(board_nr nr, int strombaustein, bool touch);
