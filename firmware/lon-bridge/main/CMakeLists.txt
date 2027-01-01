if(CONFIG_LON_EMULATOR)
    set(AUSSEN "emulator.c")
else()
    set(AUSSEN "leitung.c" "wlan.c")
endif()
idf_build_get_property(name PROJECT_NAME)
if((CONFIG_LON_EMULATOR OR CONFIG_LON_PRUEFKESSEL OR CONFIG_LON_CORE2) AND name STREQUAL "heatnexus-lon")
    message(FATAL_ERROR "Prüfkessel, Core2 und Emulator nur über LON_ZIEL bauen")
endif()
idf_component_register(
    SRCS "main.c" ${AUSSEN} "vermittlung.c" "einstellungen.c" "server.c" "webseite.c" "diagnose.c"
         "sicherung.c" "namensdienst.c" "pruefkessel.c" "usb.c"
    EMBED_TXTFILES "seite.html" "start.html"
    PRIV_REQUIRES kern esp_driver_rmt esp_driver_gpio esp_driver_uart esp_timer esp_eth esp_wifi esp_netif esp_event nvs_flash
                  esp_http_server app_update esp_app_format bootloader_support mbedtls json esp_system)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror -Wno-unused-parameter
                       -Wno-missing-field-initializers)
