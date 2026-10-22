# Three SEN0598 tests — Raspberry Pi reader

First follow full-pinout.md v4 and pi-range-setup.md. All three sensors are on Pi 4
UART3/4/5; no distance-sensor wires go to ESP32. The old ESP32 range_test/heave_ranges
images are removed from the current build configuration. Do not upload old binaries.

## Range-only test

With motor power off, run from the updated repository on the Pi:

```sh
.venv/bin/python tools/pi_ranges.py --output data/range-trial.csv
```

Use a new output filename. Ctrl+C stops the reader. It sends 0x55 to one sensor per slot
and validates the FF/high/low/sum reply. Distances are millimetres; 1953 mm = 195.3 cm.

Start with only FRONT wired in water, normal to a broad flat target. Hold at ruler-measured
10, 30, 50 and 100 cm (within tank size), recording at least 20 results per hold. Measure
sensor-face-to-target distance. The other two missing sensors should report OPEN_ERROR
or TIMEOUT as applicable, while FRONT continues. Repeat for SIDE and REAR.

Then connect all three and place targets at different known distances. Move one target
at a time and verify the FRONT/SIDE/REAR labels. Assess cross-talk, reflections, tilted
surfaces and smaller objects. Sequential pings do not prove interference is absent.

Statuses:

| Status | Meaning |
|---|---|
| OK | Checksum-valid measurement between 20 and 3000 mm |
| NO_ECHO | Sensor returned checksum-valid zero; air may produce this |
| OUT_OF_RANGE | Received distance outside configured measurement bounds |
| TIMEOUT | No accepted frame within 100 ms |
| CHECKSUM | Corrupt candidate frame(s), with no accepted frame before deadline |
| OPEN_ERROR | UART cannot open; check overlays, permissions or another reader |
| IO_ERROR | An opened port failed; result invalid and port will reopen after backoff |

Only OK is valid. A missing reading is not zero distance and not clear space. A valid
checksum cannot identify the reflector or detect every plausible corrupted/delayed reply;
the protocol has no measurement sequence number.

## GUI plus depth/heave tests

Stop the standalone reader. Upload current ESP32 heave_test; close Serial Monitor.
Start the Pi GUI with --pi-ranges as described in pi-range-setup.md. All three range
readouts appear independently of ESP32 connection; then connect the ESP32 for pressure
and bounded heave tests. Save range CSV records results including invalid rows.

First hold all sensors fixed and compare sensor noise with motors off versus during
short restrained pulses. Then follow heave-test.md for controlled vehicle motion.
The heave cap stays 40%, motor-only mode stays 50%. No obstacle avoidance or IMU
orientation acquisition was added. Physical results must be recorded separately.
