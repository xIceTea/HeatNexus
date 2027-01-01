/* Firmware über die Webseite einspielen; nach dem Neustart läuft sie zur Probe. */
#pragma once
#include "esp_http_server.h"

esp_err_t firmware_annehmen(httpd_req_t *r);
