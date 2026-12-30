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
#include "mdns.h"
#include "server.h"

enum { OHNE_NETZ_US = 180 * 1000000, NEU_US = 5 * 1000000, NEU_SELTEN_US = 60 * 1000000 };

static wlan_stand s_stand;
static bool s_eingerichtet;
static esp_netif_t *s_eigenes;
static esp_timer_handle_t s_neu, s_ohne_netz;

static void eigenes_netz(bool an)
{
    if (s_stand.eigenes_netz == an) {
        return;
    }
    if (esp_wifi_set_mode(an ? WIFI_MODE_APSTA : WIFI_MODE_STA) != ESP_OK) {
        return;
    }
    s_stand.eigenes_netz = an;
    if (an) {
        esp_netif_ip_info_t ip = {};
        esp_netif_get_ip_info(s_eigenes, &ip);
        printf("Zum Einrichten mit dem WLAN %s verbinden, dann http://" IPSTR " öffnen\n", s_stand.name,
               IP2STR(&ip.ip));
    }
}

static void ohne_netz(void *ctx) { eigenes_netz(true); }
static void neu_verbinden(void *ctx) { esp_wifi_connect(); }

static void ereignis(void *ctx, esp_event_base_t art, int32_t nr, void *daten)
{
    if (art == WIFI_EVENT && nr == WIFI_EVENT_STA_START && s_eingerichtet) {
        esp_wifi_connect();
    } else if (art == WIFI_EVENT && nr == WIFI_EVENT_STA_DISCONNECTED && s_eingerichtet) {
        if (s_stand.verbunden || !esp_timer_is_active(s_ohne_netz)) {
            esp_timer_stop(s_ohne_netz);
            esp_timer_start_once(s_ohne_netz, OHNE_NETZ_US);
        }
        s_stand.verbunden = false;
        esp_timer_stop(s_neu);
        /* Jeder Versuch wechselt den Kanal und würfe Geräte aus dem eigenen Netz. */
        esp_timer_start_once(s_neu, s_stand.eigenes_netz ? NEU_SELTEN_US : NEU_US);
    } else if (art == IP_EVENT && nr == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *ip = daten;
        snprintf(s_stand.adresse, sizeof s_stand.adresse, IPSTR, IP2STR(&ip->ip_info.ip));
        s_stand.verbunden = true;
        esp_timer_stop(s_ohne_netz);
        eigenes_netz(false);
        printf("Verbunden: http://%s\n", s_stand.adresse);
    }
}

static void namen_bekanntgeben(void)
{
    ESP_ERROR_CHECK(mdns_init());
    ESP_ERROR_CHECK(mdns_hostname_set(s_stand.name));
    ESP_ERROR_CHECK(mdns_instance_name_set("HeatNexus LON-Bridge"));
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
    s_eingerichtet = einstellungen_wlan(s_stand.ssid, passwort);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *netz = esp_netif_create_default_wifi_sta();
    s_eigenes = esp_netif_create_default_wifi_ap();
    ESP_ERROR_CHECK(esp_netif_set_hostname(netz, s_stand.name));
    ESP_ERROR_CHECK(esp_wifi_init(&start));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    esp_timer_create_args_t neu = {.callback = neu_verbinden, .name = "wlan"};
    esp_timer_create_args_t ohne = {.callback = ohne_netz, .name = "ohne_netz"};
    ESP_ERROR_CHECK(esp_timer_create(&neu, &s_neu));
    ESP_ERROR_CHECK(esp_timer_create(&ohne, &s_ohne_netz));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, ereignis, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, ereignis, NULL));

    /* Das eigene Netz bekommt Name und Passwort, bevor es zum ersten Mal aufgeht. */
    wifi_config_t ap = {.ap = {.max_connection = 2, .authmode = WIFI_AUTH_WPA2_PSK, .channel = 1}};
    strlcpy((char *)ap.ap.ssid, s_stand.name, sizeof ap.ap.ssid);
    strlcpy((char *)ap.ap.password, einstellungen_passwort(), sizeof ap.ap.password);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_APSTA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    /* Nur wer am USB-Anschluss sitzt, liest das; ohne dieses Passwort beginnt keine Einrichtung. */
    printf("\n%s, Benutzer: admin, Passwort: %s\n\n", s_stand.name, einstellungen_passwort());
    if (s_eingerichtet) {
        /* Beide Felder dürfen ohne Nullzeichen voll sein. */
        memcpy(sta.sta.ssid, s_stand.ssid, strlen(s_stand.ssid));
        memcpy(sta.sta.password, passwort, strlen(passwort));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta));
    } else {
        eigenes_netz(true);
    }
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
    namen_bekanntgeben();
}

wlan_stand wlan_lesen(void)
{
    wlan_stand s = s_stand;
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
