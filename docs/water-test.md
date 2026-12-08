# One-shot autonomous shallow-water test

Prepared 2026-12-08 for a 24.5-inch (0.6223 m) freshwater tank. This is experimental
system identification plus a conservative depth-hold attempt, not validated depth control.
Nothing starts automatically at boot or on reconnection.

## Before installation

Disconnect motor power; power Pi separately and connect ESP32 USB to Pi. Existing
pitch GUI must not own the serial port. Back up the existing ESP32 application before
flashing. Keep the known-good pitch application and restore instructions with the backup.
Build profile: firmware/platformio.ini environment water_pressure_only. Uses the Bar30/MS5837-30BA
and existing v4 DRI0041 wiring. This mode has no tilt cutoff. Only VL/VR receive nonzero commands.
The new source is independent of existing pitch/heave modes. Do not use the old Bar02 logger.

## Launch conditions

- Use a slack retrieval line and keep hands clear while the motors can run.
- Use a level starting pose. Aim for 20 cm (about 8 inches) above the sensing face.
- The launch check requires a sustained pressure rise during lowering. After that,
  motor pulses are permitted at any measured depth. The two direction checks must
  agree before closed-loop hold, including if the sub settles near the surface or floor.
- First perform the passive software/sensor check and a motors-disconnected rehearsal.
  Desktop tests do not establish physical motor direction or stop behavior.
- No other process may open /dev/ttyUSB0. Opening serial can reset ESP32.

## Set up the browser panel

From the checkout on your Mac, set the Pi SSH destination and copy the two components.
The Pi needs Python 3 with pyserial. The Mac panel uses your existing SSH key.

```sh
export WATER_TEST_PI='<pi-user>@<pi-address>'
ssh "$WATER_TEST_PI" 'mkdir -p ~/water-test/current ~/water-test/panel'
rsync -av tools/water_test.py tools/launch_water_test.py "$WATER_TEST_PI":~/water-test/current/
rsync -av tools/water_panel/ "$WATER_TEST_PI":~/water-test/panel/
./"Open Water Test.command"
```

Change the example destination to match your Pi. The browser opens at
`http://127.0.0.1:8770`. Click **Reconnect Pi** to establish the SSH tunnel and
start the Pi-side panel if needed, then click **Connect** for the passive check.
The page stays available on the Mac if the tunnel drops under water.

## Passive check (never arms)

    python3 ~/water-test/current/launch_water_test.py --check

Defaults to /dev/ttyUSB0. Checks WATER4 capability, live Bar30 pressure
and zero reported motor output in about six seconds. Check the printed result
directory for summary.json. Exit sends STOP.

## Wet launch — only when operator is ready

Keep sensing face in AIR, vehicle level, and propellers clear. Start the detached,
one-shot process (no sudo required):

    python3 ~/water-test/current/launch_water_test.py --confirm-zero-in-air

The launcher prints the PID, result directory and console-log path. It detaches from
SSH, inherits no terminal input, and never restarts at boot. Follow the printed console
log with `tail -f <console-log-path>` until calibration completes. A successful launch
acknowledgment means only that the process was created, not that checks passed.

Wait for **AIR ZERO COMPLETE** before lowering the sub. Hold it level at the starting depth, then
release with about 10 seconds left on the 35-second countdown. Keep the retrieval line slack
and hands clear after release. The countdown and settling checks continue if SSH drops.
Do not disconnect Pi/ESP32 power during the experiment.

Sequence: 6 s handshake, 5 s dry air zero, 35 s launch countdown and up to 18 s
to settle with motors off. Two pairs of short ±15% pulses, with opposite ordering,
must agree on thrust direction. Keep hands off for the entire settle, pulse and hold
sequence. A person pushing or holding the sub invalidates the response measurements.
The controller then holds a fixed 20 cm target for 30 s using short corrections and
coast periods. The initial deadband is ±2 cm and can grow if measured pressure noise
is larger. An inconclusive direction check ends the run before feedback. No thrust or
drift estimates from the prior manually assisted run are used.

Stop on a firmware fault, invalid/stale telemetry, ambiguous response, >8 mm baseline
noise, or >1.5 cm/s passive drift before arming. The motor driver limits commands to ±50%, and the current test requests
±15% pulses. Host DRIVE expires at 350 ms, heartbeat at 750 ms, and pressure freshness at 350 ms. ESP32 watchdog is 2 s, session
limit 150 s, Pi overall limit 145 s. No automatic rearm after a fault, reboot, or power loss.
The pressure-only mode does not detect excessive tilt.

At any time after reconnecting:

    kill -TERM <PID-printed-by-launcher>

Independent MCU timeouts stop outputs when the Pi process stops or hangs. Physical recovery
and power isolation remain the operator's responsibility while radio is unavailable.

## Retrieval and results

Retrieve using the line after ~2 minutes. Reconnect using your Pi’s SSH destination.
Do not assume Wi-Fi will work underwater. Results live under ~/water-test/results/run-UNIQUE:
samples.csv, serial.log, events.jsonl, summary.json. Live logs are line-flushed and fsynced
at normal completion/handled abort; abrupt power loss can lose buffered data or corrupt storage.
The summary reports the run status, direction checks and, when available, hold errors and fraction of readings within the deadband.
CSV contains raw pressure, temperature, depth, validity, reported VL/VR outputs, host command,
host target, hover bias and filtered velocity. No battery telemetry is available in this mode.
Serial includes firmware status. The summary includes the estimated
air-zero pressure when calibration passes. Repeated runs use fresh result directories.

Download to Mac:

    rsync -av "$WATER_TEST_PI":~/water-test/results/ ./water-test-results/

Next: plot depth/target, command/reported PWM, pressure and temperature, mark phase transitions,
and compare hold RMSE with the motors-off baseline before adjusting limits/gains.
