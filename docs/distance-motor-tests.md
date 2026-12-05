# Temporary ESP32 distance-to-motor tests

One **SEN0598 3 m underwater UART sensor**, directly on the laptop-connected classic ESP32. This is an alternate test profile; the normal v4 Pi range architecture is unchanged. A new Bar02 has been purchased and is awaiting arrival (Ryden, October 27).

## Temporary wiring

Disconnect all power while changing wires. Disconnect the pressure sensor and IMU from GPIO21/22. Disconnect this sensor's UART wires from the Pi: never attach two UART transmitters to the same line.

| SEN0598 wire | Temporary connection |
|---|---|
| Red VCC | Regulated 5 V supply; **not 3V3** |
| Black GND | ESP32 GND and supply GND |
| White TX | ESP32 GPIO21, configured as UART2 RX |
| Yellow RX | ESP32 GPIO22, configured as UART2 TX |

Use actual GPIO labels, not header positions. The UART uses 115200 baud, 8N1; firmware sends 0x55 and validates the four-byte reply/checksum. No Wire/I2C initialization occurs in this profile.

**Check signal levels before connecting:** manufacturer power specification is 5–24 V, but UART voltage compatibility is not established in its published table. ESP32 GPIO is not 5 V tolerant. Measure sensor TX disconnected from ESP32 and use suitable level translation if necessary; also verify the sensor recognizes ESP32 3.3 V TX. A regulated USB/board 5 V pin is usable only if its supply arrangement and current headroom are known; do not connect competing supplies to that pin.

Keep the v4 motor assignments:

| Motor | PWM / IN1 / IN2 |
|---|---|
| HL | 25 / 26 / 27 |
| HR | 14 / 13 / 23 |
| VL | 32 / 33 / 18 |
| VR | 19 / 16 / 17 |
| LAT | 4 / 5 / 15 |

Driver reference/return wiring remains as documented in wiring.md. GPIO5/15 startup behavior still requires external enable pull-downs and physical reset checks.

## Upload and open

1. Leave motor power OFF; connect laptop USB directly to ESP32.
2. Open the existing Submarine.code-workspace. PlatformIO → Project Tasks → **distance_motor_test → Build → Upload**. Close Serial Monitor afterward.
3. Double-click **Distance Tests.command**, or run:

```sh
python3 tools/motor_gui/app.py --distance
```

4. Open the reported local URL ending in `/distance`, refresh ports, select ESP32 and click **Connect distance firmware**. Only this firmware profile is accepted. Connecting requests STOP/STATUS, never motion.
5. Submerge the sensor and a suitable target in water; verify ruler-measured range before enabling motor power. SEN0598 measures reflector clearance, not surface-referenced depth. A bottom-facing sensor only approximates depth change under fixed bottom geometry and orientation.

## Experiments, in order

### 1. Sensor only

Motor power off. Compare several known underwater distances and use the 20-second hold capture for mean, error and standard deviation. CSV preserves raw millimeters and invalid rows. Recheck geometry if echoes disappear; missing echoes are not interpreted as clear space.

### 2. Fixed pulse

Secure and submerge the selected motor(s), confirm direction and clear travel. Select an individual motor first. A 10% / 1000 ms pulse is the starting example, not a guaranteed starting effort. Raise effort deliberately only as needed, within ±40%. Verify Stop All, deadline and reset. Test firmware/USB loss stopping in a restrained fixture before free movement.

### 3. Variable distance-to-effort mapping

Default for the short fixture: 1 inch → 0%, 6 inches → 20%, so 3.5 inches → 10%. Effort interpolates linearly, clamping at the endpoint values outside the interval. Adjust distances and endpoint efforts in the GUI. Endpoints must share a sign or be zero; changing sign reverses electrical motor direction. Motor outputs ramp at 50 percentage points/s, so short transients will lag the requested value. No automatic startup boost is applied.

Start with a stationary secured motor and move a separate submerged target. This tests sensor-driven variable actuation without assuming the vehicle moves toward or away from the target correctly. HEAVE sends the same signed effort to VL/VR; SURGE sends the same effort to HL/HR. Verify mounted thrust directions before using pairs. Unselected motors remain zero.

### 4. One-shot crossing

Choose closer/farther, threshold, effort, pulse time and total window. Start on the opposite side. The first crossing fires once, then stops/disarms. Starting already past the threshold does not fire. Noise may produce a crossing; this bench test has no persistence/hysteresis filter. The total window includes waiting and pulse time.

## Stops and limits

- Starts disarmed; each test needs fresh valid range and ARM acknowledgement.
- ±40% effort; pulse ≤3 s; timed mapping/crossing window ≤30 s; continuous FOLLOW has no run deadline.
- Firmware stops/disarms on STOP, checksum/no-echo/out-of-range/timeout, range older than 350 ms, missing USB command PING for 750 ms, deadline or malformed motion command.
- Browser sends heartbeat to server; server renews firmware lease only during an active test with recent browser activity and telemetry. Browser heartbeat loss is detected after 1 s, with the 750 ms firmware lease as a separate fallback. USB loss is not an instantaneous stop.
- In continuous FOLLOW only, invalid/no-echo/stale range immediately zeros all outputs, then three consecutive valid readings resume the same run. STOP, browser/USB lease loss, reconnect and power reset disarm and never auto-restart. Timed tests still disarm on invalid range.
- GUI output numbers are firmware PWM values, not RPM, thrust or measured motor current.
- Keep physical power disconnect accessible. Software tests do not prove actual motor stopping latency.

## Return to normal wiring

With power disconnected, remove this sensor from GPIO21/22, restore pressure/IMU I2C and reconnect range sensors to the Pi according to full-pinout.md. Upload the appropriate normal firmware. For the incoming Bar02, change DEPTH_SENSOR_MODEL from 0 (Bar30) to 1 (Bar02), rebuild/upload and perform fresh validation/zeroing. This temporary profile does not use DEPTH_SENSOR_MODEL.

References: https://wiki.dfrobot.com/sen0598/ and https://wiki.dfrobot.com/sen0598/docs/18120 (checked October 27, 2026).

## Short fixture update — October 27

GUI distance inputs, live readings and hold statistics use inches, with a 0–6 inch graph. Defaults: known distance 3 inches, mapping 1–6 inches, crossing 3 inches. The SEN0598 rated minimum is 20 mm (0.7874 inch), so use 0.8 inch or farther for valid tests; zero clearance cannot be validated with this sensor. Measure from the sensing face. GUI converts inches to firmware millimeters (6 inches = 152.4 mm); raw CSV stays in millimeters. Firmware and normal v4 wiring are unchanged.

## Continuous heave update

At Ryden's request, continuous mode pauses outputs on invalid/no-echo/out-of-range/checksum/timeout or stale range and resumes after three consecutive valid replies (about 0.3 seconds). The 750 ms command lease remains mandatory even while paused. Stop All cancels the run permanently until a new start. The GUI defaults now map 1 inch to 20%, 6 inches to 0%. Select HEAVE for VL/VR together; press Run continuous variable effort when the secured submerged fixture and motor power are ready.

The first timed heave attempt recorded 29 active samples over about 2.8 seconds, both firmware PWM outputs reaching 18.02%, then a no-echo shutdown. Ryden reported hearing startup but neither motor physically ran; this is not a propulsion pass. Keep the 20% limit until deliberately establishing starting effort with short pulses. If motors only hum, stop the continuous test rather than leaving them stalled.
