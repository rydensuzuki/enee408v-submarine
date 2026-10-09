#pragma once
#include <stdint.h>
// Classic ESP32-WROOM development board (presentation ESP32), NOT S3/WROVER.
// Verify pin labels on the physical board before connecting motor power.
// Each DRI0041 channel: PWM enable, IN1, IN2. All pins are output capable.
struct MotorPins { uint8_t pwm, in1, in2; bool inverted; };
constexpr MotorPins MOTOR_PINS[5] = {
    {25, 26, 27, false}, // HL: driver 1 A
    {14, 13, 23, false}, // HR: driver 1 B
    {32, 33, 18, false}, // VL: driver 2 A
    {19, 16, 17, false}, // VR: driver 2 B; GPIO16/17 assume WROOM, no PSRAM
    {4, 22, 21, false},  // LAT: driver 3 A
};
// Dedicated depth-test wiring: these pins overlap motor direction pins.
// The two firmwares are intentionally standalone; disconnect ALL driver control
// wiring before depth tests. Assign different pins before future integration.
constexpr uint8_t DEPTH_SDA = 21;
constexpr uint8_t DEPTH_SCL = 22;
constexpr uint32_t PWM_HZ = 1000; // DRI0041 minimum valid pulse is 5 us
constexpr uint8_t PWM_BITS = 10;
constexpr float BENCH_MAX_EFFORT = 0.50f;
constexpr uint32_t MAX_PULSE_MS = 3000;
constexpr uint32_t REVERSE_PAUSE_MS = 150;
constexpr float RAMP_PER_SECOND = 0.5f;
constexpr float WATER_DENSITY = 997.0f;
constexpr uint32_t DEPTH_INTERVAL_MS = 200;
constexpr unsigned ZERO_SAMPLES = 25;
