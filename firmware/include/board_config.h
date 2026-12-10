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
    {4, 5, 15, false},  // LAT: driver 3 A
};
// Temporary distance_motor_test reuses 21/22 as UART RX/TX with ALL I2C devices disconnected.
// Unified pin map revision 4: GPIO21/22 reserved for shared Bar02/BNO085 I2C.
// LAT direction wires moved to GPIO5/15. Both are strapping pins: see wiring.md.
constexpr uint8_t SENSOR_SDA = 21;
constexpr uint8_t SENSOR_SCL = 22;
constexpr uint8_t DEPTH_SDA = SENSOR_SDA;
constexpr uint8_t DEPTH_SCL = SENSOR_SCL;
// Optional BNO085 interrupt; input-only pin. IMU acquisition is not implemented here.
constexpr uint8_t IMU_INT = 34;
// All three SEN0598 sensors now connect to Pi 4 UART3/4/5, NOT this ESP32.
// GPIO0/2/12 are deliberately unassigned. GPIO35/36/39 are spare inputs.
constexpr uint8_t USB_RX=3,USB_TX=1;
constexpr uint8_t ASSIGNED_PINS[] = {
    MOTOR_PINS[0].pwm,MOTOR_PINS[0].in1,MOTOR_PINS[0].in2,
    MOTOR_PINS[1].pwm,MOTOR_PINS[1].in1,MOTOR_PINS[1].in2,
    MOTOR_PINS[2].pwm,MOTOR_PINS[2].in1,MOTOR_PINS[2].in2,
    MOTOR_PINS[3].pwm,MOTOR_PINS[3].in1,MOTOR_PINS[3].in2,
    MOTOR_PINS[4].pwm,MOTOR_PINS[4].in1,MOTOR_PINS[4].in2,
    SENSOR_SDA,SENSOR_SCL,IMU_INT,
    USB_RX,USB_TX
};
constexpr bool uniquePins(unsigned i=0,unsigned j=1) {
    return i>=sizeof(ASSIGNED_PINS)/sizeof(ASSIGNED_PINS[0]) ? true :
        j>=sizeof(ASSIGNED_PINS)/sizeof(ASSIGNED_PINS[0]) ? uniquePins(i+1,i+2) :
        ASSIGNED_PINS[i]!=ASSIGNED_PINS[j] && uniquePins(i,j+1);
}
static_assert(uniquePins(), "Motor, I2C, USB and interrupt pins must not overlap");
constexpr bool rangePinsReleased(unsigned i=0) {
    return i>=sizeof(ASSIGNED_PINS)/sizeof(ASSIGNED_PINS[0]) ? true :
        ASSIGNED_PINS[i]!=0 && ASSIGNED_PINS[i]!=2 && ASSIGNED_PINS[i]!=12 &&
        ASSIGNED_PINS[i]!=35 && ASSIGNED_PINS[i]!=36 && ASSIGNED_PINS[i]!=39 && rangePinsReleased(i+1);
}
static_assert(rangePinsReleased(), "Former ESP32 range pins must stay unassigned in v4");
constexpr uint32_t PWM_HZ = 1000; // DRI0041 minimum valid pulse is 5 us
constexpr uint8_t PWM_BITS = 10;
constexpr float BENCH_MAX_EFFORT = 0.50f;
constexpr float WATER_MAX_EFFORT = 1.0f;
constexpr uint32_t MAX_PULSE_MS = 3000;
constexpr uint32_t REVERSE_PAUSE_MS = 150;
constexpr float RAMP_PER_SECOND = 0.5f;
// Connected sensor C1=30486 and air-pressure diagnostics match MS5837-30BA.
// 0 = Bar30 / MS5837-30BA; 1 = Bar02 / MS5837-02BA. Set for actual hardware.
constexpr uint8_t DEPTH_SENSOR_MODEL=0;
static_assert(DEPTH_SENSOR_MODEL<=1, "Depth model must be 0 (Bar30) or 1 (Bar02)");
constexpr float WATER_DENSITY = 997.0f;
constexpr uint32_t DEPTH_INTERVAL_MS = 200;
constexpr unsigned ZERO_SAMPLES = 25;
