#include "firmware.h"

#include <string.h>

#include "antwort.h"
#include "esp_app_desc.h"
#include "esp_app_format.h"
#include "esp_check.h"
#include "esp_ota_ops.h"
#include "esp_timer.h"
#include "vermittlung.h"

enum { STUECK = 1024, EMPFANG_MS = 300000, REST_MS = 20000 };

static const char *TAG = "firmware";

/* Fremde Firmware fällt am Projektnamen auf, bevor sie geschrieben ist. */
static bool unsere_firmware(const char *anfang, size_t n)
{
    const size_t ort = sizeof(esp_image_header_t) + sizeof(esp_image_segment_header_t);
    esp_app_desc_t d;
    if (n < ort + sizeof d) {
        return false;
    }
    memcpy(&d, anfang + ort, sizeof d);
    return d.magic_word == ESP_APP_DESC_MAGIC_WORD &&
           strncmp(d.project_name, esp_app_get_description()->project_name, sizeof d.project_name) == 0;
}

static esp_err_t firmware_schreiben(httpd_req_t *r, const esp_partition_t *ziel, esp_ota_handle_t *ota)
{
    static char stueck[STUECK];
    size_t rest = r->content_len;
    bool erstes = true;
    int64_t beginn = esp_timer_get_time();
    while (rest) {
        ESP_RETURN_ON_FALSE(esp_timer_get_time() - beginn < EMPFANG_MS * 1000LL, ESP_FAIL, TAG, "zu langsam");
        size_t n = 0, will = rest < STUECK ? rest : STUECK;
        while (n < will) {
            int k = httpd_req_recv(r, stueck + n, will - n);
            if (k <= 0) {
                return ESP_FAIL;
            }
            n += (size_t)k;
        }
        if (erstes) {
            ESP_RETURN_ON_FALSE(unsere_firmware(stueck, n), ESP_ERR_INVALID_ARG, TAG, "fremde Firmware");
            ESP_RETURN_ON_ERROR(esp_ota_begin(ziel, OTA_WITH_SEQUENTIAL_WRITES, ota), TAG, "ota_begin");
            erstes = false;
        }
        ESP_RETURN_ON_ERROR(esp_ota_write(*ota, stueck, n), TAG, "ota_write");
        rest -= n;
    }
    return erstes ? ESP_ERR_INVALID_SIZE : ESP_OK;
}

/* Den Rest einer abgelehnten Datei lesen; sonst bräche die Verbindung ab, bevor der Browser den Grund hat. */
static void rest_verwerfen(httpd_req_t *r)
{
    static char stueck[STUECK];
    int64_t beginn = esp_timer_get_time();
    while (esp_timer_get_time() - beginn < REST_MS * 1000LL && httpd_req_recv(r, stueck, sizeof stueck) > 0) {
    }
}

esp_err_t firmware_annehmen(httpd_req_t *r)
{
    const esp_partition_t *ziel = esp_ota_get_next_update_partition(NULL);
    esp_ota_handle_t ota = 0;
    esp_err_t e = !vermittlung_anhalten()          ? ESP_ERR_TIMEOUT
                  : r->content_len > ziel->size ? ESP_ERR_INVALID_SIZE
                                                : firmware_schreiben(r, ziel, &ota);
    if (e == ESP_OK) {
        e = esp_ota_end(ota);
    } else if (ota) {
        esp_ota_abort(ota);
    }
    if (e == ESP_OK) {
        e = esp_ota_set_boot_partition(ziel);
    }
    if (e == ESP_OK) {
        return antwort_fertig(r, MIT_NEUSTART);
    }
    vermittlung_weiter();
    ESP_LOGW(TAG, "Firmware abgelehnt: %s", esp_err_to_name(e));
    if (e == ESP_FAIL) {
        return ESP_FAIL; /* Die Gegenstelle ist weg oder zu langsam. */
    }
    rest_verwerfen(r);
    switch (e) {
    case ESP_ERR_TIMEOUT:
    case ESP_ERR_OTA_ROLLBACK_INVALID_STATE:
        /* Der Bus wurde nicht still, oder die letzte Firmware läuft noch zur Probe. */
        antwort_nicht_jetzt(r);
        break;
    case ESP_ERR_INVALID_ARG:
    case ESP_ERR_INVALID_SIZE:
    case ESP_ERR_OTA_VALIDATE_FAILED:
        antwort_ungueltig(r, "Die Datei ist keine gültige Firmware dieser Bridge");
        break;
    default:
        httpd_resp_send_500(r);
    }
    return ESP_FAIL;
}
