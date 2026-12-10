# Submarine teammate handoff — 2026-12-10

**Start here.** Current goal: demonstrate hands-off depth hold at **20 cm** measured
from the water surface to the Bar30 sensing face. The Dec 10 tank run demonstrated powered control at a 30 cm target. The
20 cm target remains to be demonstrated.

## Run the app

1. Clone this repo on the Mac and open **Open Submarine Control.command**. It opens
   [Submarine Control](http://127.0.0.1:8773/). Enter your Pi's SSH destination and
   click **Connect**. The Pi and Mac must be on a reachable network and your SSH
   key must already have access. **Force reconnect** replaces a stale tunnel.
2. Click **Upload Pi code** from any tab. This sends the runner and panel without
   flashing the ESP32. The Pi needs Python 3 with pyserial.
3. If the ESP32 still has older firmware, first disconnect the motor-driver
   supply and keep the Pi and ESP32 powered by USB. In **Reset and firmware**,
   choose **Build & install ESP32 firmware**. This builds the
   `water_class_suite` PlatformIO target and installs the matching Pi code.
   Use this only for firmware changes or first install. See the
   [full operator guide](docs/submarine-control.md) for details and reset options.
4. Confirm that the left horizontal driver stays disabled through power-up and
   ESP32 reset before reconnecting motor power. It previously spun unexpectedly
   during a powered upload. The operator later reported about one second of
   startup enable at **driver 1/A ENA / GPIO25**. The issue is unresolved.
   Post-boot software status alone does not establish the physical signal during startup.

## Use the controls

| Tab | Procedure |
| --- | --- |
| **Manual Motors** | With the sub secured, propellers removed and startup verified, select a motor and direction. Set the pulse within your **Bench limits**. All pulses the motors individually. The local update supports up to 100% PWM with matching ESP32 firmware and 3 s per pulse. The earlier firmware supports 50%. |
| **Live Sensors** | Start pressure and temperature readings with the motors off. Click **Zero in air** with a dry sensing face for relative depth. Use a ruler to check readings at known tank depths and record motors-off drift after ballast changes. |
| **Depth Hold** | Select target cm, hold time and maximum power. Start level in air. Wait for zero and the lowering countdown, then release with about 10 s left and keep the retrieval line slack. The patched hold uses the installed polarity and logs a two-second motors-off baseline that allows steady drift. A timed hold defaults to 20 cm for 30 s. |

Continuous hold is optional. The Pi runs and logs locally even if the Mac loses
Wi-Fi. Wet firmware disarms on surfacing, stale pressure/drive data, or Stop.
It needs an explicit new Start. The Bar30 cannot sense hull or propeller clearance.
Keep the motor tests and retrieval procedure observable in the tank.

The **Hold 10 s, ascend up to 5 s** mode starts with one click while dry.
After air zero, lower level to the target depth and release promptly. The Pi
detects sustained immersion, allows 10 seconds to clear the sub, then records a
motors-off baseline before holding. It runs and logs independently of
the Mac. The final ascent uses the selected power ceiling and ends on surfacing,
a fault, Stop, or the five-second limit. The runner then checks for disarm and
zero output on all five motors.
The depth-hold controls allow up to 100% PWM with matching ESP32 firmware.
The runner checks the board's advertised wet limit before arming. Older firmware
supports up to 50%.

**Camera** offers a 10-second dry recording. **Record with 10 s hold and ascent**
starts the onboard camera before air zero and saves video with the run for
playback after reconnecting. The physical Camera Module 3 still needs to pass
the dry checkout. See the [camera instructions](docs/submarine-control.md#record-and-replay-the-onboard-camera).

## What the last tests showed

- **Dec 10 tank demo:** The operator reported the sub stayed level. The continuous
  run recorded 2,663 hold samples at a 30 cm target and stopped on surfacing.
  The logged depth RMS error was 6.3 cm. [Run logs](data/depth-hold-2026-12-10/run-20261210T174610.269199Z/).
- **Bench:** 15 completed runs, one failed connection attempt, and 19 logged pulses
  were recovered. The final sweep reports 50% PWM for each individual 3 s pulse.
  The operator observed forward commands pushing the sub forward on HL/HR, up on
  VL/VR, and left on LAT. Paired forward vertical commands therefore correspond to
  decreasing depth. Verify that behavior independently after propulsion changes
  before using any depth-hold mode. Earlier assisted water-pulse data is not a
  valid thrust calibration.
- **Earlier 20 cm attempt:** Continuous run `20261209T222629.310859Z`, 30% selected
  ceiling, stopped before arming. The runner incorrectly included a +1.763 cm sample received before
  `ZERO COMPLETE`. The 25 valid post-acknowledgment samples ranged from
  −0.237 to +0.581 cm, within the unchanged ±1.5 cm acceptance band. All
  reported motor outputs were zero. The local runner now validates only valid
  post-acknowledgment samples (at least 12); offline replay and host tests pass.
  The air-zero fix was uploaded and both subsequent runs that reached air zero
  passed that step.
- **Dec 9 follow-up runs:** The first run had no Bar30 firmware reply. The second
  passed air zero but failed all three settling windows and never armed. The
  last run settled at 51.8 cm, armed, and reported one 25% vertical direction
  pulse. The sensor then surfaced during the direction check. The firmware
  disarmed and the hold never started. The pressure trace cannot establish what
  caused the ascent. [Recovered Pi logs](data/depth-hold-2026-12-09-followup/).
- **Earlier tank runs:** One sank past the original start window, another included
  someone pushing the sub, and the last untouched run before the firmware update
  floated to around 6.7 cm and did not arm. Re-measure motors-off drift after any
  ballast or trim change. The test UI records vehicle mass, ballast and notes.

Saved evidence: [bench sessions](data/bench-2026-12-09/),
[earlier depth-hold CSV](data/depth-hold-2026-12-09/samples.csv),
[earlier summary](data/depth-hold-2026-12-09/summary.json) and
[earlier tank run](data/earlier-water-test-2026-12-08/).
Reported PWM is a controller output, not measured RPM, thrust, or current.

## Where to change things

- [water_test_settings.json](tools/water_test_settings.json) holds per-channel
  polarity and defaults. Use `-1` to reverse a channel; rerun direction checks
  after changing either vertical motor or the physical setup. The app can upload
  local settings when **Include motor-direction settings** is checked.
- [water_test.py](tools/water_test.py) handles run sequencing, Bar30 zero, direction
  checks, and pulse-and-coast depth control. The controller checks both current
  depth and its short-horizon projection against the deadband.
- [water_class_suite.cpp](firmware/src/water_class_suite.cpp) implements bench and
  wet motor commands, pressure telemetry, and independent ESP32 stop deadlines.
- [tools/water_panel/](tools/water_panel/) contains the Mac SSH bridge, Pi HTTP
  server, and UI. Pi logs live under `~/water-test/results/`.

Run the host checks from the repo root:

```sh
python3 tools/run_tests.py
python3 tools/test_water_test.py
python3 tools/test_class_suite.py
python3 tools/test_sub_console.py
python3 tools/test_camera_record.py
pio run -d firmware -e water_class_suite
```
