---
titel: Settings and backup of the LON bridge
beschreibung: What the LON bridge stores, backup, update and reset.
lonbridge: true
kennung: einstellungen
sprache: en
---

# Settings and backup

You open the bridge page in HeatNexus under *Settings*, card “LON bridge”. Sign in with the bridge password. If you
no longer know it, see [Forgotten password](firmware-and-wi-fi#forgotten-password).

| What | Where to change it | In Home Assistant backups |
|---|---|---|
| Wi-Fi of the bridge | Page of the bridge | no |
| Password of the bridge | Page of the bridge, then Home Assistant | yes |
| Transmitter | Page of the bridge | no |
| Names, areas and history of the values | Home Assistant | yes |

## Change the Wi-Fi
{: #change-the-wi-fi}

If the new router uses the same Wi-Fi name and password, the bridge usually connects on its own.

If the old Wi-Fi is still there, select the new one under “Wi-Fi” on the bridge page. If it is already gone, the
bridge opens its own Wi-Fi after three minutes. Enter the new one there, see [Wi-Fi without
USB](firmware-and-wi-fi#wi-fi-without-usb).

If HeatNexus then shows “Not reachable”, the bridge probably has a new address. Your router lists it under the name of the
bridge. Enter it in HeatNexus under *Settings*: the card “LON bridge” has “Change address or password” for this.

Create a new [backup](#back-up-and-replace-the-bridge) afterwards, because the old one contains the old Wi-Fi.

## Change the password
{: #change-the-password}

The new password applies to the bridge page, the bridge’s own Wi-Fi and HeatNexus. The bridge then restarts and listens for
one minute. Home Assistant reports that the login is no longer correct. After that minute, enter the new password in Home
Assistant. The transmitter must be turned on for this.

An older backup can still only be opened with the old password. Create a new one for this reason.

## Back up and replace the bridge
{: #back-up-and-replace-the-bridge}

“Download backup” saves the settings of the bridge in a file. Leave “Include passwords in the backup” ticked: the Wi-Fi and
the password are then included. The passwords are encrypted with the current bridge password. Write it down, because
the bridge asks for it when you restore the backup.

If you untick it, the backup only restores whether the transmitter was on. The name of your Wi-Fi is always readable in the file.

To replace a bridge:

1. [Wire the new board](bridge). The socket for the LON cable must have the same pin assignment as on the old bridge, so
   measure it. [Install the firmware](firmware-and-wi-fi), set up the Wi-Fi, sign in on its page and select the
   board if it asks. Leave the USB cable connected to the computer for now.
2. Open “Settings and backup” there and load the file with “Restore backup”. If it contains passwords, the Wi-Fi and password
   from the file apply afterwards. If you have changed your Wi-Fi since then, skip this step.
   Then wait half a minute and unplug the USB cable from the computer.
3. Unplug the power supply and the LON cable of the old bridge. Plug the LON cable and then the power supply into the new one.
   If the transmitter was on when you made the backup, the new one listens for ten minutes and then transmits on its own.
4. Wait until the transmitter is running. Leave the old bridge unpowered. In Home Assistant, the new one is then listed as
   “LON-Bridge” among the discovered devices under *Settings → Devices & services*. Click *Add* and enter its password. HeatNexus
   recognises the boiler and switches the existing system over. Devices, entities and history are kept.
   If your router gave the new bridge the address of the old one, it is not listed among the discovered devices. HeatNexus
   then connects on its own or asks for its password.

Without step 2, the password shown during the installation applies and the transmitter is off. Once the bridge is connected,
turn it on [as you did the first time](wiring#turn-the-transmitter-on).

## Update

If there is a newer firmware, HeatNexus shows it under *Settings*, card “LON bridge”. Download it there and install the file
on the bridge page under “Firmware” with “Choose file”. Confirm with “Replace”. Wi-Fi, password and the transmitter setting
are kept. If the transmitter was turned on, the bridge listens for one minute and then resumes transmitting on its own, as
it does after a power failure.

Leave the bridge powered afterwards until HeatNexus shows “Connected” again, and for at least two minutes. During this
time it checks the new firmware, HeatNexus shows “Not reachable” for a while, and restart, new password, restore and reset
are blocked. If the new firmware crashes, or if after ten minutes the bridge can be reached neither on
your home network nor through its own Wi-Fi, the previous firmware starts again on its own.

## Reset
{: #reset}

“Reset” on the bridge page deletes all settings, including Wi-Fi and password. The page then shows the new password
once. Write it down immediately. The bridge opens its [own Wi-Fi](firmware-and-wi-fi#wi-fi-without-usb), which you use to set it
up again. Then select the board. The transmitter is off.
Turn it on [as you did the first time](wiring#turn-the-transmitter-on), then enter the new password in HeatNexus.

If you can no longer open the page, use the BOOT button on the ESP32 board: hold it for ten seconds once the board has been
selected. Only the installation window then shows the new password, see [Forgotten
password](firmware-and-wi-fi#forgotten-password).

## Remove the bridge
{: #remove-the-bridge}

1. Turn the transmitter off on the bridge page and unplug its power supply.
2. Unplug the LON cable. If you also want to remove the wires from the terminals, take the boiler out of
   operation first and disconnect every supply, see [Connect the bridge](wiring#connect), steps 1 and 2.
3. In Home Assistant, remove the bridge from HeatNexus under *Configure → Remove controller*. If it is the only
   controller, delete the HeatNexus entry. Its devices and entities disappear with it.
