#pragma once
#include <stdint.h>
#ifndef DEG_TO_RAD
#define DEG_TO_RAD 0.017453292519943295f
#endif
struct Adafruit_LSM9DS1 {
    enum { LSM9DS1_ACCELRANGE_2G, LSM9DS1_ACCELDATARATE_119HZ, LSM9DS1_GYROSCALE_245DPS, LSM9DS1_MAGGAIN_4GAUSS };
    template<class T> explicit Adafruit_LSM9DS1(T*) {}
    bool begin() { return true; }
    void setupAccel(int,int) {}
    void setupGyro(int) {}
    void setupMag(int) {}
};
