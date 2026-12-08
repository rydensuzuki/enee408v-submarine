#include <Arduino.h>
#include <Wire.h>
#include <BenchCore.h>
#include <MotorDriver.h>
#include "pitch_control.h"
using pitch_control::V;
MotorDriver motors[5];bench::LineReader lines;
bool sensor=false,drivers=false,zeroed=false,referenced=false,running=false;
V gravity{},zero{},direction{},sum{};
uint32_t lastSample=0,lastGood=0,lastOutput=0,lastReport=0,heartbeat=0,started=0;
uint32_t lastInit=0;
unsigned capture=0,samples=0;float pitch=0,target=0;
const char *reason="Boot: stopped";
bool rd(uint8_t reg,uint8_t *out,uint8_t n){Wire.beginTransmission(0x53);Wire.write(reg);if(Wire.endTransmission(false))return false;if(Wire.requestFrom(uint8_t(0x53),n)!=n)return false;for(unsigned i=0;i<n;i++)out[i]=Wire.read();return true;}
bool wr(uint8_t reg,uint8_t value){Wire.beginTransmission(0x53);Wire.write(reg);Wire.write(value);return Wire.endTransmission()==0;}
bool initSensor(){uint8_t id=0;bool ok=rd(0,&id,1)&&id==0xE5&&wr(0x31,0x08)&&wr(0x2C,0x0A)&&wr(0x2D,0x08);Serial.printf("# ADXL345 init=%d id=0x%02X\n",ok,id);return ok;}
void stop(const char *why){running=false;target=0;for(auto &m:motors)m.stop(millis());reason=why;}
void scan(){stop("I2C scan: stopped");capture=0;for(uint8_t a=8;a<120;a++){Wire.beginTransmission(a);if(!Wire.endTransmission())Serial.printf("# I2C ACK 0x%02X\n",a);}Serial.println("# I2C scan complete");}
void command(char *s){
 if(!s){stop("Command overflow");return;}
 if(!strcmp(s,"STOP")){capture=0;stop("Stopped by operator");}
 else if(!strcmp(s,"SCAN")){scan();}
 else if(!strcmp(s,"ZERO")){stop("Capturing zero: hold still");zeroed=referenced=false;capture=1;samples=0;sum={};}
 else if(!strcmp(s,"REF")){stop("Capturing nose-up reference: hold still");referenced=false;if(zeroed){capture=2;samples=0;sum={};}else reason="Capture zero first";}
 else if(!strcmp(s,"START")){
  stop("Start rejected: calibration/sensor not ready");
  if(drivers&&sensor&&zeroed&&referenced&&!capture&&millis()-lastGood<150&&fabsf(pitch)<3){running=true;started=heartbeat=millis();reason="Running: 60 second maximum";}
  else if(zeroed&&referenced&&fabsf(pitch)>=3)reason="Return within 3 degrees of zero before Start";
 }else if(!strcmp(s,"PING")){if(running&&millis()-heartbeat<1000)heartbeat=millis();}
 else if(strcmp(s,"STATUS")){stop("Unknown command");}
}
void setup(){
 Serial.begin(115200);drivers=true;for(unsigned i=0;i<5;i++)drivers=motors[i].begin(MOTOR_PINS[i],i)&&drivers;stop("Boot: stopped");
 Wire.begin(21,22);Wire.setClock(100000);Wire.setTimeOut(30);
 sensor=initSensor();
 Serial.println("# SEN0140 PITCH_P1; 1 percent/degree; ceiling 30 percent; motors VL VR only");
}
void loop(){
 uint32_t now=millis();
 if(!sensor&&!running&&now-lastInit>=1000){lastInit=now;zeroed=referenced=false;sensor=initSensor();if(sensor)reason="IMU reconnected: capture zero again";}
 if(running&&(now-heartbeat>=1000||now-started>=60000||now-lastGood>=150))stop("Heartbeat, runtime or sensor timeout");
 for(unsigned i=0;i<32&&Serial.available();i++)lines.accept(char(Serial.read()),command);
 now=millis();
 if(now-lastSample>=20){
  lastSample=now;uint8_t b[6];
  if(sensor&&rd(0x32,b,6)){
   V g{float(int16_t(uint16_t(b[0])|(uint16_t(b[1])<<8))),float(int16_t(uint16_t(b[2])|(uint16_t(b[3])<<8))),float(int16_t(uint16_t(b[4])|(uint16_t(b[5])<<8)))};
   float norm=sqrtf(pitch_control::dot(g,g));
   if(norm<180||norm>330||!pitch_control::unit(g)){stop("Acceleration outside static tilt range");capture=0;}
   else {
    gravity=g;lastGood=millis();
    if(capture){
     if(samples){V avg=sum;pitch_control::unit(avg);if(pitch_control::dot(avg,g)<.9986f){capture=0;reason="Calibration moved: retry while stationary";}}
     if(capture){sum={sum.x+g.x,sum.y+g.y,sum.z+g.z};samples++;
      if(samples>=50){pitch_control::unit(sum);if(capture==1){zero=sum;zeroed=true;reason="Zero saved: tilt nose up 5 to 60 degrees and capture direction";}
       else {referenced=pitch_control::reference(zero,sum,direction);reason=referenced?"Nose-up direction saved: return to zero":"Reference must be 5 to 60 degrees from zero";}capture=0;}}
    }
    if(referenced)pitch=pitch_control::angle(zero,direction,g);
    if(running){V axis=pitch_control::cross(zero,direction);if(fabsf(pitch_control::dot(g,axis))>.5f||fabsf(pitch)>60)stop("Tilt outside test envelope");}
   }
  }else {sensor=false;capture=0;zeroed=referenced=false;stop("IMU read failed: checking connection");}
 }
 now=millis();if(running&&now-lastGood>=150)stop("Sensor timeout");
 target=running?pitch_control::effort(pitch):0;
 if(now-lastOutput>=10){float dt=fminf((now-lastOutput)/1000.0f,.05f);lastOutput=now;for(unsigned i=0;i<5;i++){motors[i].set((i==2||i==3)?target:0);motors[i].update(now,dt);}}
 if(now-lastReport>=100){lastReport=now;Serial.printf("{\"protocol\":\"PITCH_P1\",\"device_ms\":%lu,\"sensor\":%s,\"zeroed\":%s,\"referenced\":%s,\"capturing\":%u,\"running\":%s,\"pitch\":%.2f,\"target\":%.3f,\"vl\":%.3f,\"vr\":%.3f,\"reason\":\"%s\"}\n",(unsigned long)now,sensor?"true":"false",zeroed?"true":"false",referenced?"true":"false",capture,running?"true":"false",pitch,target,motors[2].actual(),motors[3].actual(),reason);}
}
