#include "netz.h"

void netz_beginnen(netz *n, uint32_t jetzt, bool eingerichtet)
{
    *n = (netz){.eingerichtet = eingerichtet, .ohne_seit = jetzt, .versuch = jetzt - NETZ_NEU_SELTEN_MS};
}

void netz_adresse(netz *n)
{
    n->verbunden = true;
    n->versucht = false;
}

void netz_ohne_adresse(netz *n, uint32_t jetzt)
{
    if (n->verbunden) {
        n->verbunden = false;
        n->ohne_seit = jetzt;
    }
}

void netz_getrennt(netz *n, uint32_t jetzt)
{
    netz_ohne_adresse(n, jetzt);
    n->versucht = false;
    n->versuch = jetzt;
}

netz_tat netz_faellig(const netz *n, uint32_t jetzt)
{
    if (n->verbunden) {
        return n->eigenes ? NETZ_SCHLIESSEN : NETZ_NICHTS;
    }
    if (!n->eigenes && (!n->eingerichtet || jetzt - n->ohne_seit >= NETZ_OHNE_MS)) {
        return NETZ_OEFFNEN;
    }
    /* Jeder Versuch wechselt den Kanal und würfe Geräte aus dem eigenen Netz. */
    uint32_t abstand = n->eigenes ? NETZ_NEU_SELTEN_MS : NETZ_NEU_MS;
    return n->eingerichtet && !n->versucht && jetzt - n->versuch >= abstand ? NETZ_ANMELDEN : NETZ_NICHTS;
}

void netz_getan(netz *n, uint32_t jetzt, netz_tat tat, bool gelungen)
{
    if (tat == NETZ_ANMELDEN) {
        /* Auch eine abgelehnte Anmeldung wird wiederholt; ihr folgt keine Meldung. */
        n->versucht = gelungen;
        n->versuch = jetzt;
    } else if (gelungen) {
        n->eigenes = tat == NETZ_OEFFNEN;
    }
}
