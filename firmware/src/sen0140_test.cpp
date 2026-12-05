// Isolated SEN0140 ADXL345 + ITG3200/3205 diagnostic. No motor pins configured.
#include <Arduino.h>
#include <Wire.h>
#ifdef SEN0140_BAR30_TEST
#include <MS5837.h>
MS5837 bar30; bool pressureReady=false; uint32_t pressureLast=0;
void pressureLoop(){
 if(millis()-pressureLast<200)return;
 pressureLast=millis();
 if(!pressureReady){pressureReady=bar30.init();bar30.setModel(MS5837::MS5837_30BA);if(!pressureReady){Serial.println("{\"error\":\"Bar30 init failed\"}");return;}}
 if(!bar30.read()){pressureReady=false;Serial.println("{\"error\":\"Bar30 read failed\"}");return;}
 Serial.printf("{\"sensor\":\"bar30\",\"device_ms\":%lu,\"pressure_mbar\":%.3f,\"temperature_c\":%.3f}\n",(unsigned long)millis(),bar30.pressure(),bar30.temperature());
}
#endif
uint32_t last=0; bool ready=false;
bool rd(uint8_t a,uint8_t r,uint8_t* b,uint8_t n){Wire.beginTransmission(a);Wire.write(r);if(Wire.endTransmission(false))return false;if(Wire.requestFrom(a,n)!=n)return false;for(int i=0;i<n;i++)b[i]=Wire.read();return true;}
bool wr(uint8_t a,uint8_t r,uint8_t v){Wire.beginTransmission(a);Wire.write(r);Wire.write(v);return Wire.endTransmission()==0;}
void setup(){Serial.begin(115200);Wire.begin(21,22);Wire.setClock(100000);Wire.setTimeOut(50);delay(1000);Serial.println("# SEN0140 raw accel/gyro test; SDA21 SCL22; no motor outputs");for(uint8_t a=8;a<120;a++){Wire.beginTransmission(a);if(!Wire.endTransmission())Serial.printf("# ACK 0x%02X\n",a);}}
void loop(){
#ifdef SEN0140_BAR30_TEST
pressureLoop();
#endif
if(millis()-last<100)return;last=millis();
 if(!ready){uint8_t a=0,g=0;bool ar=rd(0x53,0,&a,1),gr=rd(0x68,0,&g,1);Serial.printf("# ID accel_ok=%d accel=0x%02X gyro_ok=%d gyro=0x%02X\n",ar,a,gr,g);ready=ar&&a==0xE5&&gr&&((g&0x7E)==0x68)&&wr(0x53,0x31,0x08)&&wr(0x53,0x2D,0x08)&&wr(0x68,0x3E,0x01)&&wr(0x68,0x16,0x1B)&&wr(0x68,0x15,9);if(!ready){delay(900);return;}delay(100);}
 uint8_t a[6],g[6];if(!rd(0x53,0x32,a,6)||!rd(0x68,0x1D,g,6)){Serial.println("{\"error\":\"SEN0140 I2C read failed\"}");ready=false;return;}
 int16_t av[3],gv[3];for(int i=0;i<3;i++){av[i]=int16_t(uint16_t(a[i*2])|(uint16_t(a[i*2+1])<<8));gv[i]=int16_t((uint16_t(g[i*2])<<8)|g[i*2+1]);}
 Serial.printf("{\"device_ms\":%lu,\"accel_raw\":[%d,%d,%d],\"gyro_raw\":[%d,%d,%d]}\n",(unsigned long)millis(),av[0],av[1],av[2],gv[0],gv[1],gv[2]);
}
