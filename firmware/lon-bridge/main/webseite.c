#include "webseite.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "diagnose.h"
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
#include "sicherung.h"
#include "vermittlung.h"
#include "wlan.h"

#define BENUTZER "admin"
#define BEREICH "HeatNexus LON-Bridge"

enum { KOPF_MAX = 700, JSON_MAX = 1024, STUECK = 1024, NEUSTART_US = 1500000,
       EMPFANG_MS = 300000, REST_MS = 20000 };

static const char *TAG = "webseite";
static digest_merker s_merker;
static esp_timer_handle_t s_neustart;

extern const char seite_html[] asm("_binary_seite_html_start");
extern const char start_html[] asm("_binary_start_html_start");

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

static esp_err_t stand(httpd_req_t *r)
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
    cJSON_AddBoolToObject(j, "heatnexus", v.angemeldet);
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
    return json_senden(r, j);
}

static esp_err_t netze(httpd_req_t *r)
{
    static wlan_netz gefunden[WLAN_NETZE_MAX];
    size_t n = wlan_suchen(gefunden);
    cJSON *j = cJSON_CreateArray();
    for (size_t i = 0; i < n; i++) {
        cJSON_AddItemToArray(j, cJSON_CreateString(gefunden[i].ssid));
    }
    return json_senden(r, j);
}

static esp_err_t ungueltig(httpd_req_t *r, const char *warum)
{
    return httpd_resp_send_err(r, HTTPD_400_BAD_REQUEST, warum);
}

static esp_err_t nicht_jetzt(httpd_req_t *r)
{
    httpd_resp_set_status(r, "409 Conflict");
    return httpd_resp_sendstr(r, "Gerade nicht möglich, später noch einmal versuchen");
}

static esp_err_t wlan_setzen(httpd_req_t *r)
{
    cJSON *j = json_lesen(r);
    const char *ssid = cJSON_GetStringValue(cJSON_GetObjectItem(j, "ssid"));
    const char *passwort = cJSON_GetStringValue(cJSON_GetObjectItem(j, "passwort"));
    bool gut = einstellungen_wlan_gueltig(ssid, passwort), probiert = gut && wlan_probieren(ssid, passwort);
    cJSON_Delete(j);
    return probiert ? fertig(r, false) : gut ? nicht_jetzt(r) : ungueltig(r, "WLAN-Name oder Passwort prüfen");
}

static esp_err_t passwort_setzen(httpd_req_t *r)
{
    cJSON *j = json_lesen(r);
    const char *neu = cJSON_GetStringValue(cJSON_GetObjectItem(j, "neu"));
    bool gueltig = einstellungen_passwort_gueltig(neu), gut = false;
    if (gueltig) {
        gut = vermittlung_anhalten() && einstellungen_passwort_setzen(neu);
        vermittlung_weiter();
    }
    cJSON_Delete(j);
    return gut ? fertig(r, true) : gueltig ? httpd_resp_send_500(r) : ungueltig(r, "12 bis 63 Zeichen, ohne Umlaute");
}

static esp_err_t neustart(httpd_req_t *r) { return fertig(r, true); }

static esp_err_t sichern(httpd_req_t *r)
{
    cJSON *j = json_lesen(r);
    bool mit = cJSON_IsTrue(cJSON_GetObjectItem(j, "passwoerter"));
    cJSON_Delete(j);
    j = sicherung_erstellen(mit);
    return j ? json_senden(r, j) : httpd_resp_send_500(r);
}

static esp_err_t wiederherstellen(httpd_req_t *r)
{
    cJSON *j = json_lesen(r);
    sicherung_befund b = sicherung_einspielen(cJSON_GetObjectItem(j, "sicherung"),
                                              cJSON_GetStringValue(cJSON_GetObjectItem(j, "passwort")));
    cJSON_Delete(j);
    switch (b) {
    case SICHERUNG_GUT: return fertig(r, true);
    case SICHERUNG_UNGUELTIG: return ungueltig(r, "Die Datei ist keine Sicherung dieser Bridge");
    case SICHERUNG_PASSWORT: return httpd_resp_send_err(r, HTTPD_403_FORBIDDEN, "Passwort passt nicht zur Datei");
    default: return httpd_resp_send_500(r);
    }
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

static esp_err_t diagnose(httpd_req_t *r)
{
    char kopf[80];
    snprintf(kopf, sizeof kopf, "attachment; filename=\"%s-diagnose.txt\"", wlan_lesen().name);
    httpd_resp_set_type(r, "text/plain; charset=utf-8");
    httpd_resp_set_hdr(r, "Content-Disposition", kopf);
    diagnose_schreiben(zeile_senden, r);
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

static esp_err_t firmware(httpd_req_t *r)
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
        return fertig(r, true);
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
        nicht_jetzt(r);
        break;
    case ESP_ERR_INVALID_ARG:
    case ESP_ERR_INVALID_SIZE:
    case ESP_ERR_OTA_VALIDATE_FAILED:
        ungueltig(r, "Die Datei ist keine gültige Firmware dieser Bridge");
        break;
    default:
        httpd_resp_send_500(r);
    }
    return ESP_FAIL;
}

static esp_err_t zuruecksetzen(httpd_req_t *r)
{
    s_werk = true;
    return fertig(r, true);
}

/* Im eigenen WLAN fragt das Handy nach bekannten Adressen; die Antwort führt es hierher. Ohne Anmeldung,
 * denn sein kleines Anmeldefenster kann sie womöglich nicht. */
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
        {"/api/diagnose", HTTP_GET, diagnose},
        {"/api/wlan", HTTP_POST, wlan_setzen},
        {"/api/sender", HTTP_POST, sender},
        {"/api/suchen", HTTP_POST, suchen},
        {"/api/firmware", HTTP_POST, firmware},
        {"/api/passwort", HTTP_POST, passwort_setzen},
        {"/api/neustart", HTTP_POST, neustart},
        {"/api/sichern", HTTP_POST, sichern},
        {"/api/wiederherstellen", HTTP_POST, wiederherstellen},
        {"/api/zuruecksetzen", HTTP_POST, zuruecksetzen},
    };
    esp_timer_create_args_t neu = {.callback = neu_starten, .name = "neustart"};
    ESP_ERROR_CHECK(esp_timer_create(&neu, &s_neustart));
    httpd_config_t k = HTTPD_DEFAULT_CONFIG();
    httpd_handle_t server;
    k.stack_size = 8192;
    k.max_uri_handlers = sizeof AUFRUFE / sizeof AUFRUFE[0] + 1;
    /* Offen gebliebene Browser dürfen HeatNexus keine Verbindung nehmen. */
    k.max_open_sockets = 4;
    k.lru_purge_enable = true;
    k.keep_alive_enable = true;
    k.core_id = 0;
    ESP_ERROR_CHECK(httpd_start(&server, &k));
    httpd_uri_t offen = {.uri = "/start", .method = HTTP_GET, .handler = start};
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &offen));
    ESP_ERROR_CHECK(httpd_register_err_handler(server, HTTPD_404_NOT_FOUND, unbekannt));
    for (size_t i = 0; i < sizeof AUFRUFE / sizeof AUFRUFE[0]; i++) {
        httpd_uri_t u = {.uri = AUFRUFE[i].pfad, .method = AUFRUFE[i].art, .handler = aufruf,
                         .user_ctx = (void *)AUFRUFE[i].tun};
        ESP_ERROR_CHECK(httpd_register_uri_handler(server, &u));
    }
}
