> For the current SEN0140 replacement hardware, start with [team testing workflows](team-testing-workflows.md). This older guide does not establish combined SEN0140 motor/sensor support.

# Bar02 + two vertical motors: staged depth-control tests

**Current map: v4.** Three SEN0598 sensors are read on the Pi; ESP32 pressure/heave
uses heave_test. See full-pinout.md and pi-range-setup.md. The earlier ESP32 range
images are superseded; no range wires should remain on ESP32 GPIO0/2/12.

Prepared October 21, 2026. Assumes the existing Bar02/MS5837-02BA, classic
ESP32-WROOM, and DRI0041 setup. Confirm labels before uploading; a Bar30 or a different
motor interface needs changes. No physical tests have been performed by this code run.

## Wiring and upload

Use unified pin map v4 in full-pinout.md. All five motors can remain signal-connected;
this test initializes all channels but actuates only VL/VR. LAT direction wires must
move to GPIO5/15 before using this firmware. Bar02/BNO085 share GPIO21/22. This is a
heave experiment, not full vehicle/IMU control. Keep motor power off for calibration.

| Connection | ESP32 GPIO |
|---|---|
| Bar02 SDA / SCL | 21 / 22 |
| VL PWM / IN1 / IN2 | 32 / 33 / 18 |
| VR PWM / IN1 / IN2 | 19 / 16 / 17 |

Use existing wiring.md for power, logic reference, waterproof mounting and control return.
Both vertical driver channels must be DRI0041-compatible. The October 20 actuation report
only confirms HL/HR operation, not these vertical channels. Keep motor power disconnected
for upload. From firmware/:

```sh
pio run -e heave_test -t upload
pio device monitor -b 115200
```

Or use tools/heave_console.py --port PORT --output data/trial.serial.log to send commands
and save the entire stream. Install tools/requirements.txt first. Choose a new log filename
for each run. The old depth_logger.py supports ONLY depth_test, not this program.

## 1. Static sensor calibration, motors off

Send ZERO with the sensing face in air; wait for ZERO COMPLETE (~2.5 seconds). Baseline
is the mean of 25 pressure readings. Initialization selects the 02BA conversion model;
this is not automatic model identification. Depth is positive downward, meters relative
to air zero, using freshwater density 997 kg/m³. Temperature and pressure are logged too.

Hold at ruler-measured 0, 0.10, 0.20, 0.30 m for 20 seconds each, then return to air.
Repeat three times without zeroing between holds. Record sensing-face depth, timestamps,
mean error, standard deviation, maximum error and return-to-zero offset. Agree on the
required depth tolerance before judging pass/fail. Keep rear sensor connections dry.
Repeat a fixed-depth hold while gently changing vehicle pitch/roll.

## 2. Sign, startup effort and motor interference

Secure the vehicle in water with clearance; keep an accessible motor-power disconnect.
First verify individual VL and VR directions with motor_test (unified pin map v2) before loading heave_test and restoring this fixture wiring.
Adjust each MOTOR_PINS inverted flag if needed. Positive VL AND VR must thrust DOWN.
A wrong sign converts negative feedback into positive feedback.

Hold the sensor fixed at ~0.20 m. Send one line at a time:

```text
ARM
PULSE 0.10 1000
```

It stops and disarms after 1 second INCLUDING ramp-up. Repeat with negative effort and
then increase in small steps up to 0.40 as needed. Each trial needs a new ARM. Record motor starting
threshold, voltage/current, pressure spikes, noise, resets and actual thrust direction.
With the sensor fixed, a depth change correlated with motor operation suggests vibration,
flow pressure at the port, electrical interference or supply problems, not vehicle motion.
Reposition the port away from propeller wash if necessary.

## 3. Open-loop heave response — recommended before depth switching

Trim near neutral buoyancy, with a slack recovery tether and clear travel envelope.
Start at ~0.20–0.30 m. Repeat short positive and negative PULSE tests. Log effort and
actual depth response, rise/fall speed and motion after power stops. The output is a
normalized PWM request, NOT calibrated thrust. At 0.5 effort/second ramp rate, reaching
0.40 takes ~0.8 s. A pulse below motor startup effort may produce no motion.

## 4. Optional one-shot depth trigger

```text
ARM
TRIGGER ABOVE 0.25 -0.10 800 10000
```

ABOVE means depth numerically >= threshold (deeper); BELOW means <= (shallower).
After starting on the opposite side, crossing 0.25 m triggers one upward 800 ms pulse.
If already beyond the threshold at command time, it must leave and re-enter to fire.
The 10 second window includes waiting AND motor time; whichever deadline arrives first
stops/disarms. It never repeatedly toggles on a noisy boundary. Move the secured fixture
through the threshold first to verify behavior. This is a trigger test, not a depth controller.

## 5. P-only, then PI hold

Choose a target away from surface and floor. Example starting experiment, NOT tuned gains:

```text
ARM
HOLD 0.25 0.5 0 10000
```

This requests a 10 second P-only hold at 0.25 m. Positive error = target minus measured
depth = request downward effort. Kp units are normalized effort/metre. Observe direction,
overshoot and oscillation. Start near the target with a small displacement. Stop and reduce
Kp if oscillatory. Once P-only behavior is satisfactory, try a small Ki, for example:

```text
ARM
HOLD 0.25 0.5 0.02 10000
```

Ki units are effort/(metre·second). Increase it gradually only to remove persistent offset.
PI updates on fresh samples at approximately 10 Hz. Integral resets for each run and STOP;
conditional integration limits windup at the output ceiling. There is no buoyancy feedforward,
velocity damping, roll stabilization or deadband compensation yet. Symmetric PWM may give
unequal thrust; vehicle trim and motor matching matter. This is an initial experiment,
not a tuned autonomous depth controller.

## Limits and failure tests

- Boot is disarmed. STOP / DISARM immediately requests zero output. Malformed commands stop.
- Maximum effort is ±0.40; pulse <=3 s; HOLD/trigger window <=30 s. No heartbeat is required:
  USB loss lets the existing run finish only until its deadline; it does NOT stop immediately.
- Fixture depth envelope is -0.05 to 0.60 m; targets 0.05 to 0.55 m. Change MAX_DEPTH in
  heave_test.cpp for measured tank clearance BEFORE testing. This is a motor-stop envelope,
  not collision avoidance or automatic surfacing. A stopped negatively buoyant AUV can sink.
- Sensor faults latch off until INIT followed by a new air ZERO. Failed/short I2C transfers,
  implausible readings, sample acquisition >=150 ms, or data age >=350 ms stop a run.
- Checked reads do not provide ADC CRC or detect every plausible corrupted/stuck sample.
  Blocking sensor conversion takes ~40 ms plus bus operations; STOP/deadline servicing can
  be delayed during a read. This is not a hard real-time or independent hardware cutoff.
- With MOTOR POWER OFF, exercise unplugged sensor, malformed command, STOP, reset, run expiry
  and USB disconnect. Then repeat stopping checks on a restrained wet fixture before free motion.

CSV: timestamp_ms,pressure_mbar,temperature_c,depth_m,valid,mode,target_m,vl,vr.
Modes: 0 idle, 1 pulse, 2 trigger, 3 hold. vl/vr are ramped software output requests,
not measured motor speed. target_m is meaningful only in HOLD. Rows beginning # are events.
Keep firmware revision, wiring, inverted flags, tank geometry, air zero time, test commands,
battery voltage and mounting conditions alongside every log.

## Library change and references

lib/CheckedMS5837 vendors Blue Robotics library tag 1.1.1 with its MIT license. Local
changes make init reject failed/short transfers and read() return bool, aborting on failed
conversion commands or short ADC reads. Compensation math is unchanged. Both depth_test
and heave_test use this local library. Standalone depth_test ignores read's new return
value and retains its original documented limitations; use heave_test for checked acquisition.

- https://github.com/bluerobotics/BlueRobotics_MS5837_Library/tree/1.1.1
- https://bluerobotics.com/learn/bar-sensors-guide/

## Design cross-check — October 22, 2026

Checked the Notion design/setup pages at the user's request:

- [Depth & orientation sensing](https://app.notion.com/p/3fe5b79e68128176a552c74066c64ff8)
  specifies Bar02, BNO085 and classic ESP32. This confirms the planned depth sensor used
  by this firmware. BNO085 is not used in this initial heave test.
- [Propulsion & motor drivers](https://app.notion.com/p/3fe5b79e6812818aa874eed70fdebe89)
  specifies BM70 reversible brushed thrusters, two vertical motors for heave/roll,
  and planned DRI0041 drivers. Its October 19 L298N bench status predates the local
  October 20 report confirming HL/HR actuation after one DRI0041 replacement.
  Neither record confirms DRI0041 installation on VL/VR.
- [Motor and Depth Sensor Testing](https://app.notion.com/p/3f35b79e681281cea446fd8dafc62783)
  confirms VL 32/33/18, VR 19/16/17 and the historical LAT/I2C GPIO21/22 conflict
  resolved by pin map v2 (LAT IN1/IN2 now GPIO5/15).
  It records propeller-on L298N tests in air where all motors hummed without starting
  at 20%, and VL/VR started at 40%. Those are historical L298N observations, not
  DRI0041 underwater thresholds. The initial cap was 20%; it was raised to 40% at Ryden's request.
  Do not interpret that as a sensor or PI failure. Establish the vertical motors'
  actual DRI0041 starting efforts with restrained pulse tests before tuning PI;
  revise the cap only after characterizing that setup. No automatic minimum-effort
  boost is implemented.

The planned design matches the code's sensor and processor assumptions. Actual received
part markings, installed vertical drivers and mounted thrust direction still require
physical checks; the Notion design does not establish those as-built facts.

## GUI controls

These tests are now available through the existing motor GUI's **Depth & heave tests**
screen. Use **Depth Tests.command**, upload heave_test, then connect from the screen.
See depth-gui.md for the full GUI workflow, calibration statistics and CSV downloads.

## Pressure-sensor model configuration

The connected unit's calibration (C1=30486) and in-air diagnostics match the 30BA
conversion: Bar30 gives ~1013.3 mbar; Bar02 gives an implausible ~50.7 mbar. Physical
product-label confirmation is pending. Current DEPTH_SENSOR_MODEL in board_config.h
is 0 (Bar30/MS5837-30BA); use 1 for an actual Bar02/MS5837-02BA. Both depth_test and
heave_test use this setting. Do not select a model merely to hide an invalid reading;
confirm hardware and validate against a ruler-measured water depth before motor control.
The I2C wiring and air-zero procedure are the same. Changing model requires rebuild,
upload, reconnect and a fresh air zero. Depth/temperature compensation must match the sensor.
