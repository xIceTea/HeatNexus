/* Firmware über die Webseite einspielen; nach dem Neustart läuft sie zur Probe. */
#pragma once
#include "esp_http_server.h"
#include "wlan.h"

esp_err_t firmware_annehmen(httpd_req_t *r);

/* Liest, ob diese Firmware noch zur Probe läuft. */
void firmware_starten(void);
bool firmware_auf_probe(void);

/* Regelmäßig aufrufen, `ms` seit dem Start: bestätigt neue Firmware oder holt die alte zurück. */
void firmware_proben(uint32_t ms, const wlan_stand *w);
