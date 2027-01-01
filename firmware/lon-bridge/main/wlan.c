#include "wlan.h"

#include <stdio.h>
#include <string.h>

#include "einstellungen.h"
#include "esp_check.h"
#include "esp_event.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "leitung.h"
#include "mdns.h"
#include "netz.h"
#include "server.h"

enum { TAKT_US = 500000 };

static wlan_stand s_stand;
static netz s_netz;
static SemaphoreHandle_t s_schutz;
static esp_netif_t *s_eigenes;
static esp_timer_handle_t s_takt;

static bool eigenes_netz(bool an)
{
    if (esp_wifi_set_mode(an ? WIFI_MODE_APSTA : WIFI_MODE_STA) != ESP_OK) {
        return false;
    }
    if (an) {
        esp_netif_ip_info_t ip = {};
        esp_netif_get_ip_info(s_eigenes, &ip);
        printf("Zum Einrichten mit dem WLAN %s verbinden, dann http://" IPSTR " öffnen\n", s_stand.name,
               IP2STR(&ip.ip));
    }
    return true;
}

static void takt(void *ctx)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    netz_tat tat = netz_faellig(&s_netz, leitung_uhr());
    if (tat != NETZ_NICHTS) {
        bool gelungen = tat == NETZ_ANMELDEN ? esp_wifi_connect() == ESP_OK : eigenes_netz(tat == NETZ_OEFFNEN);
        netz_getan(&s_netz, leitung_uhr(), tat, gelungen);
    }
    xSemaphoreGive(s_schutz);
}

static void ereignis(void *ctx, esp_event_base_t art, int32_t nr, void *daten)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    if (art == WIFI_EVENT && nr == WIFI_EVENT_STA_DISCONNECTED) {
        netz_getrennt(&s_netz, leitung_uhr());
    } else if (art == IP_EVENT && nr == IP_EVENT_STA_LOST_IP) {
        netz_ohne_adresse(&s_netz, leitung_uhr());
    } else if (art == IP_EVENT && nr == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *ip = daten;
        snprintf(s_stand.adresse, sizeof s_stand.adresse, IPSTR, IP2STR(&ip->ip_info.ip));
        netz_adresse(&s_netz);
        printf("Verbunden: http://%s\n", s_stand.adresse);
    }
    xSemaphoreGive(s_schutz);
}

static void namen_bekanntgeben(void)
{
    ESP_ERROR_CHECK(mdns_init());
    ESP_ERROR_CHECK(mdns_hostname_set(s_stand.name));
    ESP_ERROR_CHECK(mdns_instance_name_set(s_stand.name));
    ESP_ERROR_CHECK(mdns_service_add(NULL, "_heatnexus-lon", "_tcp", SERVER_PORT, NULL, 0));
    ESP_ERROR_CHECK(mdns_service_add(NULL, "_http", "_tcp", 80, NULL, 0));
}

void wlan_starten(void)
{
    uint8_t mac[6];
    wifi_init_config_t start = WIFI_INIT_CONFIG_DEFAULT();
    wifi_config_t sta = {};
    char passwort[65] = "";
    ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_WIFI_STA));
    snprintf(s_stand.name, sizeof s_stand.name, "heatnexus-lon-%02x%02x", mac[4], mac[5]);
    bool eingerichtet = einstellungen_wlan(s_stand.ssid, passwort);
    netz_beginnen(&s_netz, leitung_uhr(), eingerichtet);
    s_schutz = xSemaphoreCreateMutex();
    assert(s_schutz);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *netz = esp_netif_create_default_wifi_sta();
    s_eigenes = esp_netif_create_default_wifi_ap();
    ESP_ERROR_CHECK(esp_netif_set_hostname(netz, s_stand.name));
    ESP_ERROR_CHECK(esp_wifi_init(&start));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, ereignis, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, ereignis, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_LOST_IP, ereignis, NULL));

    /* Das eigene Netz bekommt Name und Passwort, bevor es zum ersten Mal aufgeht. */
    wifi_config_t ap = {.ap = {.max_connection = 2, .authmode = WIFI_AUTH_WPA2_PSK, .channel = 1}};
    strlcpy((char *)ap.ap.ssid, s_stand.name, sizeof ap.ap.ssid);
    strlcpy((char *)ap.ap.password, einstellungen_passwort(), sizeof ap.ap.password);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_APSTA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    /* Nur wer am USB-Anschluss sitzt, liest das; ohne dieses Passwort beginnt keine Einrichtung. */
    printf("\n%s, Benutzer: admin, Passwort: %s\n\n", s_stand.name, einstellungen_passwort());
    if (eingerichtet) {
        /* Beide Felder dürfen ohne Nullzeichen voll sein. */
        memcpy(sta.sta.ssid, s_stand.ssid, strlen(s_stand.ssid));
        memcpy(sta.sta.password, passwort, strlen(passwort));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta));
    }
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
    namen_bekanntgeben();
    esp_timer_create_args_t regelmaessig = {.callback = takt, .name = "wlan"};
    ESP_ERROR_CHECK(esp_timer_create(&regelmaessig, &s_takt));
    ESP_ERROR_CHECK(esp_timer_start_periodic(s_takt, TAKT_US));
}

wlan_stand wlan_lesen(void)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    wlan_stand s = s_stand;
    s.verbunden = s_netz.verbunden;
    s.eigenes_netz = s_netz.eigenes;
    xSemaphoreGive(s_schutz);
    wifi_ap_record_t ap;
    if (s.verbunden && esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
        s.signal = ap.rssi;
    }
    return s;
}

size_t wlan_suchen(char (*ssid)[33], size_t max)
{
    static wifi_ap_record_t gefunden[20];
    uint16_t anzahl = sizeof gefunden / sizeof gefunden[0];
    size_t n = 0;
    if (esp_wifi_scan_start(NULL, true) != ESP_OK || esp_wifi_scan_get_ap_records(&anzahl, gefunden) != ESP_OK) {
        return 0;
    }
    for (size_t i = 0; i < anzahl && n < max; i++) {
        const char *name = (const char *)gefunden[i].ssid;
        bool neu = name[0] != 0;
        for (size_t k = 0; k < n; k++) {
            neu = neu && strcmp(ssid[k], name) != 0;
        }
        if (neu) {
            strlcpy(ssid[n++], name, 33);
        }
    }
    return n;
}
