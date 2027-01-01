/* Kennungen aus mitgeschnittenen Rahmen entfernen, bevor eine Datei die Bridge verlässt. */
#pragma once
#include "lon_rahmen.h"

enum { SCHWAERZEN_FRAGEN = 8 };

/* Gemerkte Anfragen: Manche Antworten nennen nicht, zu welchem Wert sie gehören. */
typedef struct {
    struct {
        uint8_t knoten, frager, lauf;
        bool belegt, geheim;
    } frage[SCHWAERZEN_FRAGEN];
    size_t n;
} lon_schwaerzung;

/* Setzt Seriennummern und MAC-Adresse auf 0. Die Rahmen müssen in ihrer Reihenfolge kommen; eine
 * Antwort ohne bekannte Anfrage verliert ihren Inhalt. Danach stimmt die Prüfsumme nicht mehr. */
void lon_schwaerzen(lon_schwaerzung *s, uint8_t *rahmen, size_t n);
