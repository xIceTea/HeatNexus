/* Kleiner Namensdienst im eigenen WLAN: Jeder Name führt zur Bridge, so öffnet das Handy ihre Seite selbst. */
#pragma once

/* Antwortet nur auf Anfragen an `hier`; jede Antwort nennt `adresse`. */
void namensdienst_starten(const char *hier, const char *adresse);
