/* Was die Webseite anzeigt: `/api/stand`. */
#pragma once
#include "esp_http_server.h"

esp_err_t zustand_senden(httpd_req_t *r);
