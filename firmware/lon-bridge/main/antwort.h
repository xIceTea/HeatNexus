/* Antworten der Webseite und der Neustart, der manchen folgt. */
#pragma once
#include "cJSON.h"
#include "esp_http_server.h"

/* Sendet `j` und gibt es frei. */
esp_err_t antwort_json(httpd_req_t *r, cJSON *j);

/* Der Rumpf einer Anfrage, höchstens 1024 Zeichen; sonst NULL. */
cJSON *antwort_lesen(httpd_req_t *r);

void antwort_starten(void);

/* „ok“, auf Wunsch mit einem Neustart kurz danach. */
typedef enum { OHNE_NEUSTART, MIT_NEUSTART } antwort_danach;
esp_err_t antwort_fertig(httpd_req_t *r, antwort_danach danach);

/* Löscht alle Einstellungen, sendet `json` und startet neu; ohne stillen Bus 409 und nichts gelöscht. */
esp_err_t antwort_werkszustand(httpd_req_t *r, const char *json);

esp_err_t antwort_ungueltig(httpd_req_t *r, const char *warum);
esp_err_t antwort_nicht_jetzt(httpd_req_t *r);
