---
titel: Install the LON bridge
beschreibung: Install the LON bridge firmware on an ESP32 from the browser and connect the bridge to Wi-Fi.
lonbridge: true
lang: en
andere_sprache: /lon-bridge/
---

<section id="installation" class="teil" markdown="1">

# LON bridge

For boilers without a network connection.

> **The firmware has not been tested on any heating system yet.** Only connecting it will show whether your
> boiler answers.

## Requirements

- A [boiler with a LON bus](guide#boilers) whose control unit has no network connection
- A computer with Chrome, Edge or Firefox 151 or later
- A USB cable that also carries data
- Wi-Fi with 2.4 GHz

Keep the board disconnected from the heating system during the installation. Read [Safety](guide#safety) before wiring.

## 1. Firmware
{: #firmware}

Connect the board via USB and choose it here.

{% include lon_installer.html %}

If the window asks about “Erase device”, tick the box. On a bridge that is already set up, the button says “Update”.
Wi-Fi and password are kept then.

## 2. Wi-Fi
{: #wi-fi}

After the installation, **Configure Wi-Fi** appears in the same window. Choose your Wi-Fi, enter its password and click
**Connect**. If it says “Unable to connect”, check the password and whether the Wi-Fi uses 2.4 GHz.

## 3. Password
{: #password}

Every bridge has its own password. After the Wi-Fi step it is shown in the overview of the window:

```text
Connected to heatnexus-lon-1a2b, User: admin, Password: …
```

Write down the name and the password. You need them for the page of the bridge and for Home Assistant. If you have
already closed the window, the “Install” button opens it again.

**Visit Device** leads to the page of the bridge. Sign in there as `admin` with this password.

## Wi-Fi without USB
{: #wi-fi-without-usb}

Without access to your home network, the bridge opens its own Wi-Fi. It also lets you change the Wi-Fi later without a
computer.

1. Connect your phone to the Wi-Fi that has the same name as the bridge. The Wi-Fi password is the password of the
   bridge. If your phone reports that there is no internet, stay connected.
2. In the browser, open its name followed by `.local`, for example `http://heatnexus-lon-1a2b.local`. If your phone
   cannot find the name, the details of this Wi-Fi show the address as “Router” or “Gateway”.
3. Under “Wi-Fi”, choose your network, enter its password and click “Connect”. If it does not work, the page gives the
   reason.

The bridge closes its own Wi-Fi five minutes after connecting.

## Next

[Wiring to the heating system](guide#wiring), then [Home Assistant](guide#home-assistant).

</section>
