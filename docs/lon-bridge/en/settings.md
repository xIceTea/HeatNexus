---
titel: Settings and backup of the LON bridge
beschreibung: What the LON bridge stores, backup, update and reset.
lonbridge: true
kennung: einstellungen
lang: en
---

# Settings and backup

You open the page of the bridge in HeatNexus under *Settings*, card “LON bridge”.

| What | Where to change it | In the Home Assistant backup |
|---|---|---|
| Wi-Fi of the bridge | Page of the bridge | no |
| Password of the bridge | Page of the bridge, then Home Assistant | yes |
| Transmitter | Page of the bridge | no |
| Names, areas and history of the values | Home Assistant | yes |

## Change the Wi-Fi
{: #change-the-wi-fi}

If the old Wi-Fi is still there, select the new one under “Wi-Fi” on the page of the bridge. If it is already gone, the
bridge opens its own Wi-Fi after three minutes. Enter the new one there, see [Wi-Fi without USB](firmware-and-wi-fi#wi-fi-without-usb).

## Change the password
{: #change-the-password}

The new password applies to the page of the bridge, its own Wi-Fi and HeatNexus. Home
Assistant then reports that the login is no longer correct. Enter the new password there as well.

## Back up and replace the bridge
{: #back-up-and-replace-the-bridge}

“Back up” saves the settings of the bridge in a file. Without passwords, a bridge only takes
over from it whether the transmitter was turned on. With “Include passwords, for a replacement device” ticked, the
Wi-Fi and the password are added, encrypted with the current password of the bridge. Write this password down, because
“Restore” asks for it.

**Replace the bridge:** install the firmware on the new board and load the file there with “Restore”. If the file or its
password is missing, set up the new bridge as you did the first time. Then select *Reconfigure* on the HeatNexus entry in
Home Assistant and enter the address and the password of the new bridge. The entities stay the same.

## Update

If there is a newer firmware, HeatNexus shows it under *Settings*, card “LON bridge”. Download it there and install the
file on the page of the bridge with “Install firmware”. Wi-Fi, password and pairing are kept.

Leave the bridge powered for two minutes afterwards. During this time it checks the new firmware and returns to the
previous one on its own if something is wrong.

## Reset
{: #reset}

“Reset” on the page of the bridge deletes all settings, including Wi-Fi and password. On the ESP32 board you can also hold the BOOT
button for ten seconds. The bridge then has a new password, and you set it up again. HeatNexus then
needs the new password.
