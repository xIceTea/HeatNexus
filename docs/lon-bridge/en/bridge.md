---
titel: Build the bridge
beschreibung: Parts and circuit of the LON bridge.
lonbridge: true
kennung: bridge
sprache: en
---

# Build the bridge

> **Not a finished building guide and not a buying recommendation.** Neither setup has been tested on a heating system
> yet. The ground of the bridge is connected to the ground of the bus; there is no galvanic isolation.

## ESP32 board

{% include lon_aufbau.html %}

| Part | Requirement |
|---|---|
| Board | ESP32 with WROOM-32E and 4 MB of memory, for example the ESP32-DevKitC |
| RS-485 module | For 3.3 V, DE and /RE on separate pins. Without a 120 Ω termination resistor and without a resistor from DE to plus |
| Capacitor | 1 µF, X7R, at least 16 V |
| Resistors | 1 kΩ and 22 kΩ |
| Diode | 1N5817, the ring points to DE |
| Cable to the boiler | Three wires, shorter than 30 cm. Windhager specifies 0.6 mm² for the LON bus |
| Enclosure | Closed and made of plastic, so that the Wi-Fi gets through |
| Power | USB power supply |

The firmware does not run on an ESP32-S2, -S3, -C3 or -C6, see
[Supported boards](firmware-and-wi-fi#supported-boards).

The capacitor, resistors and diode form a timeout circuit, which takes the transmitter off the bus if the board
hangs. A resistor from DE to plus would disable this circuit. To rule that out, measure between DE and VCC before wiring,
with the module unpowered. If the meter shows
less than 100 kΩ, there is probably such a resistor. Do not use the module in that case.

## M5Stack Core2

The second option is an M5Stack Core2 with COMMU module. It is only meant for trying things out, because it has no
timeout circuit.

With the module in its original state the bridge can only listen. Leave the transmitter turned off then, because the
bridge cannot detect the conversion. To request values, pin 4 (DI) of the SP3485 must be lifted from its pad and
connected to GPIO 19. The screen shows nothing from the bridge.
