The sensor and motor test package is now on GitHub:
https://github.com/rydensuzuki/enee408v-submarine

Start here:
https://github.com/rydensuzuki/enee408v-submarine/blob/main/docs/team-testing-workflows.md

It covers setup/wiring, bench sensor checks, a manual motor GUI with timed pulses, Pi-over-Ethernet access, staged water checks and an optional timed sensor recording after unplugging Ethernet. The replacement IMU is the DFRobot SEN0140; use the new SEN0140/Bar30 firmware, not the older LSM9DS1 profiles.

Sensor and motor tests currently use separate firmware profiles. Combined sensor monitoring during thrust and closed-loop depth/roll control still need integration and validation. Please save logs and record physical motor directions, power conditions and stop behavior when testing.
