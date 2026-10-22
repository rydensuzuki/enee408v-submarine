# Verification — October 6, 2026

Both actual ESP32 targets compiled and linked successfully with PlatformIO:

- motor_test: SUCCESS
- depth_test: SUCCESS

Pinned platform: espressif32 6.10.0, esp32dev board, Arduino ESP32 2.0.17 framework.
Sensor dependency: BlueRobotics MS5837 Library 1.1.1.

Desktop C++ tests passed for mixer combinations and scaling, finite numeric parsing,
duration bounds, timer wraparound, pressure-to-depth units, reversal pause, and serial
line overflow recovery.

The actual motor program was also run with fake Arduino GPIO/clock/serial interfaces.
Tests passed for boot-disarmed behavior, rejected unarmed motion, pulse expiration,
immediate STOP, paired heave, replacement of previous motor outputs, rejected malformed
commands, and deadline enforcement despite serial flooding. These tests verify program
behavior, not physical PWM signals or motor electronics.

Python utility syntax checks passed. Logger CLI help was exercised with pyserial installed.
No connected board was uploaded; no motors or sensors were physically tested. The team
must verify the board model/pins, motor polarity/current, input pull-downs, and sensor
accuracy using the included procedures.

## October 22, 2026 — depth/heave GUI and unified pin map v2

- `python3 tools/run_tests.py`: passed mixer/parser, motor live lease, heave controller,
  pin uniqueness and checked sensor transaction tests.
- `python3 -m unittest discover -s tools/motor_gui -p 'test_*.py'`: 20 tests passed.
- PlatformIO builds from this repository copy: motor_test, depth_test, heave_test all passed.
- New and existing GUI JavaScript syntax checks passed; local HTTP routes, request
  authentication and wrong-profile command rejection passed smoke checks.
- Disconnected Depth & Heave screen visually checked. No physical hardware was connected,
  firmware uploaded, or Pi deployment performed during this verification.
- Motor-mode effort ceiling preserves main's 50%; heave_test remains limited to 20%.
- Wiring migration is required before upload: LAT IN1/IN2 move from GPIO22/21 to GPIO5/15.

## Depth/heave cap update

Raised the heave firmware and GUI pulse/trigger ceiling from 20% to 40% at Ryden's
request. P/PI output saturation uses the same 40% firmware limit. Motor mode stays at
50%. Example commands and default form values still start below the ceiling; the cap
is not an automatic startup boost or a minimum output. GUI validation also respects
an older connected firmware's lower reported limit. Tests cover ±40% acceptance,
41% rejection, and lower installed-firmware limits.

## Full range-sensor allocation — 38-pin WROOM

Ryden confirmed a 38-pin ESP32 board with GPIO0 exposed and requested use of the existing
ESP32 without UART expansion. Pin map v3 reserves all three SEN0598 UART pairs plus USB,
I2C, motor controls and the optional IMU interrupt. Input/output roles and all assignments
are checked in source/tests. GPIO0 open-drain configuration and explicit UART1 pin routing
are covered by fake I/O tests. GPIO0/2/12 reset pull resistors and actual signal voltage
compatibility remain hardware prerequisites, not results of these software tests.

- All five PlatformIO targets build: motor_test, depth_test, heave_test, range_test,
  heave_ranges (pinned espressif32 6.10.0 / Arduino 2.0.17).
- Portable tests pass, including range reference frame 1953 mm, checksum/resynchronization,
  sequential scheduling, no-echo, timeout, stale data, timer wrap and GPIO/UART routing.
- The heave program tests also pass with range acquisition enabled and all range replies
  absent: motor deadline/stop behavior still passes in the fake-hardware harness.
- 22 Python GUI/controller tests pass, including range freshness/invalid-data handling
  without overwriting pressure depth. JavaScript syntax and disconnected GUI rendering pass.
- No physical sensor UART voltage, reset rise time, boot/upload, wet sonar, interference,
  pressure accuracy or actual motor movement/stop latency was measured here. No hardware
  upload/deployment was performed. No IMU driver or obstacle-avoidance policy was added.

## Pin map v4 — distance sensing moved to Raspberry Pi 4

Supersedes the earlier v3 ESP32 range-interface build and pin-budget notes.

- All three distance sensors now use Pi 4 UART3/4/5; Device Tree nodes and TX/RX pins
  checked against Raspberry Pi's BCM2711 DTS/overlay documentation. Device discovery
  uses sysfs/of_node identity rather than assumed ttyAMA numbering.
- ESP32 GPIO0/2/12/35/36/39 are explicitly checked unassigned at compile time.
  GPIO5/15 remain LAT motor direction pins. Optional IMU INT remains GPIO34.
- ESP32 range_test/heave_ranges modes, adapters and their mode-specific tests are removed.
  Current motor_test, depth_test and heave_test all build with the pinned PlatformIO target.
- Portable ESP32 tests pass, including motor live lease and timed heave fault/stop checks.
- Eight Pi reader tests pass using fake serial/devices: checksum/partial frame recovery,
  independent UART settings, CSV, no echo/out-of-range/timeout/checksum errors, stale data,
  open/IO failure isolation, round-robin thread shutdown, model guard and device discovery.
- Twenty-one existing GUI/controller tests pass. JavaScript syntax and local HTTP routes,
  disabled reader/CSV state, non-Pi startup rejection and disconnected GUI rendering pass.
- GUI range collection is independent of the ESP32 controller; its API snapshot and CSV
  now come from the separate Pi service. It issues no motor commands. Actual concurrent
  sensor/GUI performance on the Pi, electrical voltage compatibility, overlays/permissions,
  wet acoustic behavior and motor stopping latency still require hardware validation.
- No Pi boot configuration, wiring, deployment or ESP32 upload was performed here.
