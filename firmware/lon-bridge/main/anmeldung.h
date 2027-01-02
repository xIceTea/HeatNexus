/* Anmeldung an der Webseite: Digest mit dem Passwort der Bridge. */
#pragma once
#include "esp_http_server.h"

/* Prüft die Anmeldung und bei ändernden Aufrufen den Kopf, den nur die eigene Seite setzt. Bei false ist
 * schon geantwortet, und `ergebnis` ist der Rückgabewert des Aufrufs. */
bool anmeldung_pruefen(httpd_req_t *r, esp_err_t *ergebnis);
