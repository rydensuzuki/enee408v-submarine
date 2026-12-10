# Team testing — SEN0140 + Bar30 and motors

**New teammate or coding agent? Start with [SUBMARINE_HANDOFF_START_HERE.md](SUBMARINE_HANDOFF_START_HERE.md).**

**Start with [the bench and water test workflows](docs/team-testing-workflows.md).** They contain setup, wiring, firmware selection, Pi/USB instructions, manual motor checks and a finite disconnected sensor-recording test.

Current replacement IMU is **DFRobot SEN0140**. Older LSM9DS1 examples and `/integration` GUI are legacy and are not compatible with this replacement. Use `sen0140_bar30_test` plus `tools/sensor_checkout.py` for sensors, and `motor_test` plus the motor GUI for manual propulsion. Switch firmware between phases; combined SEN0140 motor control and closed-loop water tests remain pending.

For current work, see [the 20 cm Bar30 depth-hold test and reconnectable Pi panel](docs/water-test.md)
and [the SEN0140 pitch test](docs/pitch-test.md). Keep motor power disconnected during
firmware uploads, and verify driver enables stay off through ESP32 startup and reset.

## Testudo vision detector

[Download or run the trained YOLO11 Nano Testudo detector](vision/testudo/README.md).
The handoff includes the labeled image dataset, evaluation and camera-independent inference instructions.

## Earlier project reference

## Battery checkout and tank hold (November 3)

Use **Battery and Tank Tests.command** with the new `integration_test` firmware.
One USB GUI combines LSM9DS1 + Bar30 readings, selected motor pulses, and timed
P/PI depth holding. [Setup and test instructions](docs/battery-and-tank-tests.md).

# Big Ole Motor Boats — ESP32 control and Pi sensor tests

Team repository: https://github.com/rydensuzuki/enee408v-submarine

## Current architecture and wiring — pin map v4

- **ESP32-WROOM:** five DRI0041/BM70 motor channels, Bar02 pressure/depth sensing,
  local bounded P/PI heave tests, USB connection to Pi. BNO085 I2C/optional interrupt
  is allocated, but its orientation driver is not implemented.
- **Raspberry Pi 4 Model B:** three SEN0598 distance sensors on UART3/4/5, camera/mission
  work, and local browser GUI. A laptop views the Pi GUI through the existing SSH tunnel.
- **ESP32 GPIO0/2/12 are no longer used.** Remove the previous distance-sensor wires
  from ESP32 GPIO0/2/12/35/36/39. GPIO5/15 remain LAT motor direction pins and still
  require correct startup handling. Do not connect a sensor to ESP32 GPIO15.

**Read [full-pinout.md](docs/full-pinout.md) before wiring or uploading.** It has separate
ESP32 GPIO, Pi BCM GPIO and Pi physical-header tables, voltage checks and migration steps.
The old ESP32 range_test/heave_ranges images are superseded and removed; use current
heave_test plus the Pi reader. No UART expansion board is required for the Pi 4 solution.
Do not apply this ESP32 map to S3/C3 or WROVER/PSRAM modules without redesign.

## Get the current code

```sh
git clone https://github.com/rydensuzuki/enee408v-submarine.git
cd enee408v-submarine
```

For an existing checkout: `git pull origin main`. Preserve local test data and any
uncommitted work. Keep motor power off for wiring changes and firmware uploads.

## Upload ESP32 firmware

Open Submarine.code-workspace in VS Code with PlatformIO IDE installed. Under Project
Tasks, build/upload one of these images, then close Serial Monitor before opening the GUI:

| Image | Purpose |
|---|---|
| motor_test | All five motors, mixer, GUI/show, continuous SET/PING watchdog; 50% ceiling |
| depth_test | Pressure-only logging and air zero; all five motor outputs held off |
| heave_test | Pressure plus timed vertical-motor pulses, depth triggers and P/PI trials; 40% ceiling |

From firmware/ the equivalent commands are:

```sh
pio run -e heave_test
pio run -e heave_test -t upload
```

There is one active image at a time. The GUI does not upload automatically. Firmware
switching requires a new upload and reconnection. All current images use the same v4
ESP32 pin map. Bar02 rear/wire exit must remain dry behind a properly sealed bulkhead.

## Use the GUI on a Mac

With Python 3 installed, double-click **Motor Controls.command** or **Depth Tests.command**.
First run creates .venv and installs the pinned pyserial dependency. Select the USB-connected
ESP32 port, Connect, and wait for Ready. Keep the launcher terminal open. The ordinary Mac
launchers do not read sensors connected to the Pi header.

Motor mode uses motor_test. Depth mode uses heave_test: begin with motor power off, sensing
face in air, check the air confirmation and Zero. Then follow the staged calibration,
restrained pulse, depth-crossing and P/PI trials. Example gains are not tuned gains.

## Read all three distance sensors on the Pi

Follow [pi-range-setup.md](docs/pi-range-setup.md) first: enable the correct Pi 4 UART
boot overlays, reboot, verify sensor signal voltages, wire the header and check UART discovery.
From the repository on the Pi:

```sh
.venv/bin/python tools/pi_ranges.py --list
.venv/bin/python tools/pi_ranges.py --output data/range-first.csv
```

Choose a new CSV filename. Ctrl+C stops the standalone reader. For combined GUI use,
stop the standalone reader and older GUI process, upload ESP32 heave_test, then run:

```sh
.venv/bin/python tools/motor_gui/app.py --no-browser --depth --pi-ranges --port 8765
```

Use the team's SSH tunnel and open http://127.0.0.1:8765/depth on the laptop. All three
range readouts and Save range CSV work independently of ESP32 connection; connect the
ESP32 USB port to add depth/heave control. The server stays bound to Pi localhost.
Do not open a second reader on UARTs already owned by the GUI.

The reader polls one SEN0598 at a time at 115200 8N1, checks checksum and bounds, and
marks failed/stale readings invalid. It never issues motor commands. No obstacle avoidance
or localization is implemented. Invalid/no-echo does not mean clear space.

## Test procedures

- [Full pinout and migration](docs/full-pinout.md)
- [Driver power/wiring](docs/wiring.md) and [DRI0041 migration](docs/dri0041-migration.md)
- [Pi range-reader setup](docs/pi-range-setup.md) and [range tests](docs/range-test.md)
- [Depth/heave tests](docs/heave-test.md) and [GUI instructions](docs/depth-gui.md)
- [Motor GUI](docs/motor-gui.md), [motor tests](docs/motor-test.md), [troubleshooting](docs/motor-troubleshooting.md)

## Limits and stopping

Motor commands are signed PWM requests, not measured thrust/current. Motor mode is limited
to 50%; heave mode to 40%. Confirm mounted motor direction before feedback control. Heave
positive effort must thrust downward. Default heave depth envelope is -5 to 60 cm and
requires adjustment for the actual test fixture before motion. Start with Ki=0.

Motor-mode continuous commands require PING renewal and stop/disarm after 1 second without
renewal. Timed motor pulses stop at their deadline. Heave trials use bounded run deadlines
(up to 30 seconds) and pressure/depth fault checks, not a firmware communication watchdog.
The GUI requests STOP on browser heartbeat loss while the server/USB link work. Losing
USB/server cannot guarantee STOP delivery; use the physical motor-power disconnect if needed.
Range failure currently does not stop heave control. Boot/reset output behavior, electrical
compatibility, actual sensor accuracy and stopping latency require physical verification.

## Software checks

From the repository root:

```sh
python3 tools/run_tests.py
python3 -m unittest discover -s tools/motor_gui -p 'test_*.py'
python3 -m unittest discover -s tools -p 'test_range_sensors.py'
```

These use fake hardware; they do not prove physical performance. See docs/verification.md.
The ESP32 platform is pinned to espressif32 6.10.0 / Arduino 2.x LEDC APIs. The vendored
Blue Robotics MS5837 1.1.1 library adds checked transactions and retains its MIT license.
Keep build outputs, .venv, credentials and machine-specific settings out of Git. Record
revision, wiring, supply voltage, conditions and CSV paths with every hardware trial.

## Pressure-sensor model configuration

The connected unit's calibration (C1=30486) and in-air diagnostics match the 30BA
conversion: Bar30 gives ~1013.3 mbar; Bar02 gives an implausible ~50.7 mbar. Physical
product-label confirmation is pending. Current DEPTH_SENSOR_MODEL in board_config.h
is 0 (Bar30/MS5837-30BA); use 1 for an actual Bar02/MS5837-02BA. Both depth_test and
heave_test use this setting. Do not select a model merely to hide an invalid reading;
confirm hardware and validate against a ruler-measured water depth before motor control.
The I2C wiring and air-zero procedure are the same. Changing model requires rebuild,
upload, reconnect and a fresh air zero. Depth/temperature compensation must match the sensor.
