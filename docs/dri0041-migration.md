# L298N → DRI0041 replacement

Prepared October 20, 2026. Hardware confirmed by Ryden: DFRobot DRI0041 7A dual DC motor driver.

## What changes

Keep the existing PWM/direction GPIO assignments. The local MotorDriver already implements
the documented direction/brake states, 1 kHz PWM, a 5 microsecond minimum pulse check,
and a 150 ms reversal pause. No driver-library replacement is needed.

Important: this local source is an older bounded-pulse test snapshot (30% maximum), not
the later 50% GUI/live-control firmware described in the October 9 report. Do not overwrite
the team's newer firmware assuming these are identical. For the current team source,
verify the same wiring, brake states, reversal pause, and PWM settings before use.

## Power and first-channel wiring

Disconnect motor supply and ESP32 USB before rewiring. Start with one driver and HL only.
Remove the L298N from the circuit; do not carry over its regulator jumper assumptions.

| Connection | DRI0041 terminal |
|---|---|
| Motor supply positive through suitable fuse/disconnect | 9–24V |
| Motor supply negative | PGND |
| ESP32 regulated 3.3 V | +5V reference input |
| ESP32 GPIO25 | ENA |
| ESP32 GPIO26 | IN1 |
| ESP32 GPIO27 | IN2 |
| HL motor's existing paired leads | OUT1 and OUT2 |

The +5V terminal is an INPUT: use 3.3 V with this ESP32, never the L298N's 5 V output
or the motor supply. Power ESP32 from USB initially. Account for the driver's optocoupler
input current (3–11 mA per input) in the controller supply/GPIO budget before connecting
all three boards.

The board has opto-isolated control inputs and no separately listed control-ground pin.
Use the manufacturer's wiring diagram for the actual board; do not invent a control-ground
terminal or automatically transplant the L298N ground arrangement. PGND is motor-power
negative. A deliberate common-ground setup gives up system isolation; do not claim isolation
if USB, instruments, or other wiring joins the two sides.

DFRobot specifies 7–24 V nominal and a 6.5 V lower limit, despite the 9–24V terminal label.
For the previously used 7.4 V supply, measure at the driver under load. Do not raise voltage
beyond the BM70 motor rating to satisfy the printed terminal label. A 2S battery near empty
can approach the driver's undervoltage region.

Insulate exposed underside copper, secure the motor, and use the motor manufacturer's
allowed test conditions. Use a current-limited bench supply for initial work, with the limit
chosen for the motor and wiring; the board's 7 A rating is not a motor current limit.

## First test

1. With motor power OFF, check polarity and reference voltage. Verify control signals are
   low at startup/STOP. Check reset behavior before powering a motor. Review external input
   biasing against the actual input circuit; do not assume optocoupler inputs are ordinary CMOS.
2. Connect only HL. Hold unused channel inputs ENB/IN3/IN4 low using the manufacturer's
   supported input wiring. Upload with motor power off; close the GUI before opening serial.
3. Open serial at 115200 baud. Send each line separately:

   ```text
   STATUS
   ARM
   MOTOR HL 0.15 1000
   ```

4. It must stop and disarm at the pulse deadline. Record movement, loaded supply voltage,
   and current. If it hums without moving, stop rather than repeatedly heating a stalled motor.
   Increase cautiously within the installed firmware's reported limit after checking the load.
5. Re-arm and repeat with `MOTOR HL -0.15 1000`. Verify opposite rotation, then interrupt
   a new pulse using `STOP`. Verify reset leaves it stopped. Recheck USB-loss behavior:
   this local pulse firmware stops at its deadline, not immediately on USB loss.
6. Preserve HL's previously corrected lead order initially. If the installed direction is
   wrong, change either motor lead order (power off) or software inversion, then retest.

Do not reuse the L298N startup percentages as calibrated values for these drivers.
Do not start with the GUI Shuffle or all five motors together.

## Remaining channels

Disconnect power before every wiring change. Test each channel separately before pairs.

| Motor | Driver/channel | PWM | Direction 1 | Direction 2 | Motor outputs |
|---|---|---|---|---|---|
| HL | 1/A | GPIO25 → ENA | GPIO26 → IN1 | GPIO27 → IN2 | OUT1/OUT2 |
| HR | 1/B | GPIO14 → ENB | GPIO13 → IN3 | GPIO23 → IN4 | OUT3/OUT4 |
| VL | 2/A | GPIO32 → ENA | GPIO33 → IN1 | GPIO18 → IN2 | OUT1/OUT2 |
| VR | 2/B | GPIO19 → ENB | GPIO16 → IN3 | GPIO17 → IN4 | OUT3/OUT4 |
| LAT | 3/A | GPIO4 → ENA | GPIO5 → IN1 | GPIO15 → IN2 | OUT1/OUT2 |

Each board needs its reference input connected. Driver 3/B remains unused.
Pin map v2 reserves GPIO21/22 for Bar02/BNO085; LAT now uses GPIO5/15.
Follow wiring.md for the two-wire migration and strapping-pin startup requirements.

After individual forward/reverse/stop tests pass, repeat axis tests and measure combined
current, supply droop, and driver temperature. Physical stopping and boot behavior remain
unverified until measured on the new hardware.

## Verification

Existing desktop tests passed October 20: mixer, parsing, timer wrap, depth conversion,
reversal timing, overflow, boot/disarm, pulse deadlines, STOP, command replacement,
malformed input, and serial flooding. These do not measure physical driver outputs.
PlatformIO was unavailable on this task's command path; no new ESP32 build or upload
was performed. No hardware test results are claimed.

## Manufacturer references

- [Pinout and specifications](https://wiki.dfrobot.com/dri0041)
- [Control truth table and reference input](https://wiki.dfrobot.com/dri0041/docs/18957)
- [Wiring diagram and example](https://wiki.dfrobot.com/dri0041/docs/18958)
