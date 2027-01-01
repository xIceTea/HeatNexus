---
titel: Troubleshooting for the LON bridge
beschreibung: Help with installation, Wi-Fi, the LON bus and Home Assistant.
lonbridge: true
kennung: fehlersuche
lang: en
---

# Troubleshooting

## Installation and Wi-Fi

| What you see | What helps |
|---|---|
| The browser shows no port during the installation | Use another USB cable that carries data. On Windows and macOS the driver for the USB chip (CP210x or CH34x) may be missing. |
| The installation stops at “Preparing” or “Connecting” | Hold the BOOT button on the board and start again. |
| “Unable to connect” in the installation window | Check the Wi-Fi password. The Wi-Fi must use 2.4 GHz. The page of the bridge gives the exact reason, see [Wi-Fi without USB](firmware-and-wi-fi#wi-fi-without-usb). |
| The Wi-Fi of the bridge is missing | The bridge is already in your home network. After three minutes without a connection it opens its own Wi-Fi again. |
| “… was not found” | The bridge needs 2.4 GHz Wi-Fi. Turn it on in the router or move the bridge closer. |
| “No connection to …” | Enter the Wi-Fi password again and watch upper and lower case. |
| `heatnexus-lon-….local` cannot be opened | Look up the address of the bridge in your router and use that. |
| “The power supply was too weak” | Use another power adapter or a shorter USB cable. |

## On the LON bus

Only a qualified person may work on the terminals in the boiler, with the heating system disconnected from power.

| What you see | What helps |
|---|---|
| “Nothing can be heard on the bus” | Check the wiring of A, B and ground. A and B may be swapped. |
| “The LON bus runs at 78 kbit/s” | On this bus the bridge only listens. It does not read values there. |
| “Another device uses the number of the bridge” | A device on the bus has number 127. The transmitter stays off so that the two do not interfere. |
| “An error occurred while sending” | Unplug the power supply of the bridge, have the wiring and the module checked, then turn the transmitter on again. |
| “Search” cannot be clicked | The transmitter is off or still listening. The remaining time is shown under “Transmitter”. |
| Something is received, but “Search” finds no device | The boiler does not answer, or the requests of the bridge do not reach the bus. Check the wiring of the transmitter. If that does not help, write in the [discussions](https://github.com/xIceTea/HeatNexus/discussions) with your boiler type and the file from “Download diagnostics”. It contains no passwords or serial numbers. |

## In Home Assistant

| What you see | What helps |
|---|---|
| The bridge is missing among the discovered devices | HeatNexus must be installed, and the bridge and Home Assistant must be in the same network. Otherwise add it manually. |
| The password is rejected | The bridge shows it via USB in the installation window, see [Password](firmware-and-wi-fi#password). The qualified person has to disconnect it from the boiler first. |
| The transmitter is off or waiting | Turn it on on the page of the bridge. The first time it listens for ten minutes, after a restart for one minute. |

## LED on the board

An LED on GPIO 2 shows what the bridge is doing. Some ESP32 boards already have one there, the ESP32-DevKitC and the
M5Stack Core2 do not. On an ESP32 board you can add one with a 1 kΩ resistor to GND.

| LED | Meaning |
|---|---|
| flashes once per second | waiting for the Wi-Fi setup |
| on for five seconds | connected to the home network |
| flashes quickly | fault on the bus, the transmitter stays off |
| off | normal operation or no power |
