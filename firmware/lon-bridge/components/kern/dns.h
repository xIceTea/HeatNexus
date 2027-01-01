/* Im eigenen WLAN der Bridge führt jeder Name zu ihr; so öffnet sich die Seite auf dem Handy von selbst. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { DNS_MAX = 512 };

/* Antwort auf eine Anfrage; `adresse` in der Reihenfolge, in der sie gesprochen wird. 0 = schweigen. */
size_t dns_antwort(const uint8_t *frage, size_t n, const uint8_t adresse[4], uint8_t aus[DNS_MAX]);
