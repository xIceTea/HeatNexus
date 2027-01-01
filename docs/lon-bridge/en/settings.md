---
titel: Settings and backup of the LON bridge
beschreibung: What the LON bridge stores, backup, update and reset.
lonbridge: true
kennung: einstellungen
lang: en
---

# Settings and backup

The bridge only stores what it needs itself.

| What | Page of the bridge | HeatNexus | Home Assistant backup |
|---|---|---|---|
| Wi-Fi | change | – | – |
| Password of the bridge | change | stored | included |
| Transmitter | turn on and off | – | – |
| Firmware | install | download | – |
| Names, areas and history of the values | – | change | included |
| File for troubleshooting | “Download diagnostics” | “Download diagnostics” on the entry | – |

You open the page of the bridge in HeatNexus under *Settings*, card “LON bridge”.

### Change the password

The new password applies to the page of the bridge, its own Wi-Fi and HeatNexus. Home
Assistant then reports that the login is no longer correct. Enter the new password there as well.

### Back up and restore

“Back up” saves the settings of the bridge in a file. Without passwords, a bridge only takes
over from it whether the transmitter was turned on. With “Include passwords, for a replacement device” ticked, the
Wi-Fi and the password are added, encrypted with the current password of the bridge. Write this password down, because
“Restore” asks for it.

If the file or its password is missing, set up the replacement bridge from scratch and pair it again. The entities in
Home Assistant stay the same.

## Update

If there is a newer firmware, HeatNexus shows it under *Settings*, card “LON bridge”. Download it there and install the
file on the page of the bridge with “Install firmware”. Wi-Fi, password and pairing are kept.

Leave the bridge powered for two minutes afterwards. During this time it checks the new firmware and returns to the
previous one on its own if something is wrong.

## Reset

“Reset” on the page of the bridge deletes all settings, including Wi-Fi and password. On the ESP32 board you can also hold the BOOT
button for ten seconds. The bridge then has a new password, and you set it up again. HeatNexus then
needs the new password.
