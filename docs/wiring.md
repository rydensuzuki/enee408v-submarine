# Bench wiring

> **Full-system update:** Use [full-pinout.md](full-pinout.md) for pin map v3,
> including all three SEN0598 sensors. It keeps the v2 motor and I2C assignments,
> adds separate UART wires, and requires GPIO0/2/12 reset resistors and signal-level
> verification. The v2 motor-only pin budget did not include the range sensors.
> Range-only testing: `range_test`; combined depth GUI: `heave_ranges`.

Assumption: classic ESP32-WROOM development board with exposed pins below, no PSRAM using
GPIO16/17. Do not apply this table to an ESP32-S3 or WROVER without remapping.
GPIO numbers are GPIO labels, not physical header positions.

## Motor test

| Motor | Driver/channel | PWM enable | First direction input | Second direction input |
|---|---|---|---|---|
| HL | 1/A | GPIO25 → ENA | GPIO26 → IN1 | GPIO27 → IN2 |
| HR | 1/B | GPIO14 → ENB | GPIO13 → IN3 | GPIO23 → IN4 |
| VL | 2/A | GPIO32 → ENA | GPIO33 → IN1 | GPIO18 → IN2 |
| VR | 2/B | GPIO19 → ENB | GPIO16 → IN3 | GPIO17 → IN4 |
| LAT | 3/A | GPIO4 → ENA | GPIO5 → IN1 | GPIO15 → IN2 |

Each motor connects to its channel's output terminals: A OUT1/OUT2, B OUT3/OUT4.
Driver 3/B remains unused; hold its ENB and IN3/IN4 low, do not leave them floating.
The DRI0041 terminal labelled +5V is a logic reference INPUT that accepts 3.3 V;
connect it to the ESP32's regulated 3.3 V, not battery voltage. Verify supply capacity
for optocoupler input current (specified 3–11 mA per input).

Use the manufacturer control-ground wiring diagram for the actual board revision;
establish its required reference to the ESP32. DRI0041 has opto-isolated inputs, so do
not guess a return connection from the generic pin list or defeat isolation inadvertently.
Resolve the control return with the electrical team before applying motor power.

Battery → appropriate fuse/disconnect → driver motor-supply terminals. Use suitable wire
and terminals for battery/motor current, not solderless breadboard rails. ESP32 uses USB
for initial tests; do not connect battery directly to its 3.3 V or 5 V pins. Keep driver
undersides insulated. Add external input pull-downs and verify boot/reset behavior.

The driver documentation specifies 7–24 V nominal supply, a 6.5 V lower limit, and an
undervoltage lockout. Its terminal label says 9–24 V. Verify the physical revision and
loaded 2S-pack voltage. Do not raise motor supply above the BM70 rating to satisfy a label.

## Shared sensor bus (all firmware uses pin map v2)

| Bar02 wire | ESP32 |
|---|---|
| Red | Regulated 3.3 V |
| Black | Ground |
| White SDA | GPIO21 |
| Green SCL | GPIO22 |

Use 3.3 V I2C logic. Check pull-ups against the sensor/board schematic; do not add redundant
strong pull-ups. Keep wires short. Bar02 and BNO085 share SDA GPIO21 and SCL GPIO22.
Bar02 uses address 0x76; verify the BNO085 breakout's distinct I2C address and configuration.
Optional BNO085 INT can use GPIO34 (input only; add a pull-up if the breakout requires it).
Follow the actual breakout's supply/reset/interface-select instructions. Firmware in this
folder does not yet acquire the IMU. A shared pin allocation is not an IMU integration test.

### Migration from pin map v1 (October 22, 2026)

With USB and motor power disconnected:

1. Move driver 3/A IN1's ESP32 end from GPIO22 to GPIO5.
2. Move driver 3/A IN2's ESP32 end from GPIO21 to GPIO15.
3. Leave LAT ENA on GPIO4 and every other motor wire unchanged.
4. Connect both sensors' SDA to GPIO21 and SCL to GPIO22 with 3.3 V bus logic.
5. Rebuild/upload the selected firmware from this folder. Old binaries still use the old
   pin assignment; do not run them on the new wiring. Relabel the two moved leads.
6. First verify boot/reset, driver EN low and Stop with motor power off, then check LAT
   individually in both directions on the restrained fixture. Verify no motor moves
   during sensor-only operation before combined tests.

GPIO5 and GPIO15 are ESP32 strapping pins with internal pull-ups at reset. GPIO15 low
suppresses ROM boot messages; both affect SDIO-slave timing. This design uses neither
SDIO-slave mode nor JTAG and leaves boot-mode GPIO0/2 and flash-voltage GPIO12 unused.
Keep LAT ENA (GPIO4) externally pulled low through startup; do not rely on direction
levels to disable a motor. Confirm driver/input loading and pull-down values with the
actual board; firmware cannot control pins before boot. Verify power-up and upload with
drivers attached. GPIO16/17 still require a WROOM module without PSRAM.

References: [ESP32 pin/strap restrictions](https://documentation.espressif.com/esp32_datasheet_en.html),
[ROM boot logging](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html).

All five drivers may remain signal-connected with this wiring. depth_test initializes
and holds all outputs off; heave_test initializes all outputs and actuates only VL/VR.
Keep motor power off for initial sensor calibration. Full vehicle roll/IMU control remains
future work.

Only the sensor front is water sealed. Install its bulkhead/O-ring through a sealed fixture;
keep the rear and wire exit dry. Do not immerse a loose sensor assembly.
