> For the current SEN0140 replacement hardware, start with [team testing workflows](team-testing-workflows.md). This older guide does not establish combined SEN0140 motor/sensor support.

# November 3: battery checkout and constant-depth tank test

Use **Battery and Tank Tests.command** in the submarine-code folder. Both tests use
one new `integration_test` firmware image and the same GUI; no reflash between tests.
It combines the existing checked Bar30 acquisition, October 29 LSM9DS1 telemetry,
and heave P/PI state machine. This is implemented software, not a completed wet test.

## Hardware configuration

Classic ESP32-WROOM, DRI0041 brushed-motor drivers, five BM70 thrusters,
LSM9DS1 at 0x6B/0x1E, Bar30/MS5837-30BA at 0x76. Both sensors share SDA21/SCL22.
The build uses `DEPTH_SENSOR_MODEL=0` for **Bar30**, not Bar02. No pressure multiplier.
Use the existing [full pin map](full-pinout.md) and [driver wiring](wiring.md).

| Motor | PWM | IN1 | IN2 |
|---|---:|---:|---:|
| HL | 25 | 26 | 27 |
| HR | 14 | 13 | 23 |
| VL | 32 | 33 | 18 |
| VR | 19 | 16 | 17 |
| LAT | 4 | 5 | 15 |

LAT direction wires must be on **5/15**, freeing 21/22 for I2C. Do not flash/use
`distance_motor_test` with the I2C sensors connected; it reuses those pins as UART.
Range sensors stay on the Pi and are not needed for either test.

ESP32 remains USB-connected to the laptop for control/telemetry. Motors use the
battery through the drivers. Use the documented DRI0041 logic reference/control
return wiring; keep motor current out of breadboard rails. The software does not
measure battery voltage/current or prove the battery/power wiring is correct.

## Upload and launch

Disconnect motor battery power for upload. Close every other serial monitor/dashboard.
From the `submarine-code` folder:

```sh
~/.platformio/penv/bin/pio run -d firmware -e integration_test -t upload
```

Then double-click **Battery and Tank Tests.command**. It creates a local Python
virtual environment and installs `tools/requirements.txt` on its first run. Alternative:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements.txt
.venv/bin/python tools/motor_gui/app.py --integration
```

Select the ESP32 USB serial port and click **Connect combined firmware**. Wait for
Ready and live pressure/IMU data. If the port is absent, check the USB data cable.
The app opens disconnected and does not automatically send motion commands.
Older motor, heave, and sensor-only images cannot run the combined controls.

## Test 1: sensor readings with motor battery connected

1. With motor power off and the pressure sensing face stationary in air, confirm
   the air checkbox and click **Zero sensor in air**. Wait for zero completion.
   Raw pressure, temperature, and IMU readings are available before zeroing;
   motor commands require zeroed depth and fresh readings from both sensors.
2. With motors stopped, use **Calibrate gyro while stationary** if desired. Roll
   and pitch are gravity/gyro estimates in sensor axes. Yaw is relative and drifts;
   magnetometer readings are displayed but not used as a calibrated heading.
3. Check pressure depth against a ruler at the sensing face (10/20/30 cm), then
   return to air without re-zeroing. The GUI can summarize each 20-second hold.
   Several-centimeter Bar30 discrepancies from earlier tests remain unresolved;
   air zero alone does not validate depth accuracy.
4. Secure the assembly for wet motor tests, give propellers clearance, and make
   the physical battery disconnect accessible. Enable motor battery power and
   compare stationary sensor readings before/after power-on.
5. Confirm the fixture/direction checkbox. In **Test 1**, select HL, HR, VL, VR,
   or LAT; choose signed effort and a 100–3000 ms pulse. Each pulse operates
   just one motor, ramps output, then stops/disarms. Try both signs. Start low;
   the initial 10% value may be below the startup threshold. The cap is 40%.
   A pulse includes ramp time (0.5 effort/second), so 40% takes about 0.8 s.
6. Repeat with the sensor fixed while motors run to check pressure disturbances,
   IMU noise, read errors, or ESP32 resets. Observe actual rotation/thrust;
   displayed PWM is a software request, not measured speed or thrust.
7. Save **readings CSV**, **IMU JSONL**, **full serial log**, and activity log.
   The raw serial log includes five motor outputs, pressure, IMU, and device
   timestamps so interference can be correlated. Download before reconnecting
   or closing the server. Data are bounded in memory, not saved automatically.

## Test 2: depth readings trigger motors

Open **Depth → motors**. First use short paired pulses to confirm positive VL/VR
thrusts downward and negative thrusts upward. Then hold the sub at a marked depth
and capture a threshold with **Use stable reading here as threshold**. Move to the
opposite side before starting. Configure a deeper-than crossing with an upward
(negative) effort and a short pulse; move across the threshold while restrained.
It should fire once, stop, and disarm. Repeat separately for shallower-than crossing
with downward effort. Already being past the threshold does not immediately fire;
you must leave and re-enter. Check physical direction, timely stop, and pressure
noise during actuation. This validates the feedback path before continuous hold.

## Test 3: constant depth

Use after the depth/ruler check and restrained motor checks pass. Trim near neutral
buoyancy and use a slack recovery tether. Positive **both VL/VR** must move the sub
**downward**; verify mounted thrust, not just shaft rotation. Correct each inversion
in `board_config.h` and rebuild if necessary.

In **Hold depth**, enter the target in sensor-indicated cm, Kp, Ki, and duration. Start near the target,
with **Ki = 0**. Defaults are 25 cm, Kp=0.5 effort/metre, Ki=0, and 10 seconds;
these are initial experiments, not tuned gains. A small error may command less than
motor startup effort. Establish submerged response before increasing gains.

Click **Run timed depth hold**. ESP32 controls only VL/VR; HL/HR/LAT stay stopped.
The depth chart shows measured depth and target. After satisfactory P-only runs,
try small Ki to reduce a persistent offset. Integral anti-windup is included.
There is no roll/pitch/yaw stabilization, buoyancy feedforward, or thrust calibration.
IMU loss stops the run but orientation does not drive the motors.

Limits inherited from the heave test: target **5–55 cm**, depth stop envelope
**−5 to 60 cm**, output **±40%**, hold duration **up to 30 seconds**. These are
software fixture limits, not knowledge of the tank floor. Adjust MAX_DEPTH and
matching host/UI limits together before using a different envelope.

## Stops and faults

STOP ALL / Space outside inputs, run expiry, invalid commands, invalid/out-of-range
pressure, IMU loss, or stale sensor samples stop all five channels and disarm.
The host relays a heartbeat only while this control page is active. ESP32 expires
its **1-second USB heartbeat lease**, including if the server crashes or USB is
unplugged. Browser loss stops heartbeat forwarding after 1 second; firmware stops
about another second later. Browser-side STOP is additionally requested after
2 seconds. USB/I2C processing can add delay; this is not an independent cutoff.

Pressure faults require reinitialization and a fresh air zero. IMU reconnect can
recover acquisition, but motion never automatically restarts. Verify reset, Stop,
USB loss, and sensor faults with motor power off first, then on a restrained wet
fixture. Stopping motors does not prevent a negatively buoyant sub from sinking.

## Verification performed

ESP32 integration_test compiled successfully. Portable firmware tests cover all
five individual motors in both directions, other-channel isolation, stop, pulse
expiry, heartbeat loss and re-arm rejection, pressure/IMU faults, invalid inputs,
and vertical-only hold. GUI protocol tests cover capability checks, acknowledgement,
stale IMU rejection, heartbeat forwarding, fault stop, and reset. Existing firmware,
GUI, and orientation tests also pass. The disconnected page was checked in a browser.
No firmware was uploaded and no battery/tank test was performed during development.

References: [project hub](https://app.notion.com/p/3fe5b79e68128155bba1e8cf0dbf437d),
[Blue Robotics sensor guide](https://bluerobotics.com/learn/bar-sensors-guide/),
[DRI0041 vendor wiring](https://wiki.dfrobot.com/dri0041/).

## Focused GUI screens and recommended sequence

The combined GUI now has five separate screens. They share one USB connection and
keep collecting data in the background; switching out of an active motor test
requests STOP. Sensor-check settings stay available by returning to that screen.

1. **Sensor check:** motor battery off; raw readings, air zero, ruler repeatability,
   and stationary IMU. Verify depth increases with physical immersion and returns
   to the same reading at the same position.
2. **Battery checkout:** compare readings with battery off/on, then pulse each
   motor both ways on a secured wet fixture. Verify all channels, reset/Stop/lost
   USB behavior, and interference before paired feedback tests.
3. **Depth → motors:** paired sign checks, then one-shot threshold crossings in
   each direction. A crossing fires one bounded corrective pulse, not repeated
   on/off control. It separates sensor-to-motor correctness from controller tuning.
4. **Hold depth:** trim near neutral buoyancy; capture the stable sensor value at
   a marked physical depth. Begin near it with a short P-only run (Ki=0). Compare
   actual ruler depth before/after, recovery after a small displacement, and drift.
   Increase duration only after short runs behave. Add integral only if justified.
5. **Pi integration:** after a direct-USB test works, repeat the same test from
   the Pi, keeping the ESP32 pressure/IMU acquisition, feedback loop, motor outputs,
   and heartbeat stop unchanged. Check Pi reboot, host loss, and delayed/disconnected
   communications before adding camera/range workloads or mission logic.

**Using an offset reading:** a fixed repeatable sensor offset does not prevent
holding a fixed pressure-derived reading in this experiment. Unknown sensitivity
changes the effective controller gain; drift or motor-correlated port pressure
changes the physical depth associated with the target. Repeatability at one point
alone does not establish monotonic response or behavior under thrust. Keep the
correct Bar30 conversion model and air baseline, record physical depth separately,
and re-check after each baseline/restart. Do not air-zero while underwater or add
an arbitrary pressure multiplier to force agreement.

**Use stable reading:** averages the most recent ~2 seconds with motors stopped;
requires fresh, valid samples, at least 1.5 seconds of coverage, no >350 ms gaps,
standard deviation <=1 sensor-cm and peak-to-peak variation <=3 sensor-cm. These
are initial capture gates, not calibration/accuracy claims. The captured target
stays fixed until you change it. Hold targets remain limited to 5–55 sensor-cm.
The -5–60 sensor-cm stop envelope may not match physical tank boundaries when
readings are biased; use measured physical clearance and a restrained fixture.

For today's first stages, keep the laptop directly connected to ESP32. It removes
Pi power/network/deployment variables while validating wet control. The Pi can
later host this same GUI (`--integration`) and own the serial port. View it through
SSH port forwarding; the server binds loopback. Do not open a second program on
the same serial port. Wireless/network loss must remain a stopped-motors condition.

Additional GUI checks: pure JavaScript tests verify stable target capture, stale/
noisy/invalid rejection, unchanged target on rejected capture, and stop-before-page
switch. Run `node tools/motor_gui/test_integration_ui.cjs`. No firmware changes were
needed for the screen split or the existing one-shot threshold test.
