---
titel: Troubleshooting for the LON bridge
beschreibung: Help with installation, Wi-Fi, the LON bus and Home Assistant.
lonbridge: true
kennung: fehlersuche
sprache: en
---

# Troubleshooting

> **Does the heating system report a fault?** Unplug the power supply of the bridge. If an M5Stack Core2 keeps running on its
> battery, hold its left button until it turns off. Then follow the operating manual of
> the boiler. Do not cut its power while it is burning. If the fault remains, the qualified person has to take the bridge
> off the bus.

## Installation and Wi-Fi

| What you see | What helps |
|---|---|
| “Not reachable” after it had shown “Transmission error” | Leave the bridge unplugged until the wiring has been checked. |
| HeatNexus shows “Not reachable” | Check that the bridge is plugged in and the Wi-Fi works. After a change of router it often has a new address, see [Change the Wi-Fi](settings#change-the-wi-fi). |
| The bridge stays “Not reachable” | Unplug it briefly, plug it back in and wait a few minutes. If it then appears neither in the router nor as its own Wi-Fi, try another power supply. If you see its own Wi-Fi, [enter your Wi-Fi there again](firmware-and-wi-fi#wi-fi-without-usb). If neither helps, [replace the bridge](settings#back-up-and-replace-the-bridge). |
| The browser shows no port during the installation | Use another USB cable that carries data. On Windows and macOS the driver for the USB chip (CP210x or CH34x) may be missing. |
| The window stops at “Connecting” | Close the window, plug the USB cable in again and start over. |
| The installation stops at “Preparing installation” | Start again and press the BOOT button on the board only when you click “Install”. Release it once the installation continues. Otherwise, holding BOOT for ten seconds deletes the settings of a bridge that is already running. |
| “Unable to connect” in the installation window | Check the Wi-Fi password. The Wi-Fi must use 2.4 GHz. If that does not help, the bridge page gives the exact reason, see [Wi-Fi without USB](firmware-and-wi-fi#wi-fi-without-usb). |
| The old version is shown after an update | The bridge has undone the update. Download the file again and retry. If it fails again, ask in the [discussions](https://github.com/xIceTea/HeatNexus/discussions). |
| The Wi-Fi of the bridge is missing | The bridge is already in your home network. After three minutes without a connection it opens its own Wi-Fi again. |
| “… was not found” | The bridge needs 2.4 GHz Wi-Fi. Turn it on in the router or move the bridge closer. |
| “Could not join …” | Enter the Wi-Fi password again. It is case-sensitive. |
| `heatnexus-lon-….local` cannot be opened | Look up the address of the bridge in your router and use that. |
| “The power supply is too weak” | Use another power supply or a shorter USB cable. |
{: .faelle}

## On the LON bus

Only a qualified person may work on the terminals in the boiler, with the heating system disconnected from power.

| What you see | What helps |
|---|---|
| “Transmitter is off” | Open the bridge page and turn the transmitter on, see [Turn the transmitter on](wiring#turn-the-transmitter-on). |
| “Transmitter starting” | Wait. The first time the bridge listens for ten minutes, after a restart for one minute. |
| “Nothing received on the LON bus”, or still “Connect the bridge” after wiring | Check that the heating system has power. Use “Change board” on the bridge page to see whether the right board is selected. If you change it, turn the transmitter on again afterwards. Then have the wiring of A, B and ground checked. If it is correct, [ask](#ask). |
| “Reception error” | The bridge only receives unreadable data. Have the wiring of A, B and ground checked. If it is correct, [ask](#ask). |
| “LON bus not supported” | The bus runs at 78 kbit/s. The bridge can only listen there, and no setting changes that. You can [remove it](settings#remove-the-bridge). |
| “Duplicate bus address” | Another device on the LON bus uses the same address. Have a second bridge disconnected by the qualified person, then turn the transmitter on [as you did the first time](wiring#turn-the-transmitter-on). If there is no second bridge, leave the transmitter off and ask in the [discussions](https://github.com/xIceTea/HeatNexus/discussions). Devices of the heating system stay connected. |
| “Transmission error” | Unplug the power supply of the bridge, have the wiring and the module checked. Then turn the transmitter on [as you did the first time](wiring#turn-the-transmitter-on) and stay at the boiler. |
| “Search” is missing | The transmitter is off or still listening. The remaining time is shown under “Transmitter”. |
| “No devices found” | Check that the heating system is switched on, then choose “Search” on the bridge page. If it finds nothing again, have the wiring of the transmitter checked. If that does not help, [ask](#ask). |
{: .faelle}

### Ask for help
{: #ask}

Write in the [discussions](https://github.com/xIceTea/HeatNexus/discussions) which boiler you have and what the bridge shows.
Attach the file from “Download diagnostics” on the
bridge page. It contains no passwords or serial numbers.

## In Home Assistant

| What you see | What helps |
|---|---|
| The bridge is missing among the discovered devices | HeatNexus must be installed, and the bridge and Home Assistant must be in the same network. Otherwise add it manually. |
| The password is rejected | This is the bridge password, not your Wi-Fi password. After a change the new one applies, after restoring a backup with passwords the old one. |
| You have forgotten the bridge password | The bridge shows it again via USB, see [Forgotten password](firmware-and-wi-fi#forgotten-password). |
| “Reconfigure” or a new password is not accepted | HeatNexus searches for the devices on the bus at this point. The transmitter must be turned on and have finished listening. |
| “HeatNexus is not connected” | Is Home Assistant running, and does HeatNexus have the current bridge password? |
{: .faelle}

## LED on the board

An LED on GPIO 2 shows what the bridge is doing. Some ESP32 boards already have one there, the ESP32-DevKitC and the
M5Stack Core2 do not. On an ESP32 board you can add one with a 1 kΩ resistor to GND.

| LED | Meaning |
|---|---|
| flashes once per second | own Wi-Fi open, not connected to the home network |
| on for five seconds | connected to the home network |
| flashes quickly | fault on the bus, the transmitter stays off |
| off | normal operation, board not selected yet or no power |
