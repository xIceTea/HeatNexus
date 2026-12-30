#include "einstellungen.h"

#include <string.h>

#include "bootloader_random.h"
#include "esp_check.h"
#include "esp_random.h"
#include "nvs_flash.h"

enum { PASSWORT_LAENGE = 12 };

static nvs_handle_t s_nvs;
static char s_passwort[PASSWORT_LAENGE + 1];

static void passwort_erzeugen(void)
{
    /* Ohne Zeichen, die sich beim Abtippen verwechseln lassen; 32 Stück, damit keines häufiger ist. */
    static const char ZEICHEN[] = "abcdefghijkmnpqrstuvwxyz23456789";
    _Static_assert(sizeof ZEICHEN == 33, "32 Zeichen");
    /* Vor dem Start des WLANs liefert der Zufallsgenerator sonst vorhersagbare Werte. */
    bootloader_random_enable();
    for (int i = 0; i < PASSWORT_LAENGE; i++) {
        s_passwort[i] = ZEICHEN[esp_random() % 32];
    }
    bootloader_random_disable();
    ESP_ERROR_CHECK(nvs_set_str(s_nvs, "passwort", s_passwort));
    ESP_ERROR_CHECK(nvs_commit(s_nvs));
}

void einstellungen_starten(void)
{
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        e = nvs_flash_init();
    }
    ESP_ERROR_CHECK(e);
    ESP_ERROR_CHECK(nvs_open("bridge", NVS_READWRITE, &s_nvs));
    size_t n = sizeof s_passwort;
    if (nvs_get_str(s_nvs, "passwort", s_passwort, &n) != ESP_OK || strlen(s_passwort) != PASSWORT_LAENGE) {
        passwort_erzeugen();
    }
}

const char *einstellungen_passwort(void) { return s_passwort; }

bool einstellungen_wlan(char ssid[33], char passwort[65])
{
    size_t a = 33, b = 65;
    return nvs_get_str(s_nvs, "ssid", ssid, &a) == ESP_OK && nvs_get_str(s_nvs, "schluessel", passwort, &b) == ESP_OK;
}

bool einstellungen_wlan_setzen(const char *ssid, const char *passwort)
{
    return nvs_set_str(s_nvs, "ssid", ssid) == ESP_OK && nvs_set_str(s_nvs, "schluessel", passwort) == ESP_OK &&
           nvs_commit(s_nvs) == ESP_OK;
}

sender_stand einstellungen_sender(void)
{
    uint8_t b = 0;
    nvs_get_u8(s_nvs, "sender", &b);
    return (sender_stand){.ein = b & 1, .bewaehrt = b & 2, .belegt = b & 4, .stoerung = b & 8};
}

bool einstellungen_sender_setzen(sender_stand s)
{
    uint8_t b = (uint8_t)(s.ein | s.bewaehrt << 1 | s.belegt << 2 | s.stoerung << 3);
    return nvs_set_u8(s_nvs, "sender", b) == ESP_OK && nvs_commit(s_nvs) == ESP_OK;
}

void einstellungen_loeschen(void)
{
    ESP_ERROR_CHECK(nvs_erase_all(s_nvs));
    ESP_ERROR_CHECK(nvs_commit(s_nvs));
}
