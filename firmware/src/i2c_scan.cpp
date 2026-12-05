#include <Arduino.h>
#include <Wire.h>
#include <MotorDriver.h>
#include "board_config.h"
MotorDriver motors[5];
void setup(){
 Serial.begin(115200);
 for(unsigned i=0;i<5;++i){motors[i].begin(MOTOR_PINS[i],i); motors[i].stop(millis());}
 Wire.begin(21,22); Wire.setClock(100000); Wire.setTimeOut(50);
 delay(1000);
 Serial.println("# I2C SCAN SDA21 SCL22 100kHz; motor outputs off");
}
void loop(){
 unsigned found=0,errors=0;
 Serial.printf("# SCAN idle SDA=%d SCL=%d\n",digitalRead(21),digitalRead(22));
 for(uint8_t address=8;address<120;++address){
  Wire.beginTransmission(address); uint8_t result=Wire.endTransmission();
  if(result==0){Serial.printf("# ACK 0x%02X\n",address);++found;
   if(address==0x6A||address==0x6B||address==0x1C||address==0x1E){
    Wire.beginTransmission(address);Wire.write(0x0F);
    if(Wire.endTransmission(false)==0 && Wire.requestFrom(address,uint8_t(1))==1) Serial.printf("# WHO_AM_I 0x%02X = 0x%02X\n",address,Wire.read());
   }
  }else if(result!=2){++errors;Serial.printf("# BUS_ERROR addr=0x%02X code=%u\n",address,result);}
 }
 Serial.printf("# SCAN COMPLETE found=%u bus_errors=%u\n",found,errors);delay(3000);
}
