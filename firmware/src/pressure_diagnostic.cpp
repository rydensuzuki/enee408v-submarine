// Diagnostic only: all motor channels held off; normal SDA21/SCL22 only.
#include <Arduino.h>
#include <Wire.h>
#include <MS5837.h>
#include <MotorDriver.h>
#include "board_config.h"
MotorDriver off[5];MS5837 sensor;bool ready=false;uint32_t last=0;
void rawAdc(uint8_t command,const char *name){
    Wire.beginTransmission(0x76);Wire.write(command);unsigned e=Wire.endTransmission();delay(25);
    Wire.beginTransmission(0x76);Wire.write(0x00);unsigned r=Wire.endTransmission();
    unsigned count=(e==0&&r==0)?Wire.requestFrom(uint8_t(0x76),uint8_t(3)):0;
    uint32_t value=0;for(unsigned i=0;i<count;++i)value=(value<<8)|Wire.read();
    Serial.printf("# RAW %s command_status=%u read_status=%u bytes=%u value=%lu\n",name,e,r,count,(unsigned long)value);
}
void inspect(){
    Wire.beginTransmission(0x76);unsigned ack=Wire.endTransmission();
    Serial.printf("# ADDRESS 0x76 status=%u SDA=%d SCL=%d\n",ack,digitalRead(21),digitalRead(22));
    Wire.beginTransmission(0x76);Wire.write(0x1e);Serial.printf("# RESET status=%u\n",Wire.endTransmission());delay(20);
    for(unsigned i=0;i<7;++i){
        Wire.beginTransmission(0x76);Wire.write(0xa0+i*2);unsigned e=Wire.endTransmission();
        unsigned count=e==0?Wire.requestFrom(uint8_t(0x76),uint8_t(2)):0;
        int a=count>=1?Wire.read():-1,b=count>=2?Wire.read():-1;
        Serial.printf("# PROM%u status=%u bytes=%u value=%d\n",i,e,count,a<0||b<0?-1:(a<<8)|b);
    }
    ready=sensor.init();sensor.setModel(DEPTH_SENSOR_MODEL);sensor.setFluidDensity(WATER_DENSITY);
    Serial.printf("# INIT ready=%d model=%u\n",ready,DEPTH_SENSOR_MODEL);
}
void setup(){
    Serial.begin(115200);
    for(unsigned i=0;i<5;++i){off[i].begin(MOTOR_PINS[i],i);off[i].stop(millis());}
    Wire.begin(21,22);Wire.setClock(100000);Wire.setTimeOut(20);delay(1000);inspect();
}
void loop(){
    if(millis()-last>=1000){last=millis();
        if(!ready)inspect();
        else {bool ok=sensor.read();Serial.printf("# PRESSURE uptime=%lu ok=%d mbar=%.3f temp_c=%.3f\n",(unsigned long)millis(),ok,sensor.pressure(),sensor.temperature());rawAdc(0x4a,"D1");rawAdc(0x5a,"D2");if(!ok)ready=false;}
    }
    delay(1);
}
