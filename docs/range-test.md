# Three SEN0598 range tests

Read **full-pinout.md** first. This direct design requires the confirmed 38-pin WROOM
board with GPIO0 exposed, reset pull resistors, and verified UART signal voltages.
The range sensors are not Bar02 pressure sensors and do not use I2C.

## 1. Electrical and boot checks, motor power off

- Verify the sensor UART voltage/interface before connecting ESP32 signal pins.
- Connect regulated 5 V sensor power and ground; follow the FRONT/SIDE/REAR UART table.
- Confirm GPIO0 high and GPIO2/12 low at reset with all three sensors connected/powered.
- Confirm USB enumeration, reset and firmware upload still work with sensors connected.
- If the board fails to boot, remove sensor connections with power off and inspect the
  strap levels/interface loading. Do not repeatedly change motor wiring to diagnose it.

## 2. Sensor-only program

Upload **range_test**. This initializes all five motor outputs and holds them off;
it does not implement ARM or any motion command. Open Serial Monitor at 115200 baud.
After 600 ms, readings stream automatically:

```text
# RANGE,615,FRONT,1953,1,OK
# RANGE,815,SIDE,0,0,NO_ECHO
# RANGE,1100,REAR,0,0,TIMEOUT
```

Columns after RANGE: timestamp_ms, sensor, distance_mm, valid, status. 1953 mm = 195.3 cm.
A missing response is TIMEOUT, not zero distance. NO_ECHO is a checksum-valid zero report;
the manufacturer says air testing can produce zero. It does not prove a clear path.
CHECKSUM means no accepted frame before the deadline after a corrupt candidate.
OUT_OF_RANGE means outside 20–3000 mm. UART_ERROR means transport setup/send/read failure.
A last accepted reading must be treated stale after 1500 ms by a consumer.

Start with only FRONT connected in water, approximately normal to a broad flat target.
Hold at ruler-measured 10, 30, 50, 100 cm (within tank size), log at least 20 readings per
hold. Measure sensor-face-to-target distance, not enclosure center. Check repeatability
and missed responses. Repeat for SIDE, then REAR. Dry air is not a range accuracy test.

Connect all three and repeat against different known targets. Confirm labels correspond
to physical sensors by moving one target at a time. Unplug one SENSOR's signal with motor
power off, then run again: its readings should fail while the other two keep updating.
Test tilted surfaces and different reflector sizes. The sensor can see the wrong surface;
a valid checksum does not identify the reflector. Assess acoustic interference in water.

## 3. Combined pressure + ranges + vertical motors

Upload **heave_ranges**, close Serial Monitor, start the existing GUI and open
**Depth & heave tests**. Connect using the depth-firmware button. Front/side/rear values
will appear automatically alongside depth, with missing/stale values shown as unavailable.
Save range CSV records all received range results, including invalid rows; download before
reconnecting. The range log retains at most 36,000 result rows in memory.

Perform pressure air zero and the existing staged heave-test procedure. First hold the
sensors fixed and compare range/depth noise with motors off and during bounded pulses;
then test vehicle movement in a restrained wet fixture. The heave limit remains 40%.

Range invalidity does NOT currently stop a heave trial: ranges are observational here;
pressure/depth checks still govern heave safety. No obstacle avoidance, localization,
three-axis autonomy or IMU control is implemented. Do not interpret an unavailable range
as clear space. Firmware range results carry no sequence ID from the physical sensor, so
a sufficiently delayed plausible reply cannot always be distinguished from a new one.

The original heave_test image still works for pressure-only tests with range sensors
connected electrically but not polled. motor_test retains all five motor controls, with
range sensors unpolled. Select the image appropriate to the current test; all use the same
v3 pin registry. Firmware switching requires upload and GUI reconnection.
