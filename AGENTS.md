# ENEE408V submarine

Read [SUBMARINE_HANDOFF_START_HERE.md](SUBMARINE_HANDOFF_START_HERE.md) first for current
hardware state, operator instructions, data, and the code map.

- Keep the ESP32 boot disarmed, finite bench pulses, pressure/lease stops, and no automatic
  rearming on fault or surfacing.
- Do not flash/reset with motor-driver power connected. The left horizontal startup spin
  remains unverified at the hardware enable pin.
- Treat raw observations, reported PWM, and measured vehicle motion as separate evidence.
  Preserve original run logs. Record configuration changes before comparing wet runs.
- Run the listed host checks for control changes and build the affected firmware profile.
- Keep credentials, machine-specific SSH settings, build artifacts, and unrelated local
  files out of public commits.
