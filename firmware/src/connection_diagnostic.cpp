// Connection diagnosis only: leave all motor outputs off; optional I2C probe.
#include <Arduino.h>
#include <Wire.h>
#include <MotorDriver.h>
#include "board_config.h"
MotorDriver off[5];
uint32_t lastPrint=0;
void setup() {
    Serial.begin(115200);
    for(unsigned i=0;i<5;++i) { off[i].begin(MOTOR_PINS[i],i); off[i].stop(millis()); }
    Serial.println("# DIAGNOSTIC: motors off; I2C untouched");
}
void loop() {
    if(millis()-lastPrint>=500) {
        lastPrint=millis();
        Serial.printf("# DIAG uptime_ms=%lu heap=%u\n",(unsigned long)millis(),ESP.getFreeHeap());
    }
    delay(1);
}
