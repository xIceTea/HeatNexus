---
titel: Settings and backup of the LON bridge
beschreibung: What the LON bridge stores, backup, update and reset.
lonbridge: true
kennung: einstellungen
lang: en
---

# Settings and backup

You open the page of the bridge in HeatNexus under *Settings*, card “LON bridge”.

| What | Where to change it | In Home Assistant backups |
|---|---|---|
| Wi-Fi of the bridge | Page of the bridge | no |
| Password of the bridge | Page of the bridge, then Home Assistant | yes |
| Transmitter | Page of the bridge | no |
| Names, areas and history of the values | Home Assistant | yes |

## Change the Wi-Fi
{: #change-the-wi-fi}

If the old Wi-Fi is still there, select the new one under “Wi-Fi” on the page of the bridge. If it is already gone, the
bridge opens its own Wi-Fi after three minutes. Enter the new one there, see [Wi-Fi without USB](firmware-and-wi-fi#wi-fi-without-usb).

If the bridge then stays disconnected in Home Assistant, select *Reconfigure* on the HeatNexus entry there and enter its new
address.

## Change the password
{: #change-the-password}

The new password applies to the page of the bridge, its own Wi-Fi and HeatNexus. Home
Assistant then reports that the login is no longer correct. Enter the new password there as well.

## Back up and replace the bridge
{: #back-up-and-replace-the-bridge}

“Back up” saves the settings of the bridge in a file. Without passwords, a bridge only takes
over from it whether the transmitter was turned on. With “Include passwords” ticked, the
Wi-Fi and the password are added, encrypted with the current password of the bridge. Write this password down, because
“Restore” asks for it.

To replace a bridge:

1. Have the qualified person disconnect the old bridge.
2. [Install the firmware](firmware-and-wi-fi) on the new board, set up the Wi-Fi and sign in on its page.
3. Load the file there with “Restore”. If it contains passwords, the old password applies again afterwards.
4. Have the new bridge [connected](wiring) as you did the first time. If the transmitter of the old one was turned on, the
   new one starts transmitting on its own after listening. Stay there for this reason.
5. In Home Assistant, select *Reconfigure* on the HeatNexus entry and enter the address and password of the new bridge. The
   entities stay the same.

Without a file, skip step 3. The password shown during the installation then applies.

## Update

If there is a newer firmware, HeatNexus shows it under *Settings*, card “LON bridge”. Download it there and install the
file on the page of the bridge under “Firmware” with “Choose file”. Wi-Fi, password and pairing are kept.

Leave the bridge powered for two minutes afterwards. During this time it checks the new firmware and returns to the
previous one on its own if something is wrong.

## Reset
{: #reset}

“Reset” on the page of the bridge deletes all settings, including Wi-Fi and password. On the ESP32 board you
can also hold the BOOT button for ten seconds once the board has been selected. You then set the bridge up again.

The bridge shows the new password only via USB in the installation window. Have the qualified person disconnect it before you
reset it. Afterwards, enter the new password in HeatNexus as well.
