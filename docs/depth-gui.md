> For the current SEN0140 replacement hardware, start with [team testing workflows](team-testing-workflows.md). This older guide does not establish combined SEN0140 motor/sensor support.

# Depth & Heave GUI

**Current map: v4.** Distance sensors are read directly on Pi UART3/4/5. Use ESP32
heave_test plus the Pi GUI's --pi-ranges option. See pi-range-setup.md and full-pinout.md.
The old ESP32 range_test/heave_ranges build targets are superseded and removed.

Added October 22, 2026. This is a new screen in the existing local motor GUI,
not a separate service. It uses heave_test firmware and unified pin map v4.
No hardware tests, uploads or deployment to the Pi were performed during authoring.

## Start on the Mac

1. Follow wiring.md: LAT direction leads move to GPIO5/15, leaving GPIO21/22 for sensors.
2. With motor power off, build/upload heave_test using PlatformIO. Close Serial Monitor.
3. Double-click **Depth Tests.command** in the submarine-code folder. It creates a local
   Python environment if needed and installs the pinned pyserial dependency on first use.
4. Choose the ESP32 serial port and click **Connect depth firmware**.
5. The app sends STOP and STATUS and waits for the heave firmware's status. Wait for Ready.
   If another serial tool is open, close it. The app does not upload firmware for you.

You can also open **Motor Controls.command** and click **Depth & heave tests**.
Switching screens through the navigation link sends STOP and disconnects. Only one firmware
can run on the ESP32 at a time: motor controls use motor_test; depth/heave uses heave_test.
Use the updated source for both so they agree on pin map v2. The original motor GUI's
LIVE1/SET/PING firmware support was restored from the saved October 15 setup bundle;
its one-second motor-mode heartbeat lease is separate from heave_test's timed runs.
The motor-mode cap remains 50%; the depth/heave cap is 40%.

## Start on the Raspberry Pi

Copy the updated submarine-code source bundle to the Pi. Update the files in the installed
project with motor power off and the old GUI stopped; preserve the Pi's existing .venv and
other local test data. The changed files include tools/motor_gui, firmware, docs, and launchers.
Do not merely refresh an old running GUI process: restart it using the updated files.

From ~/submarine-code:

```sh
.venv/bin/python tools/motor_gui/app.py --no-browser --depth --pi-ranges --port 8765
```

Use the existing SSH tunnel/bridge to view http://127.0.0.1:8765/depth on your laptop.
It remains bound to the Pi's localhost; do not expose the server on the public network.
Do not start duplicate servers on port 8765. If .venv is not already set up, install
requirements from tools/requirements.txt using the team's existing setup procedure.

## Run tests through the screen

- **Sensor calibration:** motor power off, sensing face stationary in air. Check the air
  confirmation and click Zero. Wait for completion. Set Known depth in cm, place the face
  at that ruler-measured depth, and click Measure a 20-second hold. The result gives mean,
  signed error and standard deviation. Repeat at 0/10/20/30 cm and return to air. Each hold
  result is also included by Save activity log. Return-to-zero offset is the error at 0 cm.
- **Motor interference / heave pulses:** verify both motor directions first. Check the wet
  fixture confirmation. Choose signed percent and milliseconds, then Run one pulse. The
  GUI arms and waits for acknowledgement before sending the pulse. No repeated pulses.
- **One-shot crossing:** choose deeper/shallower, threshold in cm, signed effort, pulse time,
  and total window. Start on the opposite side. One crossing triggers one pulse.
- **P / PI depth hold:** enter target in cm, Kp, Ki and duration. Begin with Ki=0, near target;
  only then add a small integral gain. Example defaults are not tuned controller gains.
- **STOP ALL:** available while connected; requests immediate stop and confirms stopped status.
  Spacebar also requests stop while focus is outside form fields/buttons. Unchecking the
  wet-fixture confirmation requests STOP. No test restarts automatically.

All five motor signals can stay connected with pin map v2. Only VL/VR actuate in depth
mode. The BNO085 bus allocation is reserved; its data/control are not integrated yet.

## Readings and records

Live depth is shown in cm; CSV depth is in metres. Pressure is mbar and temperature °C.
The graph shows measured depth and the target during HOLD over the latest 60 seconds.
VL/VR values are software PWM requests, not measured speed or thrust. A stale or invalid
reading disables motor-test start. The server also rejects out-of-range/non-finite values,
missing confirmations and stale data regardless of browser controls.

Save readings CSV downloads up to 36,000 readings (~one hour at 10 Hz), including invalid
rows with nan fields. Save activity log downloads the latest 500 command/event messages
and calibration hold summaries. Download before reconnecting or closing the app; these
buffers are in memory, not automatic disk recording. The chart retains 1,800 recent samples.
The 20-second calibration calculation is done in the open browser; keep the page open and
connected throughout the hold. This is a descriptive measurement, not an automatic pass/fail.

## Limits

Effort ±40%, pulse <=3 seconds, hold/crossing window <=30 seconds. Default fixture depth
bounds -5 to 60 cm, hold targets 5 to 55 cm. See heave-test.md for motor startup effort,
physical setup and tuning details. The old L298N results do not establish DRI0041 wet
starting effort; the 40% ceiling is a command limit, not a calibrated thrust or current limit.

Browser heartbeat loss requests STOP after 2 seconds while the local server and serial link
work. USB/server loss cannot guarantee STOP delivery: heave_test then relies on sensor/depth
fault checks and the original bounded run deadline, up to 30 seconds. There is no heave
firmware communication watchdog. A physical power disconnect remains necessary.

## Verification

20 GUI/controller tests pass, including the existing motor/show tests and new depth protocol
tests for confirmed zeroing, acknowledgement ordering, validation, cancellation, stale-data
handling and unsupported firmware. Portable firmware tests pass; motor_test and heave_test
build with PlatformIO. JavaScript syntax checks pass. The disconnected browser screen was
visually checked. Sensor readings, actual motion and stopping latency require hardware tests.

```sh
python3 -m unittest discover -s tools/motor_gui -p 'test_*.py'
python3 tools/run_tests.py
```

## Pi-owned distance readings

All three distance sensors connect to the Pi header. The Mac launchers do not read the
Pi header remotely. To see ranges alongside depth, use the Pi-hosted GUI through the
SSH tunnel with --pi-ranges enabled. Follow pi-range-setup.md before launching it.
The Pi reader has separate serial ports, a separate thread and its own CSV buffer, so
ESP32 disconnect/reconnect does not erase range results. Save range CSV works before
ESP32 connection; it includes UTC plus Pi-service elapsed milliseconds. These timestamps
are not synchronized with ESP32 uptime. No obstacle-avoidance behavior is enabled.
