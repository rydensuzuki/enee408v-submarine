Source: https://github.com/bluerobotics/BlueRobotics_MS5837_Library/tree/1.1.1
Fetched October 21, 2026. Original MIT license retained.
Changes: read() returns bool; every Wire.endTransmission() must succeed and every
PROM/ADC requestFrom() must return its requested byte count. Failed acquisition
returns false without calculate(). Compensation equations remain upstream 1.1.1.

Bar30 high-temperature compensation now multiplies dT using 64-bit operands before
squaring; upstream 1.1.1 used a 32-bit product that could overflow. Equations unchanged.
