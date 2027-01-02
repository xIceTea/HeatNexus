#include "pruefkessel.h"

#include <stdio.h>
#include <string.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "leitung.h"

enum { KNOTEN = 60, MODUL = 15, MELDEN_MS = 3000 };

static const uint8_t NEURON[6] = {0x02, 0xA4, 0xC6, 0xE8, 0x00, 0x3C};
static const uint8_t PROGRAMM[8] = {0x90, 0x00, 0x01, 0x14, 0x03, 0x00, 0x00, 0x01};
static QueueHandle_t s_empfangen;
/* Der Korrekturwert `3/58` des Heizkreises am Modul, in Zehntel Kelvin. */
static int16_t s_korrektur;

static void empfangen(const leitung_rahmen *f) { xQueueSend(s_empfangen, f, 0); }

/* Die Antwort auf eine Anfrage; 0 heißt, das Gerät schweigt. */
static size_t antworten(const uint8_t *apdu, size_t n, bool *sucht, uint8_t *aus)
{
    if (n == 3 && apdu[0] == 0x0B && apdu[1] == 2) {
        memcpy(aus, (uint8_t[]){0x0B, 1, apdu[2], 0, apdu[2]}, 5);
        return 5;
    }
    if (n == 2 && apdu[0] == 0x62) {
        *sucht = apdu[1];
        aus[0] = 0x22;
        return 1;
    }
    if (n == 2 && apdu[0] == 0x61 && *sucht) {
        aus[0] = 0x21;
        memcpy(aus + 1, NEURON, sizeof NEURON);
        memcpy(aus + 7, PROGRAMM, sizeof PROGRAMM);
        return 15;
    }
    return 0;
}

/* Das Modul kennt nur `3/58`: Beschreibung mit Grenzen und Wert lesen, Wert schreiben. */
static size_t modul_antworten(const uint8_t *apdu, size_t n, bool *quittung, uint8_t *aus)
{
    static const uint8_t ADRESSE[] = {0x03, 0x80 | 58, 0x00, 0x40};
    if (n < 9 || apdu[0] != 0x0E || apdu[2] != 0x06 || memcmp(apdu + 5, ADRESSE, sizeof ADRESSE) != 0) {
        return 0;
    }
    if (apdu[3] == 0x23 && apdu[4] == 6 && n == 11) {
        s_korrektur = (int16_t)(apdu[9] | apdu[10] << 8);
        *quittung = true;
        return 0;
    }
    if (apdu[3] != 0x21 || apdu[4] != 4 || n != 9) {
        return 0;
    }
    /* Kopf: Adresse, Typ 13 (Zehntel mit Vorzeichen), Einheit K; dann oben, unten, Wert. */
    const uint8_t antwort[] = {0x0E, apdu[1], 0x06, 0x21, 10, 0xBA, 0x01, 0x0D, 0x04, 30, 0, 0xE2, 0xFF,
                               (uint8_t)s_korrektur, (uint8_t)((uint16_t)s_korrektur >> 8)};
    memcpy(aus, antwort, sizeof antwort);
    return sizeof antwort;
}

size_t pruefkessel_antwort(const uint8_t *r, size_t laenge, uint8_t *aus)
{
    static bool sucht;
    /* 0x09 ist ein bestätigter Dienst an einen Knoten; die Antwort darauf ist eine Quittung. */
    bool an_knoten = r[1] == 0x19 || r[1] == 0x09;
    size_t kopf = r[1] == 0x11 ? 5 : an_knoten ? 6 : r[1] == 0x1D ? 11 : 0;
    uint8_t wer = an_knoten ? r[5] & 0x7F : KNOTEN;
    if (!kopf || laenge < kopf + 5 || r[kopf] != LON_DOMAIN || r[kopf + 1] > 15 ||
        (an_knoten && (!(r[5] & 0x80) || (wer != KNOTEN && wer != MODUL))) ||
        (r[1] == 0x1D && memcmp(r + 5, NEURON, 6) != 0)) {
        return 0;
    }
    const uint8_t anfang[] = {0, r[1] == 0x09 ? 0x09 : 0x19, LON_SUBNETZ, 0x80 | wer, r[2], r[3], LON_DOMAIN,
                              0x20 | r[kopf + 1]};
    memcpy(aus, anfang, sizeof anfang);
    const uint8_t *apdu = r + kopf + 2;
    size_t n = laenge - kopf - 4;
    bool quittung = false;
    n = wer == MODUL ? modul_antworten(apdu, n, &quittung, aus + 8) : antworten(apdu, n, &sucht, aus + 8);
    return n || quittung ? lon_abschliessen(aus, 8 + n) : 0;
}

size_t pruefkessel_meldung(uint8_t *aus)
{
    static const uint8_t MELDUNG[] = {0, 0x09, LON_SUBNETZ, 0x80 | KNOTEN, LON_SUBNETZ, 0x80 | 15,
                                      LON_DOMAIN, 0x80, 0x01, 0x00};
    memcpy(aus, MELDUNG, sizeof MELDUNG);
    return lon_abschliessen(aus, sizeof MELDUNG);
}

static void aufgabe(void *ctx)
{
    static leitung_rahmen f;
    uint8_t aus[LON_RAHMEN_MAX];
    TickType_t gemeldet = 0;
    for (;;) {
        if (xQueueReceive(s_empfangen, &f, pdMS_TO_TICKS(100)) == pdTRUE) {
            printf("%lu %d%s ", (unsigned long)f.zeit, f.befund, f.eigen ? " eigen" : "");
            for (size_t i = 0; i < f.n; i++) {
                printf("%02X", f.rahmen[i]);
            }
            printf("\n");
            size_t n = f.befund == LON_GUT && !f.eigen ? pruefkessel_antwort(f.rahmen, f.n, aus) : 0;
            if (n) {
                leitung_senden(aus, n);
            }
        }
        if (xTaskGetTickCount() - gemeldet >= pdMS_TO_TICKS(MELDEN_MS)) {
            leitung_senden(aus, pruefkessel_meldung(aus));
            gemeldet = xTaskGetTickCount();
        }
    }
}

void pruefkessel_starten(void)
{
    s_empfangen = xQueueCreate(8, sizeof(leitung_rahmen));
    assert(s_empfangen);
    printf("Prüfkessel, Knoten %d. Nur für den Tisch.\n", KNOTEN);
    leitung_starten(board_profil_von(BOARD_DEVKIT), empfangen);
    assert(xTaskCreatePinnedToCore(aufgabe, "pruefkessel", 4096, NULL, 8, NULL, 1) == pdPASS);
}
