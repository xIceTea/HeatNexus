---
titel: LON bridge in Home Assistant
beschreibung: Pair the LON bridge with HeatNexus.
lonbridge: true
kennung: home-assistant
lang: en
---

# Home Assistant

The transmitter is turned on, and “Search” on the page of the bridge has found at least one device.

1. In Home Assistant, open *Settings → Devices & services*. The bridge is listed as “LON-Bridge” among the discovered
   devices.
2. Click *Add* and enter its password.

HeatNexus then reads in the boiler, and its values appear in the HeatNexus panel.

## The bridge does not appear

Add the HeatNexus integration manually. Use the address of the bridge as the IP address and its password as the
password.
