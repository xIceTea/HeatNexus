#include "wlan.h"

#include <stdio.h>
#include <string.h>

#include "einstellungen.h"
#include "esp_check.h"
#include "esp_event.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "leitung.h"
#include "mdns.h"
#include "namensdienst.h"
#include "server.h"
#include "vermittlung.h"

enum { TAKT_MS = 500, SUCHVERSUCHE = 4, SUCHPAUSE_MS = 700 };

static wlan_stand s_stand;
static netz s_netz;
static SemaphoreHandle_t s_schutz, s_suche;
static char s_eigene[16], s_probe_passwort[65];

static bool eigenes_netz(bool an)
{
    if (esp_wifi_set_mode(an ? WIFI_MODE_APSTA : WIFI_MODE_STA) != ESP_OK) {
        return false;
    }
    if (an) {
        printf("Zum Einrichten mit dem WLAN %s verbinden, dann http://%s öffnen\n", s_stand.name, s_eigene);
    }
    return true;
}

static bool einstellen(const char *ssid, const char *passwort)
{
    wifi_config_t sta = {.sta = {.sae_pwe_h2e = WPA3_SAE_PWE_BOTH}};
    /* Beide Felder dürfen ohne Nullzeichen voll sein. */
    memcpy(sta.sta.ssid, ssid, strlen(ssid));
    memcpy(sta.sta.password, passwort, strlen(passwort));
    esp_wifi_disconnect();
    if (esp_wifi_set_config(WIFI_IF_STA, &sta) != ESP_OK) {
        return false;
    }
    strlcpy(s_stand.ssid, ssid, sizeof s_stand.ssid);
    return true;
}

static bool zurueck(void)
{
    char ssid[33] = "", passwort[65] = "";
    einstellungen_wlan(ssid, passwort);
    return einstellen(ssid, passwort);
}

static bool sichern(void)
{
    bool gut = vermittlung_anhalten() && einstellungen_wlan_setzen(s_stand.probe_ssid, s_probe_passwort);
    vermittlung_weiter();
    return gut;
}

static bool tun(netz_tat tat)
{
    switch (tat) {
    case NETZ_ANMELDEN: return esp_wifi_connect() == ESP_OK;
    case NETZ_TRENNEN: return esp_wifi_disconnect() == ESP_OK;
    case NETZ_OEFFNEN:
    case NETZ_SCHLIESSEN: return eigenes_netz(tat == NETZ_OEFFNEN);
    case NETZ_WECHSELN: return einstellen(s_stand.probe_ssid, s_probe_passwort);
    case NETZ_SICHERN: return sichern();
    case NETZ_ZURUECK: return zurueck();
    default: return true;
    }
}

static void aufgabe(void *ctx)
{
    for (;; vTaskDelay(pdMS_TO_TICKS(TAKT_MS))) {
        xSemaphoreTake(s_schutz, portMAX_DELAY);
        netz_tat tat = netz_faellig(&s_netz, leitung_uhr());
        if (tat != NETZ_NICHTS) {
            bool gelungen = tun(tat);
            netz_getan(&s_netz, leitung_uhr(), tat, gelungen);
        }
        xSemaphoreGive(s_schutz);
    }
}

static netz_grund grund(uint8_t nummer)
{
    switch (nummer) {
    case WIFI_REASON_AUTH_LEAVE:
    case WIFI_REASON_ASSOC_LEAVE:
    case WIFI_REASON_STA_LEAVING: return NETZ_SELBST;
    case WIFI_REASON_NO_AP_FOUND:
    case WIFI_REASON_NO_AP_FOUND_W_COMPATIBLE_SECURITY:
    case WIFI_REASON_NO_AP_FOUND_IN_AUTHMODE_THRESHOLD:
    case WIFI_REASON_NO_AP_FOUND_IN_RSSI_THRESHOLD: return NETZ_NICHT_GEFUNDEN;
    case WIFI_REASON_MIC_FAILURE:
    case WIFI_REASON_4WAY_HANDSHAKE_TIMEOUT:
    case WIFI_REASON_HANDSHAKE_TIMEOUT:
    case WIFI_REASON_AUTH_FAIL: return NETZ_PASSWORT;
    default: return NETZ_ABGELEHNT;
    }
}

static void ereignis(void *ctx, esp_event_base_t art, int32_t nr, void *daten)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    if (art == WIFI_EVENT && nr == WIFI_EVENT_STA_CONNECTED) {
        netz_angemeldet(&s_netz);
    } else if (art == WIFI_EVENT && nr == WIFI_EVENT_STA_DISCONNECTED) {
        const wifi_event_sta_disconnected_t *d = daten;
        netz_getrennt(&s_netz, leitung_uhr(), grund(d->reason));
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
    char ssid[33] = "", passwort[65] = "";
    ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_WIFI_STA));
    snprintf(s_stand.name, sizeof s_stand.name, "heatnexus-lon-%02x%02x", mac[4], mac[5]);
    bool eingerichtet = einstellungen_wlan(ssid, passwort);
    netz_beginnen(&s_netz, leitung_uhr(), eingerichtet);
    s_schutz = xSemaphoreCreateMutex();
    s_suche = xSemaphoreCreateMutex();
    assert(s_schutz && s_suche);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *heim = esp_netif_create_default_wifi_sta(), *eigenes = esp_netif_create_default_wifi_ap();
    esp_netif_ip_info_t ip;
    ESP_ERROR_CHECK(esp_netif_get_ip_info(eigenes, &ip));
    snprintf(s_eigene, sizeof s_eigene, IPSTR, IP2STR(&ip.ip));
    ESP_ERROR_CHECK(esp_netif_set_hostname(heim, s_stand.name));
    ESP_ERROR_CHECK(esp_wifi_init(&start));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_CONNECTED, ereignis, NULL));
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
        assert(einstellen(ssid, passwort));
    }
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
    namen_bekanntgeben();
    namensdienst_starten(s_eigene, s_eigene);
    assert(xTaskCreatePinnedToCore(aufgabe, "netz", 4096, NULL, 5, NULL, 0) == pdPASS);
}

const char *wlan_eigene_adresse(void) { return s_eigene; }

bool wlan_probieren(const char *ssid, const char *passwort)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    bool gut = netz_probieren(&s_netz, leitung_uhr());
    if (gut) {
        strlcpy(s_stand.probe_ssid, ssid, sizeof s_stand.probe_ssid);
        strlcpy(s_probe_passwort, passwort, sizeof s_probe_passwort);
    }
    xSemaphoreGive(s_schutz);
    return gut;
}

wlan_stand wlan_lesen(void)
{
    xSemaphoreTake(s_schutz, portMAX_DELAY);
    wlan_stand s = s_stand;
    s.eingerichtet = s_netz.eingerichtet;
    s.verbunden = s_netz.verbunden;
    s.eigenes_netz = s_netz.eigenes;
    s.abbrueche = s_netz.abbrueche;
    s.grund = netz_warum(&s_netz);
    s.probe = s_netz.probe;
    s.probe_grund = s_netz.probe_grund;
    xSemaphoreGive(s_schutz);
    wifi_ap_record_t ap;
    if (s.verbunden && esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
        s.signal = ap.rssi;
        s.kanal = ap.primary;
    }
    return s;
}

size_t wlan_suchen(wlan_netz netze[WLAN_NETZE_MAX])
{
    static wifi_ap_record_t gefunden[WLAN_NETZE_MAX];
    uint16_t anzahl = WLAN_NETZE_MAX;
    size_t n = 0;
    /* Webseite und USB-Anschluss können gleichzeitig suchen. */
    xSemaphoreTake(s_suche, portMAX_DELAY);
    esp_err_t e = esp_wifi_scan_start(NULL, true);
    /* Während einer Anmeldung lehnt der Treiber die Suche ab. */
    for (int i = 1; e != ESP_OK && i < SUCHVERSUCHE; i++) {
        vTaskDelay(pdMS_TO_TICKS(SUCHPAUSE_MS));
        e = esp_wifi_scan_start(NULL, true);
    }
    if (e != ESP_OK || esp_wifi_scan_get_ap_records(&anzahl, gefunden) != ESP_OK) {
        anzahl = 0;
    }
    for (size_t i = 0; i < anzahl; i++) {
        const char *name = (const char *)gefunden[i].ssid;
        bool neu = name[0] != 0;
        for (size_t k = 0; k < n; k++) {
            neu = neu && strcmp(netze[k].ssid, name) != 0;
        }
        if (neu) {
            strlcpy(netze[n].ssid, name, sizeof netze[n].ssid);
            netze[n].signal = gefunden[i].rssi;
            netze[n++].offen = gefunden[i].authmode == WIFI_AUTH_OPEN;
        }
    }
    xSemaphoreGive(s_suche);
    return n;
}
