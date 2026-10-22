# Pi 4 setup for three SEN0598 sensors

This replaces the old ESP32 range_test/heave_ranges workflow. Use full-pinout.md v4.
The Pi reader uses UART3/4/5; ESP32 runs heave_test and receives commands over USB.
The GUI must run on the Pi to read its header UARTs. A laptop views it through the
existing SSH tunnel. This code does not edit Pi boot configuration automatically.

## 1. Enable the three Pi UARTs

With motor power off, edit the Pi's boot configuration. On current Raspberry Pi OS
this is /boot/firmware/config.txt; older images use /boot/config.txt. Use the file
that actually exists on the Pi. Under an applicable [all] section, add each line once:

```ini
[all]
dtoverlay=uart3
dtoverlay=uart4
dtoverlay=uart5
```

Do not add ctsrts parameters. Check for conflicting overlays or devices using GPIO4
(1-Wire), GPIO8/9 (SPI0), or GPIO12/13 (PWM). Resolve conflicts before rebooting;
do not blindly disable an interface used by other hardware. These are Pi 4/BCM2711
overlays, not the similarly named Pi 5 overlays. The tool rejects non-Pi-4-Model-B hosts.
Additional UART3/4/5 are distinct from the usual primary serial console/Bluetooth UART;
there is no reason to disable Bluetooth or change the primary console for this mapping.

Reboot the Pi, reconnect SSH, and work from the repository folder:

```sh
cd ~/submarine-code
git pull origin main
.venv/bin/python tools/pi_ranges.py --list
```

This must print FRONT, SIDE and REAR with three different /dev/ttyAMA paths. Actual numbers
vary by enabled devices/kernel, so the code maps the UART Device Tree nodes instead of
assuming ttyAMA1/2/3 correspond to particular header pins. Missing overlays cause an
explicit error. No sensor or motor commands are sent by --list.

If the Python environment is missing:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements.txt
```

The reader uses the existing pyserial dependency. For permission errors on ttyAMA devices,
check the login user's dialout-group membership and serial-console/getty ownership of the
specific device. Add appropriate dialout access and log out/back in if needed. Do not run
the whole GUI as root to bypass permissions. Only one process may own each sensor UART.

## 2. Wire and test range sensors without motors

Power down before wiring. Follow full-pinout.md's Pi BCM and PHYSICAL header table;
verify voltage compatibility first. Then power the Pi/sensors with motor power still off.
From the repository folder, choose a new log filename:

```sh
.venv/bin/python tools/pi_ranges.py --output data/range-first.csv
```

The reader opens the three discovered UARTs at 115200 8N1, with no hardware flow control.
It waits 600 ms initially, then commands one sensor every 200 ms. It checks the four-byte
checksum, validates 20–3000 mm, and reports invalid/no-echo/timeout/IO errors separately.
A disconnected sensor does not stop the other two being polled. Failed ports retry opening
after five seconds. Ctrl+C stops acquisition and closes the UARTs; no motor commands exist
in this tool. See range-test.md for known-distance and interference trials.

## 3. Start the integrated GUI on the Pi

Stop the standalone reader first; otherwise the GUI cannot open those same UARTs.
Upload current ESP32 **heave_test** with motor power off and close Serial Monitor.
Stop the older GUI server, then start the updated one:

```sh
.venv/bin/python tools/motor_gui/app.py --no-browser --depth --pi-ranges --port 8765
```

Use the existing local tunnel. For a new tunnel from the laptop:

```sh
ssh -N -L 8765:127.0.0.1:8765 ryden@192.168.77.2
```

Open http://127.0.0.1:8765/depth on the laptop. The server remains bound to Pi localhost;
do not expose it on the network. The tunnel example assumes the team's existing Pi
address/username and an unused local port 8765. Do not run a duplicate tunnel or server.

Range readings start with the Pi service even before connecting the ESP32. Select the
ESP32 USB port (the team has used /dev/ttyUSB0), then Connect depth firmware for pressure
and heave tests. Do the existing sensor-in-air zero and staged wet motor checks.
The motor screen uses the same --pi-ranges process, but upload motor_test to use its controls.

Save range CSV works independently of ESP32 connection and retains up to 36,000 results
in memory. ESP32 disconnect/reconnect does not restart the Pi range reader. Rebooting or
closing the GUI process clears the in-memory range log: download it beforehand.

Opening the ordinary Mac launcher does NOT read the Pi GPIOs. To view Pi-acquired ranges,
use the GUI hosted on the Pi through the tunnel. A Mac-only GUI still controls a USB-connected
ESP32, with the range section disabled unless the Pi-hosted service is being used.

## Time bases and fault behavior

Range CSV includes UTC time plus timestamp_ms elapsed since the Pi range service started.
Depth CSV timestamp_ms is ESP32 uptime. They are different clocks, not synchronized
localization measurements; do not subtract them directly. The Pi reader never computes
PI gains, writes motor commands or implements obstacle avoidance.

One reader thread polls the three UARTs sequentially; the GUI's ESP32 control thread is
separate. Missing/old ranges appear invalid/stale after 1.5 seconds and do not mean clear
space. Range failure does not stop a heave test. If a future mission relies on ranges, it
needs an explicit invalid/stale-range response policy. Existing motor and heave stopping
limits remain as documented. Actual UART voltage, permissions, boot overlays, acoustic
behavior and physical stopping still need testing on the Pi/vehicle.
