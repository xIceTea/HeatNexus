/* Ablauf am Bus: Sendeerlaubnis, eine Leseanfrage zur Zeit, Knotensuche.
 * Zeiten sind Millisekunden aus einer umlaufenden 32-Bit-Uhr. */
#pragma once
#include "lon_rahmen.h"

enum {
    LON_KNOTEN = 127,            /* eigene Nummer */
    LON_SUBNETZ = 1,
    LON_DOMAIN = 0x54,
    LON_APDU_MAX = 11,           /* längste erlaubte Anfrage */
    LON_ANTWORT_MAX = LON_RAHMEN_MAX - 10,
    LON_GERAETE_MAX = 64,
    LON_ABSTAND_MS = 250,
    LON_FRIST_MS = 1000,
    LON_VERSUCHE = 2,
    LON_HOEREN_ERST_MS = 600000,
    LON_HOEREN_MS = 60000,
};

typedef enum {
    LON_AUS,        /* am Gerät ausgeschaltet */
    LON_HOERT,      /* hört vor dem Einschalten mit */
    LON_STILL,      /* noch kein gültiger Rahmen gehört */
    LON_SCHNELL,    /* der Bus läuft mit 78 kbit/s, dort hört die Bridge nur zu */
    LON_BELEGT,     /* die eigene Nummer gehört schon einem Gerät */
    LON_STOERUNG,   /* ein Senden endete nicht */
    LON_FREI,
} lon_sender;

typedef enum { LON_GESENDET, LON_LEITUNG_BELEGT, LON_SENDEFEHLER } lon_ausgang;

typedef enum { LON_KEINS, LON_ANTWORT, LON_ZEIT_UM, LON_BESETZT, LON_GESPERRT, LON_VERBOTEN, LON_SUCHE_FERTIG } lon_ergebnis;

typedef struct {
    uint8_t neuron[6], programm[8];
    uint8_t knoten;
    bool stumm;                  /* antwortet in dieser Suche nicht mehr */
} lon_geraet;

typedef struct {
    uint32_t rahmen, pruefsumme, gestoert, gesendet, fristen;
    uint32_t andere_rate, ohne_echo, belegt_ms;
} lon_zaehler;

typedef struct {
    /* Sendeerlaubnis */
    bool ein, bewaehrt, frei, belegt, stoerung, gehoert;
    uint32_t hoeren_seit;
    /* Empfänge mit 78 kbit/s seit dem letzten Rahmen mit 39: mit richtiger Prüfsumme und alle */
    uint8_t schnelle, verdacht;
    /* Laufender Auftrag */
    enum { RUHT, SENDEN, UNTERWEGS, WARTEN } stand;
    enum { FRAGE, SCHREIBEN, SUCHE_AN, SUCHE_FRAGE, SUCHE_STUMM, SUCHE_AUS } auftrag;
    uint8_t rahmen[LON_RAHMEN_MAX], apdu[LON_APDU_MAX];
    size_t laenge, apdu_n;
    uint8_t ziel, versuch;
    uint32_t zuletzt;
    bool je_gesendet;
    bool echo;                   /* das eigene Senden kam zurück */
    uint8_t ohne_echo;           /* so oft in Folge nicht */
    bool echo_kaputt;            /* es kam verändert oder unlesbar zurück */
    uint8_t kaputte;             /* so oft in Folge, ohne dass ein Gerät geantwortet hat */
    bool hoert_sich_nicht;       /* Baustein, der beim Senden nicht empfängt; nach bus_beginnen setzen */
    /* Transaktionsnummern: zuletzt vergebene und je Ziel die letzte, Platz 0 ist der Rundruf. */
    uint8_t lauf, lauf_je_ziel[128];
    bool lauf_begonnen;
    /* Knotensuche */
    lon_geraet geraete[LON_GERAETE_MAX];
    size_t geraete_n, geraet;
    unsigned leere_runden;
    bool neues;
    /* Die Suche vorzeitig beenden: danach ausschalten oder nur ruhen */
    bool danach_aus, haelt;
    uint32_t suche_seit;
    /* Ergebnis der letzten Anfrage */
    uint8_t antwort[LON_ANTWORT_MAX];
    size_t antwort_n;
    lon_zaehler zaehler;
} lon_bus;

void bus_beginnen(lon_bus *b, uint32_t jetzt, bool ein, bool bewaehrt, bool belegt, bool stoerung);

/* Schalter am Gerät. Einschalten löscht eine Sperre und beginnt neu mitzuhören. Ausschalten während
 * der Knotensuche wirkt, sobald die Geräte aus dem Suchzustand geholt sind. */
void bus_schalten(lon_bus *b, uint32_t jetzt, bool ein);

/* Wie bus_schalten, aber ohne Wirkung, solange der Sender gesperrt ist. */
void bus_uebernehmen(lon_bus *b, uint32_t jetzt, bool ein);
lon_sender bus_sender(lon_bus *b, uint32_t jetzt);

/* Vor Neustart und Update: nimmt nichts mehr an; still ist der Bus, sobald bus_ruht es sagt. */
void bus_halten(lon_bus *b, bool halten);
bool bus_ruht(const lon_bus *b);
bool bus_sucht(const lon_bus *b);

/* Letzte Grenze vor dem Senden, unabhängig vom Ablauf: höchstens zehn Rahmen je Sekunde. Die Uhr ist
 * 64 Bit breit, denn ein Irrtum nach ihrem Überlauf sperrte den Sender auf Dauer. */
enum { LON_JE_SEKUNDE = 10 };
typedef struct {
    uint64_t zeit[LON_JE_SEKUNDE];
    size_t n;
} lon_drossel;
bool lon_zu_oft(lon_drossel *d, uint64_t jetzt);

bool lon_nur_lesend(const uint8_t *apdu, size_t n);

/* Der einzige Schreibbefehl: `3/58` Behaglichkeit Korrekturwert eines Heizkreises, -3,0 bis +3,0 K.
 * Er geht wie beim Hersteller als bestätigter Dienst hinaus; die Antwort ist eine Quittung ohne Daten. */
bool lon_schreibt(const uint8_t *apdu, size_t n);

/* Eine Anfrage oder die Knotensuche beginnen; LON_KEINS heißt angenommen.
 * LON_VERBOTEN: weder Leseanfrage noch der erlaubte Schreibbefehl, oder kein Gerät hat diese Nummer. */
lon_ergebnis bus_fragen(lon_bus *b, uint32_t jetzt, uint8_t knoten, const uint8_t *apdu, size_t n);
lon_ergebnis bus_suchen(lon_bus *b, uint32_t jetzt);

/* Den nächsten fälligen Rahmen holen; danach muss bus_gesendet folgen. Sonst 0. */
size_t bus_faellig(lon_bus *b, uint32_t jetzt, uint8_t *rahmen);
lon_ergebnis bus_gesendet(lon_bus *b, uint32_t jetzt, lon_ausgang ausgang);

/* Empfang ohne gültigen Rahmen; zählt und erkennt das eigene, gestörte Echo. `n` ist die Länge aus
 * lon_dekodieren. Folgen drei geprüfte Rahmen mit 78 kbit/s, hört die Bridge wieder nur mit. */
void bus_unlesbar(lon_bus *b, uint32_t jetzt, lon_befund befund, size_t n, bool eigen);
bool bus_schnell(const lon_bus *b);

/* Ein Rahmen mit richtiger Prüfsumme; `eigen` heißt, er kam während des eigenen Sendens. */
lon_ergebnis bus_empfangen(lon_bus *b, uint32_t jetzt, const uint8_t *rahmen, size_t n, bool eigen);

/* Fristen; mindestens alle 50 ms aufrufen. */
lon_ergebnis bus_takt(lon_bus *b, uint32_t jetzt);
