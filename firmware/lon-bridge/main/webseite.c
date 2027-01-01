#include "webseite.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "digest.h"
#include "einstellungen.h"
#include "esp_app_desc.h"
#include "esp_app_format.h"
#include "esp_check.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_random.h"
#include "esp_rom_md5.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "vermittlung.h"
#include "wlan.h"

#define BENUTZER "admin"
#define BEREICH "HeatNexus LON-Bridge"

enum { KOPF_MAX = 700, JSON_MAX = 256, STUECK = 1024, NETZE = 20, NEUSTART_US = 1500000 };

static const char *TAG = "webseite";
static digest_merker s_merker;
static esp_timer_handle_t s_neustart;

extern const char seite_html[] asm("_binary_seite_html_start");

/* --- Anmeldung --- */

static void md5(const char *text, char hex[33])
{
    md5_context_t c;
    uint8_t aus[16];
    esp_rom_md5_init(&c);
    esp_rom_md5_update(&c, text, strlen(text));
    esp_rom_md5_final(aus, &c);
    for (int i = 0; i < 16; i++) {
        snprintf(hex + 2 * i, 3, "%02x", aus[i]);
    }
}

static esp_err_t abweisen(httpd_req_t *r, bool alt)
{
    char zufall[DIGEST_ZUFALL], kopf[160];
    snprintf(zufall, sizeof zufall, "%08lx%08lx%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random(),
             (unsigned long)esp_random(), (unsigned long)esp_random());
    digest_ausgeben(&s_merker, zufall);
    snprintf(kopf, sizeof kopf, "Digest realm=\"" BEREICH "\", qop=\"auth\", algorithm=MD5, nonce=\"%s\"%s", zufall,
             alt ? ", stale=true" : "");
    httpd_resp_set_status(r, "401 Unauthorized");
    httpd_resp_set_hdr(r, "WWW-Authenticate", kopf);
    /* Ein nicht gelesener Rumpf stünde sonst vor der nächsten Anfrage. */
    httpd_resp_set_hdr(r, "Connection", "close");
    httpd_resp_sendstr(r, "Anmeldung nötig");
    return r->content_len ? ESP_FAIL : ESP_OK;
}

/* Prüft die Anmeldung und bei ändernden Aufrufen den Kopf, den nur die eigene Seite setzt. */
static bool darf(httpd_req_t *r, esp_err_t *ergebnis)
{
    static char kopf[KOPF_MAX];
    digest_befund b = DIGEST_FALSCH;
    char eigen[4];
    if (httpd_req_get_hdr_value_str(r, "Authorization", kopf, sizeof kopf) == ESP_OK) {
        b = digest_pruefen(&s_merker, md5, kopf, r->method == HTTP_POST ? "POST" : "GET", r->uri, BENUTZER, BEREICH,
                           einstellungen_passwort());
    }
    if (b != DIGEST_GUT) {
        *ergebnis = abweisen(r, b == DIGEST_ALT);
        return false;
    }
    if (r->method == HTTP_POST && httpd_req_get_hdr_value_str(r, "X-HeatNexus", eigen, sizeof eigen) != ESP_OK) {
        httpd_resp_send_err(r, HTTPD_403_FORBIDDEN, "X-HeatNexus fehlt");
        *ergebnis = ESP_FAIL;
        return false;
    }
    httpd_resp_set_hdr(r, "Cache-Control", "no-store");
    httpd_resp_set_hdr(r, "X-Frame-Options", "DENY");
    return true;
}

/* --- Hilfen --- */

static esp_err_t json_senden(httpd_req_t *r, cJSON *j)
{
    char *text = cJSON_PrintUnformatted(j);
    cJSON_Delete(j);
    if (!text) {
        return httpd_resp_send_500(r);
    }
    httpd_resp_set_type(r, "application/json");
    esp_err_t e = httpd_resp_sendstr(r, text);
    cJSON_free(text);
    return e;
}

static cJSON *json_lesen(httpd_req_t *r)
{
    char text[JSON_MAX + 1];
    size_t n = 0;
    if (r->content_len > JSON_MAX) {
        return NULL;
    }
    while (n < r->content_len) {
        int k = httpd_req_recv(r, text + n, r->content_len - n);
        if (k <= 0) {
            return NULL;
        }
        n += (size_t)k;
    }
    text[n] = 0;
    return cJSON_Parse(text);
}

static bool s_werk;
static void neu_starten(void *ctx) { vermittlung_neustart(s_werk); }

/* Erst antworten, dann neu starten. */
static esp_err_t fertig(httpd_req_t *r, bool neustart)
{
    if (neustart) {
        esp_timer_start_once(s_neustart, NEUSTART_US);
    }
    return httpd_resp_sendstr(r, "ok");
}

/* --- Aufrufe --- */

static esp_err_t seite(httpd_req_t *r)
{
    httpd_resp_set_type(r, "text/html; charset=utf-8");
    return httpd_resp_sendstr(r, seite_html);
}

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

/* Warum die Bridge zuletzt neu gestartet hat; bei einer Fehlersuche die erste Frage. */
static const char *neustart_grund(void)
{
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "strom";
    case ESP_RST_SW: return "gewollt";
    case ESP_RST_BROWNOUT: return "unterspannung";
    case ESP_RST_PANIC: return "absturz";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "haenger";
    default: return "unbekannt";
    }
}

static esp_err_t stand(httpd_req_t *r)
{
    static const char *const SENDER[] = {"aus", "hoert", "still", "bitrate", "belegt", "stoerung", "frei"};
    vermittlung_stand v = vermittlung_lesen();
    wlan_stand w = wlan_lesen();
    cJSON *j = cJSON_CreateObject();
    cJSON_AddStringToObject(j, "name", w.name);
    cJSON_AddStringToObject(j, "fassung", esp_app_get_description()->version);
    cJSON_AddStringToObject(j, "ssid", w.verbunden ? w.ssid : "");
    cJSON_AddStringToObject(j, "adresse", w.adresse);
    cJSON_AddNumberToObject(j, "signal", w.signal);
    cJSON_AddStringToObject(j, "sender", SENDER[v.sender]);
    cJSON_AddNumberToObject(j, "wartet", v.wartet_s);
    cJSON_AddBoolToObject(j, "heatnexus", v.angemeldet);
    cJSON_AddNumberToObject(j, "rahmen", v.zaehler.rahmen);
    cJSON_AddNumberToObject(j, "fehler", v.zaehler.pruefsumme + v.zaehler.gestoert);
    cJSON_AddNumberToObject(j, "gesendet", v.zaehler.gesendet);
    cJSON_AddNumberToObject(j, "fristen", v.zaehler.fristen);
    cJSON_AddNumberToObject(j, "bitrate", v.zaehler.andere_rate);
    cJSON_AddBoolToObject(j, "schnell", v.schnell);
    cJSON_AddNumberToObject(j, "ohneEcho", v.zaehler.ohne_echo);
    cJSON_AddNumberToObject(j, "belegt", v.zaehler.belegt_ms);
    cJSON_AddBoolToObject(j, "sucht", v.sucht);
    cJSON_AddItemToObject(j, "geraete", geraete());
    cJSON_AddNumberToObject(j, "speicher", esp_get_free_heap_size());
    cJSON_AddNumberToObject(j, "speicherMin", esp_get_minimum_free_heap_size());
    cJSON_AddStringToObject(j, "neustart", neustart_grund());
    cJSON_AddNumberToObject(j, "laeuft", (double)(esp_timer_get_time() / 1000000));
    return json_senden(r, j);
}

static esp_err_t netze(httpd_req_t *r)
{
    static char ssid[NETZE][33];
    size_t n = wlan_suchen(ssid, NETZE);
    cJSON *j = cJSON_CreateArray();
    for (size_t i = 0; i < n; i++) {
        cJSON_AddItemToArray(j, cJSON_CreateString(ssid[i]));
    }
    return json_senden(r, j);
}

static esp_err_t wlan_setzen(httpd_req_t *r)
{
    cJSON *j = json_lesen(r);
    const char *ssid = cJSON_GetStringValue(cJSON_GetObjectItem(j, "ssid"));
    const char *passwort = cJSON_GetStringValue(cJSON_GetObjectItem(j, "passwort"));
    size_t a = ssid ? strlen(ssid) : 0, b = passwort ? strlen(passwort) : 99;
    bool gut = a >= 1 && a <= 32 && (b == 0 || (b >= 8 && b <= 64)) && einstellungen_wlan_setzen(ssid, passwort);
    cJSON_Delete(j);
    return gut ? fertig(r, true) : httpd_resp_send_err(r, HTTPD_400_BAD_REQUEST, "WLAN-Name oder Passwort prüfen");
}

static esp_err_t sender(httpd_req_t *r)
{
    cJSON *j = json_lesen(r), *ein = cJSON_GetObjectItem(j, "ein");
    bool gut = cJSON_IsBool(ein), an = cJSON_IsTrue(ein);
    cJSON_Delete(j);
    if (!gut) {
        return httpd_resp_send_err(r, HTTPD_400_BAD_REQUEST, "ein fehlt");
    }
    vermittlung_schalten(an);
    return fertig(r, false);
}

static esp_err_t suchen(httpd_req_t *r)
{
    vermittlung_suchen();
    return fertig(r, false);
}

static bool zeile_senden(void *ctx, const char *zeile) { return httpd_resp_sendstr_chunk(ctx, zeile) == ESP_OK; }

static esp_err_t mitschnitt(httpd_req_t *r)
{
    httpd_resp_set_type(r, "text/plain");
    httpd_resp_set_hdr(r, "Content-Disposition", "attachment; filename=\"lon-mitschnitt.txt\"");
    vermittlung_mitschnitt(zeile_senden, r);
    return httpd_resp_sendstr_chunk(r, NULL);
}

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
    while (rest) {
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
static void rest_verwerfen(httpd_req_t *r, size_t hoechstens)
{
    char stueck[128];
    int k = 1;
    for (size_t n = 0; n < hoechstens && k > 0; n += (size_t)k) {
        k = httpd_req_recv(r, stueck, sizeof stueck);
    }
}

static esp_err_t firmware(httpd_req_t *r)
{
    const esp_partition_t *ziel = esp_ota_get_next_update_partition(NULL);
    esp_ota_handle_t ota = 0;
    esp_err_t e = !vermittlung_anhalten(true)      ? ESP_ERR_TIMEOUT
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
        return fertig(r, true);
    }
    vermittlung_anhalten(false);
    ESP_LOGW(TAG, "Firmware abgelehnt: %s", esp_err_to_name(e));
    rest_verwerfen(r, ziel->size);
    if (e == ESP_ERR_TIMEOUT || e == ESP_ERR_OTA_ROLLBACK_INVALID_STATE) {
        /* Der Bus wurde nicht still, oder die letzte Firmware läuft noch zur Probe. */
        httpd_resp_set_status(r, "409 Conflict");
        httpd_resp_sendstr(r, "Gerade nicht möglich, später noch einmal versuchen");
    } else {
        httpd_resp_send_err(r, HTTPD_400_BAD_REQUEST, "Die Datei ist keine gültige Firmware dieser Bridge");
    }
    return ESP_FAIL;
}

static esp_err_t zuruecksetzen(httpd_req_t *r)
{
    s_werk = true;
    return fertig(r, true);
}

static esp_err_t aufruf(httpd_req_t *r)
{
    esp_err_t e = ESP_OK;
    return darf(r, &e) ? ((esp_err_t(*)(httpd_req_t *))r->user_ctx)(r) : e;
}

void webseite_starten(void)
{
    static const struct {
        const char *pfad;
        httpd_method_t art;
        esp_err_t (*tun)(httpd_req_t *);
    } AUFRUFE[] = {
        {"/", HTTP_GET, seite},
        {"/api/stand", HTTP_GET, stand},
        {"/api/netze", HTTP_GET, netze},
        {"/api/mitschnitt", HTTP_GET, mitschnitt},
        {"/api/wlan", HTTP_POST, wlan_setzen},
        {"/api/sender", HTTP_POST, sender},
        {"/api/suchen", HTTP_POST, suchen},
        {"/api/firmware", HTTP_POST, firmware},
        {"/api/zuruecksetzen", HTTP_POST, zuruecksetzen},
    };
    esp_timer_create_args_t neu = {.callback = neu_starten, .name = "neustart"};
    ESP_ERROR_CHECK(esp_timer_create(&neu, &s_neustart));
    httpd_config_t k = HTTPD_DEFAULT_CONFIG();
    httpd_handle_t server;
    k.stack_size = 8192;
    k.max_uri_handlers = sizeof AUFRUFE / sizeof AUFRUFE[0];
    /* Offen gebliebene Browser dürfen HeatNexus keine Verbindung nehmen. */
    k.max_open_sockets = 4;
    k.lru_purge_enable = true;
    k.keep_alive_enable = true;
    k.core_id = 0;
    ESP_ERROR_CHECK(httpd_start(&server, &k));
    for (size_t i = 0; i < k.max_uri_handlers; i++) {
        httpd_uri_t u = {.uri = AUFRUFE[i].pfad, .method = AUFRUFE[i].art, .handler = aufruf,
                         .user_ctx = (void *)AUFRUFE[i].tun};
        ESP_ERROR_CHECK(httpd_register_uri_handler(server, &u));
    }
}
