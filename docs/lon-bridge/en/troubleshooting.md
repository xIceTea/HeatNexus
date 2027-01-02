---
titel: Troubleshooting for the LON bridge
beschreibung: Help with installation, Wi-Fi, the LON bus and Home Assistant.
lonbridge: true
kennung: fehlersuche
sprache: en
---

# Troubleshooting

> **Does the heating system report a fault?** Unplug the power supply of the bridge and then its LON cable. Do not cut the
> power of the boiler while it is burning.

## Installation and Wi-Fi

| What you see | What helps |
|---|---|
| “Not reachable” after it had shown “Transmission error” | Unplug the power supply and the LON cable of the bridge and [measure the wiring](bridge#measure-the-wiring) before you plug them back in. |
| HeatNexus shows “Not reachable” | Check that the bridge is plugged in and the Wi-Fi works. After a change of router it often has a new address, see [Change the Wi-Fi](settings#change-the-wi-fi). |
| The bridge stays “Not reachable” | Unplug it briefly, plug it back in and wait a few minutes. If you then see the Wi-Fi of the bridge, [enter your Wi-Fi there again](firmware-and-wi-fi#wi-fi-without-usb). If it appears nowhere, not even in the router, try another power supply. If it stays missing, [replace the bridge](settings#back-up-and-replace-the-bridge). |
| The browser shows no port during the installation | Use another USB cable that carries data. On Windows and macOS the driver for the USB chip (CP210x or CH34x) may be missing. |
| The window stops at “Connecting” | Close the window, plug the USB cable in again and start over. |
| The installation stops at “Preparing installation” | Start again and press the BOOT button on the board only when you click “Install” in the installation window. Release it once the installation continues. Otherwise, holding BOOT for ten seconds deletes the settings of a bridge that is already running. |
| “Unable to connect” in the installation window | Check the Wi-Fi password. The Wi-Fi must use 2.4 GHz. If that does not help, click **Skip** or **Back**. The window then shows the name and password of the bridge. With these you can use [its own Wi-Fi](firmware-and-wi-fi#wi-fi-without-usb) to open its page, which gives the exact reason. |
| The old version is shown after an update | The bridge has undone the update. Download the file again and retry. If it fails again, ask in the [discussions](https://github.com/xIceTea/HeatNexus/discussions). |
| The Wi-Fi of the bridge is missing | The bridge is usually in your home network already. Otherwise it opens its own Wi-Fi after three minutes without a connection. |
| “… was not found” | The bridge needs 2.4 GHz Wi-Fi. Turn it on in the router or move the bridge closer. |
| “Could not join …” | Enter the Wi-Fi password again. It is case-sensitive. |
| `heatnexus-lon-….local` cannot be opened | Look up the address of the bridge in your router and use that. |
| “The power supply is too weak” | Use another power supply or a shorter USB cable. |
{: .faelle}

## On the LON bus

For work on the terminals, see the notes on [safety](wiring#safety).

| What you see | What helps |
|---|---|
| “Transmitter is off” | Open the bridge page and turn the transmitter on, see [Turn the transmitter on](wiring#turn-the-transmitter-on). The M5Stack Core2 needs this after every restart. |
| “Transmitter starting” | Wait. The first time the bridge listens for ten minutes, after a restart for one minute. |
| “Nothing received on the LON bus”, or still “Connect the bridge” after wiring | Check that the heating system has power. Use “Change board” on the bridge page to see whether the right board is selected. If you change it, turn the transmitter on again afterwards. If that is not the cause, unplug the power supply and the LON cable of the bridge and [measure the wiring](bridge#measure-the-wiring). If it is correct, check the [wires at the terminals](wiring#connect) with the boiler switched off as in steps 1 and 2. If they are correct too, [ask](#ask). |
| “Reception error” | The bridge only receives unreadable data. Unplug the power supply and the LON cable of the bridge and [measure the wiring](bridge#measure-the-wiring). If it is correct, check the [wires at the terminals](wiring#connect) with the boiler switched off as in steps 1 and 2. If they are correct too, [ask](#ask). |
| “LON bus not supported” | The bus runs at 78 kbit/s. The bridge can only listen there, and no setting changes that. You can [remove it](settings#remove-the-bridge). |
| “Duplicate bus address” | Another device on the LON bus uses the same address. If two bridges are connected, unplug the power supply of one of them and then its LON cable. On the other one, turn the transmitter on [as you did the first time](wiring#turn-the-transmitter-on). If you only have one, leave the transmitter off and [ask](#ask). Devices of the heating system stay connected. |
| “Transmission error” | Unplug the power supply and the LON cable of the bridge and [measure the wiring](bridge#measure-the-wiring). If it is correct, replace the RS-485 module. Then plug in the LON cable first and the power supply second, and turn the transmitter on [as you did the first time](wiring#turn-the-transmitter-on). |
| “Search” is missing | The transmitter is off or still listening. The remaining time is shown under “Heating system” or “Transmitter”. |
| “No devices found” | Check that the heating system is switched on, then choose “Search” on the bridge page. If it finds nothing again, unplug the power supply and the LON cable and [measure the wiring](bridge#measure-the-wiring). If it is correct, [ask](#ask). |
{: .faelle}

### Ask for help
{: #ask}

Write in the [discussions](https://github.com/xIceTea/HeatNexus/discussions) which boiler you have and what the bridge
shows. Attach the file from “Download diagnostics” on the bridge page. It contains no passwords or serial numbers.

## In Home Assistant

| What you see | What helps |
|---|---|
| The bridge is missing among the discovered devices | HeatNexus must be installed, and the bridge and Home Assistant must be in the same network. You can also [add it manually](home-assistant#the-bridge-does-not-appear). |
| The password is rejected | This is the bridge password, not your Wi-Fi password. After a change the new one applies, after restoring a backup with passwords the old one. |
| You have forgotten the bridge password | The bridge shows it again via USB, see [Forgotten password](firmware-and-wi-fi#forgotten-password). |
| “Reconfigure” or a new password is not accepted | HeatNexus searches for the devices on the bus at this point. The transmitter must be turned on and have finished listening. |
| “HeatNexus is not connected” | Check that Home Assistant is running and that HeatNexus has the current bridge password. |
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
