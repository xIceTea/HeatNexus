/* LON-Bridge für HeatNexus: liest am LON-Bus einer Heizung und gibt Antworten im Heimnetz weiter. */
#include "driver/gpio.h"
#include "einstellungen.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pruefkessel.h"
#include "server.h"
#include "vermittlung.h"
#include "webseite.h"
#include "wlan.h"

enum { TASTE = GPIO_NUM_0, TASTE_MS = 10000, ABFRAGE_MS = 100, PROBE_MS = 120000, BEWAEHRT_MS = 600000 };

/* Neue Firmware gilt, wenn die Bridge nach zwei Minuten erreichbar ist, auch über das eigene Netz; bis
 * dahin hat sie auch gesendet. Stürzt sie vorher ab oder schafft es nicht, startet die alte wieder. */
static void firmware_bestaetigen(void)
{
    esp_ota_img_states_t stand;
    if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &stand) != ESP_OK ||
        stand != ESP_OTA_IMG_PENDING_VERIFY) {
        return;
    }
    for (int ms = 0; ms < BEWAEHRT_MS; ms += ABFRAGE_MS) {
        wlan_stand w = wlan_lesen();
        if (ms >= PROBE_MS && (w.verbunden || w.eigenes_netz)) {
            ESP_ERROR_CHECK(esp_ota_mark_app_valid_cancel_rollback());
            return;
        }
        vTaskDelay(pdMS_TO_TICKS(ABFRAGE_MS));
    }
    vermittlung_anhalten(true);
    esp_ota_mark_app_invalid_rollback_and_reboot();
}

void app_main(void)
{
#if CONFIG_LON_PRUEFKESSEL
    pruefkessel_starten();
    return;
#endif
    gpio_config_t taste = {.pin_bit_mask = 1ULL << TASTE, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    einstellungen_starten();
    vermittlung_starten();
    wlan_starten();
    server_starten();
    webseite_starten();
    firmware_bestaetigen();

#if CONFIG_LON_EMULATOR || CONFIG_LON_CORE2
    return; /* QEMU meldet die Taste dauernd als gedrückt, der Core2 hat an diesem Anschluss keine. */
#endif
    ESP_ERROR_CHECK(gpio_config(&taste));
    for (int ms = 0;; vTaskDelay(pdMS_TO_TICKS(ABFRAGE_MS))) {
        ms = gpio_get_level(TASTE) ? 0 : ms + ABFRAGE_MS;
        if (ms >= TASTE_MS) {
            vermittlung_neustart(true);
        }
    }
}
