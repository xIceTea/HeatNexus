#include "zustand.h"

#include <stdio.h>

#include "antwort.h"
#include "diagnose.h"
#include "esp_app_desc.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "vermittlung.h"
#include "wlan.h"

static cJSON *geraete(void)
{
    static lon_geraet g[LON_GERAETE_MAX];
    char text[17];
    size_t n = vermittlung_geraete(g);
    cJSON *liste = cJSON_CreateArray();
    for (size_t i = 0; i < n; i++) {
        cJSON *e = cJSON_CreateObject();
        cJSON_AddNumberToObject(e, "knoten", g[i].knoten);
        for (int b = 0; b < 8; b++) {
            snprintf(text + 2 * b, 3, "%02X", g[i].programm[b]);
        }
        cJSON_AddStringToObject(e, "programm", text);
        cJSON_AddItemToArray(liste, e);
    }
    return liste;
}

static cJSON *wlan_zeigen(const wlan_stand *w)
{
    static const char *const GRUND[] = {"", "", "nichtgefunden", "passwort", "adresse", "abgelehnt", "speicher"};
    static const char *const PROBE[] = {"", "laeuft", "gelungen", "gescheitert"};
    cJSON *j = cJSON_CreateObject();
    cJSON_AddBoolToObject(j, "eingerichtet", w->eingerichtet);
    cJSON_AddBoolToObject(j, "verbunden", w->verbunden);
    cJSON_AddBoolToObject(j, "eigenes", w->eigenes_netz);
    cJSON_AddStringToObject(j, "name", w->ssid);
    cJSON_AddStringToObject(j, "grund", GRUND[w->grund]);
    cJSON_AddStringToObject(j, "probe", PROBE[w->probe]);
    cJSON_AddStringToObject(j, "probeName", w->probe_ssid);
    cJSON_AddStringToObject(j, "probeGrund", GRUND[w->probe_grund]);
    return j;
}

esp_err_t zustand_senden(httpd_req_t *r)
{
    static const char *const SENDER[] = {"aus", "hoert", "still", "bitrate", "belegt", "stoerung", "frei"};
    vermittlung_stand v = vermittlung_lesen();
    wlan_stand w = wlan_lesen();
    cJSON *j = cJSON_CreateObject();
    cJSON_AddStringToObject(j, "name", w.name);
    cJSON_AddStringToObject(j, "fassung", esp_app_get_description()->version);
    cJSON_AddItemToObject(j, "wlan", wlan_zeigen(&w));
    cJSON_AddStringToObject(j, "adresse", w.adresse);
    cJSON_AddNumberToObject(j, "signal", w.signal);
    cJSON_AddStringToObject(j, "sender", SENDER[v.sender]);
    cJSON_AddNumberToObject(j, "wartet", v.wartet_s);
    cJSON_AddNumberToObject(j, "stille", v.still_s);
    cJSON_AddBoolToObject(j, "heatnexus", v.angemeldet);
    cJSON_AddBoolToObject(j, "gekoppelt", v.gekoppelt);
    cJSON_AddNumberToObject(j, "rahmen", v.zaehler.rahmen);
    cJSON_AddNumberToObject(j, "fehler", v.zaehler.pruefsumme + v.zaehler.gestoert);
    cJSON_AddNumberToObject(j, "gesendet", v.zaehler.gesendet);
    cJSON_AddNumberToObject(j, "fristen", v.zaehler.fristen);
    cJSON_AddNumberToObject(j, "bitrate", v.zaehler.andere_rate);
    cJSON_AddNumberToObject(j, "ohneEcho", v.zaehler.ohne_echo);
    cJSON_AddNumberToObject(j, "belegt", v.zaehler.belegt_ms);
    cJSON_AddBoolToObject(j, "sucht", v.sucht);
    cJSON_AddItemToObject(j, "geraete", geraete());
    cJSON_AddNumberToObject(j, "speicher", esp_get_free_heap_size());
    cJSON_AddNumberToObject(j, "speicherMin", esp_get_minimum_free_heap_size());
    cJSON_AddStringToObject(j, "neustart", diagnose_neustart());
    cJSON_AddNumberToObject(j, "laeuft", (double)(esp_timer_get_time() / 1000000));
    return antwort_json(r, j);
}
