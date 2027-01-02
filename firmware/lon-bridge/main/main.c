/* LON-Bridge für HeatNexus: liest am LON-Bus einer Heizung und gibt Antworten im Heimnetz weiter. */
#include "boardwahl.h"
#include "driver/gpio.h"
#include "einstellungen.h"
#include "firmware.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "leuchte.h"
#include "pruefkessel.h"
#include "server.h"
#include "usb.h"
#include "vermittlung.h"
#include "webseite.h"
#include "wlan.h"

enum {
    TASTE = GPIO_NUM_0, TASTE_MS = 10000,
    LEUCHTE = GPIO_NUM_2,        /* auf vielen Boards schon verbaut, sonst Leuchtdiode mit 1 kΩ nach Masse */
    ABFRAGE_MS = 50,
};

/* true, sobald Taste und Leuchte eingerichtet sind; nicht jedes Board hat sie. */
static bool bedienung_bereit(void)
{
    static bool bereit;
#if CONFIG_LON_EMULATOR
    return false; /* QEMU meldet die Taste dauernd als gedrückt. */
#endif
    const board_profil *board = board_profil_von(boardwahl_lesen());
    if (!bereit && board && board->bedienung) {
        gpio_config_t taste = {.pin_bit_mask = 1ULL << TASTE, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
        gpio_config_t leuchte = {.pin_bit_mask = 1ULL << LEUCHTE, .mode = GPIO_MODE_OUTPUT};
        ESP_ERROR_CHECK(gpio_config(&taste));
        ESP_ERROR_CHECK(gpio_config(&leuchte));
        bereit = true;
    }
    return bereit;
}

static void bedienen(uint32_t ms, const wlan_stand *w)
{
    static leuchte l;
    static uint32_t gedrueckt;
    lon_sender s = vermittlung_lesen().sender;
    gpio_set_level(LEUCHTE, leuchte_takt(&l, ms, w->verbunden, w->eigenes_netz, s == LON_STOERUNG || s == LON_BELEGT));
    /* Während der Probe holte der Neustart die alte Firmware zurück. */
    gedrueckt = gpio_get_level(TASTE) || firmware_auf_probe() ? 0 : gedrueckt + ABFRAGE_MS;
    if (gedrueckt >= TASTE_MS) {
        vermittlung_neustart(true);
    }
}

void app_main(void)
{
#if CONFIG_LON_PRUEFKESSEL
    pruefkessel_starten();
    return;
#endif
    firmware_starten();
    einstellungen_starten();
    boardwahl_starten();
    vermittlung_starten();
    wlan_starten();
    usb_starten(); /* früh, denn der Browser wartet beim Öffnen nur kurz auf eine Antwort */
    server_starten();
    webseite_starten();
    for (uint32_t ms = 0;; ms += ABFRAGE_MS, vTaskDelay(pdMS_TO_TICKS(ABFRAGE_MS))) {
        wlan_stand w = wlan_lesen();
        firmware_proben(ms, &w);
        if (bedienung_bereit()) {
            bedienen(ms, &w);
        }
    }
}
