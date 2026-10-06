# Verification — October 6, 2026

Both actual ESP32 targets compiled and linked successfully with PlatformIO:

- motor_test: SUCCESS
- depth_test: SUCCESS

Pinned platform: espressif32 6.10.0, esp32dev board, Arduino ESP32 2.0.17 framework.
Sensor dependency: BlueRobotics MS5837 Library 1.1.1.

Desktop C++ tests passed for mixer combinations and scaling, finite numeric parsing,
duration bounds, timer wraparound, pressure-to-depth units, reversal pause, and serial
line overflow recovery.

The actual motor program was also run with fake Arduino GPIO/clock/serial interfaces.
Tests passed for boot-disarmed behavior, rejected unarmed motion, pulse expiration,
immediate STOP, paired heave, replacement of previous motor outputs, rejected malformed
commands, and deadline enforcement despite serial flooding. These tests verify program
behavior, not physical PWM signals or motor electronics.

Python utility syntax checks passed. Logger CLI help was exercised with pyserial installed.
No connected board was uploaded; no motors or sensors were physically tested. The team
must verify the board model/pins, motor polarity/current, input pull-downs, and sensor
accuracy using the included procedures.
