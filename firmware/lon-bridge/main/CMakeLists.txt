if(CONFIG_LON_EMULATOR)
    set(AUSSEN "emulator.c")
else()
    set(AUSSEN "leitung.c" "wlan.c")
endif()
idf_build_get_property(name PROJECT_NAME)
if((CONFIG_LON_EMULATOR OR CONFIG_LON_PRUEFKESSEL) AND name STREQUAL "heatnexus-lon")
    message(FATAL_ERROR "Prüfkessel und Emulator nur über LON_ZIEL bauen")
endif()
# Die Webseite entsteht beim Bau aus `seite/`.
set(SEITE "${CMAKE_CURRENT_BINARY_DIR}")
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    idf_build_get_property(python PYTHON)
    file(GLOB_RECURSE QUELLEN CONFIGURE_DEPENDS "${COMPONENT_DIR}/../seite/*.*")
    list(FILTER QUELLEN EXCLUDE REGEX "__pycache__")
    add_custom_command(OUTPUT "${SEITE}/seite.html.gz" "${SEITE}/start.html" "${SEITE}/anmelden.html"
        COMMAND ${python} "${COMPONENT_DIR}/../seite/bauen.py" "${SEITE}"
        DEPENDS ${QUELLEN} VERBATIM)
endif()
idf_component_register(
    SRCS "main.c" ${AUSSEN} "boardwahl.c" "vermittlung.c" "einstellungen.c" "server.c" "webseite.c" "anmeldung.c"
         "antwort.c" "zustand.c" "firmware.c" "diagnose.c" "sicherung.c" "namensdienst.c" "pruefkessel.c" "usb.c"
    EMBED_FILES "${SEITE}/seite.html.gz"
    EMBED_TXTFILES "${SEITE}/start.html" "${SEITE}/anmelden.html"
    PRIV_REQUIRES kern esp_driver_rmt esp_driver_gpio esp_driver_i2c esp_driver_uart esp_timer esp_eth esp_wifi esp_netif esp_event nvs_flash
                  esp_http_server app_update esp_app_format bootloader_support mbedtls json esp_system)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror -Wno-unused-parameter
                       -Wno-missing-field-initializers)
