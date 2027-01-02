#include "netz.h"

#include <ctype.h>
#include <string.h>

bool netz_daten_gueltig(const char *ssid, const char *passwort)
{
    size_t a = ssid ? strlen(ssid) : 0, b = passwort ? strlen(passwort) : 99;
    /* 64 Zeichen sind kein Passwort mehr, sondern der fertige Schlüssel in Hex. */
    for (size_t i = 0; b == 64 && i < b; i++) {
        if (!isxdigit((unsigned char)passwort[i])) {
            return false;
        }
    }
    return a >= 1 && a <= 32 && (b == 0 || (b >= 8 && b <= 64));
}

void netz_beginnen(netz *n, uint32_t jetzt, bool eingerichtet)
{
    *n = (netz){.eingerichtet = eingerichtet, .ohne_seit = jetzt, .versuch = jetzt - NETZ_NEU_SELTEN_MS};
}

bool netz_probieren(netz *n, uint32_t jetzt)
{
    if (n->schritt != PROBE_RUHT) {
        return false;
    }
    n->schritt = PROBE_WECHSELT;
    n->probe = NETZ_PROBIERT;
    n->probe_grund = NETZ_OHNE_GRUND;
    n->probe_seit = jetzt;
    return true;
}

void netz_angemeldet(netz *n) { n->angemeldet = true; }

void netz_adresse(netz *n)
{
    if (n->schritt == PROBE_LAEUFT && n->versucht) {
        n->schritt = PROBE_SICHERT;
    }
    n->verbunden = n->angemeldet = true;
    n->versucht = false;
    n->grund = NETZ_OHNE_GRUND;
}

void netz_ohne_adresse(netz *n, uint32_t jetzt)
{
    if (n->verbunden) {
        n->verbunden = false;
        n->ohne_seit = n->versuch = jetzt;
        n->abbrueche++;
    }
}

static void getrennt(netz *n, uint32_t jetzt)
{
    if (n->verbunden) {
        n->verbunden = false;
        n->ohne_seit = jetzt;
    }
    n->angemeldet = n->versucht = false;
}

void netz_getrennt(netz *n, uint32_t jetzt, netz_grund grund)
{
    if (grund == NETZ_SELBST) {
        /* Auch ein Router meldet beim Ausschalten diesen Grund. */
        if (n->schritt == PROBE_RUHT) {
            netz_ohne_adresse(n, jetzt);
        }
        getrennt(n, jetzt);
        return;
    }
    /* Vor der ersten Anmeldung mit neuen Daten gehört die Meldung noch zum alten Netz. */
    if (n->schritt == PROBE_LAEUFT && n->versucht) {
        n->gescheitert++;
        n->probe_grund = grund;
    }
    netz_ohne_adresse(n, jetzt);
    getrennt(n, jetzt);
    n->versuch = jetzt;
    n->grund = grund;
}

netz_grund netz_warum(const netz *n)
{
    return n->verbunden ? NETZ_OHNE_GRUND : n->angemeldet ? NETZ_KEINE_ADRESSE : n->grund;
}

static netz_tat probe_faellig(netz *n, uint32_t jetzt)
{
    switch (n->schritt) {
    case PROBE_WECHSELT:
        if (jetzt - n->probe_seit >= NETZ_PROBE_MS) {
            /* Der Treiber nimmt die Daten nicht an. */
            n->probe_grund = NETZ_ABGELEHNT;
            n->schritt = PROBE_ZURUECK;
            return NETZ_ZURUECK;
        }
        return jetzt - n->probe_seit >= NETZ_PROBE_AB_MS ? NETZ_WECHSELN : NETZ_NICHTS;
    case PROBE_SICHERT: return NETZ_SICHERN;
    case PROBE_ZURUECK: return NETZ_ZURUECK;
    default: break;
    }
    if (n->gescheitert < NETZ_PROBEN && jetzt - n->probe_seit < NETZ_PROBE_MS) {
        return !n->versucht && jetzt - n->versuch >= NETZ_PROBE_NEU_MS ? NETZ_ANMELDEN : NETZ_NICHTS;
    }
    if (n->angemeldet) {
        n->probe_grund = NETZ_KEINE_ADRESSE;
    } else if (n->probe_grund == NETZ_OHNE_GRUND) {
        n->probe_grund = NETZ_ABGELEHNT;
    }
    n->schritt = PROBE_ZURUECK;
    return NETZ_ZURUECK;
}

netz_tat netz_faellig(netz *n, uint32_t jetzt)
{
    if (!n->eigenes && !n->verbunden && (!n->eingerichtet || jetzt - n->ohne_seit >= NETZ_OHNE_MS)) {
        return NETZ_OEFFNEN;
    }
    if (n->schritt != PROBE_RUHT) {
        return probe_faellig(n, jetzt);
    }
    if (n->verbunden) {
        n->noch_offen = n->noch_offen && jetzt - n->offen_seit < NETZ_NOCH_MS;
        return n->eigenes && !n->noch_offen ? NETZ_SCHLIESSEN : NETZ_NICHTS;
    }
    if (n->versucht || n->angemeldet) {
        return jetzt - n->versuch >= NETZ_WARTEN_MS ? NETZ_TRENNEN : NETZ_NICHTS;
    }
    /* Jeder Versuch wechselt den Kanal und würfe Geräte aus dem eigenen Netz. */
    uint32_t abstand = n->eigenes ? NETZ_NEU_SELTEN_MS : NETZ_NEU_MS;
    return n->eingerichtet && jetzt - n->versuch >= abstand ? NETZ_ANMELDEN : NETZ_NICHTS;
}

static void probe_getan(netz *n, uint32_t jetzt, netz_tat tat, bool gelungen)
{
    if (tat == NETZ_SICHERN) {
        if (!gelungen) {
            n->probe_grund = NETZ_SPEICHER;
            n->schritt = PROBE_ZURUECK;
            return;
        }
        n->eingerichtet = n->noch_offen = true;
        n->offen_seit = jetzt;
        n->probe = NETZ_GELUNGEN;
        n->schritt = PROBE_RUHT;
        return;
    }
    if (!gelungen) {
        return; /* Der Treiber lehnt ab, solange er sucht oder sich anmeldet; der nächste Takt versucht es wieder. */
    }
    getrennt(n, jetzt);
    if (tat == NETZ_WECHSELN) {
        n->schritt = PROBE_LAEUFT;
        n->gescheitert = 0;
        n->probe_seit = n->versuch = jetzt;
    } else {
        n->schritt = PROBE_RUHT;
        n->probe = NETZ_GESCHEITERT;
        n->grund = NETZ_OHNE_GRUND;
        n->versuch = jetzt - NETZ_NEU_SELTEN_MS;
    }
}

void netz_getan(netz *n, uint32_t jetzt, netz_tat tat, bool gelungen)
{
    switch (tat) {
    case NETZ_NICHTS:
        break;
    case NETZ_ANMELDEN:
        /* Auch eine abgelehnte Anmeldung wird wiederholt; ihr folgt keine Meldung. */
        n->versucht = gelungen;
        n->versuch = jetzt;
        break;
    case NETZ_TRENNEN:
        getrennt(n, jetzt);
        n->versuch = jetzt;
        break;
    case NETZ_OEFFNEN:
    case NETZ_SCHLIESSEN:
        if (gelungen) {
            n->eigenes = tat == NETZ_OEFFNEN;
        }
        break;
    default:
        probe_getan(n, jetzt, tat, gelungen);
    }
}
