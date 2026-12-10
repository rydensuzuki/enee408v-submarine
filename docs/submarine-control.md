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
  motor, direction, power and pulse length. **Bench limits** allows up to 100% PWM
  with matching ESP32 firmware and up to 3000 ms. Older firmware supports up to 50%.
  **All** runs the five motors one at a time. The motor ramps toward the selected
  PWM, so a short pulse may end before reaching it. Watch the physical shaft as
  the panel reports output.
- **Live Sensors:** Start readings with all motors off. Watch pressure and temperature.
  Click **Zero in air** with the Bar30 dry to see a relative depth. Use **Stop current
  test** when done, or start a powered test to close the sensor-only reader.
- **Depth Hold:** Enter target depth in cm, hold time (5–120 s) and maximum PWM
  (5–100% with matching ESP32 firmware). The Pi checks the board's advertised wet
  limit before it arms. Older firmware supports up to 50%. The hold timer begins
  after launch and a two-second motors-off baseline. The baseline accepts steady
  rise or sink and rejects excessive pressure noise. Start with the Bar30 sensing
  face in air, follow the countdown, and leave the sub untouched after release.
  Hold uses the installed polarity: forward vertical commands raise the sub.
  Confirm that direction independently after a propulsion change. Continuous
  mode stops and disarms when the sensor surfaces or pressure/drive data goes stale.
  Saved runs include a plot and CSV under **Test status**.
- **Hold 10 s, ascend up to 5 s:** Start while the sub is dry and the Mac can
  reach the Pi. Wait for the air-zero prompt, then lower level to the target
  depth and release with the line slack. The Pi detects immersion and waits at
  least 10 seconds with motors off before recording the baseline. It uses the
  installed polarity to attempt a 10-second hold, then ascends at the selected
  power for up to 5 seconds and disarms. Surfacing or a fault can end the run
  earlier. Wait for **Air zero complete** on the Mac while the sensing face is
  still dry. At that point Wi-Fi can disappear immediately. The Pi detects
  immersion over its USB connection to the ESP32, runs the sequence, and saves
  the logs locally. The Mac's Stop button requires a connection. After recovery,
  use **Connect** or **Force reconnect** and open the saved run. If the link
  drops before the air-zero prompt, the launch state is unknown. Check the run
  status before lowering the sub or issuing another Start.

The selected settings apply to the next run. Stop an active run before changing its
settings, firmware, or Pi service.


## Record and replay the onboard camera

Use the Pi 4 CSI camera connector and Camera Module 3. Power down the Pi before
attaching the ribbon. The camera modes use the Raspberry Pi OS system Python
packages `python3-picamera2` (with `PyavOutput`) and `python3-av`. The ordinary
depth-hold demo works independently of those packages. Upload the Pi code to
install the recorder alongside the runner.

1. In **Camera**, select **Preview and record 10 s** while dry. Check focus and framing
   through the housing. This checkout can run with the ESP32 unplugged. Disconnect
   the Mac link if desired. Reconnect and select the saved run to play the clip.
2. For a recorded wet run, use **Depth Hold**, set target and power, confirm the existing
   wet setup, and select **Record with 10 s hold and ascent**. The Pi checks for
   a decodable frame on disk before starting air zero. Lower the sub only after
   the GUI reports **Air zero complete**. The camera and runner work locally
   throughout immersion. A camera fault after launch is reported with the video result.
3. After surfacing, reconnect and select the run under **Test status**. Play or
   scrub the video alongside the depth plot. Depth at the playhead uses the nearest
   valid sample and is approximately aligned using the Pi clock at the first
   encoded frame. Video and telemetry are saved in the same Pi result directory.
   A camera error alongside a playable clip can indicate partial footage.

The default capture is 960 × 540 at a requested 20 frames/s, with H.264 video
in `camera.mp4`. Allow 96 MiB free on the Pi before starting. The camera records
onboard even while the Mac preview and Stop button are offline.

## Use the logs to compare ballast and motor response

Open **Run notes and weight** before starting. Record the total mass and installed ballast
in grams if measured, and give each trim arrangement a short label. Use notes for the
fore/aft ballast placement, tether tension, propeller changes, and whether anyone touched
the sub. After changing ballast, first compare the motors-off drift. The depth-hold
run records its own drift baseline. The run log shows requested and reported PWM:
short correction pulses can end before the ESP32 reaches the requested output.

Every test writes `samples.csv`, `events.jsonl`, a raw serial log, and a configuration
record in its Pi result directory. **Test status** has the depth and per-motor plots and
downloads. Bench traces come from repeated tagged PWM snapshots without requiring a
pressure reading. Wet traces contain pressure, temperature, depth, estimated vertical
speed, per-motor commands, and the channels reported by the firmware. Older firmware
reports only the wet vertical channels, which remain usable; upgrade the ESP32 to log
all five in the wet trace. Reported PWM does not measure RPM, thrust, current, or battery
sag. Compare results only with comparable launch depth, trim, and release conditions.
