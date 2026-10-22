#include <Arduino.h>
#include <RangeIO.h>
#include <MotorDriver.h>
#include <BenchCore.h>
#include "board_config.h"
MotorDriver motors[5]; RangeTelemetry ranges; bench::LineReader lines;
void stopAll() { for(auto& motor:motors) motor.stop(millis()); }
void command(char* line) {
    stopAll(); // This sensor-only image can NEVER arm or move a motor.
    if(line && !strcmp(line,"STATUS")) Serial.println("# RANGE_TEST pin map v3; all motors held off");
    else Serial.println("# RANGE_TEST sensor-only; motor commands disabled");
}
void setup() {
    Serial.begin(115200);
    for(unsigned i=0;i<5;++i) { motors[i].begin(MOTOR_PINS[i],i);motors[i].stop(millis()); }
    ranges.begin();
    Serial.println("# RANGE_TEST pin map v3; SENSOR TX voltage must be ESP32-safe");
    Serial.println("# FORMAT: RANGE,timestamp_ms,FRONT|SIDE|REAR,distance_mm,valid,status");
}
void loop() {
    for(unsigned i=0;i<32 && Serial.available();++i) lines.accept(char(Serial.read()),command);
    ranges.update();
}
