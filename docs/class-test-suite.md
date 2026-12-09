# Class test suite

Use one ESP32 image and one Mac panel for the whole class. All wet runs save their data on
the Pi and can continue through a Wi-Fi drop. Each test has its own **Start** because
moving between the bench and tank requires different preparation.

## Install once

1. Disconnect motor-driver power. Leave the separately powered Pi and ESP32 connected
   by USB. In particular, investigate the unexpected left horizontal start from December 8.
   At driver 1/A, check **ENA / GPIO25** through power-up and reset with motor power
   disconnected. The ESP32's disarmed status after boot cannot validate the physical signal
   before its firmware starts. Resolve the enable/wiring fault before any powered run.
2. On the Mac, use the kit with its included firmware, or build the `water_class_suite`
   PlatformIO environment from the repository. The Pi needs Python 3, pyserial, the
   ESP32 uploader (the existing offline copy works), and the configured SSH key.
3. Open Terminal in the kit or repo folder. Run the installer once, then open the panel:

   ```sh
   ./"Class Tests.command" install
   ./"Class Tests.command"
   ```

   Enter the Pi SSH destination when prompted. The installer verifies the flash and runs
   a passive Bar30 check. It keeps the previous Pi release and existing result files.
   The class panel is at `http://127.0.0.1:8772/`. Use **Reconnect Pi** and then
   **Connect**. The bench test can run even when the Bar30 is unavailable.

## Suggested order for the first 20 cm hold

| Test | What to do | What it answers |
| --- | --- | --- |
| **Bench motor check** | Secure the sub out of water and remove propellers. After the startup fault is resolved, select an individual motor or All, choose a direction, and Start. | Everything is pulsed separately for 0.9 s. Watch for actual rotation. The reported output alone only verifies the controller's command. |
| **Bar30 log · motors off** | Zero in air. Lower to a ruler mark and release on the countdown. For a drift check, leave it alone for the full 30 s. | Checks the pressure trace and whether the sub drifts toward the surface or floor without thrust. If it drifts quickly, adjust ballast before interpreting a powered run. |
| **Vertical thrust direction** | Start level in air, lower around 20 cm measured at the sensor face, then release with 10 seconds left. Keep hands and the retrieval line off the sub during the pulses. | The Pi checks two pairs of opposite pulses and records the sign only when both pairs agree. If the result is inconclusive, review the plotted response, check propulsion and trim, or adjust the direction pulse effort and repeat. |
| **Timed depth hold** | Repeat the air-zero and hands-off launch. Leave it alone for the default 30-second hold. | Plots depth versus 20 cm and reports RMS error and fraction within the deadband. Use this first to tune one setting at a time. |
| **Continuous depth hold** | Use the same launch when the timed response looks good. Leave a slack retrieval line. | The Pi keeps correcting while submerged. Use Stop when reachable, or bring the Bar30 sensing face above the water using the line. The ESP32 stops all outputs at about 1.5 cm measured depth and stays disarmed. |
| **Rise to upper mark / Dive to lower mark** | Run Direction successfully first. Set upper and lower marks with real hull/propeller clearance. Start near the middle. | Uses the configured travel effort, up to the existing 50% driver ceiling. Stops at the mark or after 5 s by default. Coast can carry the sub past the mark. |

The Bar30 measures depth at its own sensing face. It cannot tell whether a propeller is
still immersed or whether the hull has touched the floor. Use marked depths with
clearance. The firmware requires about 3 cm sensor depth to arm a wet mode and stops at
about 1.5 cm. The below-surface interlock applies to wet runs, while the bench mode is
separate and times out each pulse. If the Pi's drive messages or pressure readings go
stale, a local ESP32 deadline stops the motors even without Wi-Fi. Another Start is needed.

Yesterday's first tank run drifted deep. The next pulse trace included a teammate pushing
the vehicle, and the last hands-off run floated to about 6.7 cm and stopped before arming.
All five propellers were observed rotating in a separate 25% pulse check. Use fresh
direction and drift measurements. Keep hands off after release.

## Change directions or test settings without reflashing

Open [water_test_settings.json](../tools/water_test_settings.json) in VS Code. These are
the fields most likely to change:

- `motor_direction` uses `1` for normal and `-1` to reverse that motor. Swap only
  the affected motor and rerun the direction check when changing either vertical motor.
- `target_cm` and `deadband_cm` set the depth and tolerance. Defaults are 20 cm and ±2 cm.
- `direction_effort`, `hold_effort`, and `travel_effort` are fractions such as `0.25`
  for 25% output. The panel labels represent electrical commands, not measured thrust.
- `upper_stop_cm`, `lower_stop_cm`, and `travel_seconds` set the travel marks and deadline.

Save the file and run:

```sh
./"Class Tests.command" settings
```

The next run reads and validates it. The panel can reuse a successful Direction check
from the previous eight hours when the configured motor signs match. Rerun Direction
after changing wiring, propellers, or loading before relying on the earlier sign.

For code changes, [water_test.py](../tools/water_test.py) owns the test sequence and
[water_class_suite.cpp](../firmware/src/water_class_suite.cpp) owns motor and pressure
deadlines. The hold controller projects depth a short time forward from measured speed
and corrects with a short pulse when both current and projected depth are outside the
deadband. Between corrections the sub coasts. All runs retain a CSV and event log under
`~/water-test/results/`.
