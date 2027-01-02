/* Zugang der Tests zum Kern der LON-Bridge: ein Zustand auf dem Heap, Felder über Funktionen. */
#include <stdlib.h>

#include "digest.h"
#include "dns.h"
#include "improv.h"
#include "board.h"
#include "leuchte.h"
#include "lon_protokoll.h"
#include "lon_schwaerzen.h"
#include "netz.h"

#ifdef _WIN32
#define OFFEN __declspec(dllexport)
#else
#define OFFEN
#endif

typedef void (*schreiben_f)(void *, int, const char *);
typedef void (*trennen_f)(void *, int);
typedef void (*ausweis_f)(void *, const uint8_t *, uint8_t *);

OFFEN lon_protokoll *t_neu(schreiben_f s, trennen_f t, ausweis_f a)
{
    lon_protokoll *p = malloc(sizeof *p);
    lon_umgebung u = {.schreiben = s, .trennen = t, .ausweis = a};
    protokoll_beginnen(p, &u, "0.1.0");
    return p;
}
OFFEN void t_frei(lon_protokoll *p) { free(p); }
OFFEN void t_beginnen(lon_protokoll *p, uint32_t j, bool ein, bool bewaehrt, bool belegt, bool stoerung)
{
    bus_beginnen(&p->bus, j, ein, bewaehrt, belegt, stoerung);
}
OFFEN void t_hoert_sich_nicht(lon_protokoll *p) { p->bus.hoert_sich_nicht = true; }
OFFEN void t_uebernehmen(lon_protokoll *p, uint32_t j, bool ein) { bus_uebernehmen(&p->bus, j, ein); }
OFFEN void t_schalten(lon_protokoll *p, uint32_t j, bool ein) { bus_schalten(&p->bus, j, ein); }
OFFEN void t_halten(lon_protokoll *p, bool h) { bus_halten(&p->bus, h); }
OFFEN bool t_ruht(lon_protokoll *p) { return bus_ruht(&p->bus); }
OFFEN lon_drossel *t_drossel(void) { return calloc(1, sizeof(lon_drossel)); }
OFFEN bool t_zu_oft(lon_drossel *d, uint64_t j) { return lon_zu_oft(d, j); }
OFFEN int t_sender(lon_protokoll *p, uint32_t j) { return bus_sender(&p->bus, j); }
OFFEN int t_fragen(lon_protokoll *p, uint32_t j, uint8_t k, const uint8_t *a, size_t n)
{
    return bus_fragen(&p->bus, j, k, a, n);
}
OFFEN int t_suchen(lon_protokoll *p, uint32_t j) { return bus_suchen(&p->bus, j); }
OFFEN size_t t_faellig(lon_protokoll *p, uint32_t j, uint8_t *r) { return bus_faellig(&p->bus, j, r); }
OFFEN int t_gesendet(lon_protokoll *p, uint32_t j, int a) { return bus_gesendet(&p->bus, j, (lon_ausgang)a); }
OFFEN int t_empfangen(lon_protokoll *p, uint32_t j, const uint8_t *r, size_t n, bool eigen)
{
    return bus_empfangen(&p->bus, j, r, n, eigen);
}
OFFEN int t_takt(lon_protokoll *p, uint32_t j) { return bus_takt(&p->bus, j); }
OFFEN size_t t_antwort(lon_protokoll *p, uint8_t *aus)
{
    for (size_t i = 0; i < p->bus.antwort_n; i++) {
        aus[i] = p->bus.antwort[i];
    }
    return p->bus.antwort_n;
}
OFFEN size_t t_geraete(lon_protokoll *p) { return p->bus.geraete_n; }
OFFEN int t_geraet(lon_protokoll *p, size_t i) { return p->bus.geraete[i].knoten; }
OFFEN unsigned t_gestoert(lon_protokoll *p) { return p->bus.zaehler.gestoert; }
OFFEN void t_offen(lon_protokoll *p, int l, uint32_t j, const uint8_t *z) { protokoll_offen(p, l, j, z); }
OFFEN void t_leitungen(lon_protokoll *p, uint32_t j) { protokoll_takt(p, j); }
OFFEN void t_zu(lon_protokoll *p, int l) { protokoll_zu(p, l); }
OFFEN void t_daten(lon_protokoll *p, int l, uint32_t j, const char *d, size_t n) { protokoll_daten(p, l, j, d, n); }
OFFEN void t_ergebnis(lon_protokoll *p, uint32_t j, int e) { protokoll_ergebnis(p, j, (lon_ergebnis)e); }
OFFEN void t_unlesbar(lon_protokoll *p, uint32_t j, int b, size_t n, bool eigen)
{
    bus_unlesbar(&p->bus, j, (lon_befund)b, n, eigen);
}
OFFEN netz *t_netz(uint32_t j, bool eingerichtet)
{
    netz *n = malloc(sizeof *n);
    netz_beginnen(n, j, eingerichtet);
    return n;
}
OFFEN void t_netz_frei(netz *n) { free(n); }
OFFEN void t_netz_adresse(netz *n) { netz_adresse(n); }
OFFEN void t_netz_ohne(netz *n, uint32_t j) { netz_ohne_adresse(n, j); }
OFFEN void t_netz_getrennt(netz *n, uint32_t j, int grund) { netz_getrennt(n, j, (netz_grund)grund); }
OFFEN void t_netz_angemeldet(netz *n) { netz_angemeldet(n); }
OFFEN bool t_netz_gueltig(const char *ssid, const char *passwort) { return netz_daten_gueltig(ssid, passwort); }
OFFEN bool t_netz_probieren(netz *n, uint32_t j) { return netz_probieren(n, j); }
OFFEN int t_netz_probe(netz *n) { return n->probe; }
OFFEN int t_netz_probe_grund(netz *n) { return n->probe_grund; }
OFFEN int t_netz_warum(netz *n) { return netz_warum(n); }
OFFEN unsigned t_netz_abbrueche(netz *n) { return n->abbrueche; }
OFFEN lon_schwaerzung *t_schwaerzung(void) { return calloc(1, sizeof(lon_schwaerzung)); }
OFFEN void t_schwaerzen(lon_schwaerzung *s, uint8_t *r, size_t n) { lon_schwaerzen(s, r, n); }
OFFEN size_t t_dns(const uint8_t *f, size_t n, const uint8_t *adresse, uint8_t *aus) { return dns_antwort(f, n, adresse, aus); }
OFFEN improv *t_improv(void) { return calloc(1, sizeof(improv)); }
OFFEN int t_improv_lesen(improv *i, uint8_t byte, improv_auftrag *a) { return improv_lesen(i, byte, a); }
OFFEN void t_improv_pause(improv *i) { improv_pause(i); }
OFFEN size_t t_improv_paket(uint8_t *aus, int art, const uint8_t *d, size_t n) { return improv_paket(aus, art, d, n); }
OFFEN size_t t_improv_ergebnis(uint8_t *aus, uint8_t befehl, const char *const *texte, size_t n)
{
    return improv_ergebnis(aus, befehl, texte, n);
}
OFFEN int t_board_erkennen(int baustein, bool touch) { return board_erkennen(baustein, touch); }
OFFEN bool t_board_moeglich(int nr, int baustein) { return board_moeglich((board_nr)nr, baustein); }
OFFEN int t_board_suchen(const char *kennung) { return board_suchen(kennung); }
OFFEN bool t_board_sendet_wieder(int nr, bool ein) { return board_sendet_wieder((board_nr)nr, ein); }
OFFEN const char *t_board_name(int nr)
{
    const board_profil *b = board_profil_von((board_nr)nr);
    return b ? b->name : NULL;
}
OFFEN leuchte *t_leuchte(void) { return calloc(1, sizeof(leuchte)); }
OFFEN bool t_leuchte_takt(leuchte *l, uint32_t j, bool verbunden, bool einrichten, bool stoerung)
{
    return leuchte_takt(l, j, verbunden, einrichten, stoerung);
}
OFFEN void t_freigeben(void *p) { free(p); }
OFFEN int t_netz_takt(netz *n, uint32_t j, bool gelungen)
{
    netz_tat t = netz_faellig(n, j);
    if (t != NETZ_NICHTS) {
        netz_getan(n, j, t, gelungen);
    }
    return t;
}
OFFEN void t_mitlesen(lon_protokoll *p, uint32_t j, const uint8_t *r, size_t n) { protokoll_mitlesen(p, j, r, n); }
OFFEN digest_merker *t_merker(void) { return calloc(1, sizeof(digest_merker)); }
OFFEN void t_ausgeben(digest_merker *m, const char *z) { digest_ausgeben(m, z); }
OFFEN int t_digest(digest_merker *m, digest_md5 h, const char *k, const char *a, const char *u, const char *n,
                   const char *b, const char *p)
{
    return digest_pruefen(m, h, k, a, u, n, b, p);
}
OFFEN size_t t_kodieren(const uint8_t *r, size_t n, uint16_t *p, size_t max) { return lon_kodieren(r, n, p, max); }
OFFEN int t_dekodieren(const uint16_t *p, size_t k, uint8_t *r, size_t *n) { return lon_dekodieren(p, k, r, n); }
