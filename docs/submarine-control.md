# Submarine Control

Open **Open Submarine Control.command** on your Mac. The app is at
`http://127.0.0.1:8773/` and stays open even when the Pi drops off Wi-Fi.

## Connect or install

- Enter the Pi's SSH address and click **Connect**. Use **Force reconnect** to replace a
  stale tunnel. You can change the address to a known IP if hostname lookup fails.
- **Upload Pi code** is on every tab. It sends the Mac workspace's current runner and
  panel code to the Pi. It does not flash the ESP32. To also send edited motor directions,
  check **Include motor-direction settings from the Mac on upload** under **Reset and firmware**.
- If the ESP32 doesn't have the classroom firmware yet, isolate the motor-driver supply
  and choose **Build & install ESP32 firmware**. The Mac builds the current source using
  PlatformIO, uploads it, and verifies the data. Do this only for a firmware change or
  a first install. You can switch between the three tabs without reflashing.
- **Restart Pi panel** restarts the test service after the active test has stopped.
  **Reset ESP32** pulses the board reset through USB. Keep motor-driver power isolated
  before resetting or flashing. Inspect the left horizontal driver's startup enable
  before any powered bench or wet test. A software disarmed status does not prove its
  physical enable stayed low at reset.

## Run a test

- **Manual Motors:** Secure the sub and remove the propellers out of water. Select a
  motor, direction, power and pulse length. **Bench limits** sets the maximum for both, up to 50% and 3000 ms. **All** runs the five motors one at a
  time. Watch the physical shaft as the panel reports commanded output.
- **Live Sensors:** Start readings with all motors off. Watch pressure and temperature.
  Click **Zero in air** with the Bar30 dry to see a relative depth. Use **Stop current
  test** when done, or start a powered test to close the sensor-only reader.
- **Depth Hold:** Enter target depth in cm, hold time (5–120 s) and maximum output
  (5–50%). The hold timer begins after launch and thrust verification. Start with the
  Bar30 sensing face in air, then follow the lower/release countdown. Leave the sub
  untouched after release. You can run the direction check alone before a hold, or
  let the hold verify it when fresh compatible results are unavailable. Continuous
  mode stops and disarms when the sensor surfaces or pressure/drive data goes stale.
  Saved runs include a plot and CSV under **Test status**.

The selected settings apply to the next run. Stop an active run before changing its
settings, firmware, or Pi service.


## Use the logs to compare ballast and motor response

Open **Run notes and weight** before starting. Record the total mass and installed ballast
in grams if measured, and give each trim arrangement a short label. Use notes for the
fore/aft ballast placement, tether tension, propeller changes, and whether anyone touched
the sub. After changing ballast, first compare the motors-off drift. Depth Hold takes a
new drift baseline and skips cached thrust direction from a different recorded
configuration.

Every test writes `samples.csv`, `events.jsonl`, a raw serial log, and a configuration
record in its Pi result directory. **Test status** has the depth and per-motor plots and
downloads. Bench traces come from repeated tagged PWM snapshots without requiring a
pressure reading. Wet traces contain pressure, temperature, depth, estimated vertical
speed, per-motor commands, and the channels reported by the firmware. Older firmware
reports only the wet vertical channels, which remain usable; upgrade the ESP32 to log
all five in the wet trace. Reported PWM does not measure RPM, thrust, current, or battery
sag. Compare results only with comparable launch depth, trim, and release conditions.
