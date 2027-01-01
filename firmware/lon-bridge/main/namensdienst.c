#include "namensdienst.h"

#include <assert.h>
#include <string.h>

#include "dns.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"

enum { PORT = 53, PAUSE_MS = 1000 };

static uint32_t s_hier, s_adresse;

static int horchen(void)
{
    struct sockaddr_in ort = {.sin_family = AF_INET, .sin_port = htons(PORT), .sin_addr.s_addr = s_hier};
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd >= 0 && bind(fd, (struct sockaddr *)&ort, sizeof ort) != 0) {
        close(fd);
        fd = -1;
    }
    return fd;
}

static void aufgabe(void *ctx)
{
    static uint8_t frage[DNS_MAX], antwort[DNS_MAX];
    uint8_t adresse[4];
    memcpy(adresse, &s_adresse, sizeof adresse);
    for (int fd = -1;;) {
        struct sockaddr_in wer;
        socklen_t laenge = sizeof wer;
        int n = fd < 0 ? -1 : recvfrom(fd, frage, sizeof frage, 0, (struct sockaddr *)&wer, &laenge);
        if (n < 0) {
            /* Ohne Namensdienst bleibt die Seite über ihre Adresse erreichbar; kein Grund für einen Neustart. */
            if (fd >= 0) {
                close(fd);
                vTaskDelay(pdMS_TO_TICKS(PAUSE_MS));
            }
            fd = horchen();
            if (fd < 0) {
                ESP_LOGW("namensdienst", "Port %d ist nicht frei", PORT);
                vTaskDelay(pdMS_TO_TICKS(PAUSE_MS));
            }
            continue;
        }
        size_t k = dns_antwort(frage, (size_t)n, adresse, antwort);
        if (k) {
            sendto(fd, antwort, k, 0, (struct sockaddr *)&wer, laenge);
        }
    }
}

void namensdienst_starten(const char *hier, const char *adresse)
{
    s_hier = inet_addr(hier);
    s_adresse = inet_addr(adresse);
    assert(xTaskCreatePinnedToCore(aufgabe, "namensdienst", 3072, NULL, 4, NULL, 0) == pdPASS);
}
