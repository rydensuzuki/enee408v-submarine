# Team sensor and motor testing — start here

Updated December 5, 2026. Hardware: classic ESP32-WROOM, DFRobot SEN0140 replacement IMU, Bar30 pressure sensor, five brushed motors and three DRI0041 drivers.

## What is ready

| Workflow | Firmware | Tool | Scope |
|---|---|---|---|
| Bench sensor checkout | `sen0140_bar30_test` | `tools/sensor_checkout.py` | SEN0140 raw acceleration/gyro + Bar30 pressure/temperature, motors off |
| Bench motor checkout | `motor_test` | `tools/motor_gui/app.py` | Manual motors, stop, timed pulses and heartbeat watchdog |
| Water sensor/trim checkout | `sen0140_bar30_test` | Same logger | Measured-depth observations, sensor stability; no thrust |
| Water manual propulsion | `motor_test` | Motor GUI | Individual/axis thrust checks; no sensor telemetry |
| Disconnected Pi proof | `sen0140_bar30_test` | Same logger launched with `nohup` | Finite onboard recording with Ethernet-carrier evidence; no thrust |

**Switch firmware between sensor and motor phases. Neither current workflow reads the SEN0140 while driving motors.** Legacy `integration_test`, `dual_sensor_test`, `imu_test`, and the `/integration` dashboard expect LSM9DS1 and must not be used to claim SEN0140 compatibility. Legacy depth-control firmware does not establish combined SEN0140 validation. Depth hold/roll stabilization and autonomous propulsion are not approved by this package's test evidence.

## Setup once

Clone the private repository using your own GitHub access:

```sh
git clone https://github.com/rydensuzuki/enee408v-submarine.git
cd enee408v-submarine
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements.txt
```

Install PlatformIO Core (or VS Code PlatformIO extension) on the computer used for flashing. Examples below use `pio`; use the PlatformIO terminal if it is not on your normal PATH. Firmware lives in `firmware/`.

Find the ESP32 USB port. On Mac: `ls /dev/cu.*`; on Pi/Linux: `ls -l /dev/serial/by-id/`. Observed ports are `/dev/cu.usbserial-0001` on Ryden's Mac and `/dev/ttyUSB0` on the Pi; do not assume these on another machine. Close other serial monitors/GUI connections before opening the port or flashing. If two ESP32s are present, identify the main motor/sensor board explicitly, not the acoustic board.

### Wiring

Disconnect USB and motor/battery power before changing connections. Use the SEN0140 board's printed power/GND/SDA/SCL labels, not the old Adafruit header positions.

| Signal | ESP32 |
|---|---|
| SEN0140 power and Bar30 red | 3V3 |
| Both grounds / Bar30 black | GND |
| SEN0140 SDA and Bar30 white | GPIO21 |
| SEN0140 SCL and Bar30 green | GPIO22 |

Bar30 uses address 0x76. The replacement SEN0140 scanned at 0x0C, 0x53, 0x68 and 0x77; this test reads the acceleration/gyro at 0x53/0x68. SEN0140 compass and onboard barometer are not read. Its onboard barometer is not the external underwater Bar30.

| Motor | PWM | IN1 | IN2 |
|---|---|---|---|
| HL | 25 | 26 | 27 |
| HR | 14 | 13 | 23 |
| VL | 32 | 33 | 18 |
| VR | 19 | 16 | 17 |
| LAT | 4 | 5 | 15 |

Motor power goes through the drivers, never through the ESP32/Pi supply pins. Use common control ground. Verify driver supply voltage/rating and converter routing independently; the proposed series battery setup is not validated here. Driver enables need hardware pull-downs to hold off during boot/reset; GPIO5/15 are boot-strapping pins. See [wiring](wiring.md) and [driver migration](dri0041-migration.md).

## Workflow A — outside the water / bench

### A1. Sensor acquisition, motor power physically disconnected

Flash with ESP32 connected directly to the flashing computer:

```sh
pio run -d firmware -e sen0140_bar30_test -t upload --upload-port /dev/cu.usbserial-0001
.venv/bin/python tools/sensor_checkout.py --port /dev/cu.usbserial-0001 --seconds 60
```

Replace the port for your system. The test prints its output directory and final `summary.json`; `samples.jsonl` holds timestamped readings. It never sends motor commands. A pass requires both streams, no reported sensor errors/malformed messages, and no gaps longer than two seconds. Longer stationary runs are important given historical Bar30 drift:

```sh
.venv/bin/python tools/sensor_checkout.py --port /dev/cu.usbserial-0001 --seconds 300
```

First keep still, then gently tilt/rotate. Confirm accelerometer/gyro values respond and identify physical axes. Values are **raw counts**, not calibrated orientation. Bar30 output is absolute mbar and °C, not zeroed depth. Do not treat plausible readings as depth accuracy.

### A2. Manual motors

With motor power off, replace firmware:

```sh
pio run -d firmware -e motor_test -t upload --upload-port /dev/cu.usbserial-0001
.venv/bin/python tools/motor_gui/app.py
```

Open the printed local URL, choose USB port, Connect and wait for Ready/stopped. Nothing should move on connection. For dry bench work, remove propellers and secure motors; otherwise use a suitable secured wet fixture. No BM70 dry-running duration is established here.

1. Start at low effort using the **timed pulse** controls (100–3000 ms), not the continuous/show controls. Effort is PWM, not measured speed/current. Increase only within verified current/voltage/thermal limits.
2. Test HL, HR, VL, VR, LAT separately, forward then reverse. Record actual physical direction and correct labels/polarity before axis tests.
3. Verify STOP ALL. Verify control-link loss stops output within the configured watchdog behavior; physical observation is required.
4. Do not infer rotation from an acknowledgement. Stop on stall, resets, abnormal heating or supply collapse.

The firmware's ±50% ceiling is a software bound, not a safe current limit. Timed pulses expire locally; continuous mode requires firmware PING (1 second lease) and browser heartbeat. Closing a browser is not an independent hardware cutoff. Keep physical motor-power disconnect accessible.

## Running either workflow through the Pi

Pi hostname: `bigolmotorboats`; direct Ethernet address: `192.168.77.2`; username: `ryden`. Get credentials privately from the team; none are included here. Mac adapter uses 192.168.77.1/24. Connect ESP32 USB to Pi, Ethernet to laptop.

Install/update the same repository and Python environment on Pi, or transfer the checkout directory. Existing deployment is `~/submarine-code`; the clone directory name can differ. Flash on the laptop first, then move ESP32 USB to Pi. Do not assume PlatformIO is installed on Pi.

Read sensors over SSH (run from the Pi repository root):

```sh
.venv/bin/python tools/sensor_checkout.py --port /dev/ttyUSB0 --seconds 60
```

For motor GUI, launch on Pi:

```sh
.venv/bin/python tools/motor_gui/app.py --no-browser --port 8765
```

In a separate laptop terminal:

```sh
ssh -N -L 8765:127.0.0.1:8765 ryden@192.168.77.2
```

Open http://127.0.0.1:8765 and select the Pi's `/dev/ttyUSB0`. Keep the tunnel and server alive for manual controls. The service is localhost-only. USB reconnection may change port or reset the ESP32. If serial data is garbled, the logger reapplies 115200 baud; if still unreadable, stop and investigate before motion.

## Workflow B — water checkout

Do these as separate phases, changing firmware only with motor power disconnected. Opening/resealing after a leak test can require repeating that test.

1. **Unpowered ingress:** test the final caps/penetrations and wiring, inspect dry interior afterward. Record duration/depth and result; no completed result is assumed here.
2. **Passive trim:** motors off, shallow accessible water and retrieval line clear of propellers. Observe buoyancy, level attitude, retention and leaks.
3. **Sensor phase:** use `sen0140_bar30_test` and logger. Hold the Bar30 sensing face at ruler-measured depths (e.g. air, 10, 20, 30 cm, then return). Record physical depth and pressure separately; do not immerse bare IMU/electronics. Freshwater pressure rise is approximately 0.98 mbar/cm; a short acquisition pass does not validate accuracy or resolve historical drift.
4. **Motor phase:** use `motor_test` and GUI, secured wet fixture first. Test each motor both ways, then short surge/sway/heave/yaw/roll actions after direction mapping passes. Observe supply/current, resets, thrust response and mounts. This phase does not collect sensor telemetry.
5. Stop and inspect for leaks/loose wiring. Re-run sensor phase if motor tests disturbed the assembly.

Positive mixer vectors are surge HL+/HR+, sway LAT+, heave VL+/VR+, yaw HL−/HR+, roll VL+/VR−. Physical direction must be verified; positive heave is not automatically known to mean down. Pitch is passive.

**Next integration gate:** add SEN0140 support to the motor/sensor controller, validate sensor streams under running-motor load, validate fault stops and depth measurements. Only then attempt sensor-triggered thrust, P-only depth hold and roll feedback. Do not run the old LSM9DS1 dashboard as a substitute.

## Optional — prove Pi execution after Ethernet removal

Use sensor firmware and disconnect motor power. This finite test records sensors only; it does not demonstrate autonomous propulsion.

On Pi, from repository root:

```sh
mkdir -p ~/submarine-test-runs
nohup .venv/bin/python -u tools/sensor_checkout.py --port /dev/ttyUSB0 --delay 15 --seconds 60 > ~/submarine-test-runs/disconnected-console.log 2>&1 < /dev/null &
```

Within 15 seconds unplug Ethernet. Wait at least 90 seconds, reconnect and SSH back in. Read `~/submarine-test-runs/disconnected-console.log` for the run directory, then inspect that directory's `summary.json` and `samples.jsonl`.

Require `status: passed`, nonzero counts for both sensors, and `ethernet_down_rows > 0`. Carrier evidence is Pi eth0 only; it does not establish that Wi-Fi was disabled. Timestamps and elapsed times distinguish a run from old output. A status left at recording/countdown after a process/power failure is **incomplete**, never a pass. Correct Pi clock before wall-time comparisons. This new logger is software-tested; detached execution has not yet been demonstrated on this Pi.

## Evidence and limits

- Dec 4: direct USB combined test received 199 raw IMU samples and 100 Bar30 readings in 20 s, pressure 1031.9–1033.3 mbar, no reported read errors.
- Pi/USB retest received 100 raw IMU and 50 Bar30 samples in 10 s after reapplying baud; latest pressure 1024.4 mbar, 21.83°C.
- After motor wiring, latest retry connected to Pi but did not decode either stream; recovery remains pending. Do not claim the final assembly has passed.
- Motor controls have historical functional evidence, but new soldered wiring, loaded wet operation, hardware stop behavior and all integrated control remain to be rechecked.
- The replaced LSM9DS1 remains undiagnosed conclusively. SEN0140 is not a drop-in firmware replacement.

Save logs plus notes on power source, water/air conditions, measured supply/current, physical motor directions and stop behavior. Logs/large videos stay out of Git by default.
