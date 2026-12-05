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

## Initial live pressure connection — October 22, 2026

User confirmed Mac USB connected, motor power OFF, pressure sensor in air, LAT direction
pins 5/15, sensor SDA/SCL 21/22. Board enumerated as CP2102 at /dev/cu.usbserial-0001.
Existing motor_test reported all five outputs zero. Uploaded heave_test; Bar02 conversion
reported ~50.56 mbar and correctly latched the sensor fault with vertical outputs zero.
A temporary sensor-only diagnostic (no motion commands) verified calibration CRC/PROM:
C0=24577, C1=30486, C2=29567, C3=18858, C4=19084, C5=28653, C6=26841. Bar30 conversion
reported 1013.3–1013.4 mbar in air; Bar02 reported 50.65–50.68 mbar. This supports using
30BA conversion; physical product labeling and ruler-depth validation remain pending.

Current default model is explicit in board_config.h and shared by both pressure programs.
Also widened the Bar30 warm-temperature dT square to 64-bit before multiplication;
a CRC-valid PROM fixture with synthetic warm ADC data now tests 45.50 °C compensation.
Portable firmware tests passed, and the corrected heave image was uploaded successfully.
Air ZERO completed through the GUI; a later ~25-sample window had mean -1.207 cm and
standard deviation 0.236 cm relative to that zero. This is an initial air observation,
not validated water-depth accuracy. No motor actuation or wet calibration was performed
in this initial connection step. The latest user-confirmed motor power state was OFF.

At a later idle observation the reported depth was -3.75 cm relative to the earlier zero,
with vertical outputs 0/0. Sensor position/handling was not reconfirmed for that observation.
The reference therefore needs rechecking after thermal/handling stabilization and against
known water depths before treating the depth scale or drift as validated. Firmware and
GUI software checks pass; this does not constitute successful closed-loop or motor testing.

## October 27, 2026 — temporary single-sensor ESP32 distance/motor tests

- Added isolated distance_motor_test profile: SEN0598 UART2 RX21/TX22 replaces I2C only for this fixture; existing motor assignments and normal Pi range architecture retained.
- Compiled ESP32 firmware successfully with pinned PlatformIO toolchain.
- Portable firmware harness passes for boot disarm, selected outputs, linear mapping/clamping, trigger crossing/no initial fire, malformed/over-limit input rejection, no automatic resume, sensor checksum/no-echo/timeout/stale stops, independent command lease, deadline and timer wrap.
- 26 GUI/controller unit tests pass, including wrong-firmware rejection, fresh-range/setup requirements, acknowledged start, pending-command cancellation and heartbeat behavior.
- JavaScript syntax and HTTP route/authentication/wrong-profile/unavailable-port smoke checks pass. Disconnected UI visually inspected; motion buttons disabled.
- Firmware uses 40% cap, 750ms command lease, 350ms range freshness bound and 30s maximum run; these checks do not measure physical stop latency or validate wet ranging or motor response.
- See distance-motor-tests.md for wiring, procedures and restoring normal Bar02/Pi wiring.

Live follow-up: upload succeeded after user confirmed motor power off; USB GUI reached stopped/disarmed Ready and all five outputs zero. No valid range at handoff and no motors run. Added bounded STATUS retry regression; final GUI/controller suite: 27 tests passed.
