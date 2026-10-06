# Bench wiring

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
| LAT | 3/A | GPIO4 → ENA | GPIO22 → IN1 | GPIO21 → IN2 |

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

## Depth test (separate wiring)

| Bar02 wire | ESP32 |
|---|---|
| Red | Regulated 3.3 V |
| Black | Ground |
| White SDA | GPIO21 |
| Green SCL | GPIO22 |

Use 3.3 V I2C logic. Check pull-ups against the sensor/board schematic; do not add redundant
strong pull-ups. Keep wires short. These I2C pins overlap LAT direction pins, so disconnect
ALL motor-driver signal wiring and motor power before loading depth-test firmware.
Installing a sensor and motors simultaneously requires a future combined pin map.

Only the sensor front is water sealed. Install its bulkhead/O-ring through a sealed fixture;
keep the rear and wire exit dry. Do not immerse a loose sensor assembly.
