# Bar02 measurement procedure

1. Use unified pin map v4 in wiring.md; keep motor power off. Assemble a sealed sensor fixture
   with its rear dry. Wire Bar02 and ESP32 per wiring.md; upload depth_test.
2. Confirm initialization succeeds. If it fails, check supply, SDA/SCL, connector orientation
   and pull-ups; reconnect and send INIT. No depth is valid before ZERO completes.
3. With the sensing face in air near the tank, send ZERO and keep it still for 25 samples
   (~5 s). Do not zero while submerged unless intentionally defining a different reference.
4. Measure to the sensing face, not enclosure bottom. Hold at 0.10, 0.20, 0.30 m (or other
   ruler-measured depths supported by the fixture), each for at least 10 s.
5. Return to air and hold 10 s. Repeat the sequence three times without re-zeroing between
   holds; this lets you measure repeatability and drift rather than hiding them.
6. Record known depth and time intervals in a trial note alongside CSV and serial logs.
   Calculate mean error, spread, and return-to-zero offset for each hold. Do not invent a
   pass tolerance: agree on the depth-control accuracy target with the team.
7. Unplug the sensor during a dry test: expect DISCONNECTED and invalid depth. Reconnect,
   send INIT, and zero again. No fabricated previous reading should be presented as valid.

Depth positive downward, pressure mbar, temperature °C, depth meters. Formula:
(pressure_mbar - surface_mbar) * 100 / (997 * 9.80665).
Density 997 kg/m³ is a freshwater bench assumption; adjust for the actual fluid/temperature.
Small negative depths in air can reflect noise or atmospheric drift; they are not clamped.

valid=1 means zeroed and within broad bench plausibility bounds, with sensor I2C ACKs
before and after the read. Upstream read() lacks transaction-error reporting, so this is
not a full integrity check. Zero aborts on an invalid sample. If initialization fails,
no measurement rows are emitted until INIT succeeds. The raw serial log records the error.

Unified pin map v4 removes shared motor/sensor pins. All motor outputs are initialized
and held off in this program. Use heave_test for checked acquisition and motor interference tests.

## Pressure-sensor model configuration

The connected unit's calibration (C1=30486) and in-air diagnostics match the 30BA
conversion: Bar30 gives ~1013.3 mbar; Bar02 gives an implausible ~50.7 mbar. Physical
product-label confirmation is pending. Current DEPTH_SENSOR_MODEL in board_config.h
is 0 (Bar30/MS5837-30BA); use 1 for an actual Bar02/MS5837-02BA. Both depth_test and
heave_test use this setting. Do not select a model merely to hide an invalid reading;
confirm hardware and validate against a ruler-measured water depth before motor control.
The I2C wiring and air-zero procedure are the same. Changing model requires rebuild,
upload, reconnect and a fresh air zero. Depth/temperature compensation must match the sensor.
