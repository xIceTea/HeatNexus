---
titel: Firmware and Wi-Fi
beschreibung: Install the firmware of the LON bridge and connect it to your Wi-Fi.
lonbridge: true
kennung: firmware
sprache: en
---

# Firmware and Wi&#8209;Fi

Keep the board disconnected from the heating system.

{% include lon_installer.html %}

1. Connect the board to the computer via USB.
2. Click “Install” and choose the port of the board. If there are several, unplug the cable briefly and see which one
   disappears.
3. Start the installation. If the window asks about “Erase device”, tick the box.
4. Under **Configure Wi-Fi**, choose your Wi-Fi, enter its password and click **Connect**. The Wi-Fi must use 2.4 GHz.
5. Once the Wi-Fi is connected, click **Skip**. The window now shows the name and password of the bridge:
   `Connected to heatnexus-lon-1a2b, User: admin, Password: …`<br>
   **Write both down.** You need them for the bridge page and for Home Assistant.
6. **Visit Device** opens the bridge page. Sign in as `admin` with this password. If the page asks which board the bridge
   is, select it.
7. Unplug the USB cable from the computer.

Home Assistant may already report the bridge after this. Only add it once it is [connected to the boiler](wiring) and its
transmitter is running.

## Forgotten password
{: #forgotten-password}

The bridge shows its password again via USB. You do not have to install the firmware again for this.

1. If the bridge is already connected to the boiler, have the qualified person disconnect it. It must not be connected to a
   computer while it is connected to the boiler.
2. Connect it via USB, click “Install” at the top and choose its port.
3. The window shows the password in the line that starts with `Connected to`. If it asks about the Wi-Fi first, click
   **Skip** or **Back**.
4. Write it down and unplug the USB cable. If the bridge was connected to the boiler, have it [connected](wiring#connect)
   again. If the transmitter was turned on, it starts again on its own, sometimes as soon as it receives something. Stay
   with it until the heating system runs without a fault.

## Wi-Fi without USB
{: #wi-fi-without-usb}

You only need this if the bridge is not in your home network. It then opens its own Wi-Fi.

1. Connect your phone to the Wi-Fi that has the same name as the bridge. The Wi-Fi password is the bridge password. If your
   phone reports that there is no internet, stay connected.
2. In the browser, open its name followed by `.local`, for example `http://heatnexus-lon-1a2b.local`. If your phone
   cannot find the name, the details of this Wi-Fi show the address as “Router” or “Gateway”.
3. Under “Wi-Fi”, choose your network, enter its password and click “Connect”. If it does not work, the page gives the
   reason.

The bridge closes its own Wi-Fi five minutes after connecting.
