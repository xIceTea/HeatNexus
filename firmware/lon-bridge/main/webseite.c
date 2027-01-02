#include "webseite.h"

#include <stdio.h>
#include <string.h>

#include "anmeldung.h"
#include "antwort.h"
#include "boardwahl.h"
#include "diagnose.h"
#include "einstellungen.h"
#include "esp_check.h"
#include "firmware.h"
#include "netz.h"
#include "sicherung.h"
#include "vermittlung.h"
#include "wlan.h"
#include "zustand.h"

static const char *TAG = "webseite";

extern const char seite_html[] asm("_binary_seite_html_gz_start");
extern const char seite_html_ende[] asm("_binary_seite_html_gz_end");
extern const char start_html[] asm("_binary_start_html_start");

/* --- Seiten --- */

/* Ohne Anmeldung: Sie enthält nichts über diese Bridge und fragt selbst nach dem Passwort. */
static esp_err_t seite(httpd_req_t *r)
{
    httpd_resp_set_hdr(r, "Cache-Control", "no-store");
    httpd_resp_set_hdr(r, "X-Frame-Options", "DENY");
    httpd_resp_set_type(r, "text/html; charset=utf-8");
    httpd_resp_set_hdr(r, "Content-Encoding", "gzip");
    return httpd_resp_send(r, seite_html, seite_html_ende - seite_html);
}

/* Im eigenen WLAN fragt das Handy nach bekannten Adressen; die Antwort führt es hierher. */
static esp_err_t start(httpd_req_t *r)
{
    static const char PLATZ[] = "{ort}";
    const char *ort = strstr(start_html, PLATZ);
    httpd_resp_set_type(r, "text/html; charset=utf-8");
    ESP_RETURN_ON_ERROR(httpd_resp_send_chunk(r, start_html, ort - start_html), TAG, "Startseite");
    ESP_RETURN_ON_ERROR(httpd_resp_sendstr_chunk(r, wlan_eigene_adresse()), TAG, "Startseite");
    ESP_RETURN_ON_ERROR(httpd_resp_sendstr_chunk(r, ort + sizeof PLATZ - 1), TAG, "Startseite");
    return httpd_resp_sendstr_chunk(r, NULL);
}

static esp_err_t unbekannt(httpd_req_t *r, httpd_err_code_t fehler)
{
    char ort[40];
    if (r->method != HTTP_GET || !wlan_lesen().eigenes_netz) {
        return httpd_resp_send_err(r, fehler, NULL);
    }
    snprintf(ort, sizeof ort, "http://%s/start", wlan_eigene_adresse());
    httpd_resp_set_status(r, "302 Found");
    httpd_resp_set_hdr(r, "Location", ort);
    httpd_resp_set_hdr(r, "Cache-Control", "no-store");
    return httpd_resp_sendstr(r, ort);
}

/* --- Aufrufe --- */

static esp_err_t netze(httpd_req_t *r)
{
    static wlan_netz gefunden[WLAN_NETZE_MAX];
    size_t n = wlan_suchen(gefunden);
    cJSON *j = cJSON_CreateArray();
    for (size_t i = 0; i < n; i++) {
        cJSON_AddItemToArray(j, cJSON_CreateString(gefunden[i].ssid));
    }
    return antwort_json(r, j);
}

static esp_err_t wlan_setzen(httpd_req_t *r)
{
    cJSON *j = antwort_lesen(r);
    const char *ssid = cJSON_GetStringValue(cJSON_GetObjectItem(j, "ssid"));
    const char *passwort = cJSON_GetStringValue(cJSON_GetObjectItem(j, "passwort"));
    bool gut = netz_daten_gueltig(ssid, passwort), probiert = gut && wlan_probieren(ssid, passwort);
    cJSON_Delete(j);
    return probiert ? antwort_fertig(r, OHNE_NEUSTART) : gut ? antwort_nicht_jetzt(r) : antwort_ungueltig(r, "WLAN-Name oder Passwort prüfen");
}

static esp_err_t passwort_setzen(httpd_req_t *r)
{
    cJSON *j = antwort_lesen(r);
    const char *neu = cJSON_GetStringValue(cJSON_GetObjectItem(j, "neu"));
    bool gueltig = einstellungen_passwort_gueltig(neu), gut = false;
    if (gueltig) {
        gut = vermittlung_anhalten() && einstellungen_passwort_setzen(neu);
        vermittlung_weiter();
    }
    cJSON_Delete(j);
    return gut ? antwort_fertig(r, MIT_NEUSTART) : gueltig ? httpd_resp_send_500(r) : antwort_ungueltig(r, "12 bis 63 Zeichen, ohne Umlaute");
}

static esp_err_t neustart(httpd_req_t *r) { return antwort_fertig(r, MIT_NEUSTART); }

static esp_err_t sichern(httpd_req_t *r)
{
    cJSON *j = antwort_lesen(r);
    bool mit = cJSON_IsTrue(cJSON_GetObjectItem(j, "passwoerter"));
    cJSON_Delete(j);
    j = sicherung_erstellen(mit);
    return j ? antwort_json(r, j) : httpd_resp_send_500(r);
}

static esp_err_t wiederherstellen(httpd_req_t *r)
{
    cJSON *j = antwort_lesen(r);
    sicherung_befund b = sicherung_einspielen(cJSON_GetObjectItem(j, "sicherung"),
                                              cJSON_GetStringValue(cJSON_GetObjectItem(j, "passwort")));
    cJSON_Delete(j);
    switch (b) {
    case SICHERUNG_GUT: return antwort_fertig(r, MIT_NEUSTART);
    case SICHERUNG_UNGUELTIG: return antwort_ungueltig(r, "Die Datei ist keine Sicherung dieser Bridge");
    case SICHERUNG_PASSWORT: return httpd_resp_send_err(r, HTTPD_403_FORBIDDEN, "Passwort passt nicht zur Datei");
    default: return httpd_resp_send_500(r);
    }
}

static esp_err_t board_setzen(httpd_req_t *r)
{
    cJSON *j = antwort_lesen(r);
    boardwahl_ergebnis e = boardwahl_setzen(board_suchen(cJSON_GetStringValue(cJSON_GetObjectItem(j, "kennung"))));
    cJSON_Delete(j);
    switch (e) {
    case BOARD_GESETZT: return antwort_fertig(r, OHNE_NEUSTART);
    case BOARD_NEUSTART: return antwort_fertig(r, MIT_NEUSTART);
    case BOARD_FALSCH: return antwort_ungueltig(r, "Dieses Board ist es nicht");
    case BOARD_NICHT_JETZT: break;
    }
    return antwort_nicht_jetzt(r);
}

static esp_err_t sender(httpd_req_t *r)
{
    cJSON *j = antwort_lesen(r), *ein = cJSON_GetObjectItem(j, "ein");
    bool gut = cJSON_IsBool(ein), an = cJSON_IsTrue(ein);
    cJSON_Delete(j);
    if (!gut) {
        return antwort_ungueltig(r, "ein fehlt");
    }
    vermittlung_schalten(an);
    return antwort_fertig(r, OHNE_NEUSTART);
}

static esp_err_t suchen(httpd_req_t *r)
{
    vermittlung_suchen();
    return antwort_fertig(r, OHNE_NEUSTART);
}

static bool zeile_senden(void *ctx, const char *zeile) { return httpd_resp_sendstr_chunk(ctx, zeile) == ESP_OK; }

static esp_err_t diagnose(httpd_req_t *r)
{
    char kopf[80];
    snprintf(kopf, sizeof kopf, "attachment; filename=\"%s-diagnose.txt\"", wlan_lesen().name);
    httpd_resp_set_type(r, "text/plain; charset=utf-8");
    httpd_resp_set_hdr(r, "Content-Disposition", kopf);
    diagnose_schreiben(zeile_senden, r);
    return httpd_resp_sendstr_chunk(r, NULL);
}

/* Die Bridge verlässt danach das Heimnetz; ihre neuen Zugangsdaten stehen nur in dieser Antwort und am USB-Anschluss. */
static esp_err_t zuruecksetzen(httpd_req_t *r)
{
    char json[160]; /* ohne Sonderzeichen: Alle drei Werte vergibt die Bridge selbst. */
    snprintf(json, sizeof json, "{\"wlan\":\"%s\",\"passwort\":\"%s\",\"adresse\":\"http://%s\"}",
             wlan_lesen().name, einstellungen_naechstes_passwort(), wlan_eigene_adresse());
    return antwort_werkszustand(r, json);
}

typedef struct {
    const char *pfad;
    httpd_method_t art;
    esp_err_t (*tun)(httpd_req_t *);
    bool startet_neu;
} seitenaufruf;

static esp_err_t aufruf(httpd_req_t *r)
{
    const seitenaufruf *a = r->user_ctx;
    esp_err_t e = ESP_OK;
    if (!anmeldung_pruefen(r, &e)) {
        return e;
    }
    /* Ein Neustart während der Probe holte die alte Firmware zurück, obwohl nichts fehlschlug. */
    return a->startet_neu && firmware_auf_probe() ? antwort_nicht_jetzt(r) : a->tun(r);
}

void webseite_starten(void)
{
    static const httpd_uri_t OFFEN[] = {
        {.uri = "/", .method = HTTP_GET, .handler = seite},
        {.uri = "/start", .method = HTTP_GET, .handler = start},
    };
    static const seitenaufruf AUFRUFE[] = {
        {"/api/stand", HTTP_GET, zustand_senden},
        {"/api/netze", HTTP_GET, netze},
        {"/api/diagnose", HTTP_GET, diagnose},
        {"/api/wlan", HTTP_POST, wlan_setzen},
        {"/api/board", HTTP_POST, board_setzen},
        {"/api/sender", HTTP_POST, sender},
        {"/api/suchen", HTTP_POST, suchen},
        {"/api/firmware", HTTP_POST, firmware_annehmen},
        {"/api/passwort", HTTP_POST, passwort_setzen, true},
        {"/api/neustart", HTTP_POST, neustart, true},
        {"/api/sichern", HTTP_POST, sichern},
        {"/api/wiederherstellen", HTTP_POST, wiederherstellen, true},
        {"/api/zuruecksetzen", HTTP_POST, zuruecksetzen, true},
    };
    antwort_starten();
    httpd_config_t k = HTTPD_DEFAULT_CONFIG();
    httpd_handle_t server;
    k.stack_size = 8192;
    k.max_uri_handlers = sizeof AUFRUFE / sizeof AUFRUFE[0] + sizeof OFFEN / sizeof OFFEN[0];
    /* Offen gebliebene Browser dürfen HeatNexus keine Verbindung nehmen. */
    k.max_open_sockets = 4;
    k.lru_purge_enable = true;
    k.keep_alive_enable = true;
    k.core_id = 0;
    ESP_ERROR_CHECK(httpd_start(&server, &k));
    for (size_t i = 0; i < sizeof OFFEN / sizeof OFFEN[0]; i++) {
        ESP_ERROR_CHECK(httpd_register_uri_handler(server, &OFFEN[i]));
    }
    ESP_ERROR_CHECK(httpd_register_err_handler(server, HTTPD_404_NOT_FOUND, unbekannt));
    for (size_t i = 0; i < sizeof AUFRUFE / sizeof AUFRUFE[0]; i++) {
        httpd_uri_t u = {.uri = AUFRUFE[i].pfad, .method = AUFRUFE[i].art, .handler = aufruf,
                         .user_ctx = (void *)&AUFRUFE[i]};
        ESP_ERROR_CHECK(httpd_register_uri_handler(server, &u));
    }
}
