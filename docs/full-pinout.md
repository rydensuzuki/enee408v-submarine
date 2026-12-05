> Current sensor workflows and firmware compatibility: [team testing guide](team-testing-workflows.md). SEN0140 replaced LSM9DS1; older sensor examples elsewhere are historical.

# Full pinout v4 — Pi range sensors, ESP32 motor/depth control

This is the current wiring. **It replaces v3's distance-sensor connections to ESP32
GPIO0/2/12/35/36/39.** All three SEN0598s move to the Raspberry Pi 4 Model B. The ESP32
remains the classic ESP32-WROOM without PSRAM; the team confirmed a 38-pin board.

## ESP32: five motors — unchanged from v2/v3

Numbers are ESP32 GPIO labels, not physical header positions.

| Motor | DRI0041 channel | PWM enable | Direction 1 | Direction 2 |
|---|---|---|---|---|
| HL | Driver 1 A | 25 → ENA | 26 → IN1 | 27 → IN2 |
| HR | Driver 1 B | 14 → ENB | 13 → IN3 | 23 → IN4 |
| VL | Driver 2 A | 32 → ENA | 33 → IN1 | 18 → IN2 |
| VR | Driver 2 B | 19 → ENB | 16 → IN3 | 17 → IN4 |
| LAT | Driver 3 A | 4 → ENA | 5 → IN1 | 15 → IN2 |

GPIO15 is ONLY LAT IN2. No distance sensor remains on any ESP32 GPIO.
GPIO5/15 still have startup-strapping functions; keep all driver PWM enables externally
pulled low through boot/reset. Firmware cannot disable motors before it starts.
GPIO0/2/12 are now **unassigned**; the v3 range-interface pull-up/pull-down resistors on
those pins are no longer required. Follow wiring.md for driver reference, return and power.

## ESP32: pressure / IMU / USB

| Signal | ESP32 connection |
|---|---|
| Bar30 red / black | 3V3 / GND |
| Bar30 white SDA / green SCL | GPIO21 / GPIO22 |
| SEN0140 power / GND | 3V3 / GND (follow board labels) |
| SEN0140 SDA / SCL | Shared GPIO21 / GPIO22 |
| SEN0140 other pins | Not used in the current raw accel/gyro test |
| USB UART0 TX / RX | GPIO1 / GPIO3; leave to onboard USB bridge |

The actual IMU is the **Adafruit LSM9DS1 STEMMA QT** (replacing the previously
planned BNO085). VIN goes to ESP32 3V3; 3Vo is a regulator output, not the power
input. Default IMU I2C addresses are 0x1E (magnetometer) and 0x6B
(accelerometer/gyro), separate from the pressure sensor at 0x76. Share SDA/SCL
with the pressure sensor. Only 3.3 V I2C pull-ups should be present, accounting for
resistors already on both breakouts. GPIO34 remains reserved but is not needed
for basic LSM9DS1 polling. IMU acquisition is not implemented in current firmware.
GPIO34/35/36/39 are input-only.

**Temporary firmware conflict:** `distance_motor_test` uses GPIO21/22 for UART,
with all I2C devices disconnected. Do not attach the IMU or pressure sensor to those
pins while that temporary profile is in use. Restore an I2C-compatible firmware
profile before reading the IMU; existing profiles still need an LSM9DS1 driver.

GPIO35/36/39 are now spare inputs, potentially useful for a future leak circuit once its
interface is defined. GPIO6–11 remain flash-reserved and must not be used.

## Raspberry Pi 4: all three SEN0598 distance sensors

**BCM GPIO numbers below belong to the Pi, NOT the ESP32.** The physical pin numbers
refer to the Pi's 40-pin header. Do not confuse these two numbering schemes.

| Sensor | Pi UART | White sensor TX → Pi RX | Yellow sensor RX ← Pi TX |
|---|---|---|---|
| FRONT | UART3 | BCM GPIO5, physical pin **29** | BCM GPIO4, physical pin **7** |
| SIDE | UART4 | BCM GPIO9, physical pin **21** | BCM GPIO8, physical pin **24** |
| REAR | UART5 | BCM GPIO13, physical pin **33** | BCM GPIO12, physical pin **32** |

All sensor red wires → a suitable regulated **5 V** rail; black wires → that supply's
GND and Pi GND. If powering from the Pi header, pin 2 or 4 is 5 V and pin 6 is GND;
verify supply/current headroom for the Pi, camera and sensors. Never feed motor-battery
voltage into the Pi header. Do not power SEN0598 sensors from a GPIO or the 3V3 rail.

**Verify UART electrical levels before connection.** The SEN0598 pages specify 5–24 V
power but do not sufficiently specify UART high-level voltage/threshold for a certified
direct 3.3 V connection. Measure white TX idle-high with it disconnected from the Pi;
use a scope if available. Pi GPIOs are not 5 V tolerant. Use appropriate downward level
translation if sensor TX exceeds Pi limits, and upward translation if the sensor RX does
not recognize Pi's 3.3 V command level. Do not assume a sensor powered at 5 V outputs
5 V or 3.3 V UART. Keep added signal leads short and establish a common reference ground.

## Pi interfaces and software

Enable UART3, UART4 and UART5 overlays with CTS/RTS left OFF; see pi-range-setup.md.
These pins overlap optional Pi interfaces: GPIO4 with 1-Wire, GPIO8/9 with SPI0 and
GPIO12/13 with PWM. Do not enable conflicting uses. CSI camera and Ethernet do not use
these header UART pins, but check the actual camera/HAT wiring before changing overlays.
Pi USB → ESP32 USB remains the GUI/motor-control link; no GPIO UART link is added
between Pi and ESP32. The two boards' identically numbered GPIOs are unrelated nets.

The reader discovers each actual /dev/ttyAMA device by its Device Tree hardware node;
it never guesses that a particular ttyAMA index belongs to a particular sensor.
Only one sensor receives the 0x55 ranging command per 200 ms slot; each gets a turn
about every 600 ms. The three UARTs are separate electrical connections, not a shared
TX bus. This conservative scheduling still requires wet acoustic-interference tests.

## Migration from v3

1. Disconnect motor power, ESP32 USB and Pi power before changing wiring.
2. Remove all distance-sensor UART wires from ESP32 GPIO0/2/12/35/36/39 (and any older
   GPIO15 range wiring). Remove the no-longer-required v3 reset-interface resistors.
3. Move the three sensors' UART leads to the Pi table above, after checking voltage levels.
4. Keep existing motor and Bar30/IMU wiring on ESP32 unchanged.
5. Configure Pi UART overlays, reboot, and verify the device mapping as documented.
6. Pull the updated code, upload **heave_test** on ESP32, close Serial Monitor, then
   launch the Pi GUI with **--pi-ranges**. Do not use old heave_ranges/range_test binaries.

## Pin budget and limitations

The ESP32 now uses 15 motor outputs, two shared I2C pins, two onboard USB-UART pins and
one optional IMU interrupt: 20 assigned GPIOs. GPIO0/2/12 and GPIO35/36/39 are unassigned.
GPIO5/15 remain in use as motor direction pins: this migration reduces startup-sensitive
connections but does not eliminate all of them. Compiler checks cover the ESP32 allocation;
Pi header assignments are separately documented/tested against Pi 4 Device Tree nodes.

No Pi setup, electrical/wet testing or firmware upload was performed during authoring.
The reader is observational: it does not implement obstacle avoidance or stop a heave
trial on a missing range. Depth PI remains local on ESP32; no IMU driver was added.

## References

- Pi 4 UART3/4/5 overlays: https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README
- Pi UART setup: https://www.raspberrypi.com/documentation/computers/configuration.html
- SEN0598 power, pin colors and protocol: https://wiki.dfrobot.com/sen0598/
- ESP32 pin and strapping restrictions: https://documentation.espressif.com/esp32_datasheet_en.html

## Pressure-sensor model configuration

The connected unit's calibration (C1=30486) and in-air diagnostics match the 30BA
conversion: Bar30 gives ~1013.3 mbar; Bar30 gives an implausible ~50.7 mbar. Physical
product-label confirmation is pending. Current DEPTH_SENSOR_MODEL in board_config.h
is 0 (Bar30/MS5837-30BA); use 1 for an actual Bar30/MS5837-02BA. Both depth_test and
heave_test use this setting. Do not select a model merely to hide an invalid reading;
confirm hardware and validate against a ruler-measured water depth before motor control.
The I2C wiring and air-zero procedure are the same. Changing model requires rebuild,
upload, reconnect and a fresh air zero. Depth/temperature compensation must match the sensor.
