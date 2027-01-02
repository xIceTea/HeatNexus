/* Anmeldung der Webseite: HTTP Digest (RFC 7616, qop=auth). Ohne Hardware. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { DIGEST_ZUFALL = 40, DIGEST_MERKEN = 8 };

/* MD5 als 32 Hexzeichen mit Nullzeichen; Browser kennen kein anderes Verfahren überall. */
typedef void (*digest_md5)(const char *text, char hex[33]);

typedef struct {
    struct {
        char zufall[DIGEST_ZUFALL];
        uint32_t benutzt;        /* höchster Zähler, kleinere gelten nicht mehr */
    } ausgegeben[DIGEST_MERKEN];
    unsigned naechster;
} digest_merker;

typedef enum { DIGEST_GUT, DIGEST_FALSCH, DIGEST_ALT } digest_befund;

/* Einen neuen Zufallswert (32 Hexzeichen) ausgeben; der älteste verfällt. */
void digest_ausgeben(digest_merker *m, const char *zufall);

/* `kopf` ist der Wert von „Authorization“. DIGEST_ALT: Passwort stimmt, Zufallswert ist verbraucht. */
digest_befund digest_pruefen(digest_merker *m, digest_md5 md5, const char *kopf, const char *methode,
                             const char *uri, const char *name, const char *bereich, const char *passwort);
