# Full system pin map v3 — 38-pin ESP32-WROOM

This replaces the incomplete motor/sensor pin budget in v2. Ryden confirmed a **38-pin
board with GPIO0 exposed**. This map supports five independent 3-wire motor channels,
three separate SEN0598 command/reply pairs, shared Bar02/BNO085 I2C, one optional IMU
interrupt, and USB serial. No UART expansion board or second MCU is required.

There are enough GPIOs for THIS set, but it uses all 26 normally exposed, non-flash GPIOs
on the 38-pin WROOM board, including all five strapping pins. It has no spare direct pins
for a leak input, a separate IMU reset output, or acoustic electronics. Those additions
need another allocation/design (for example, omit the optional IMU interrupt and use
polling to free GPIO34 for an input). They are not implemented by this firmware.
Do not apply this to a 30-pin board without exposed GPIO0, WROVER/PSRAM, S3, or C3.

## Motors — unchanged from v2

| Motor | DRI0041 | ESP32 PWM enable | ESP32 direction 1 | ESP32 direction 2 |
|---|---|---|---|---|
| HL | Driver 1 A | 25 → ENA | 26 → IN1 | 27 → IN2 |
| HR | Driver 1 B | 14 → ENB | 13 → IN3 | 23 → IN4 |
| VL | Driver 2 A | 32 → ENA | 33 → IN1 | 18 → IN2 |
| VR | Driver 2 B | 19 → ENB | 16 → IN3 | 17 → IN4 |
| LAT | Driver 3 A | 4 → ENA | 5 → IN1 | 15 → IN2 |

GPIO15 belongs ONLY to LAT IN2. Disconnect any distance-sensor signal previously wired
there and move it according to the table below. Do not parallel two outputs on that pin.
For v1 wiring, first make the v2 LAT move from 22/21 to 5/15. See wiring.md and
DRI0041 migration instructions for driver power, logic reference and control return.
All motor enable inputs need external pull-downs so motors stay disabled through reset.
GPIO5/15 are startup straps; their direction levels cannot substitute for enable low.

## Three SEN0598 sensors

RX/TX are named from each device's viewpoint: **sensor TX goes to ESP32 RX**.

| Sensor | White sensor TX → ESP32 RX | Yellow sensor RX ← ESP32 TX |
|---|---|---|
| FRONT | GPIO35 | GPIO0 |
| SIDE | GPIO36 (VP) | GPIO2 |
| REAR | GPIO39 (VN) | GPIO12 |

All three sensors: red → regulated **5 V** (within manufacturer 5–24 V range),
black → sensor supply ground / ESP32 ground. Do NOT power these range sensors from
ESP32 3V3. Use a properly sized regulated supply, not an ESP32 GPIO or breadboard motor
power path. Maintain the required DRI0041 control-return/isolation arrangement separately.

### Electrical checks required before connecting UART wires

The published SEN0598 pages give supply voltage and protocol, but do not specify UART
VOH/VIH sufficiently to certify a direct 3.3 V ESP32 connection. **5 V sensor power does
not establish its TX voltage.** With signals disconnected from the ESP32, measure the
sensor TX idle-high voltage relative to its ground; use a scope/logic analyzer if available.
Do not apply a 5 V TX signal to ESP32 GPIO35/36/39. If TX exceeds ESP32 limits, add proper
UART level translation to 3.3 V (or a divider designed for the verified source voltage).
Also verify that the sensor RX recognizes a 3.3 V command high; use upward translation
if required. A common ground is necessary. Don't guess from wire colors alone for an
extension cable; verify continuity to the sensor's white/yellow leads.

No serial expansion is needed, but signal-level conditioning may still be necessary.
The firmware cannot fix incompatible electrical levels. Keep added signal leads short.

### Reset/boot straps — mandatory for this direct map

Use these external resistor connections on the ESP32 side of any level translation:

| ESP32 pin | External resistor / required reset level | Why |
|---|---|---|
| GPIO0 | 4.7 kΩ to **3V3**; high at normal boot | Low selects download mode; also connects to BOOT button |
| GPIO2 | 10 kΩ to **GND**; low/floating for download | Must not be pulled high during serial download |
| GPIO12 | 10 kΩ to **GND**; low at reset | High can select 1.8 V flash supply and prevent boot |

These connect to sensor RECEIVING inputs, never sensor TX outputs. Verify the sensor or
translator does not override the reset levels; choose interface circuitry with suitable
power-off/high-impedance behavior. Check reset voltages with motor power off before
trying uploads. GPIO0 is driven open-drain by the range adapter with the external pull-up
providing high, so BOOT/auto-reset can pull it low without opposing a sustained push-pull
high. Check rise time/command decoding at 115200 baud on the actual wiring. The BOOT
button is not a motor stop; use Stop All or the physical power disconnect.

## Pressure, IMU and USB

| Device / signal | ESP32 |
|---|---|
| Bar02 red | 3V3 |
| Bar02 black | GND |
| Bar02 white SDA | GPIO21 |
| Bar02 green SCL | GPIO22 |
| BNO085 SDA / SCL | Same GPIO21 / GPIO22 |
| Optional BNO085 INT | GPIO34 (input-only; external pull-up if breakout needs one) |
| USB serial RX / TX | GPIO3 / GPIO1 — leave attached to onboard USB bridge only |

BNO085 power, reset, interface-select and address must follow its actual breakout's
instructions. No dedicated reset GPIO is allocated; this firmware does not yet read
orientation. Bar02 uses 0x76; BNO085 needs a different address. Only one set of suitable
I2C pull-ups is needed overall; account for resistors already fitted on both boards.
GPIO34/35/36/39 are input-only and have no internal pull-up/down resistors.
GPIO6–11 are flash pins and are never assigned here.

## Why three sensors work with one available UART

USB uses UART0. The reader uses **UART1**, assigning it to one of the three physical
TX/RX pairs at a time. It sends 0x55 only on that sensor's TX command pin, waits for its
four-byte reply, checks the checksum, then leaves quiet time before selecting the next.
Unselected command wires remain idle high; sensor TX outputs are NEVER tied together.
UART2 is unused. We do not use three SoftwareSerial instances or disturb USB serial.

Default scheduling: 600 ms initial startup wait; one sensor slot every 200 ms; 100 ms
reply deadline; FRONT/SIDE/REAR cycle ~600 ms, ~1.7 updates/second per sensor. This is a
conservative bench cadence, not a validated collision-avoidance rate. Motor ramps and
sensor reads can add scheduling jitter. The scheduler does not intentionally trigger
simultaneous pings, but wet tests must still establish cross-talk/reverberation limits.

## Verification status

The source checks pin uniqueness across ALL motors, range UARTs, I2C, IMU interrupt and
USB at compile time. That proves allocation consistency, not electrical compatibility,
board-header identification, boot behavior, sonar performance or waterproofing.
Software tests and builds are recorded in verification.md. Physical tests remain.

## Manufacturer references

- SEN0598 pin colors/power: https://wiki.dfrobot.com/sen0598/
- Command example: https://wiki.dfrobot.com/sen0598/docs/18121
- 115200 8N1, framing/checksum/timing: https://wiki.dfrobot.com/sen0598/docs/18120
- ESP32 pins/straps: https://documentation.espressif.com/esp32_datasheet_en.html
- GPIO/UART restrictions: https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32/schematic-checklist.html
- Serial boot levels: https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html
