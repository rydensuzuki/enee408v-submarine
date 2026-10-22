# Big Ole Motor Boats: ESP32 bench firmware

> **Full-system update:** Use [full-pinout.md](docs/full-pinout.md) for pin map v3,
> including all three SEN0598 sensors. It keeps the v2 motor and I2C assignments,
> adds separate UART wires, and requires GPIO0/2/12 reset resistors and signal-level
> verification. The v2 motor-only pin budget did not include the range sensors.
> Range-only testing: `range_test`; combined depth GUI: `heave_ranges`.

Five independently uploadable C++/Arduino test programs for the classic ESP32 in the PDR.
Target: generic ESP32 Dev Module, ESP32-WROOM, 4 MB flash. The presentation says ESP-32D,
not an exact development-board SKU. Verify the actual board matches this classic ESP32
assumption before upload. This is not an ESP32-S3 or PSRAM/WROVER pin assignment.

## Update for the team — depth GUI and pin map v2

**Before uploading the updated firmware:** with USB and motor power disconnected,
move lateral driver IN1 from GPIO22 to **GPIO5** and IN2 from GPIO21 to **GPIO15**.
Leave LAT PWM on GPIO4; other motor wiring stays unchanged. GPIO21/22 are now the
shared sensor bus. Read [wiring.md](docs/wiring.md) for startup-pin requirements.
Old firmware must not be used with the new wiring.

For the new tests, upload **heave_test**, close Serial Monitor, then double-click
**Depth Tests.command** and connect the ESP32. On the Pi, restart the updated GUI
and open **/depth** through your existing tunnel. See [depth-gui.md](docs/depth-gui.md).
Motor mode retains its 50% ceiling; depth/heave trials use a separate 40% ceiling.
These are experimental tests; physical validation and controller tuning remain.

## Quick start in VS Code

1. Install VS Code and the PlatformIO IDE extension.
2. Open `Submarine.code-workspace` in VS Code. The firmware, instructions, and laptop tools appear as separate folders.
3. Review `firmware/include/board_config.h` and wire according to `docs/wiring.md`.
4. Connect the ESP32 by a USB data cable. Keep motor battery disconnected during upload.
5. Under Project Tasks select `motor_test`, `depth_test`, or `heave_test`, then Build and Upload.
6. Open Monitor at 115200 baud. Commands are uppercase and must end with newline.

Equivalent terminal commands, from `firmware/`:

```sh
pio run -e motor_test
pio run -e motor_test -t upload
pio device monitor -b 115200
```

Replace `motor_test` with `depth_test` for the sensor program. If auto detection selects
another board, append `--upload-port /dev/cu.YOUR_PORT` to the upload command.
Close any other serial monitor before upload or before running the laptop logger.

## Motor control GUI

Double-click `Motor Controls.command` in Finder to open the USB motor controls in your browser. Close Serial Monitor first. See `docs/motor-gui.md` for setup and operation. The GUI provides continuous independent motor controls and five axis mixer presets. Upload the updated motor_test firmware once to enable its heartbeat watchdog; it reads the installed PWM limit and does not connect or upload automatically.

## Motor test: first run

With a secured motor and suitable underwater test fixture, start with driver 1 channel A
only. Follow `docs/motor-test.md`; test a low effort before increasing within the limit.
Send one command per line:

```text
STATUS
ARM
MOTOR HL 0.15 1000
```

After a maximum of 1000 ms **including ramp-up**, outputs stop and disarm automatically.
The motor may not turn at this effort; measure its starting threshold instead of assuming
that PWM equals thrust. Re-arm for every pulse:

```text
ARM
MOTOR HL -0.15 1000
STOP
```

Available names: HL, HR, VL, VR, LAT. Current source output ceiling: 0.50 (older uploads may still report 0.30 or 0.40). Duration: 1–3000 ms.
`STOP`/`DISARM` immediately stop all motors. Boot is disarmed. Any malformed command
stops and disarms. HELP and STATUS do not extend pulse duration. A new valid motion
command replaces all previous requested outputs. Timed MOTOR/AXIS/MIX commands stop at their deadline without a heartbeat. Continuous GUI SET commands require PING renewals and stop/disarm after 1000 ms without renewal. See docs/motor-gui.md for controls and watchdog behavior.

Paired testing, after confirming each motor's physical direction:

```text
ARM
AXIS HEAVE 0.20 1500
ARM
AXIS YAW 0.15 1500
ARM
MIX 0.20 0 0.10 0 0.05 1500
```

MIX order: surge, sway, heave, yaw, roll, duration. Outputs are uniformly scaled if
combined commands exceed the bench limit. This is an initial geometry mixer, not calibrated
thrust allocation. Motor inversions are in the pin table. STOP is immediate; normal
commands ramp at 0.5 effort/second. Reversal ramps to zero and waits at least 150 ms.

## Depth test: first run

Use unified pin map v2 in docs/wiring.md; keep motor power off initially.
The sensor firmware initializes all five motor channels and holds them off. Mount Bar02 correctly with its rear kept dry. Upload `depth_test`.
The program streams pressure/temperature with depth `nan` until you explicitly zero it.
With the sensing face in air, send:

```text
ZERO
```

It averages 25 readings (~5 seconds), announces the reference pressure, and streams
depth in meters relative to that baseline. Move to measured water depths and back to air.
Send INIT after a sensor disconnect; then ZERO again in air. See `docs/depth-test.md`.

CSV columns: timestamp_ms, pressure_mbar, temperature_c, depth_m, valid, status.
Messages beginning with # are comments. A valid row requires plausible readings and a
completed zero. It does not certify per-conversion bus integrity (see limitations below).

To log from your laptop, install `tools/requirements.txt` in a local Python environment:

```sh
python3 -m pip install -r tools/requirements.txt
python3 tools/depth_logger.py --port /dev/cu.YOUR_PORT --output data/depth-trial.csv
```

The logger saves data rows to CSV and all device messages to a companion `.serial.log`.
It prompts you to place the sensor in air before sending ZERO. Ctrl+C ends logging.

## Segmentation

- `board_config.h`: pins, limits, density, timing.
- `BenchCore`: portable mixer, number parsing, elapsed-time checks, reversal ramp,
  pressure-to-depth conversion, bounded serial line parsing.
- `MotorDriver`: DRI0041 GPIO/PWM adapter.
- `motor_test.cpp`: bounded command-driven test program; no sensor dependencies.
- `depth_test.cpp`: Bar02 zero/log test; all motor channels held off.
- `firmware/test`: desktop tests without a connected ESP32.
- `tools`: laptop logging utilities.
- `docs`: wiring and repeatable test procedures.

The pinned PlatformIO ESP32 platform uses Arduino ESP32 2.x LEDC APIs. Do not upgrade
Arduino to 3.x without adapting the PWM adapter. Keep dependency versions pinned after
successful team builds.

## Verification and limitations

Run portable tests from this folder:

```sh
python3 tools/run_tests.py
```

These check mixer limits, depth units, reversal delay, timer wraparound, invalid numbers,
and line overflow. The actual motor program is also exercised with fake GPIO, time, and
serial interfaces to check arming, pulse expiry, STOP, replacement, and serial flooding. Physical PWM behavior, polarity, current, stopping, and depth accuracy
still require hardware tests. `docs/verification.md` records build verification.

The upstream sensor library blocks about 40 ms and does not return per-read I2C status.
This program checks address acknowledgement and broad bench plausibility, but cannot
prove every conversion was received intact. Do not connect this unchanged logger to a
closed-loop controller. Future integrated firmware needs checked transactions, bounded
sensor scheduling, stale-data handling and a mission/fault policy. The new heave_test program implements
checked acquisition and bounded experimental control; pin map v2 removes the overlap.

Motor outputs depend on MCU execution. Add suitable pull-downs on driver inputs so reset
and boot cannot float them; verify their effect with the electrical team. The physical
battery disconnect remains the way to stop power if firmware hangs.

## Team source control

Private team repository: https://github.com/rydensuzuki/enee408v-submarine. Keep firmware and future Pi software in the same repo;
add `pi/vision`, `pi/missions`, and `pi/communication` when those programs are implemented.
Use branches for motor tests, depth tests, and integration; review changes before merging.
Record commit/revision, pin map, battery voltage, and hardware version with each test.
Keep small CSV logs; store large videos outside Git. Do not commit `.pio`, credentials,
or machine-specific serial-port settings.

## Hardware references

- [PlatformIO esp32dev board](https://docs.platformio.org/en/latest/boards/espressif32/esp32dev.html)
- [DRI0041 pinout/specifications](https://wiki.dfrobot.com/dri0041/)
- [DRI0041 direction/brake example](https://wiki.dfrobot.com/dri0041/docs/18958)
- [Bar02 wiring and sealing](https://bluerobotics.com/store/sensors-cameras/sensors/bar-depth-pressure-sensor/)
- [Blue Robotics MS5837 library](https://github.com/bluerobotics/BlueRobotics_MS5837_Library)

## Combined sensor + vertical motor tests (October 21)

Use the new `heave_test` environment for checked Bar02 acquisition, two-motor pulses,
one-shot depth triggers, and bounded PI trials. Start with [the staged procedure](docs/heave-test.md).
Unified pin map v2 allows all motor signals to stay connected; only VL/VR actuate.
Move LAT IN1/IN2 to GPIO5/15; GPIO21/22 are shared sensor I2C. See docs/wiring.md.
`tools/heave_console.py` saves the combined stream and allows manual commands.
The local checked MS5837 1.1.1 library replaces the registry dependency for sensor builds.

## Depth & Heave GUI

Double-click **Depth Tests.command**, or open the motor GUI and choose **Depth & heave tests**.
Upload `heave_test` first, then select the ESP32 port and connect. The screen offers air
zeroing, 20-second calibration statistics, live depth/target graph, timed motor pulses,
one-shot depth triggers, P/PI trials, STOP ALL and CSV downloads. Instructions for Mac
and Raspberry Pi are in [docs/depth-gui.md](docs/depth-gui.md). Firmware switching is manual;
the app does not upload or run a test merely by opening the page.

## Three distance sensors

Use [the full v3 wiring map](docs/full-pinout.md), then follow
[range-test.md](docs/range-test.md). Upload `range_test` for serial-only range tests
with all motor outputs held off, or `heave_ranges` for front/side/rear range display
and CSV in the depth GUI alongside pressure and bounded heave tests. No obstacle
avoidance or IMU orientation acquisition is enabled by these additions.
