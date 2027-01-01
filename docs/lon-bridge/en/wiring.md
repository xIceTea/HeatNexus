---
titel: Connection to the boiler
beschreibung: Connect the LON bridge to the terminals of the LON bus.
lonbridge: true
kennung: anschluss
lang: en
---

# Connection to the boiler

## Safety

- **There is mains voltage inside the boiler and the controller.** Work there belongs in the hands of an
  electrician or your heating engineer. Disconnect the heating system and the bridge from power before wiring.
- **The bridge is connected to the bus of the controller.** A transmitter that hangs can block the bus and put the
  heating system into a fault. The first time, only turn the transmitter on while you are standing next to it, and
  not on a frosty day. If the heating system runs normally, it stays on with the ESP32 board.
- **The M5Stack Core2 is only meant for trying things out.** It has no timeout circuit. Turn the transmitter off again
  before you leave.
- **If in doubt, unplug it.** If the heating system reports a fault, take the bridge off the bus and restart the
  heating system.
- **Warranty:** modifications by unauthorised companies can void the warranty. Ask Windhager or your heating
  engineer first.
- **Home network only:** the bridge transmits without encryption. Do not make it reachable from the internet.

## Terminals

{% include lon_klemme.html %}

Go by the wiring diagram of your boiler and the labels on the terminals, not by number or wire colour. Without a wiring
diagram, ask your heating engineer instead of guessing.

| Boiler | Block | Terminals |
|---|---|---|
| [PuroWIN](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Montageanleitung_PuroWIN-DELUXE.pdf) | `-X5` | 1 12V, 2 GND, 3 LON A, 4 LON B |
| [BioWIN 2 Touch](https://documents.unidomo.de/de/Bedienungsanleitung/Windhager/Windhager-1090147860.pdf) | `-XB` | 1 +12V, 2 GND, 3 LON+, 4 LON− |
| [BioWIN 2 DELUXE 382 to 632](https://www.windhager.com/fileadmin/user_upload/023963_06_MA_BioWIN2_DELUXE_382-632_DE_7pdf.pdf) | `-XB1` | 1 +12V, 2 GND, 3 LON A, 4 LON B |
| FireWIN | `-XV`, with suction turbine `-XZ` | 7 GND, 8 LON+, 9 LON−, 10 12V |

For all other boilers, the terminals are still open here. The details come from the installation manuals and have not been
tried out.

- **ModA and ModB:** these terminals carry Modbus. Do not connect the bridge there, even if the block has the same
  name.
- **120 Ω resistor:** there is often one between LON A and LON B from the factory. According to Windhager, it has to be
  removed as soon as something is connected to the terminals. Whether this also applies to the short cable of the bridge
  is still open. Clarify this with your heating engineer.

## Connect

1. Disconnect the heating system from power and unplug the power supply of the bridge.
2. Connect the three wires as drawn. The 12 V terminal stays empty.
3. Power the bridge from a USB power supply, neither from the 12 V of the bus nor from a computer.
4. Turn the heating system on and check that it starts without a fault.

## Turn the transmitter on

1. Open the page of the bridge, for example `http://heatnexus-lon-1a2b.local`. Under “Status”, “Received” must count up. The transmitter is off by default, so until
   now the bridge only listens.
2. If the heating system runs normally, turn the transmitter on. The first time, the bridge listens for another ten
   minutes before it asks.
3. Click “Search” under “Devices on the bus”. It then shows which devices answer.

If nothing is received or “Search” finds no device, see [Troubleshooting](troubleshooting#on-the-lon-bus).
