#pragma once
#include <MS5837.h>
MS5837 bar30;
bool pressureReady=false;
uint32_t pressureLastInit=0,pressureLastRead=0;
void pressureAirLoop() {
    uint32_t now=millis();
    if(!pressureReady) {
        if(now-pressureLastInit<2000) return;
        pressureLastInit=now;
        pressureReady=bar30.init();
        bar30.setModel(MS5837::MS5837_30BA);
        if(!pressureReady) {
            Serial.println("{\"kind\":\"pressure\",\"valid\":false,\"error\":\"Bar30 init failed at 0x76 (no response or calibration CRC failure)\"}");
            return;
        }
    }
    if(now-pressureLastRead<200) return;
    pressureLastRead=now;
    if(!bar30.read()) {
        pressureReady=false;
        Serial.println("{\"kind\":\"pressure\",\"valid\":false,\"error\":\"Bar30 conversion I2C read failed\"}");
        return;
    }
    float p=bar30.pressure(),t=bar30.temperature();
    if(!isfinite(p)||!isfinite(t)||p<0||p>35000||t< -40||t>85) {
        Serial.println("{\"kind\":\"pressure\",\"valid\":false,\"error\":\"Bar30 result outside plausible sensor range\"}");
        return;
    }
    Serial.printf("{\"kind\":\"pressure\",\"valid\":true,\"device_ms\":%lu,\"pressure_mbar\":%.3f,\"temperature\":%.3f}\n",static_cast<unsigned long>(millis()),p,t);
}
