/* LON-Bridge für HeatNexus: liest am LON-Bus einer Heizung und gibt Antworten im Heimnetz weiter. */
#include "boardwahl.h"
#include "driver/gpio.h"
#include "einstellungen.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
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
    ABFRAGE_MS = 50, PROBE_MS = 120000, BEWAEHRT_MS = 600000,
#if CONFIG_LON_EMULATOR
    OHNE_TASTE = 1,              /* QEMU meldet sie dauernd als gedrückt */
#else
    OHNE_TASTE = 0,
#endif
};

static bool auf_probe(void)
{
    esp_ota_img_states_t stand;
    return esp_ota_get_state_partition(esp_ota_get_running_partition(), &stand) == ESP_OK &&
           stand == ESP_OTA_IMG_PENDING_VERIFY;
}

/* Neue Firmware gilt, wenn die Bridge nach zwei Minuten erreichbar ist, auch über das eigene Netz; bis
 * dahin hat sie auch gesendet. Stürzt sie vorher ab oder schafft es nicht, startet die alte wieder.
 * Zurück kommt, ob die Probe noch läuft. */
static bool probe_weiter(uint32_t ms, const wlan_stand *w)
{
    if (ms >= PROBE_MS && (w->verbunden || w->eigenes_netz)) {
        bool still = vermittlung_anhalten();
        if (still) {
            ESP_ERROR_CHECK(esp_ota_mark_app_valid_cancel_rollback());
        }
        vermittlung_weiter();
        return !still;
    }
    if (ms >= BEWAEHRT_MS) {
        vermittlung_anhalten();
        esp_ota_mark_app_invalid_rollback_and_reboot();
        vermittlung_weiter(); /* nur ohne ältere Firmware */
    }
    return true;
}

/* true, sobald Taste und Leuchte eingerichtet sind; nicht jedes Board hat sie. */
static bool bedienung_bereit(void)
{
    static bool bereit;
    const board_profil *board = board_profil_von(boardwahl_lesen());
    if (!bereit && board && board->bedienung && !OHNE_TASTE) {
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
    gedrueckt = gpio_get_level(TASTE) ? 0 : gedrueckt + ABFRAGE_MS;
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
    einstellungen_starten();
    boardwahl_starten();
    vermittlung_starten();
    wlan_starten();
    usb_starten(); /* früh, denn der Browser wartet beim Öffnen nur kurz auf eine Antwort */
    server_starten();
    webseite_starten();
    bool probe = auf_probe();
    for (uint32_t ms = 0;; ms += ABFRAGE_MS, vTaskDelay(pdMS_TO_TICKS(ABFRAGE_MS))) {
        wlan_stand w = wlan_lesen();
        probe = probe && probe_weiter(ms, &w);
        if (bedienung_bereit()) {
            bedienen(ms, &w);
        }
    }
}
