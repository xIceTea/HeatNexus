#include "einstellungen.h"

#include <string.h>

#include "bootloader_random.h"
#include "esp_check.h"
#include "esp_random.h"
#include "nvs_flash.h"

enum { PASSWORT_LAENGE = 12, BOARD_MAX = 16 };

static nvs_handle_t s_nvs;
static char s_passwort[PASSWORT_MAX + 1], s_naechstes[PASSWORT_LAENGE + 1];
static uint32_t s_starts;

static void passwort_wuerfeln(char *ziel)
{
    /* Ohne Zeichen, die sich beim Abtippen verwechseln lassen; 32 Stück, damit keines häufiger ist. */
    static const char ZEICHEN[] = "abcdefghijkmnpqrstuvwxyz23456789";
    _Static_assert(sizeof ZEICHEN == 33, "32 Zeichen");
    for (int i = 0; i < PASSWORT_LAENGE; i++) {
        ziel[i] = ZEICHEN[esp_random() % 32];
    }
    ziel[PASSWORT_LAENGE] = 0;
}

static void passwort_erzeugen(void)
{
    /* Vor dem Start des WLANs liefert der Zufallsgenerator sonst vorhersagbare Werte. */
    bootloader_random_enable();
    passwort_wuerfeln(s_passwort);
    bootloader_random_disable();
    ESP_ERROR_CHECK(nvs_set_str(s_nvs, "passwort", s_passwort));
    ESP_ERROR_CHECK(nvs_commit(s_nvs));
}

static void zugang_uebernehmen(void);

void einstellungen_starten(void)
{
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        e = nvs_flash_init();
    }
    ESP_ERROR_CHECK(e);
    ESP_ERROR_CHECK(nvs_open("bridge", NVS_READWRITE, &s_nvs));
    zugang_uebernehmen();
    size_t n = sizeof s_passwort;
    if (nvs_get_str(s_nvs, "passwort", s_passwort, &n) != ESP_OK || !einstellungen_passwort_gueltig(s_passwort)) {
        passwort_erzeugen();
    }
    nvs_get_u32(s_nvs, "starts", &s_starts);
    s_starts++;
    /* Nur für die Fehlersuche; ohne Platz dafür läuft die Bridge weiter. */
    if (nvs_set_u32(s_nvs, "starts", s_starts) == ESP_OK) {
        nvs_commit(s_nvs);
    }
}

uint32_t einstellungen_starts(void) { return s_starts; }
const char *einstellungen_passwort(void) { return s_passwort; }

bool einstellungen_passwort_gueltig(const char *passwort)
{
    size_t n = passwort ? strlen(passwort) : 0;
    for (size_t i = 0; i < n; i++) {
        if (passwort[i] < ' ' || passwort[i] > '~') {
            return false;
        }
    }
    return n >= PASSWORT_MIN && n <= PASSWORT_MAX;
}

bool einstellungen_passwort_setzen(const char *passwort)
{
    return einstellungen_passwort_gueltig(passwort) && nvs_set_str(s_nvs, "passwort", passwort) == ESP_OK &&
           nvs_commit(s_nvs) == ESP_OK;
}

/* Name und Passwort liegen in einem Eintrag, damit nie das eine ohne das andere gilt. */
typedef struct {
    char ssid[33], passwort[65];
} wlan_daten;

bool einstellungen_wlan(char ssid[33], char passwort[65])
{
    wlan_daten w;
    size_t n = sizeof w;
    if (nvs_get_blob(s_nvs, "wlan", &w, &n) != ESP_OK || n != sizeof w) {
        return false;
    }
    strlcpy(ssid, w.ssid, sizeof w.ssid);
    strlcpy(passwort, w.passwort, sizeof w.passwort);
    return true;
}

bool einstellungen_wlan_setzen(const char *ssid, const char *passwort)
{
    wlan_daten w = {0};
    strlcpy(w.ssid, ssid, sizeof w.ssid);
    strlcpy(w.passwort, passwort, sizeof w.passwort);
    return nvs_set_blob(s_nvs, "wlan", &w, sizeof w) == ESP_OK && nvs_commit(s_nvs) == ESP_OK;
}

typedef struct {
    wlan_daten wlan;
    char passwort[PASSWORT_MAX + 1];
} zugang_daten;

bool einstellungen_zugang_setzen(const char *ssid, const char *wlan_passwort, const char *passwort)
{
    zugang_daten z = {0};
    if (ssid) {
        strlcpy(z.wlan.ssid, ssid, sizeof z.wlan.ssid);
        strlcpy(z.wlan.passwort, wlan_passwort, sizeof z.wlan.passwort);
    }
    strlcpy(z.passwort, passwort, sizeof z.passwort);
    return einstellungen_passwort_gueltig(passwort) && nvs_set_blob(s_nvs, "zugang", &z, sizeof z) == ESP_OK &&
           nvs_commit(s_nvs) == ESP_OK;
}

/* Der Eintrag verschwindet erst, wenn beides gespeichert ist. Fällt vorher der Strom aus, holt es der nächste Start nach. */
static void zugang_uebernehmen(void)
{
    zugang_daten z;
    size_t n = sizeof z;
    if (nvs_get_blob(s_nvs, "zugang", &z, &n) == ESP_OK && n == sizeof z &&
        (!z.wlan.ssid[0] || einstellungen_wlan_setzen(z.wlan.ssid, z.wlan.passwort)) &&
        einstellungen_passwort_setzen(z.passwort) && nvs_erase_key(s_nvs, "zugang") == ESP_OK) {
        nvs_commit(s_nvs);
    }
}

sender_stand einstellungen_sender(void)
{
    uint8_t b = 0;
    nvs_get_u8(s_nvs, "sender", &b);
    return (sender_stand){.ein = b & 1, .bewaehrt = b & 2, .belegt = b & 4, .stoerung = b & 8,
                          .gekoppelt = b & 16};
}

bool einstellungen_sender_setzen(sender_stand s)
{
    uint8_t b = (uint8_t)(s.ein | s.bewaehrt << 1 | s.belegt << 2 | s.stoerung << 3 | s.gekoppelt << 4);
    return nvs_set_u8(s_nvs, "sender", b) == ESP_OK && nvs_commit(s_nvs) == ESP_OK;
}

const char *einstellungen_board(void)
{
    static char kennung[BOARD_MAX];
    size_t n = sizeof kennung;
    return nvs_get_str(s_nvs, "board", kennung, &n) == ESP_OK ? kennung : "";
}

bool einstellungen_board_setzen(const char *kennung)
{
    return nvs_set_str(s_nvs, "board", kennung) == ESP_OK && nvs_commit(s_nvs) == ESP_OK;
}

const char *einstellungen_naechstes_passwort(void)
{
    if (!s_naechstes[0]) {
        passwort_wuerfeln(s_naechstes);
    }
    return s_naechstes;
}

void einstellungen_loeschen(void)
{
    ESP_ERROR_CHECK(nvs_erase_all(s_nvs));
    if (s_naechstes[0]) {
        ESP_ERROR_CHECK(nvs_set_str(s_nvs, "passwort", s_naechstes));
    }
    ESP_ERROR_CHECK(nvs_commit(s_nvs));
}
