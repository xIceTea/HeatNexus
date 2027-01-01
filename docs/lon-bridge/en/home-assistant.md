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

HeatNexus then reads in the boiler. Meanwhile the *Settings* of the HeatNexus panel show the bridge as “Being read in”, then as
“Connected”, and the values appear in the panel.

## Backup

Now create a [backup](settings#back-up-and-replace-the-bridge) with passwords on the page of the bridge. If the
bridge breaks, a replacement device takes over the Wi-Fi and the password from it.

## The bridge does not appear

Add the HeatNexus integration manually. Use the address of the bridge as the IP address. Your router lists it under
`heatnexus-lon-…`. The password is the password of the bridge.
