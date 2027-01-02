#include "board.h"

#include <string.h>

/* AXP192 im Core2, AXP2101 im Core2 v1.1 */
enum { AXP192 = 0x03, AXP2101 = 0x4A };

static const board_profil PROFILE[BOARD_ENDE] = {
#define BOARD(nr, ...) [BOARD_##nr] = {__VA_ARGS__},
#include "boards.def"
#undef BOARD
};

static bool von_m5(int strombaustein) { return strombaustein == AXP192 || strombaustein == AXP2101; }

const board_profil *board_profil_von(board_nr nr)
{
    return nr > BOARD_UNBEKANNT && nr < BOARD_ENDE ? &PROFILE[nr] : NULL;
}

bool board_sendet_wieder(board_nr nr, bool ein)
{
    const board_profil *board = board_profil_von(nr);
    return ein && board && board->zeitabschaltung;
}

board_nr board_suchen(const char *kennung)
{
    for (board_nr nr = BOARD_UNBEKANNT + 1; kennung && nr < BOARD_ENDE; nr++) {
        if (strcmp(PROFILE[nr].kennung, kennung) == 0) {
            return nr;
        }
    }
    return BOARD_UNBEKANNT;
}

board_nr board_erkennen(int strombaustein, bool touch)
{
    return von_m5(strombaustein) && touch ? BOARD_CORE2 : BOARD_UNBEKANNT;
}

bool board_moeglich(board_nr nr, int strombaustein)
{
    return board_profil_von(nr) && (!von_m5(strombaustein) || nr == BOARD_CORE2);
}
