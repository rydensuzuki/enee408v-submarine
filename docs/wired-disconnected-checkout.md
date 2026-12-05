> Legacy LSM9DS1 workflow. For the current SEN0140, use [team testing workflows](team-testing-workflows.md) and `tools/sensor_checkout.py`. The legacy GUI recorder is not SEN0140 compatible.

# Wired checkout and disconnected proof

Run the combined GUI on the Pi, not the laptop, for the autonomous recording.
The required ESP32 profile is integration_test (motor_test does not stream sensors).
Upload only with motor power disconnected; opening the GUI does not flash firmware.

Deploy the updated tools/motor_gui directory to ~/submarine-code/tools/motor_gui
on the Pi. Stop an old GUI gracefully before replacing its running process.

On the Pi, launch independently of SSH (no automatic start on boot):

```sh
cd ~/submarine-code
mkdir -p ~/submarine-test-runs
nohup .venv/bin/python tools/motor_gui/app.py --integration --no-browser --port 8767 > ~/submarine-test-runs/server.log 2>&1 < /dev/null &
```

On the laptop, open a tunnel:

```sh
ssh -N -L 8767:127.0.0.1:8767 ryden@192.168.77.2
```

Open http://127.0.0.1:8767/integration. Connect the main motor/sensor ESP32
(not the acoustic ESP32). Check readings, zero in air, and test individual motors
in the secured wet fixture. Manual motion retains browser and firmware watchdogs.
Optional Pi UART range readings require --pi-ranges and existing UART setup.

After wired checks, STOP, physically disconnect motor power and confirm the
checkbox. Start the timed onboard recording. Unplug Ethernet during the 15-second
countdown, wait at least 90 seconds, reconnect Ethernet and restore the SSH tunnel.
The GUI shows the saved result. Files persist in ~/submarine-test-runs/<run-id>/:
summary.json and samples.jsonl; latest.json is the latest run summary.

A completed run with fresh samples and ethernet_down_rows > 0 demonstrates
recording while eth0 reported no carrier. Sample rows record carrier state and
timestamps. This does not prove that all other network interfaces were offline,
physical motion, depth calibration, or mission autonomy. A restart during a run
shows interrupted; it never resumes or arms motors automatically. Sensor loss
fails the run and preserves partial data. STOP cancels recording. Runs issue no
ARM/thrust commands and prevent other test actions until finished/cancelled.
