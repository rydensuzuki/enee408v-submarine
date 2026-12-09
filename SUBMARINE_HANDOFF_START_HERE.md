# Submarine teammate handoff — 2026-12-09

**Start here.** Current goal: demonstrate hands-off depth hold at **20 cm** measured
from the water surface to the Bar30 sensing face. The control code and test tooling
are in place. No successful powered depth hold has been recorded yet.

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
   during a powered upload. The cause is unresolved. The mapped enable is
   **driver 1/A ENA / GPIO25**. Post-boot software status alone does not establish
   the physical signal during startup.

## Use the three tabs

| Tab | Procedure |
| --- | --- |
| **Manual Motors** | With the sub secured, propellers removed and startup verified, select a motor and direction. Set the pulse within your **Bench limits**. All pulses the motors individually. The board ceiling is 50% and 3 s per pulse. |
| **Live Sensors** | Start pressure and temperature readings with the motors off. Click **Zero in air** with a dry sensing face for relative depth. Use a ruler to check readings at known tank depths and record motors-off drift after ballast changes. |
| **Depth Hold** | Select target cm, hold time and maximum power. Start level in air. Wait for zero and the lowering countdown, then release with about 10 s left and keep the retrieval line slack. Run **Check thrust direction only** first if polarity evidence needs refreshing. A timed hold defaults to 20 cm for 30 s. |

Continuous hold is optional. The Pi runs and logs locally even if the Mac loses
Wi-Fi. Wet firmware disarms on surfacing, stale pressure/drive data, or Stop.
It needs an explicit new Start. The Bar30 cannot sense hull or propeller clearance.
Keep the motor tests and retrieval procedure observable in the tank.

## What the last tests showed

- **Bench:** 15 completed runs, one failed connection attempt, and 19 logged pulses
  were recovered. The final sweep reports 50% PWM for each individual 3 s pulse.
  The operator observed forward commands pushing the sub forward on HL/HR, up on
  VL/VR, and left on LAT. Paired forward vertical commands therefore correspond to
  decreasing depth. Preserve automatic fresh hands-off polarity verification;
  earlier assisted water-pulse data is not a valid thrust calibration.
- **Latest 20 cm attempt:** Continuous run `20261209T222629.310859Z`, 30% selected
  ceiling, stopped before arming. During air zero the apparent depth reached
  +1.76 cm, outside the ±1.5 cm acceptance band. All motor outputs were zero.
  Review the pressure trace with the sensing face dry and held still before
  changing the air-zero checks.
- **Earlier tank runs:** One sank past the original start window, another included
  someone pushing the sub, and the last untouched run before the firmware update
  floated to around 6.7 cm and did not arm. Re-measure motors-off drift after any
  ballast or trim change. The test UI records vehicle mass, ballast and notes.

Saved evidence: [bench sessions](data/bench-2026-12-09/),
[latest depth-hold CSV](data/depth-hold-2026-12-09/samples.csv),
[latest summary](data/depth-hold-2026-12-09/summary.json) and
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
pio run -d firmware -e water_class_suite
```
