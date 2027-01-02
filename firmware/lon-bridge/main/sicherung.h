/* Einstellungen der Bridge als Datei sichern und wieder einspielen. */
#pragma once
#include <stdbool.h>

#include "cJSON.h"

/* Passwörter stehen nur auf Wunsch in der Datei, verschlüsselt mit dem Passwort der Bridge. NULL, wenn
 * das misslingt. Sonst enthält sie den Namen des WLANs und den Schalter des Senders. */
cJSON *sicherung_erstellen(bool mit_passwoertern);

/* Prüft zuerst alles und schreibt dann; eine ungültige Datei ändert nichts. Gilt ab dem nächsten
 * Start. Sperren und Wartezeiten des Senders stehen nie in der Datei. */
typedef enum { SICHERUNG_GUT, SICHERUNG_UNGUELTIG, SICHERUNG_PASSWORT, SICHERUNG_NICHT_GESPEICHERT } sicherung_befund;
/* passwort: das der gesicherten Bridge; nötig nur, wenn die Datei Passwörter enthält. */
sicherung_befund sicherung_einspielen(const cJSON *j, const char *passwort);
