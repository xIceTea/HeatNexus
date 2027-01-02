/* Ersatz für WLAN und Bus in QEMU. Der Rest der Firmware läuft unverändert. */
#include <stdio.h>
#include <string.h>

#include "einstellungen.h"
#include "esp_check.h"
#include "esp_eth.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "leitung.h"
#include "namensdienst.h"
#include "pruefkessel.h"
#include "wlan.h"

static wlan_stand s_stand = {.name = "heatnexus-lon-qemu", .eigenes_netz = true};
static void (*s_empfaenger)(const leitung_rahmen *);

/* --- Netz --- */

static void adresse_da(void *ctx, esp_event_base_t art, int32_t nr, void *daten)
{
    const ip_event_got_ip_t *ip = daten;
    snprintf(s_stand.adresse, sizeof s_stand.adresse, IPSTR, IP2STR(&ip->ip_info.ip));
    s_stand.verbunden = true;
    namensdienst_starten("0.0.0.0", wlan_eigene_adresse());
    printf("Bereit, Passwort: %s\n", einstellungen_passwort());
}

void wlan_starten(void)
{
    char passwort[65];
    s_stand.eingerichtet = einstellungen_wlan(s_stand.ssid, passwort);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_config_t netz = ESP_NETIF_DEFAULT_ETH();
    esp_netif_t *n = esp_netif_new(&netz);
    eth_mac_config_t mac = ETH_MAC_DEFAULT_CONFIG();
    eth_phy_config_t phy = ETH_PHY_DEFAULT_CONFIG();
    phy.autonego_timeout_ms = 100;
    esp_eth_config_t eth = ETH_DEFAULT_CONFIG(esp_eth_mac_new_openeth(&mac), esp_eth_phy_new_dp83848(&phy));
    esp_eth_handle_t h;
    ESP_ERROR_CHECK(esp_eth_driver_install(&eth, &h));
    ESP_ERROR_CHECK(esp_netif_attach(n, esp_eth_new_netif_glue(h)));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_ETH_GOT_IP, adresse_da, NULL));
    ESP_ERROR_CHECK(esp_eth_start(h));
}

wlan_stand wlan_lesen(void) { return s_stand; }
const char *wlan_eigene_adresse(void) { return "192.0.2.1"; }

/* Jedes WLAN außer „Emulator“ fehlt, und dessen Passwort beginnt mit „richtig“. */
bool wlan_probieren(const char *ssid, const char *passwort)
{
    bool da = strcmp(ssid, "Emulator") == 0, gut = da && strncmp(passwort, "richtig", 7) == 0;
    strlcpy(s_stand.probe_ssid, ssid, sizeof s_stand.probe_ssid);
    s_stand.probe = gut ? NETZ_GELUNGEN : NETZ_GESCHEITERT;
    s_stand.probe_grund = gut ? NETZ_OHNE_GRUND : da ? NETZ_PASSWORT : NETZ_NICHT_GEFUNDEN;
    if (gut && einstellungen_wlan_setzen(ssid, passwort)) {
        s_stand.eingerichtet = true;
        strlcpy(s_stand.ssid, ssid, sizeof s_stand.ssid);
    }
    return true;
}

size_t wlan_suchen(wlan_netz netze[WLAN_NETZE_MAX])
{
    netze[0] = (wlan_netz){.ssid = "Emulator", .signal = -60};
    return 1;
}

/* --- Bus --- */

uint32_t leitung_uhr(void) { return (uint32_t)(esp_timer_get_time() / 1000); }
bool leitung_abgestuerzt(void) { return false; }
void leitung_absturz_vermerkt(void) {}
void leitung_absturz_annehmen(void) {}
size_t leitung_unlesbar(size_t nr, uint32_t *zeit, uint16_t pulse[LEITUNG_PULSE]) { return 0; }

static void melden(const uint8_t *rahmen, size_t n, bool eigen)
{
    leitung_rahmen f = {.zeit = leitung_uhr(), .befund = LON_GUT, .eigen = eigen, .n = (uint8_t)n, .dauer = 4};
    memcpy(f.rahmen, rahmen, n);
    s_empfaenger(&f);
}

lon_ausgang leitung_senden(const uint8_t *rahmen, size_t n)
{
    uint8_t aus[LON_RAHMEN_MAX];
    melden(rahmen, n, true);
    n = pruefkessel_antwort(rahmen, n, aus);
    if (n) {
        melden(aus, n, false);
    }
    return LON_GESENDET;
}

static void meldungen(void *ctx)
{
    uint8_t m[LON_RAHMEN_MAX];
    for (;; vTaskDelay(pdMS_TO_TICKS(3000))) {
        melden(m, pruefkessel_meldung(m), false);
    }
}

void leitung_starten(const board_profil *board, void (*empfangen)(const leitung_rahmen *))
{
    s_empfaenger = empfangen;
    assert(xTaskCreate(meldungen, "meldungen", 3072, NULL, 5, NULL) == pdPASS);
}
