#include "leuchte.h"

bool leuchte_takt(leuchte *l, uint32_t jetzt, bool verbunden, bool einrichten, bool stoerung)
{
    if (verbunden && !l->verbunden) {
        l->seit = jetzt;
        l->kurz = true;
    }
    l->verbunden = verbunden;
    l->kurz = l->kurz && verbunden && jetzt - l->seit < LEUCHTE_KURZ_MS;
    if (l->kurz) {
        return true;
    }
    if (stoerung) {
        return jetzt / (LEUCHTE_SCHNELL_MS / 2) % 2;
    }
    return einrichten && !verbunden && jetzt / (LEUCHTE_LANGSAM_MS / 2) % 2;
}
