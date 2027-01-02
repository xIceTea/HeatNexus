#include "sicherung.h"

#include <string.h>

#include "einstellungen.h"
#include "esp_app_desc.h"
#include "esp_random.h"
#include "mbedtls/base64.h"
#include "mbedtls/gcm.h"
#include "mbedtls/pkcs5.h"
#include "mbedtls/platform_util.h"
#include "netz.h"
#include "vermittlung.h"

#define ART "heatnexus-lon-sicherung"
enum { FASSUNG = 1, RUNDEN = 10000, SALZ = 16, IV = 12, MARKE = 16 };

/* Feste Länge, damit die Datei nicht verrät, wie lang die Passwörter sind. */
typedef struct {
    char wlan[65], bridge[64];
} geheimnis;

typedef struct {
    uint8_t salz[SALZ], iv[IV], marke[MARKE], daten[sizeof(geheimnis)];
} umschlag;

enum { TEXT_MAX = (sizeof(umschlag) + 2) / 3 * 4 + 1 };

/* Schlüssel aus dem Passwort der Bridge. Der WLAN-Name ist mitgeprüft, niemand kann ihn austauschen. */
static bool verschluesseln(int richtung, const char *passwort, const char *ssid, umschlag *u, geheimnis *g)
{
    uint8_t schluessel[32];
    mbedtls_gcm_context k;
    mbedtls_gcm_init(&k);
    bool gut = mbedtls_pkcs5_pbkdf2_hmac_ext(MBEDTLS_MD_SHA256, (const uint8_t *)passwort, strlen(passwort), u->salz,
                                             SALZ, RUNDEN, sizeof(schluessel), schluessel) == 0 &&
               mbedtls_gcm_setkey(&k, MBEDTLS_CIPHER_ID_AES, schluessel, 256) == 0;
    const uint8_t *name = (const uint8_t *)ssid;
    if (gut && richtung == MBEDTLS_GCM_ENCRYPT) {
        gut = mbedtls_gcm_crypt_and_tag(&k, MBEDTLS_GCM_ENCRYPT, sizeof(*g), u->iv, IV, name, strlen(ssid),
                                        (const uint8_t *)g, u->daten, MARKE, u->marke) == 0;
    } else if (gut) {
        gut = mbedtls_gcm_auth_decrypt(&k, sizeof(*g), u->iv, IV, name, strlen(ssid), u->marke, MARKE, u->daten,
                                       (uint8_t *)g) == 0;
    }
    mbedtls_gcm_free(&k);
    mbedtls_platform_zeroize(schluessel, sizeof(schluessel));
    return gut;
}

static bool geheim_anhaengen(cJSON *j, const char *ssid, const char *schluessel)
{
    geheimnis g = {0};
    umschlag u;
    char text[TEXT_MAX];
    size_t n;
    strlcpy(g.wlan, schluessel, sizeof(g.wlan));
    strlcpy(g.bridge, einstellungen_passwort(), sizeof(g.bridge));
    esp_fill_random(u.salz, SALZ);
    esp_fill_random(u.iv, IV);
    bool gut = verschluesseln(MBEDTLS_GCM_ENCRYPT, g.bridge, ssid, &u, &g) &&
               mbedtls_base64_encode((uint8_t *)text, sizeof(text), &n, (const uint8_t *)&u, sizeof(u)) == 0 &&
               cJSON_AddStringToObject(j, "geheim", text);
    mbedtls_platform_zeroize(&g, sizeof(g));
    return gut;
}

cJSON *sicherung_erstellen(bool mit_passwoertern)
{
    char ssid[33] = "", schluessel[65] = "";
    cJSON *j = cJSON_CreateObject();
    cJSON_AddStringToObject(j, "art", ART);
    cJSON_AddNumberToObject(j, "fassung", FASSUNG);
    cJSON_AddStringToObject(j, "firmware", esp_app_get_description()->version);
    cJSON_AddBoolToObject(j, "sender", einstellungen_sender().ein);
    if (einstellungen_wlan(ssid, schluessel)) {
        cJSON *wlan = cJSON_AddObjectToObject(j, "wlan");
        cJSON_AddStringToObject(wlan, "name", ssid);
    }
    if (mit_passwoertern && !geheim_anhaengen(j, ssid, schluessel)) {
        cJSON_Delete(j);
        return NULL;
    }
    return j;
}

/* Ohne WLAN in der Datei ist das WLAN-Passwort leer und der Name fehlt. */
static sicherung_befund oeffnen(const char *geheim, const char *passwort, const char *ssid, geheimnis *g)
{
    umschlag u;
    size_t n;
    if (!geheim || mbedtls_base64_decode((uint8_t *)&u, sizeof(u), &n, (const uint8_t *)geheim, strlen(geheim)) != 0 ||
        n != sizeof(u)) {
        return SICHERUNG_UNGUELTIG;
    }
    if (!passwort || !einstellungen_passwort_gueltig(passwort) ||
        !verschluesseln(MBEDTLS_GCM_DECRYPT, passwort, ssid ? ssid : "", &u, g)) {
        return SICHERUNG_PASSWORT;
    }
    g->wlan[sizeof(g->wlan) - 1] = g->bridge[sizeof(g->bridge) - 1] = 0;
    bool gut = einstellungen_passwort_gueltig(g->bridge) && (!ssid || netz_daten_gueltig(ssid, g->wlan));
    return gut ? SICHERUNG_GUT : SICHERUNG_UNGUELTIG;
}

sicherung_befund sicherung_einspielen(const cJSON *j, const char *passwort)
{
    const char *art = cJSON_GetStringValue(cJSON_GetObjectItem(j, "art"));
    const cJSON *fassung = cJSON_GetObjectItem(j, "fassung"), *sender = cJSON_GetObjectItem(j, "sender");
    const cJSON *wlan = cJSON_GetObjectItem(j, "wlan"), *geheim = cJSON_GetObjectItem(j, "geheim");
    const char *ssid = cJSON_GetStringValue(cJSON_GetObjectItem(wlan, "name"));
    if (!art || strcmp(art, ART) != 0 || !cJSON_IsNumber(fassung) || fassung->valueint != FASSUNG ||
        (sender && !cJSON_IsBool(sender)) ||
        (wlan && !netz_daten_gueltig(ssid, ""))) {
        return SICHERUNG_UNGUELTIG;
    }
    if (geheim) {
        geheimnis g;
        sicherung_befund b = oeffnen(cJSON_GetStringValue(geheim), passwort, ssid, &g);
        if (b == SICHERUNG_GUT) {
            bool gut = vermittlung_anhalten() && (!ssid || einstellungen_wlan_setzen(ssid, g.wlan)) &&
                       einstellungen_passwort_setzen(g.bridge);
            vermittlung_weiter();
            b = gut ? SICHERUNG_GUT : SICHERUNG_NICHT_GESPEICHERT;
        }
        mbedtls_platform_zeroize(&g, sizeof(g));
        if (b != SICHERUNG_GUT) {
            return b;
        }
    }
    /* Eine Sperre löscht nur, wer den Sender von Hand einschaltet. */
    if (sender) {
        vermittlung_uebernehmen(cJSON_IsTrue(sender));
    }
    return SICHERUNG_GUT;
}
