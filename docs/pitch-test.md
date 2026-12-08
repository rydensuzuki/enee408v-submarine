# Zeroed IMU proportional test

Dedicated `pitch_test` firmware and `tools/pitch_test_gui.py`, using the SEN0140 ADXL345 at address 0x53 on SDA21/SCL22. This replaces motor_test during the experiment. The previous motor application backup is on the Pi under `offline/pre-sensor-retry-app-20261207.bin`.

The requested mapping is `VL = VR = clamp(0.01 * pitch_degrees, 0, 0.30)` in signed effort units. Thus 10° gives 10% PWM and 30° or more gives 30%. HL, HR, LAT remain zero. Output ramps through the existing motor driver at 50 percentage points per second. This drives both vertical motors in their configured positive electrical direction; it does not stabilize the vehicle's pitch.

1. Upload with motor battery disconnected and Pi/ESP32 powered from the separate Pi supply.
2. Open the Pi-hosted GUI at localhost:8766 through an SSH tunnel. Only this server may own `/dev/ttyUSB0`; close the old motor GUI's serial connection.
3. With outputs stopped, hold the vehicle still and capture zero (50 samples / approximately 1 second).
4. Tilt the nose upward 5–60°, hold still, and capture the nose-up direction. This establishes the tilt plane from two gravity vectors without assuming the mounting axes. It is not a general fused attitude estimate.
5. Return near zero. Check that nose-up gives positive pitch. Select the readiness checkbox, then Start. Start requires pitch within 3° of zero. A test lasts at most 60 seconds; further runs require another explicit Start.
6. STOP ALL or Spacebar stops immediately. The firmware stops on sensor acquisition failure, stale data (150 ms), excessive tilt, missing host renewals (1000 ms), and maximum runtime. The server stops renewal if browser heartbeat is over 800 ms old or telemetry is over 400 ms old.

Static acceleration must stay within roughly 0.7–1.3 g, and out-of-plane tilt is limited to 30°. Rapid movement affects the accelerometer estimate even within these bounds. Zero is cleared on reboot or sensor read failure. Sensor recovery never restarts actuation. No output runs merely by connecting, calibrating, or refreshing.

Use the normal verified power arrangement after flashing. Do not assume the Pi direct supply and buck output can be connected together. If switching power reboots either board, reconnect and repeat calibration.

Validation: PlatformIO ESP32 build; actual firmware exercised with simulated I2C/GPIO/time for calibration, wrong-direction/reference rejection, start-at-zero requirement, proportional output and saturation, other-motor isolation, heartbeat expiry and sensor fault. Physical orientation/direction and powered motor operation must be verified on the vehicle.

Build: `pio run -e pitch_test` from `firmware/`.

Host firmware test: compile `test/pitch_program_test.cpp` with include paths `test/pitch_fakes`, `test/fakes`, `include`, `lib/BenchCore`, and `lib/MotorDriver`.

The GUI records telemetry under `~/submarine-test-runs/pitch-*.jsonl` on the Pi. The Pi clock has been observed to be several days behind the Mac; do not interpret its filenames as an accurate current date.
