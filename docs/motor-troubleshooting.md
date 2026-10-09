# One-motor troubleshooting: L298N bench module

The current physical bench driver appears to be an L298N, while the original project driver is DRI0041. Do not transfer the DRI0041 power/reference wiring to the L298N. The existing motor firmware uses compatible ENA/IN1/IN2 control signals, but its banner still names DRI0041.

## 1. Serial and timing
Motor supply off. Send STATUS, then ARM, then MOTOR HL 0.30 3000 as separate uppercase lines. Expect PULSE and automatic completion/disarm. STATUS during the pulse shows the commanded ramp, not measured motor speed or current. Do not use arrow keys or backspace in the raw monitor: these bytes are not interpreted as editing by the firmware.

## 2. ESP32 signals without driver
Power everything off before disconnecting. Disconnect all driver signal wires and the motor; leave ESP32 powered only by USB. Measure DC voltage relative to ESP32 GND. Send ARM then MOTOR HL 0.30 3000. After the first 0.6 second of ramp, GPIO26 should be about 3.3 V; GPIO27 about 0 V. GPIO25 carries 1 kHz PWM at 30% duty: a DC meter may show about 1 V, but an oscilloscope is conclusive (0–3.3 V pulses, about 300 us high per 1 ms). All three should return low at completion. Repeat only as needed for separate measurements. Measure actual GPIO labels, not physical pin numbers.

## 3. Driver power, motor disconnected
Supply off for rewiring. Common ESP32/driver/supply-negative ground; 7.4 V to motor supply; 5V-EN regulator jumper installed; ENA jumper removed; driver 5 V terminal left disconnected from ESP32; GPIO25 to ENA, 26 to IN1, 27 to IN2. Keep motor disconnected. Enable supply and measure motor supply relative to driver GND (about 7.4 V) and logic 5 V terminal (about 5 V). Repeat pulse and measure signals at the driver header, not just ESP32. Compare with step 2. A missing signal here indicates wiring/contact/pin mapping trouble.

## 4. Driver output, motor disconnected
Measure OUT1 relative to OUT2 during the pulse, ideally with an oscilloscope. Output should switch during the pulse and stop afterward. A multimeter can indicate activity but PWM averaging and unloaded outputs make its exact reading unreliable. Correct input signals and logic power with no output suggest driver/module failure or misidentified pins.

## 5. Unloaded motor
Only after preceding checks. Supply off; remove propeller, secure motor, connect OUT1/OUT2. Set 7.4 V and a 0.5 A bench supply current limit. Repeat ARM then MOTOR HL 0.30 2000. Record rotation, current, supply voltage, and current-limit indicator. Stop if it does not start; do not leave it stalled or increase the limit blindly. PWM effort does not limit current. BM70 manufacturer lists max load current 4 A; L298 DC absolute maximum is 2 A per channel, and thermal limits may be lower. Use the planned DRI0041 for loaded thrust tests.

Sources: https://www.st.com/resource/en/datasheet/l298.pdf ; https://handsontec.com/dataspecs/module/L298N%20Motor%20Driver.pdf ; https://www.underwaterthruster.com/en-ca/collections/underwater-thruster-set-1/products/apisqueen-2s-lipo-8-4v-28w-bm70-brushed-thruster-for-rov-toy-boats
