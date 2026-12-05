# LSM9DS1 live dashboard

From the repository root on the laptop:

```sh
python3 tools/imu_gui/app.py --ssh ryden@192.168.77.2
```

Open http://127.0.0.1:8766. SSH must already work without an interactive password prompt. On the Pi, enable I2C and install Adafruit's LSM9DS1 CircuitPython library into a virtual environment with system packages enabled:

```sh
python3 -m venv --system-site-packages ~/imu-venv
~/imu-venv/bin/pip install adafruit-circuitpython-lsm9ds1
```

Point the laptop reader at that environment using `--python /home/ryden/imu-venv/bin/python`. Alternatively run app.py directly on the Pi without --ssh and use an SSH tunnel for port 8766. The server binds localhost only.

VIN → Pi pin 1 (3.3 V), GND → pin 6, SDA → pin 3, SCL → pin 5. Power down before wiring. The reader only reads the IMU and has no motor controls.

The dashboard shows raw acceleration (m/s²), gyro (degrees/s), magnetic field (µT), temperature (°C), and stationary gravity-based roll/pitch (degrees). CSV gyro units are rad/s. No magnetometer calibration or heading fusion is applied. Plots retain 30 seconds of samples received by the browser; CSV retains up to 36,000 reader samples in server memory and resets when the server restarts. Sampling is approximately 20 Hz; browser polling is 10 Hz. Missing/stale data is marked explicitly, with no simulated readings.

## ESP32 USB (current bench setup)

Motor power disconnected, build/upload `imu_test` from firmware/ using PlatformIO.
This replaces the active motor/depth/distance test profile, holds all five motor outputs
off, and reads LSM9DS1 on GPIO21/22. No pressure readings are collected by imu_test.

```sh
python3 -m pip install pyserial
python3 tools/imu_gui/app.py --serial /dev/cu.usbserial-0001
```

Select the actual ESP32 serial device on your system. Keep Serial Monitor closed.
20 Hz JSON samples use host receipt timestamps plus device_ms; failed/partial I2C
reads emit errors instead of samples. Temperature is an uncalibrated die temperature,
using ST's 25 + raw/16 conversion, not an ambient-water temperature measurement.
Adafruit library 2.2.1 initializes the device; checked Wire reads supply telemetry.

## Fused orientation

The server runs a six-axis quaternion complementary filter on every accepted sample
(20 Hz), using ESP32 timestamps. Accelerometer tilt initializes roll/pitch; gyro rates
propagate orientation and gravity feedback corrects tilt when acceleration magnitude
is within 0.8 m/s² of gravity. This gate cannot detect every translational acceleration.
Gaps over 250 ms or device clock resets reinitialize orientation and relative heading.
Yaw is gyro-relative and drifts; the magnetometer is not used for heading correction.
Euler angles wrap at ±180 degrees and become ambiguous near pitch ±90 degrees.

Rest the IMU completely still and click Calibrate gyro; 60 consecutive samples estimate
three-axis gyro bias. Excess motion/noise rejects calibration; previous bias is retained.
Calibration is a bench aid and cannot distinguish all very slow motion from bias.
Click Zero yaw to choose a relative heading reference. Neither action changes raw sensor
readings. Bias and heading reference reset when the dashboard server restarts.
CSV adds fused roll/pitch/relative-yaw degrees. Orientation is for observation, not motor
feedback. Seven deterministic fusion checks cover initialization, rotation, gravity
correction, gaps, bias calibration, motion rejection and acceleration gating.

## Concurrent Bar30 + IMU air test

Upload the `dual_sensor_test` PlatformIO environment. Both sensors share ESP32
GPIO21 SDA and GPIO22 SCL at 100 kHz: Bar30 0x76, IMU 0x6B/0x1E. Use the same
USB dashboard command above. This sensor-only profile inherits motor-off setup.
Bar30 conversion uses the vendored checked MS5837 driver, explicitly 30BA model.
Pressure is polled about 5 Hz and requires ~40 ms for conversions; IMU intervals
can lengthen during those reads. These are interleaved bus transactions, not
simultaneous electrical transfers. Each sensor has separate errors/freshness.
The air panel shows absolute pressure and temperature, no water depth or zero.
Export Bar30 CSV saves pressure samples separately from the IMU/orientation CSV.
Nine backend checks and JS syntax checks passed; actual readings must be checked
on the connected hardware. Live test notes are in reports/.
