#include "anmeldung.h"

#include <stdio.h>
#include <string.h>

#include "digest.h"
#include "einstellungen.h"
#include "esp_random.h"
#include "esp_rom_md5.h"

#define BENUTZER "admin"
#define BEREICH "HeatNexus LON-Bridge"
#define EIGEN "X-HeatNexus"

enum { KOPF_MAX = 700, RUMPF_KLEIN = 1024 };

static digest_merker s_merker;

static void md5(const char *text, char hex[33])
{
    md5_context_t c;
    uint8_t aus[16];
    esp_rom_md5_init(&c);
    esp_rom_md5_update(&c, text, strlen(text));
    esp_rom_md5_final(aus, &c);
    for (int i = 0; i < 16; i++) {
        snprintf(hex + 2 * i, 3, "%02x", aus[i]);
    }
}

/* Die eigene Seite fragt selbst nach dem Passwort. Beim Namen „Digest“ käme ihr der Browser mit seinem Fenster zuvor. */
static bool von_der_seite(httpd_req_t *r)
{
    char wert[8];
    return httpd_req_get_hdr_value_str(r, EIGEN, wert, sizeof wert) == ESP_OK && strcmp(wert, "seite") == 0;
}

/* Schließt die Bridge mit ungelesenem Rumpf, geht die Antwort womöglich verloren und niemand fragt neu an. */
static void rumpf_verwerfen(httpd_req_t *r)
{
    char weg[128];
    size_t rest = r->content_len <= RUMPF_KLEIN ? r->content_len : 0;
    while (rest) {
        int n = httpd_req_recv(r, weg, rest < sizeof weg ? rest : sizeof weg);
        if (n <= 0) {
            return;
        }
        rest -= (size_t)n;
    }
}

static esp_err_t abweisen(httpd_req_t *r, bool alt)
{
    char zufall[DIGEST_ZUFALL], kopf[160];
    snprintf(zufall, sizeof zufall, "%08lx%08lx%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random(),
             (unsigned long)esp_random(), (unsigned long)esp_random());
    digest_ausgeben(&s_merker, zufall);
    rumpf_verwerfen(r);
    snprintf(kopf, sizeof kopf, "%s realm=\"" BEREICH "\", qop=\"auth\", algorithm=MD5, nonce=\"%s\"%s",
             von_der_seite(r) ? "HeatNexus" : "Digest", zufall, alt ? ", stale=true" : "");
    httpd_resp_set_status(r, "401 Unauthorized");
    httpd_resp_set_hdr(r, "WWW-Authenticate", kopf);
    /* Ein nicht gelesener Rumpf stünde sonst vor der nächsten Anfrage. */
    httpd_resp_set_hdr(r, "Connection", "close");
    httpd_resp_set_type(r, "text/plain; charset=utf-8");
    httpd_resp_sendstr(r, "Anmeldung nötig");
    return r->content_len ? ESP_FAIL : ESP_OK;
}

bool anmeldung_pruefen(httpd_req_t *r, esp_err_t *ergebnis)
{
    static char kopf[KOPF_MAX];
    digest_befund b = DIGEST_FALSCH;
    char eigen[8];
    if (httpd_req_get_hdr_value_str(r, "Authorization", kopf, sizeof kopf) == ESP_OK) {
        b = digest_pruefen(&s_merker, md5, kopf, r->method == HTTP_POST ? "POST" : "GET", r->uri, BENUTZER, BEREICH,
                           einstellungen_passwort());
    }
    if (b != DIGEST_GUT) {
        *ergebnis = abweisen(r, b == DIGEST_ALT);
        return false;
    }
    if (r->method == HTTP_POST && httpd_req_get_hdr_value_str(r, EIGEN, eigen, sizeof eigen) != ESP_OK) {
        httpd_resp_send_err(r, HTTPD_403_FORBIDDEN, "X-HeatNexus fehlt");
        *ergebnis = ESP_FAIL;
        return false;
    }
    httpd_resp_set_hdr(r, "Cache-Control", "no-store");
    return true;
}
