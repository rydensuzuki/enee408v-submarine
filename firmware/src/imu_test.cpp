#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_LSM9DS1.h>
#ifndef ISOLATED_IMU_TEST
#include <MotorDriver.h>
#include "board_config.h"
#else
constexpr uint8_t SENSOR_SDA=21, SENSOR_SCL=22;
#endif
#ifdef SHARED_PRESSURE_TEST
#include "pressure_air_test.h"
#endif
Adafruit_LSM9DS1 imu(&Wire);
#ifndef ISOLATED_IMU_TEST
MotorDriver disabledMotors[5];
#endif
bool ready=false;
uint32_t lastSample=0,lastInit=0;
bool identity(uint8_t address,uint8_t expected) {
    Wire.beginTransmission(address); Wire.write(0x0F);
    if (Wire.endTransmission(false)!=0) return false;
    if (Wire.requestFrom(address,uint8_t(1))!=1) return false;
    return Wire.read()==expected;
}
// Checked register reads: do not publish partial I2C transactions.
bool readBytes(uint8_t address,uint8_t reg,uint8_t *out,uint8_t count) {
    Wire.beginTransmission(address); Wire.write(reg);
    if(Wire.endTransmission(false)!=0) return false;
    if(Wire.requestFrom(address,count)!=count) return false;
    for(uint8_t i=0;i<count;++i) out[i]=Wire.read();
    return true;
}
int16_t signedWord(const uint8_t *p) { return int16_t(uint16_t(p[0])|(uint16_t(p[1])<<8)); }
bool writeByte(uint8_t address,uint8_t reg,uint8_t value) {
    Wire.beginTransmission(address); Wire.write(reg); Wire.write(value);
    return Wire.endTransmission()==0;
}
void setup() {
    #ifndef ISOLATED_IMU_TEST
    for(unsigned i=0;i<5;++i) {
        disabledMotors[i].begin(MOTOR_PINS[i],i);
        disabledMotors[i].stop(millis());
    }
    #endif
    Serial.begin(115200);
    Wire.begin(SENSOR_SDA,SENSOR_SCL);
    Wire.setClock(100000); Wire.setTimeOut(50);
#ifdef ISOLATED_IMU_TEST
    delay(1000);
    Serial.println("# ISOLATED LSM9DS1 TEST; only SDA21/SCL22 configured; 115200 baud");
    unsigned found=0;
    for(uint8_t address=8;address<120;++address){
        Wire.beginTransmission(address);
        if(Wire.endTransmission()==0){Serial.printf("# I2C ACK 0x%02X\n",address);++found;}
    }
    Serial.printf("# SCAN found=%u; expected 0x6B and 0x1E\n",found);
#else
    Serial.println("# IMU_TEST LSM9DS1; motors held off; SDA21 SCL22");
#endif
}
void loop() {
#ifdef SHARED_PRESSURE_TEST
    pressureAirLoop();
#endif
    const uint32_t now=millis();
    if(!ready) {
        if(now-lastInit<2000) return;
        lastInit=now;
        ready=identity(0x6B,0x68)&&identity(0x1E,0x3D)&&imu.begin();
        if(!ready) {
            Serial.println("{\"error\":\"LSM9DS1 not found at 0x6B/0x1E; check 3V3, GND, SDA21, SCL22\"}");
            return;
        }
        imu.setupAccel(imu.LSM9DS1_ACCELRANGE_2G,imu.LSM9DS1_ACCELDATARATE_119HZ);
        imu.setupGyro(imu.LSM9DS1_GYROSCALE_245DPS);
        imu.setupMag(imu.LSM9DS1_MAGGAIN_4GAUSS);
        // BDU + auto-increment for accel/gyro; BDU for magnetometer.
        if(!writeByte(0x6B,0x22,0x44)||!writeByte(0x1E,0x24,0x40)) {
            ready=false; Serial.println("{\"error\":\"IMU configuration write failed\"}"); return;
        }
    }
    if(now-lastSample<50) return;
    lastSample=now;
    if(!identity(0x6B,0x68)||!identity(0x1E,0x3D)) {
        ready=false; Serial.println("{\"error\":\"IMU I2C connection lost\"}"); return;
    }
    uint8_t ab[6],gb[6],mb[6],tb[2];
    if(!readBytes(0x6B,0x28,ab,6)||!readBytes(0x6B,0x18,gb,6)||
       !readBytes(0x1E,0x28|0x80,mb,6)||!readBytes(0x6B,0x15,tb,2)) {
        ready=false; Serial.println("{\"error\":\"IMU sample I2C read failed\"}"); return;
    }
    float a[3],g[3],m[3];
    for(unsigned i=0;i<3;++i) {
        a[i]=signedWord(ab+2*i)*0.000061f*9.80665f;
        g[i]=signedWord(gb+2*i)*0.00875f*DEG_TO_RAD;
        m[i]=signedWord(mb+2*i)*0.014f;
    }
    // ST datasheet: zero at 25 C, 16 LSB/C; die temperature, uncalibrated.
    float temperature=25.0f+signedWord(tb)/16.0f;
    Serial.printf("{\"device_ms\":%lu,\"acceleration\":[%.6f,%.6f,%.6f],\"gyro\":[%.6f,%.6f,%.6f],\"magnetic\":[%.6f,%.6f,%.6f],\"temperature\":%.3f}\n",
        static_cast<unsigned long>(now),a[0],a[1],a[2],
        g[0],g[1],g[2],m[0],m[1],m[2],temperature);
}
