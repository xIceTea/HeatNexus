#include "antwort.h"

#include "einstellungen.h"
#include "esp_check.h"
#include "esp_timer.h"
#include "vermittlung.h"

enum { JSON_MAX = 1024, NEUSTART_US = 1500000 };

esp_err_t antwort_json(httpd_req_t *r, cJSON *j)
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

cJSON *antwort_lesen(httpd_req_t *r)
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

static volatile bool s_werk;
static esp_timer_handle_t s_neustart;
static void neu_starten(void *ctx) { vermittlung_neustart(s_werk); }

void antwort_starten(void)
{
    esp_timer_create_args_t a = {.callback = neu_starten, .name = "neustart"};
    ESP_ERROR_CHECK(esp_timer_create(&a, &s_neustart));
}

/* Erst antworten, dann neu starten; läuft der Zeitgeber schon, bleibt es dabei. */
esp_err_t antwort_fertig(httpd_req_t *r, antwort_danach danach)
{
    if (danach != OHNE_NEUSTART) {
        esp_timer_start_once(s_neustart, NEUSTART_US);
    }
    return httpd_resp_sendstr(r, "ok");
}

/* Gelöscht wird vor der Antwort, damit sie auch gilt, wenn der Strom gleich danach ausfällt. Der Neustart
 * löscht noch einmal, was andere Aufrufe bis dahin gespeichert haben. */
esp_err_t antwort_werkszustand(httpd_req_t *r, const char *json)
{
    if (!vermittlung_anhalten()) {
        vermittlung_weiter();
        return antwort_nicht_jetzt(r);
    }
    s_werk = true;
    einstellungen_loeschen();
    esp_timer_start_once(s_neustart, NEUSTART_US);
    httpd_resp_set_type(r, "application/json");
    return httpd_resp_sendstr(r, json);
}

esp_err_t antwort_ungueltig(httpd_req_t *r, const char *warum)
{
    return httpd_resp_send_err(r, HTTPD_400_BAD_REQUEST, warum);
}

esp_err_t antwort_nicht_jetzt(httpd_req_t *r)
{
    httpd_resp_set_status(r, "409 Conflict");
    return httpd_resp_sendstr(r, "Gerade nicht möglich, später noch einmal versuchen");
}
