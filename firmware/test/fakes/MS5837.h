#pragma once
extern bool sensorOK;
extern float sensorPressure;
struct MS5837 {
 enum { MS5837_02BA=1 };
 bool init() { return sensorOK; }
 void setModel(int) {} void setFluidDensity(float) {}
 bool read() { return sensorOK; }
 float pressure() { return sensorPressure; } float temperature() { return 20; }
};
